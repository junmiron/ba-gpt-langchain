# Design: Prototype IR (`add-prototype-ir`)

## Context
`ba_agent` needs an intermediate representation for interactive HTML prototypes analogous to `ProcessDiagram` for swimlanes: the local 35B-A3B model produces only schema-validated JSON, never raw HTML, CSS, JS, or URLs. Q0 and PS1 established that OpenAI `json_schema` strict mode requires flat list-with-id models without dynamic dictionary keys, and `ProcessDiagram` enforces `^[a-z][a-z0-9_]{0,39}$` IDs (no leading underscores) plus the 24-node / 737.0 pt natural-width budget.

## Goals / Non-Goals
- **Goals**:
  - Define immutable, strictly typed Pydantic v2 models for both internal IR (`elements` dict, `datasets` dict, `slots` dict) and model-facing wire schemas (`list[...]` with `id`, `extra="forbid"`, discriminated union per element type).
  - Export OpenAI/llama.cpp `strict: true` JSON Schemas cleanly from wire models and verify on `Qwen4-35B-A3B`.
  - Enforce structural, navigation, state-coverage, active-content security, privacy, and size/width/node budgets deterministically in `lint_prototype` and `lint_screen_plan`.
  - Compute set-membership coverage across `FR-`/`US-`/`KPI-` rows and produce valid `ProcessDiagram` instances via `plan_to_flow_ir`.
- **Non-Goals**:
  - HTML/CSS/JS rendering, daisyUI asset vendoring, or headless Chromium QA (`add-prototype-renderer`).
  - `PrototypeConfig` keys in `config.py`/`config.yaml` (deferred until each knob is read by `add-prototype-renderer` / `add-prototype-authoring` so `config_audit.py` remains clean).
  - LLM authoring prompts or deliverable pipeline wiring (`add-prototype-authoring`).

## Decisions
1. **Separate wire models from internal IR maps**: `RowClassificationWire`, `ScreenPlanWire`, `RowClassificationBatchWire`, `ScreenPlanOutlineWire`, `Stage2ScreenOutput`, and `PrototypeWire` keep strict LLM wire JSON schemas cleanly list-with-id (`3` fields on `RowClassificationWire`) without dynamic keys or internal flags like `RowClassification.forced_noted`. `wire_to_screen` and `wire_to_prototype` validate uniqueness before constructing internal `Screen` and `Prototype` maps.
2. **All budgets enforced in lint before rendering**: `len(screens) <= 12`, `len(elements) <= 40`, nesting depth `<= 4`, table columns `<= 8`, dataset rows `<= 10`, canonical JSON bytes (`warn > 128 KiB`, `fail > 256 KiB`), and Graphviz screen-flow width (`<= 24` nodes, `<= 737.0 pt`). `plan_to_flow_ir(..., enforce_budget=True)` prunes unused actor lanes, collapses excess steps using customer-readable `"+N more screens"` (`"+1 more screen"`) labels instead of internal jargon, and normalises real screen IDs into `FidelityLedgerEntry` records.
3. **Regex-safe flow endpoints**: Synthetic endpoints use `flow_start` (`kind="start"`) and `flow_end` (`kind="end"`) to satisfy `process_ir.ID_PATTERN` (`^[a-z][a-z0-9_]{0,39}$`).
4. **Coverage boundary & `US-` invariant**: Coverage ratio denominator is `FR-` + `US-` + `KPI-` rows (`shown`, `noted`, `non-ui`, `gap`). **`"shown"` means referenced by at least one non-note element's `req_refs` (set membership), not that the behaviour is demonstrated or simulated.** `enforce_user_story_not_non_ui` reclassifies any `US-` row marked `"non-ui"` to `"noted"` with `forced_noted=True` and preserves the original `reason` in `non_ui_audit`. `INT-`/`NFR-`/`DAT-` references are validated as supporting refs alongside dangling refs; `UC-` rows stay planner context only.

## Risks / Trade-offs
- **Discriminated union size in strict JSON Schema**: A 22-member `anyOf` union inside `Stage2ScreenOutput` may challenge local structured decoding latency or grammar compilation. Mitigation: probe the exact schema against `Qwen4-35B-A3B` on `127.0.0.1:8080` at the end of Q2 before starting Q3, and stop immediately if strict mode fails.
