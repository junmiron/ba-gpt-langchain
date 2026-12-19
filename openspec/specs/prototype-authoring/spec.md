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

### Requirement: Idea-brief extraction preserves provenance boundaries, exclusions, and caps
The system SHALL extract concept-prototype inputs from a session's `IdeaBrief` on demand (decoding `IdeaBriefWire` from `SessionState.idea_brief` or `<session_dir>/idea_brief.json`) after running `lint_idea_brief`, enforcing the ordered `3×10` `(status, field)` table, refusing briefs with lint errors, zero confirmed claims outside `scope_out`, or more than 60 usable claims, and extracting concise actor IDs.

#### Scenario: Invalid, corrupt, zero-confirmed, or oversized brief is refused without writing files
- **WHEN** concept-prototype generation runs on a corrupt `idea_brief` payload, a brief failing `lint_idea_brief`, a brief with zero confirmed claims outside `scope_out` (including inferred-only briefs), or more than 60 usable claims
- **THEN** authoring raises `PrototypeAuthoringError` (CLI exits non-zero, HTTP returns `409`) without writing partial concept bundle files

#### Scenario: Ordered claim routing preserves distinct roles and concise actor IDs
- **WHEN** `extract_prototype_input_from_brief` processes a valid brief containing `scope_out` (any status), `unknown`, `confirmed` (including `assumptions` and clipped claims), `inferred` (including `assumptions`), prose `actors`, `objections`, and missing readiness fields
- **THEN** `scope_out` beats `inferred` and routes exclusively to exclusions, `unknown` claims are omitted from rows, confirmed claims (including confirmed `assumptions`) map under `c<n>` with clipped IDs flagged, `inferred` claims carry localized unconfirmed prefixes and join `unconfirmed_ids`, `actors` yield concise leading-phrase IDs with fallback `primary_user`/`operator`, and objections and missing readiness entries travel as context

### Requirement: Concept-prototype authoring uses a bounded screen cap and non-clobbering bundle
When authoring from an `IdeaBrief`, the system SHALL run on demand (never inside `Phase.REFINE`), cap planned screens at `min(max_screens, 6)` using a module constant, emit flat `concept_prototype.html`, `concept_prototype_ir.json`, `concept_prototype_coverage.json`, and `concept_prototype_metadata.json` files without overwriting `prototype_*`, and preserve `BA_EVAL_ENABLED` byte parity.

#### Scenario: Brief-sourced generation writes four flat concept files without clobbering spec outputs
- **WHEN** on-demand concept-prototype generation runs for a persisted session
- **THEN** the four `concept_prototype_*` files are written with matching canonical SHA-256 digests, metadata records `source_kind: "idea_brief"`, `brief_readiness` (`{"ready", "missing"}`), `unconfirmed_claim_ids`, `clipped_claim_ids`, `title_clipped`, `hypothesis_clipped`, `scope_out_count`, and `open_objections_count`, existing `prototype_*` and `idea_brief.*` files stay untouched, and `BA_EVAL_ENABLED=0` vs `1` produces byte-identical HTML

#### Scenario: Concept screen budget caps Stage 1 planning and grounded review matches brief IDs
- **WHEN** `author_prototype_ir` runs with `source_kind="idea_brief"` and default config
- **THEN** Stage 1 planning and lint stay on the single-call path enforcing `min(max_screens, 6)` (`6`) rather than `max_screens` (`12`), and optional grounded review retains findings citing known brief claim IDs (`c[0-9]{1,3}`) embedded in prose evidence

### Requirement: CLI, HTTP, and export entrypoints support explicit and automatic source selection
The system SHALL accept `source` (`"auto"`, `"spec"`, or `"idea_brief"`, defaulting to `"auto"`) on `POST /api/sessions/{session_id}/prototype` and `--source` on session-scoped `ba-agent prototype generate`, preferring spec rows in `"auto"` mode, falling back to `IdeaBrief` when no `FR-`/`US-`/`KPI-` rows exist, and excluding `concept_prototype_*` from default export ZIPs unless opted in.

#### Scenario: Auto source selects spec rows when present and IdeaBrief otherwise
- **WHEN** `generate_prototype_for_session` or `POST /api/sessions/{session_id}/prototype` is invoked with `source="auto"`
- **THEN** sessions with `FR-`/`US-`/`KPI-` rows stay on `"spec"` (`prototype.html`), sessions with only an `IdeaBrief` select `"idea_brief"` (`concept_prototype.html`), and sessions with neither fail cleanly (`PrototypeAuthoringError` / HTTP `409` / CLI non-zero)

#### Scenario: Explicit idea_brief source runs even when spec rows exist
- **WHEN** a session has both FSD rows and an `IdeaBrief`, and prototype generation is called with `source="idea_brief"` (or `--source idea_brief`)
- **THEN** generation uses the `IdeaBrief`, writes `concept_prototype_*`, and leaves existing `prototype_*` artifacts untouched

#### Scenario: Default export ZIP excludes concept prototype files unless opted in
- **WHEN** `GET /api/sessions/{session_id}/export` is called on a session containing `concept_prototype_*` artifacts
- **THEN** the default ZIP excludes files prefixed with `concept_prototype_`, whereas `GET /api/sessions/{session_id}/export?include_concept=true` includes them
