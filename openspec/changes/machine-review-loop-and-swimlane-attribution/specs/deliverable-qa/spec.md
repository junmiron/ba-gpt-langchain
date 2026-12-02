# deliverable-qa delta

## ADDED Requirements

### Requirement: Human review loops finish before machine-only remediation

Every stakeholder-facing question and approval budget SHALL be exercised to completion before any machine-only
remediation loop runs, and the machine loop SHALL never set the session waiting on a human.

#### Scenario: Machine loop after the last human gate

- **WHEN** remediation runs after the final human gate has completed
- **THEN** it applies only fixes the record evidences, and a newly discovered question only a person can answer is
  added to the listed open findings instead of asked

#### Scenario: No-progress stop

- **WHEN** a remediation round applies zero fixes, even below the configured machine-round cap
- **THEN** the loop ends and the remaining findings ship as listed

#### Scenario: Machine-resolvable findings are resolved before delivery

- **WHEN** a finding's missing field is evidenced by sibling register rows, a verified diagram link, or the pinned
  corpus
- **THEN** the field is filled with its citation before the document ships, instead of shipping as an open blocker

#### Scenario: Human-resolvable findings are listed, not looped

- **WHEN** a finding records a position nobody has taken (scope, legal regime, declaration authority)
- **THEN** it stays listed for sign-off and consumes no machine round
