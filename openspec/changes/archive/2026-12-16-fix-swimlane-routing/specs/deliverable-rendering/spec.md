# Spec Delta

## MODIFIED Requirements

### Requirement: Graphviz neato -n swimlane renderer for process kind
The renderer chain SHALL register a `GraphvizRenderer` for kind `"process"` that computes own-grid swimlane coordinates (`Inter-Regular.ttf`), invokes `neato -n2 -Tsvg` via an argument list (no shell) with `stdin`, timeout, and output size cap, strips XML declarations/DOCTYPE/comments/`<title>` tags, injects `bands_friendly` lane headers and hairline dividers, namespaces ids per kind, and records the pinned Graphviz version in provenance.

#### Scenario: Process SVG normalised with kind-namespaced ids and determinism
- **WHEN** `render_process_svg` renders the same `ProcessDiagram` twice with the same slug on one machine
- **THEN** both outputs are byte-identical SVGs free of XML declarations, DOCTYPE, and `<title>`, with `-graph`, `-n-`, `-e-`, and `-l-` ids

## ADDED Requirements

### Requirement: Swimlane edges route around node boxes with clear labels
Rendered swimlane diagrams SHALL keep every edge segment outside the interior of any node box it does not attach to, keep self-loop edges visible, and place each edge label on the routing grid clear of node boxes and other labels instead of leaving placement to Graphviz's default splines.

#### Scenario: Skip and back edges stay outside every node
- **WHEN** forward, skip, and back edges between node boxes are routed
- **THEN** every route is axis-aligned and no segment of any route passes through the interior of any box

#### Scenario: A self-loop stays visible
- **WHEN** a single edge whose source and destination are the same node is routed
- **THEN** the route carries at least four distinct points (a visible loop, not a collapsed stub)

#### Scenario: A rendered multi-screen flow has no line through any node
- **WHEN** a multi-screen process IR with skip and back edges is rendered to SVG and geometrically verified
- **THEN** the verification report is ok (no edge line crosses a node interior) and the verified edge count equals the IR's edge count