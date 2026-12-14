# Proposal: Add Prototype IR (`add-prototype-ir`)

## Why
Customers struggle to validate abstract specification registers without seeing concrete screens, yet asking a local 35B-A3B model to generate raw HTML/JSX fails on syntax, leaks active content, and drops requirement traceability. Introducing a typed, validated Prototype IR ensures models output structured JSON only, enabling deterministic linting, width/size/screen budgets, requirement coverage auditing, and Graphviz screen-flow conversion.

## What Changes
- Add Pydantic v2 Prototype IR models (`Prototype`, `Screen`, `Element`, `Action`, `Dataset`, `ScreenPlan`, `RowClassification`, per-type props models for all 22 Catalog v1 elements) in `src/ba_agent/prototype_ir.py`.
- Add list-with-id wire schemas (`RowClassificationWire`, `ScreenPlanWire`, `RowClassificationBatchWire`, `ScreenPlanOutlineWire`, `Stage2ScreenOutput`, `PrototypeWire`), deterministic wire-to-internal converters (`RowClassification` carrying `forced_noted: bool = False`), and `strict_json_schema()` export for local OpenAI-compatible `json_schema` strict decoding.
- Add deterministic linters (`lint_screen_plan`, `lint_row_classifications`, `lint_prototype`) enforcing archetypes/slots, props validation, navigation reachability and return paths, empty/error states, active-content/HTML/URL exclusion, synthetic-data heuristics, and element (`<= 40`)/screen/size/Graphviz width budgets.
- Add set-membership coverage (`compute_prototype_coverage`) over `FR-`/`US-`/`KPI-` rows (`shown`/`noted`/`non-ui`/`gap`) with `non-ui` audit and `INT-`/`NFR-`/`DAT-` supporting ref validation, where **`"shown"` means referenced by at least one non-note element's `req_refs` (not that the behaviour is demonstrated/simulated)** and `enforce_user_story_not_non_ui` prevents any `US-` row from remaining `non-ui` (reclassified to `noted` with `forced_noted=True` and original reason in `non_ui_audit`).
- Add `plan_to_flow_ir()` converting a `ScreenPlan` or `Prototype` into a budget-enforced `ProcessDiagram` (`<= 24` nodes, `<= 737 pt`) with unused-actor lane pruning, customer-readable `"+N more screens"` (`"+1 more screen"`) summary labels, normalized real screen IDs in `flow_ledger`, and `canonical_prototype_json()` / `prototype_ir_sha256()`.

## Capabilities

### New Capabilities
- `prototype-ir`: Typed Prototype IR and wire schemas, strict JSON Schema export, deterministic linting and budgets, requirement coverage auditing, canonical SHA-256 hashing, and `ProcessDiagram` screen-flow conversion.

### Modified Capabilities
- None. Existing `deliverable-qa` and `spec-traceability` workflows are untouched until authoring hooks arrive in `add-prototype-authoring`.

## Impact
- **Code**: New module `src/ba_agent/prototype_ir.py` only; no pipeline or config changes (default behavior unchanged).
- **Tests**: New unit and adversarial test suite `tests/test_prototype_ir.py` plus 3 synthetic golden IR fixtures in `tests/golden/prototype_irs.py`.
- **Verification**: Strict-mode `json_schema` live probe against `http://127.0.0.1:8080/v1` (`Qwen4-35B-A3B`).
