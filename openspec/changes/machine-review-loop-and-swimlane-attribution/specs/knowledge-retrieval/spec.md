# knowledge-retrieval delta

## ADDED Requirements

### Requirement: Machine review lanes hold the full collected record including the corpus

Review rounds, the machine remediation loop and the final gate SHALL be handed the full register, the verified
diagram-node links with their verdicts, and retrieved reference blocks from the pinned corpus, with the retrieval
counted under the review lane's own counters. This obligation reaches only machine channels; the stakeholder answer
lane stays retrieval-free.

#### Scenario: The review lane's retrieval is visible

- **WHEN** a review round or remediation fix runs with a non-empty knowledge index
- **THEN** the run records the review lane's retrieval queries and block size under its own counters

#### Scenario: Machine lanes see what the run collected

- **WHEN** remediation evaluates a finding about a register field or a diagram lane
- **THEN** the pass is given the sibling rows, the verified link verdicts and corpus blocks for that finding rather
  than the finding alone
