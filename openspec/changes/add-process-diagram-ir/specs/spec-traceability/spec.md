## ADDED Requirements

### Requirement: IR traceability verifies step links by set membership
For diagrams carrying `ProcessDiagram` IR, step-link verification SHALL check each node's `step_ref` directly against the ledger row id set, counting missing `step_ref` values as `unlinked` and unknown `step_ref` values as `dangling` without fabricating links.

#### Scenario: Verified, unlinked, and dangling IR links counted
- **WHEN** an IR diagram has nodes with a known `step_ref`, `null` `step_ref`, and an unknown `step_ref`
- **THEN** known links are reported as `verified`, `null` nodes remain `unlinked`, and unknown refs are dropped and counted as unverifiable

### Requirement: Derived process steps come from deterministic IR walk
For IR-authored diagrams, derived process-step rows and lane actors SHALL be produced by a deterministic walk from `start` nodes over edges rather than parsing Mermaid syntax.

#### Scenario: XOR branches and loops rendered deterministically
- **WHEN** an IR diagram includes an `xor` branch and a cycle back to an earlier node
- **THEN** `derived_process_steps` emits branch rows with edge condition labels, terminates loops via a visited set with a `returns to` row, and reads lane actors directly from `Lane.name`

#### Scenario: Mermaid-authored diagrams retain existing traceability path
- **WHEN** a diagram carries no IR payload
- **THEN** `_swimlane_derivation` executes the existing Mermaid graph parser and link-verification path unchanged
