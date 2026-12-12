## 1. Pre-P6 Calibration & OpenSpec Proposal

- [x] 1.1 Run P6 calibration checks in `.scratch/changes/diagram-ir/P6_CALIBRATION.md` (`proc_mid_3lane` 15n/3l `498.5x916.0`, `proc_mid_4lane` 16n/4l `688.9x916.0` vs `737.0 pt`; Mermaid `12.2.0` `%%{init: {"c4": ...}}%%` reducing `C4Context` to `668.5x529.5` and 8-elem `C4Container` to `704.0x820.0`).
- [x] 1.2 Author `openspec/changes/add-bpmn-c4-diagram-kinds/` and validate strictly with `openspec validate add-bpmn-c4-diagram-kinds --strict`.

## 2. Graphviz Swimlane Renderer & Geometry Gate

- [x] 2.1 Implement `src/ba_agent/graphviz_swimlane.py` (`build_dot`, `render_process_svg`, `bands_friendly` lane injection, SVG normalisation, `PINNED_GRAPHVIZ_VERSION = "16.1.0"`, safe subprocess execution, `measure_process_width`, `enforce_process_width_budget` at `737.0 pt` + 24 nodes, Check 8 `verify_svg_geometry`).
- [x] 2.2 Register `GraphvizRenderer` (`kind="process"`) in `src/ba_agent/diagram_renderers.py` while leaving the `mermaid` chain unchanged.

## 3. C4 IR Schema, Emitter & Authoring Prompt

- [x] 3.1 Implement `src/ba_agent/c4_ir.py` (`C4Diagram`, `C4Element`, `C4Boundary`, `C4Relationship`, lint, `MAX_C4_ELEMENTS = 9` budget ledger, `canonical_c4_json`, `c4_sha256`, `to_mermaid_c4` with calibrated `%%{init: {"c4": ...}}%%`, `element_link_verdicts`).
- [x] 3.2 Add `prompts/c4_author.md.j2` and register `C4AuthorContext` in `src/ba_agent/prompt_context.py` without editing existing frozen templates.

## 4. Pipeline, Typst Landscape Fallback & QA Integration

- [x] 4.1 Wire closed-set kind selection (`process`, `c4_context`/`c4_container`, `max_diagrams <= 3`), Graphviz rendering + `mmdc` fallback, `"process flow (BPMN-style)"` labeling, and C4 `element_ref` traceability into `schemas.py`, `roles/diagram.py`, `workflow.py`, `export.py`, and `spec.py`.
- [x] 4.2 Wire C4-only landscape fallback (`#page(flipped: true)`), effective minimum font helper, C4 JSON/DOT leak & disclosure checks, and `c4_sha256` hash audit into `artifacts/typst.py`, `artifacts/html.py`, `artifacts/qa.py`, and `svg_checks.py`.
- [x] 4.3 Generate per-kind banding fixtures (`process_swimlane.svg`, `c4_container.svg`) and update `tests/fixtures/diagrams/cuts.json`.

## 5. Verification & Ledger

- [x] 5.1 Add `tests/test_bpmn_c4_kinds.py` with unit, integration, determinism (run twice), and adversarial tests (geometry failures, C4 JSON leak, landscape allowed only for C4, default `authoring: mermaid` byte-identical).
- [x] 5.2 Run full Tier 2 (`ruff check`, `ruff format --check`, `mypy src`, `config_audit`, `check_workspace.py`, `openspec validate --all --strict`, determinism check twice, full offline `pytest -q`: `1172 passed, 1 deselected`) and log P6 in `docs/e2e_pending.md` (`HIGH`, opt-in behind `diagram.authoring=ir`).
