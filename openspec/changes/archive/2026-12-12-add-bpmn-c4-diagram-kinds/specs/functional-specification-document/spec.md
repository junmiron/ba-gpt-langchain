## ADDED Requirements

### Requirement: Process diagram uses BPMN-style subset without conformance claim
When `diagram.authoring` is `"ir"`, process diagrams SHALL render using the BPMN-style symbol subset (`start` thin circle, `end` thick circle, `task` rounded box, `xor` diamond `X`, `and` diamond `+`, dashed conditional edges) labelled `"process flow (BPMN-style)"` with no BPMN 2.0 conformance claim and without bundling `bpmn-js`.

#### Scenario: Process figure disclosure labels BPMN-style subset only
- **WHEN** an IR-authored `process` diagram is rendered to HTML
- **THEN** its figure caption or metadata carries `"process flow (BPMN-style)"` and makes no conformance claim

### Requirement: Calibrated process natural-width budget and ledger collapse
A `ProcessDiagram` whose Graphviz own-grid natural width exceeds `737.0 pt` (below `7.0 pt` effective node font at `469 pt` content width) or whose node count exceeds `24` SHALL collapse detail deterministically and record each omitted step in a `FidelityLedgerEntry` rather than silently shrinking typography or using landscape pages.

#### Scenario: Over-wide swimlane collapses with fidelity ledger entry
- **WHEN** a `ProcessDiagram` measures wider than `737.0 pt`
- **THEN** `enforce_process_width_budget` reduces the graph until `natural_w <= 737.0 pt` (when structurally possible) and emits a non-empty `FidelityLedgerEntry` list

### Requirement: C4 architecture diagrams authored as JSON IR
When `diagram.authoring` is `"ir"` and the specification brief warrants system or container context, diagram planning SHALL support including a C4 diagram (`c4_context`, `c4_container`, or `c4_component`) selected from the closed kind set within `max_diagrams`, authored strictly as `C4Diagram` JSON IR with a `9`-element budget and deterministic `to_mermaid_c4()` emission.

#### Scenario: C4 over-budget collapses via ledger
- **WHEN** a `C4Diagram` contains more than `9` elements
- **THEN** `enforce_c4_element_budget` retains at most `9` elements and records omitted elements in `FidelityLedgerEntry` rows
