# knowledge-retrieval delta

## ADDED Requirements

### Requirement: Machine review lanes hold the full collected record including the corpus

The machine remediation rounds and the final-gate story pass SHALL be handed the full register, the verified
diagram-node links with their verdicts, and retrieved reference blocks from the pinned corpus, with the retrieval
counted under the review lane's own counters. This obligation reaches only machine channels; the stakeholder answer
lane stays retrieval-free.

#### Scenario: The remediation lane's retrieval is visible

- **WHEN** a remediation round or final-gate story pass runs with a non-empty knowledge index
- **THEN** the run records that pass's retrieval queries and block size under the review lane's own counters

#### Scenario: The critique block keeps its own lane

- **WHEN** a review critique round runs
- **THEN** its corpus block stays counted under the critic lane's counters and no call carries two corpus blocks

#### Scenario: Machine lanes see what the run collected

- **WHEN** remediation evaluates a finding about a register field or a diagram lane
- **THEN** the pass is given the sibling rows, the verified link verdicts and corpus blocks for that finding rather
  than the finding alone
