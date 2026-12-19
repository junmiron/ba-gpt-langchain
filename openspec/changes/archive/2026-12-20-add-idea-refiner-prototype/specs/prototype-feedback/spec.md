# Spec Delta

## ADDED Requirements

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
