## Why

P5 (`add-process-diagram-ir`) introduced `ProcessDiagram` IR behind `diagram.authoring` (default `mermaid`), still rendering through Mermaid/mmdc. Spike S1 (`Graphviz 16.1.0`, `neato -n`, `bands_friendly`) and follow-up pre-P6 calibrations (`.scratch/changes/diagram-ir/P6_CALIBRATION.md`) established that:
1. Own-grid swimlane layout + `neato -n` routing produces true vertical swimlanes with zero geometry violations and clean page-band cuts (`straddling_weight=1`), keeping `<= 737.0 pt` natural width (`>= 7.0 pt` effective node font at `469 pt` A4 content width) through 16-node / 4-lane linear flows and failing cleanly only when wide side-by-side fanout exceeds `737.0 pt` (e.g. `proc_large` at `1086.0 pt`).
2. Mermaid `12.2.0` C4 (`C4Context` and `C4Container`) passes SVG acceptance (`<text>` native labels, `0` `<foreignObject>`) and, when configured via `%%{init: {"c4": {"c4ShapeInRow": 2|3, "c4BoundaryInRow": 1, "diagramMarginX": 16, "width": 160, "*FontSize": 16}}}%%`, fits portrait at `>= 7.0 pt` conservative font (`668.5x529.5` for `C4Context`, `704.0x820.0` for 8-element `C4Container`).

This change adds the Graphviz BPMN-style process lane (`process`), C4 IR (`C4Diagram` -> `to_mermaid_c4` via `mmdc`), width/element budgets with fidelity ledger collapse, Check 8 geometry verification, per-kind banding fixtures, and kind selection. Default `diagram.authoring: mermaid` output remains byte-identical.

## What Changes

- Add `src/ba_agent/graphviz_swimlane.py`: own-grid vertical swimlane layout, `build_dot`, subprocess `neato -n -Tsvg` execution (argument list, stdin, timeout, byte cap, Graphviz `16.1.0` version pin), `bands_friendly` lane injection, SVG normalisation (XML decl/DOCTYPE/comments/`<title>` removal + kind-namespaced ids), calibrated natural-width budget (`<= 737.0 pt` -> `>= 7.0 pt` effective font, ledger collapse, no landscape for tall swimlanes), and `verify_svg_geometry` (Check 8).
- Register `GraphvizRenderer` in `src/ba_agent/diagram_renderers.py` for `kind="process"` while leaving the `mermaid` chain unchanged.
- Add `src/ba_agent/c4_ir.py`, `prompts/c4_author.md.j2`, and `C4AuthorContext` in `src/ba_agent/prompt_context.py`: `C4Diagram` JSON IR, lint, `MAX_C4_ELEMENTS = 9` budget ledger, `canonical_c4_json`/`c4_sha256`, calibrated `to_mermaid_c4()` emitter (`%%{init: {"c4": ...}}%%`), and `element_ref` set-membership traceability.
- Wire closed-set kind planning (`process`, `c4_context`/`c4_container`, `max_diagrams <= 3`), C4-only landscape page fallback in `artifacts/typst.py`, C4 IR JSON / DOT QA & HTML disclosure in `artifacts/{qa,html}.py` and `svg_checks.py`, and per-kind banding fixtures in `tests/fixtures/diagrams/cuts.json`.

## Capabilities

- `functional-specification-document`: BPMN-style process labeling (`"process flow (BPMN-style)"`), width budget ledger, C4 IR authoring behind `diagram.authoring: ir`, and closed-set kind selection.
- `spec-traceability`: C4 `element_ref` set-membership verification alongside `step_ref`.
- `deliverable-rendering`: `GraphvizRenderer` (`neato -n`, `bands_friendly`) for `process` and calibrated `mmdc` + C4-only landscape fallback for C4.
- `deliverable-qa`: Geometry verifier (Check 8), effective font/text checks, C4 JSON/DOT leak detection, and per-kind `cuts.json` fixtures.

## Impact

- Affected files: `src/ba_agent/{graphviz_swimlane,c4_ir,diagram_renderers,svg_checks,process_ir,prompt_context,schemas,spec,workflow}.py`, `src/ba_agent/roles/diagram.py`, `src/ba_agent/artifacts/{typst,html,qa}.py`, `prompts/c4_author.md.j2`, `tests/fixtures/diagrams/`, and `tests/test_bpmn_c4_kinds.py`.
- Default `diagram.authoring: mermaid` remains byte-identical.
