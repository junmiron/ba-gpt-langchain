# prototype-authoring Specification

## Purpose

Defines on-demand two-stage prototype authoring from a persisted `SessionState` via strict JSON Schema calls, bounded fix rounds without silent truncation, optional grounded self-review, and the flat `prototype_*` CLI and HTTP bundle entrypoints.

## Requirements

### Requirement: On-demand session extraction preserves spec identifiers and session language
The system SHALL extract specification inputs (`FR-`, `US-`, `INT-`, `NFR-`, `DAT-`, `KPI-` rows, actors, sensitive sponsor tokens, and `UC-` context) from a persisted `SessionState` on demand without executing in `Phase.DIAGRAM` or `write_deliverables`, resolving the session language (`override` → session attribute → `"en"`) independently of localization branch state.

#### Scenario: Empty specification ledger is refused cleanly
- **WHEN** `generate_prototype_for_session` is invoked for a session lacking any `FR-`, `US-`, or `KPI-` rows
- **THEN** authoring raises `PrototypeAuthoringError` (CLI exits non-zero, HTTP returns `409`) without writing partial prototype files

#### Scenario: Session language flows end-to-end into prompts, lint, and rendered HTML
- **WHEN** a session specifies language `"es"` (or `--lang es` / request `language="es"`)
- **THEN** Stage 1/Stage 2 prompts instruct writing in `"es"`, deterministic lint validates script hygiene for `"es"`, and `prototype.html` renders `<html lang="es">` with `UI_STRINGS["es"]`

### Requirement: Two-stage strict-JSON-schema authoring runs a bounded fix loop without silent truncation
The system SHALL author `ScreenPlanWire` (Stage 1) and per-screen `Stage2ScreenOutput` (Stage 2) via `strict: true` JSON Schema calls, retrying failing plans or individual screens with typed lint errors for at most `max_fix_rounds` (`<= 2`), without auto-injecting elements, dropping non-empty screens, or silently truncating text.

#### Scenario: Bounded fix loop repairs lint errors within two rounds and halts when exhausted
- **WHEN** Stage 2 initially returns `empty_screen_slots`, `dangling_slot_element`, `text_too_long`, or `unexpected_script_character` errors
- **THEN** the authoring loop targets the failing screen with the exact typed findings, repairs it within `<= 2` rounds while leaving all strings untruncated, and stops cleanly after `max_fix_rounds` if errors persist

### Requirement: Optional grounded review documents its shared-model limitation
When `prototype.review` is enabled (`true`, default `false`), the system SHALL execute one structured review pass over the assembled prototype, retain only findings grounded in known specification row IDs, and record open findings plus the permanent caveat that the reviewer shares the author's local model inside `prototype_metadata.json`.

#### Scenario: Default configuration skips review while opt-in review filters ungrounded findings
- **WHEN** `prototype.review` is `false`
- **THEN** zero review model calls run; when `true`, only findings citing known spec row IDs are retained and `model_caveat` documents the shared local model

### Requirement: Flat prototype bundle and on-demand entrypoints preserve existing deliverables and eval parity
The system SHALL expose `ba-agent prototype generate <session_id>` and `POST /api/sessions/{session_id}/prototype`, emitting only flat `prototype.html`, `prototype_ir.json`, `prototype_coverage.json`, and `prototype_metadata.json` into the session output folder, recording `flow_ledger` and `t4_rubric_status: "open"`, and producing byte-identical output regardless of `BA_EVAL_ENABLED`.

#### Scenario: Persisted session produces four flat prototype files without mutating existing deliverables
- **WHEN** on-demand prototype generation runs via CLI or `POST /api/sessions/{session_id}/prototype`
- **THEN** the four flat `prototype_*` files are written with matching canonical SHA-256 hashes, flow-collapse ledger entries are captured in `prototype_metadata.json`, `functional_specification.md` and `metadata.json` remain untouched, and `BA_EVAL_ENABLED=0` vs `1` writes byte-identical `prototype.html`

### Requirement: Actor ids fold diacritics before slugifying
The system SHALL derive IR actor ids from role names by folding diacritics to their ASCII equivalents before replacing non-id characters, so an accented role name yields a readable whole-word id with no placeholder underscore; lane headers derived from those ids therefore read as words rather than fragments.

#### Scenario: Accented role name produces a readable actor id
- **WHEN** the role name "Dirección de Siniestros" is derived into an IR actor id
- **THEN** the id is "direccion_de_siniestros" (the accented character folds to its ASCII letter, leaving no "_" placeholder)
