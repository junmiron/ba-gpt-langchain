# Tasks: Add Prototype IR (`add-prototype-ir`)

## 1. IR & Wire Schemas (`src/ba_agent/prototype_ir.py`)
- [x] 1.1 Define primitives (`ID`, `PROTOTYPE_ID_PATTERN`, `Text`, `Archetype`, `SlotName`, `ARCHETYPE_SLOTS`, `StateName`, `ElementType`, `ActionKind`, `EventTrigger`, `SkinName`) and budget constants (`uv run --no-sync pytest tests/test_prototype_ir.py -v` -> 22 passed).
- [x] 1.2 Define per-type Pydantic props models (`ConfigDict(extra="forbid")`) for all 22 Catalog v1 element types (`PROPS_MODELS`) and discriminated `ElementWire` union (`22 passed`).
- [x] 1.3 Define internal models (`Action`, `Element`, `Screen`, `Dataset`, `FlowEdge`, `RowClassification`, `ScreenPlanItem`, `ScreenPlan`, `Prototype`) and wire models (`ScreenPlanWire`, `ScreenWire`, `Stage2ScreenOutput`, `PrototypeWire`) (`22 passed`).
- [x] 1.4 Implement `wire_to_screen`, `wire_to_prototype`, `prototype_to_wire`, and `strict_json_schema` (`test_strict_json_schema_structure_for_stage1_and_stage2` passed).

## 2. Deterministic Lint, Coverage, Flow Conversion & Hashing
- [x] 2.1 Implement `lint_screen_plan` and `lint_prototype` enforcing unique IDs, archetype slots, nesting DAG (`<= 4`), per-type props, action targets, reachability, return paths, empty/error state or `state_waiver`, HTML/JS/URL exclusion, synthetic-data warnings, and screen/element/column/row/byte/flow-width budgets.
- [x] 2.2 Implement `compute_prototype_coverage` over `FR-`/`US-`/`KPI-` (`shown`/`noted`/`non-ui`/`gap`), `non_ui_audit`, `supporting_refs` (`INT-`/`NFR-`/`DAT-`), `UC-` context exclusion, and `dangling_refs`.
- [x] 2.3 Implement `plan_to_flow_ir` producing a `ProcessDiagram` with `flow_start`/`flow_end` obeying 24-node / 737 pt budgets via `enforce_process_width_budget`.
- [x] 2.4 Implement `canonical_prototype_json` and `prototype_ir_sha256`.

## 3. Golden Fixtures & Tests (`tests/golden/prototype_irs.py`, `tests/test_prototype_ir.py`)
- [x] 3.1 Port the 3 golden IRs (`order_checkout_01`, `invoice_approval_02`, `ticket_triage_05`) as fixtures and verify wire conversion, lint cleanliness, and determinism twice (`test_golden_irs_wire_roundtrip_lint_coverage_and_determinism` passed for all 3).
- [x] 3.2 Test `strict_json_schema` output structure (`additionalProperties: false`, all properties `required`, field `title` preserved) for `ScreenPlanWire` and `Stage2ScreenOutput`.
- [x] 3.3 Add adversarial tests for mismatched props, HTML/JS/URL injection, unreachable/dead-end screens, missing empty/error state vs `state_waiver`, all budgets (screens, elements, depth, columns, rows, bytes, 24-node / 737 pt flow width), and synthetic-data warnings.
- [x] 3.4 Test `compute_prototype_coverage` across `shown`, `noted`, `non-ui`, `gap`, `INT-`/`NFR-`/`DAT-` supporting refs, `UC-` context rows, and `dangling_refs`.
- [x] 3.5 Test `plan_to_flow_ir` against `lint_process_diagram`, `render_process_svg` (real Graphviz `neato`), and budget collapse ledger entries.

## 4. Strict-Mode Probe, Verification & Ledger
- [x] 4.1 Probe real Stage-1 (`ScreenPlanWire`) and Stage-2 (`Stage2ScreenOutput`) schemas with `strict: true` against `http://127.0.0.1:8080/v1` (`Qwen4-35B-A3B`) — 3/3 HTTP 200 and Pydantic `model_validate_json` passed (`stage1`: 3.60s, 1435 reasoning / 615 output tokens; `stage2_checkout_form`: 4.88s, 2173 reasoning / 1191 output tokens; `stage2_invoice_queue`: 3.24s, 1513 reasoning / 1016 output tokens).
- [x] 4.2 Run Tier 2 verification in isolated worktree (`ruff check`, `ruff format --check`, `mypy src` 51 files, `config_audit.py` 81 fields/0 dead/0 drift, `check_workspace.py`, `openspec validate --all --strict` 11/11 -> all exit 0; full offline `pytest -q` -> `1198 passed, 1 skipped [AutoGen sibling dir absent beside worktree], 1 deselected`, exit 0).
- [x] 4.3 Empty `.scratch/tmp/`, record `LOW` entry in `docs/e2e_pending.md`.
