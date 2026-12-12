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
1. **Separate wire models from internal IR maps**: `ScreenWire` and `Stage2ScreenOutput` represent `slots`, `elements`, `on`, and `datasets` as lists of objects with explicit `id`/`event`/`slot` keys and a discriminated union on `ElementWire.type`. `wire_to_screen` and `wire_to_prototype` validate uniqueness before constructing the internal dict-keyed `Screen` and `Prototype`.
2. **All budgets enforced in lint before rendering**: `len(screens) <= 12`, `len(elements) <= 40`, nesting depth `<= 4`, table columns `<= 8`, dataset rows `<= 10`, canonical JSON bytes (`warn > 128 KiB`, `fail > 256 KiB`), and Graphviz screen-flow width (`<= 24` nodes, `<= 737.0 pt`). Note `plan_to_flow_ir(..., enforce_budget=True)` also supports deterministic collapse with `FidelityLedgerEntry` records for oversized plans.
3. **Regex-safe flow endpoints**: Synthetic endpoints use `flow_start` (`kind="start"`) and `flow_end` (`kind="end"`) to satisfy `process_ir.ID_PATTERN` (`^[a-z][a-z0-9_]{0,39}$`).
4. **Coverage boundary**: Coverage ratio denominator is `FR-` + `US-` + `KPI-` rows (split into `shown`, `noted`, `non-ui` with one-line reason, `gap`). `INT-`/`NFR-`/`DAT-` references are checked as supporting refs and reported alongside any dangling refs; `UC-` rows are ignored as planner context.

## Risks / Trade-offs
- **Discriminated union size in strict JSON Schema**: A 22-member `anyOf` union inside `Stage2ScreenOutput` may challenge local structured decoding latency or grammar compilation. Mitigation: probe the exact schema against `Qwen4-35B-A3B` on `127.0.0.1:8080` at the end of Q2 before starting Q3, and stop immediately if strict mode fails.
