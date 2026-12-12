## ADDED Requirements

### Requirement: Authoring mode configuration selects process IR or Mermaid
The system SHALL expose `diagram.authoring` (`mermaid` or `ir`) defaulting to `mermaid`, keeping Mermaid output unchanged by default while enabling `ProcessDiagram` IR authoring when set to `ir`.

#### Scenario: Default mermaid authoring preserves legacy path
- **WHEN** `diagram.authoring` is `mermaid` (default)
- **THEN** the diagram generator authors raw Mermaid via `prompts/diagram.md.j2` and emits no `process_diagram.json`

#### Scenario: IR authoring emits canonical JSON and derived Mermaid
- **WHEN** `diagram.authoring` is `ir`
- **THEN** the author produces a validated `ProcessDiagram` JSON payload with plain-text labels
- **AND** the pipeline derives Mermaid compatibility source deterministically via `to_mermaid` and writes `process_diagram.json` beside `process_diagram.mmd`

### Requirement: Deterministic IR node budget and fidelity ledger
When an IR diagram exceeds the node budget cap (`24`), the system SHALL deterministically collapse excess tail tasks instead of silently dropping detail and SHALL record a structured fidelity ledger entry naming the collapsed ids and reason.

#### Scenario: Over-budget IR collapsed with ledger entry
- **WHEN** a `ProcessDiagram` contains more than `24` nodes
- **THEN** `enforce_node_budget` reduces the graph to at most `24` lint-clean nodes
- **AND** a `collapse` entry naming every collapsed node id is appended to `fidelity_ledger` and exported in `metadata.json`

### Requirement: Opt-in bounded semantic review with grounded patches
When `diagram.authoring` is `ir` and `diagram.semantic_review` is `true`, the system SHALL run `process_review` for up to bounded rounds, drop findings lacking resolvable spec citations via `grounded()`, and apply typed patches atomically.

#### Scenario: Ungrounded findings dropped and lint-breaking patches rejected
- **WHEN** a reviewer emits a finding with no valid spec id citation, or a patch batch whose result fails `lint_process_diagram`
- **THEN** ungrounded findings are dropped before patching
- **AND** an invalid patch batch is rejected atomically, leaving the prior valid IR intact

#### Scenario: Unresolved findings ship after bounded rounds
- **WHEN** review rounds reach the configured cap without approval
- **THEN** the diagram ships with `review_status` set to `unresolved` and open findings recorded in metadata
