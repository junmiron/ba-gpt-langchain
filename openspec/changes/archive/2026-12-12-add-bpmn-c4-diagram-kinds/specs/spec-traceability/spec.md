## ADDED Requirements

### Requirement: C4 traceability verifies element_ref by set membership
For any diagram carrying a `C4Diagram` IR, `element_ref` links on `C4Element` entries SHALL be verified deterministically against the requirement ledger by exact set membership, counting verified links, unverified/dropped links, and unlinked elements without prose-matching guesswork.

#### Scenario: Valid and dangling C4 element_ref links scored deterministically
- **WHEN** a `C4Diagram` contains one element with `element_ref` in the ledger and one with an unknown `element_ref`
- **THEN** traceability counts `verified=1`, `unverified=1`, and records the unknown reference in `dropped`
