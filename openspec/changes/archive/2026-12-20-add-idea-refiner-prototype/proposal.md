# Proposal

## Why

Stakeholders who finish the Idea Refiner (`Phase.REFINE`) hold a typed `IdeaBrief` (`idea_brief.json` / `idea_brief.md`) before the full requirements interview runs, yet they cannot generate a visual concept prototype from it because `extract_prototype_spec_input()` requires `FR-`, `US-`, or `KPI-` rows. Because the refiner deliberately mints zero requirement rows, stakeholders miss the chance to react to concrete screen sketches when changing direction is cheapest. This change adds an on-demand `source_kind: "idea_brief"` profile to the existing prototype stack so a first concept prototype can be generated directly from an `IdeaBrief` without inventing fake requirement IDs or clobbering Functional Specification Document (FSD)-backed prototypes.

## What Changes

- Add a `source_kind` discriminator (`"spec" | "idea_brief"`, default `"spec"`) to `Prototype` and `PrototypeWire`, omitting `"source_kind"` from canonical JSON when `"spec"` so existing FSD-backed `ir_sha256` hashes remain unchanged.
- Extend Prototype IR lint and coverage rules to accept brief claim IDs (`c[0-9]{1,3}`) without `non_standard_req_ref` warnings when `source_kind == "idea_brief"`, enforce `unconfirmed_claim_missing_disclosure` when an unconfirmed claim lacks a `note`/`badge` disclosure on a screen referencing it, validate `row_classifications[i].req_id` against `known_ids`, exclude `scope_out` IDs from `known_ids`, and flag unknown IDs as dangling.
- Add module constant `CONCEPT_MAX_SCREENS = 6` (zero new config knobs or `config.yaml` edits) and `extract_prototype_input_from_brief()` enforcing `lint_idea_brief`, the locked `3×10` `(status, field)` routing table (zero-confirmed refusal, `scope_out` winning over `inferred`, `unknown` excluded from rows), concise leading-phrase `actors` extraction, and `<= 60` usable brief claims for single-call Stage 1.
- Extend inline Stage 1, Stage 2, and optional grounded review prompt builders in `src/ba_agent/prototype_authoring.py` (not files under `prompts/`) for `source_kind == "idea_brief"`, keeping `"spec"` prompts unchanged.
- Write non-clobbering flat concept bundle files (`concept_prototype.html`, `concept_prototype_ir.json`, `concept_prototype_coverage.json`, `concept_prototype_metadata.json`) on demand, never auto-running inside `_step_refine`, and exclude `concept_prototype_*` from default `GET /api/sessions/{session_id}/export` unless `?include_concept=true`.
- Add a separate `CONCEPT_UI_STRINGS` table (`en` and draft `es`) overlaid only when `source_kind == "idea_brief"`, keeping `"spec"` HTML and `boot_json.strings` byte-identical.
- Extend feedback ingestion (`ingest_prototype_feedback`) to join `c1..cN` refs against `IdeaBrief.claims` read-only (sharing the `IdeaBriefWire` loader with `<session_dir>/idea_brief.json` fallback), add optional `claim_field` / `claim_status` / `claim_clipped` / `claim_proposed_by` fields to `RequirementFeedbackGroup`, and emit `concept_prototype_feedback_report.json`, `concept_prototype_feedback_report.md`, and `concept_prototype_open_questions.md` without mutating SQLite.
- Add `--source {auto,spec,idea_brief}` (default `"auto"`, session-only for v1) to `ba-agent prototype generate` and `ingest-feedback`, and `source: "auto" | "spec" | "idea_brief"` to `POST /api/sessions/{session_id}/prototype`.

## Capabilities

### New Capabilities

None — all four affected capabilities already exist under `openspec/specs/`.

### Modified Capabilities

- `prototype-ir`: Support `source_kind: "idea_brief"` discriminator with backward-compatible `"spec"` canonical hashing, brief claim ID (`c[0-9]{1,3}`) validation, hard `unconfirmed_claim_missing_disclosure` lint, `row_classifications` dangling checks, and coverage auditing.
- `prototype-authoring`: Add session-only on-demand concept-prototype authoring from `IdeaBrief` (`CONCEPT_MAX_SCREENS = 6`, `<= 60` usable claims, `lint_idea_brief` + zero-confirmed refusal, locked `3×10` routing, concise leading-phrase actors), non-clobbering `concept_prototype_*` bundle outputs, opt-in `?include_concept=true` export, and `auto` / `spec` / `idea_brief` source selection on CLI and HTTP entrypoints.
- `prototype-rendering`: Overlay `CONCEPT_UI_STRINGS` (`en` / draft `es`) for `source_kind == "idea_brief"` exploratory concept banners, claim panel labels, error wording, and brief-claim coverage summaries while keeping `"spec"` HTML byte-identical.
- `prototype-feedback`: Join feedback references (`c1..cN`) against `IdeaBrief.claims` read-only via the shared `IdeaBriefWire` loader, populate optional `claim_*` metadata fields on `RequirementFeedbackGroup`, disambiguate `--source auto` via `ir_sha256`, and write `concept_prototype_feedback_report.{json,md}` and `concept_prototype_open_questions.md` without mutating `SessionState`.

## Impact

- Code: `src/ba_agent/prototype_ir.py`, `src/ba_agent/prototype_authoring.py`, `src/ba_agent/prototype_renderer.py`, `src/ba_agent/prototype_feedback.py`, `src/ba_agent/cli.py`, `src/ba_agent/server/app.py`.
- Config: **None** (`config.py` and `config.yaml` untouched; `CONCEPT_MAX_SCREENS = 6` is a module constant).
- Tests: `tests/test_prototype_ir.py`, `tests/test_prototype_authoring.py`, `tests/test_prototype_renderer.py`, `tests/test_prototype_feedback.py`.
- Existing behavior: No edits to `prompts/`, `src/ba_agent/prototype_qa.py`, `config.yaml`, or `openspec/specs/`; `source_kind == "spec"` hashes, HTML bytes, filenames, and defaults remain unchanged; risk class is `HIGH` (`AGENTS.md` §13), verified offline with no live E2E leg scheduled.
