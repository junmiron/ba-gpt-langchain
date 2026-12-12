## ADDED Requirements

### Requirement: Graphviz neato -n swimlane renderer for process kind
The renderer chain SHALL register a `GraphvizRenderer` for kind `"process"` that computes own-grid swimlane coordinates (`Inter-Regular.ttf`), invokes `neato -n -Tsvg` via an argument list (no shell) with `stdin`, timeout, and output size cap, strips XML declarations/DOCTYPE/comments/`<title>` tags, injects `bands_friendly` lane headers and hairline dividers, namespaces ids per kind, and records the pinned Graphviz version in provenance.

#### Scenario: Process SVG normalised with kind-namespaced ids and determinism
- **WHEN** `render_process_svg` renders the same `ProcessDiagram` twice with the same slug on one machine
- **THEN** both outputs are byte-identical SVGs free of XML declarations, DOCTYPE, and `<title>`, with `-graph`, `-n-`, `-e-`, and `-l-` ids

### Requirement: C4 diagrams routed via mmdc with calibrated config and C4-only landscape fallback
`C4Diagram` IR SHALL emit calibrated `%%{init: {"c4": ...}}%%` Mermaid code routed through the existing `mmdc` lane, and Typst PDF figure preparation MAY rotate ONLY C4 diagrams onto landscape figure pages (`#page(flipped: true)`) when portrait scaling drops effective text below `7.0 pt` and landscape scaling improves legibility.

#### Scenario: Landscape page allowed for wide C4, disallowed for vertical process
- **WHEN** a wide C4 SVG and a vertical `process` SVG are prepared for Typst
- **THEN** `DiagramFigure.landscape` may be `True` for the C4 figure when landscape improves scale above `7.0 pt`, and MUST stay `False` for the `process` figure
