# prototype-feedback Specification

## Purpose

Defines stakeholder feedback JSON bundle validation, `ir_sha256` mismatch detection, read-only mapping back to `Prototype` IR elements and `SessionState` requirements via scoped DOM IDs, and emission of per-requirement/per-screen reports and open questions.

## Requirements

### Requirement: Prototype feedback schema validates exported review bundles and warns on IR hash mismatch
The system SHALL validate exported stakeholder feedback JSON bundles against `PrototypeFeedbackBundle` (`prototype_id`, `ir_sha256`, `reviewer`, `created`, `items[]` with `screen`, `element`, `state`, `req_refs`, `kind`, `text`) and SHALL record an explicit non-fatal mismatch warning whenever `ir_sha256` differs from `prototype_ir_sha256(proto)`.

#### Scenario: Mismatched ir_sha256 emits a prominent warning without dropping matching feedback
- **WHEN** `ingest_prototype_feedback` processes a bundle whose `ir_sha256` differs from `prototype_ir_sha256(proto)`
- **THEN** `ir_sha256_match` is `false`, a clear hash-mismatch warning is recorded in both report JSON and Markdown, and matching screens/elements still resolve

#### Scenario: Malformed bundle or invalid feedback kind is rejected cleanly
- **WHEN** a feedback file contains invalid JSON, an unknown `kind`, or empty comment text
- **THEN** schema validation fails with a clear error (`cli` exits `1`)

### Requirement: Feedback ingestion joins items per requirement and per screen without mutating SessionState
The system SHALL normalize scoped DOM IDs (`el-{screen}--{el}`), join each feedback item to its `Prototype` IR screen/element and `SessionState` specification row read-only, write `prototype_feedback_report.json`, `prototype_feedback_report.md`, and `prototype_open_questions.md`, and NEVER mutate the persisted `SessionState` in SQLite (deferring typed IR patches to a later change).

#### Scenario: Headless Chromium comment export round-trips cleanly through ingest-feedback CLI
- **WHEN** a stakeholder opens rendered `prototype.html` (with `id="el-{screen}--{el}"` elements) in Chromium, creates comments, exports feedback JSON, and runs `ba-agent prototype ingest-feedback <session_id> <feedback_file>`
- **THEN** every comment resolves to its exact IR `screen`, IR `element`, scoped `dom_id`, and joined specification row text inside `prototype_feedback_report.*`, `question` items appear in `prototype_open_questions.md`, and `SessionState` in SQLite remains byte-identical

#### Scenario: Unknown screen, element, or requirement IDs are surfaced as warnings
- **WHEN** a feedback item references a missing `screen`, missing `element`, or unknown `req_ref`
- **THEN** ingestion records a descriptive warning without crashing and keeps the comment visible in the screen/unmatched section

### Requirement: Feedback ingestion joins concept-prototype comments to IdeaBrief claims read-only
When ingesting feedback for an `"idea_brief"` prototype, the system SHALL resolve `c1..cN` references read-only against `IdeaBrief.claims`, populate optional `claim_*` metadata fields on `RequirementFeedbackGroup`, emit concept-specific warning wording, write non-clobbering concept report files, and never mutate SQLite `SessionState`.

#### Scenario: Concept feedback resolves brief claims and leaves SQLite unchanged
- **WHEN** `ingest_prototype_feedback` runs on a feedback bundle referencing an `"idea_brief"` prototype and brief claim IDs such as `c1` and `c2`
- **THEN** each matched `RequirementFeedbackGroup` populates `claim_field`, `claim_status`, `claim_clipped`, and `claim_proposed_by` alongside `spec_kind`/`spec_title`/`spec_text`, warnings reference `concept_prototype_ir.json` and brief claims, the three report files (`concept_prototype_feedback_report.json`, `concept_prototype_feedback_report.md`, `concept_prototype_open_questions.md`) are written, and `SessionState` in SQLite stays byte-identical

#### Scenario: Spec feedback leaves optional claim metadata fields unset
- **WHEN** `ingest_prototype_feedback` runs on a `"spec"` prototype
- **THEN** `claim_field`, `claim_status`, `claim_clipped`, and `claim_proposed_by` remain `None` on every `RequirementFeedbackGroup` and existing `prototype_feedback_*` / `prototype_open_questions.md` outputs remain unchanged

#### Scenario: CLI ingest-feedback disambiguates concept_prototype_ir.json and loads idea_brief.json fallback
- **WHEN** `ba-agent prototype ingest-feedback <session_id> <feedback_file>` runs with `--source idea_brief`, or with `--source auto` when only `concept_prototype_ir.json` exists or when the feedback bundle's `ir_sha256` matches `concept_prototype_ir.json`
- **THEN** the CLI loads `concept_prototype_ir.json`, resolves the brief via the shared loader (including `<session_dir>/idea_brief.json` fallback), and writes `concept_prototype_feedback_report.json`, `concept_prototype_feedback_report.md`, and `concept_prototype_open_questions.md`
