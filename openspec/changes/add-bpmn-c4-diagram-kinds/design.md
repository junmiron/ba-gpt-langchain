## Context

Gate G1 decisions (`.scratch/changes/diagram-ir/S1_S3_RESULTS.md`) and pre-P6 calibration measurements (`.scratch/changes/diagram-ir/P6_CALIBRATION.md`):
- **Process lane (`Graphviz 16.1.0`, `neato -n`, `bands_friendly`):** Own-grid layout using `vendor/fonts/Inter-Regular.ttf` keeps `proc_small` (`489 pt`), `proc_typical` (`525 pt`), `proc_mid_3lane` (`15n`, `3 lanes`, `498.5 pt` -> `10.35 pt` effective), and `proc_mid_4lane` (`16n`, `4 lanes`, `688.9 pt` -> `7.49 pt` effective) at `>= 7.0 pt` effective node font. Side-by-side parallel fanout across 4+ lanes (`proc_large`, `1086 pt` -> `4.75 pt`) breaches `737.0 pt`. Replacing an arbitrary node-count-only guess with **`MAX_PROCESS_NATURAL_WIDTH_PT = 737.0`** (alongside hard cap `MAX_PROCESS_NODES = 24`) ties collapse directly to `effective_node_pt >= 7.0`. Over-budget diagrams collapse excess detail with a `FidelityLedgerEntry` (never landscape for tall vertical swimlanes).
- **C4 lane (`mmdc 12.2.0`):** `UpdateLayoutConfig(...)` had `0` effect in Mermaid `12.2.0`, whereas `%%{init: {"c4": {"c4ShapeInRow": 2|3, "c4BoundaryInRow": 1, "diagramMarginX": 16, "diagramMarginY": 8, "c4ShapeMargin": 20, "c4ShapePadding": 12, "width": 160, "height": 55, "*FontSize": 16, "messageFontSize": 14}}}%%` (preserved by `clean_mermaid`) reduces `C4Context` to `668.5x529.5` (`7.37 pt` portrait) and 8-element `C4Container` to `704.0x820.0` (`7.00 pt` conservative portrait / `7.99 pt` actual `.c4-type`). `MAX_C4_ELEMENTS = 9` keeps elements bounded; landscape (`#page(flipped: true)`) is enabled ONLY for C4 when portrait effective font falls below `7.0 pt` and landscape scaling improves legibility.

## Goals / Non-Goals

- Goals:
  - Ship Graphviz `neato -n` `bands_friendly` renderer for `process` diagrams under `diagram.authoring: ir`, falling back to `mmdc` only when `neato` is unavailable.
  - Label rendered process figures `"process flow (BPMN-style)"` with shapes `{start, end, task, xor, and}` and conditional dashed edges; make no BPMN 2.0 conformance claim and do not bundle `bpmn-js`.
  - Ship `C4Diagram` IR JSON schema + deterministic lint + `MAX_C4_ELEMENTS = 9` budget + calibrated `to_mermaid_c4()` emitter + `element_ref` traceability.
  - Add Check 8 geometry verification, per-kind banding fixtures (`cuts.json`), and adversarial tests for geometry/leaks/fallback.
- Non-Goals:
  - No Graphviz C4 emitter and no PlantUML jar.
  - No flip of `diagram.authoring` default (stays `"mermaid"` until the post-P6/P7 flip gate).
  - No edits to existing frozen prompt templates under `prompts/`.

## Decisions

- **Subprocess safety (`graphviz_swimlane.py`)**: Invoke `neato -n -Tsvg` with an argument list (`shell=False`), DOT on `stdin`, `30s` timeout, and `5 MiB` SVG output cap. Strip `<?xml`, `<!DOCTYPE`, comments, and Graphviz `<title>` elements, decode `&#45;`, inject `bands_friendly` lane headers + hairline dividers, set root `<svg id="{slug}">`, and apply `normalise_svg`. Record `PINNED_GRAPHVIZ_VERSION = "16.1.0"` and detected version in provenance.
- **Process width budget (`enforce_process_width_budget`)**: Measure `natural_w_pt` using `build_dot(..., font_file=DEFAULT_FONT_FILE)`. If `len(ir.nodes) > 24` or `natural_w_pt > 737.0`, iteratively collapse unreferenced/leaf tasks or non-gateway intermediate tasks (recording a `FidelityLedgerEntry` per removed/merged node with reason `"natural width exceeds 737.0 pt (effective font < 7.0 pt)"` or `"node budget"`) while keeping connectivity, `start`, `end`, and `step_ref` coverage intact where possible. Never use landscape orientation for tall swimlanes.
- **C4 IR & fallback (`c4_ir.py`, `typst.py`)**: `C4Diagram` covers `c4_context`, `c4_container`, and `c4_component`. `to_mermaid_c4` emits plain-text escaped Mermaid C4 with calibrated `%%{init: {"c4": ...}}%%` header (`c4ShapeInRow=2` for `<= 5` elements else `3`). Typst `DiagramFigure.landscape` activates ONLY when `diagram_type` starts with `"c4_"` and `eff_portrait_pt < 7.0` and `landscape_scale > portrait_scale`.
- **Cross-platform determinism**: Pinned Graphviz `16.1.0` matches exact SHA-256 within one `(platform, version)` pair; cross-platform validation uses Check 8 tolerance geometry checks.

## Risks / Trade-offs

- **Cross-platform Graphviz binary availability**: When `neato` is missing on a minimal host, `diagram.authoring: ir` degrades gracefully via `mmdc` using the derived Mermaid text (`render_process_with_fallback`) and records the rejected/missing Graphviz attempt in provenance.
- **Banding fixture stability**: `tests/fixtures/diagrams/process_swimlane.svg` and `c4_container.svg` pin `Graphviz 16.1.0` + `mmdc 12.2.0` outputs on Windows so `cuts.json` assertions remain fast, deterministic, and independent of external binaries during offline QA tests.
