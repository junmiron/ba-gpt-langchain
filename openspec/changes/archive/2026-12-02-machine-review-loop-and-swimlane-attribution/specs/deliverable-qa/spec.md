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

- **WHEN** a finding's missing field is empty in the register and evidenced by sibling register rows, a verified
  diagram link, or the pinned corpus
- **THEN** the field is filled with its citation before the document ships, instead of shipping as an open blocker

#### Scenario: A recorded value is never machine-overwritten

- **WHEN** a proposed fill targets a register field that already holds a value
- **THEN** no write happens, the clash (recorded value, proposed value, evidence) is listed for sign-off, and the
  listing consumes no further machine round

#### Scenario: Exhaustion names its cause

- **WHEN** the machine loop ends with findings still open
- **THEN** the run's §14 and metadata state which cause ended it (cap, no-progress, or missing lane), and that line
  is never phrased as the stakeholder having stopped answering

#### Scenario: Human-resolvable findings are listed, not looped

- **WHEN** a finding records a position nobody has taken (scope, legal regime, declaration authority)
- **THEN** it stays listed for sign-off and consumes no machine round

### Requirement: Machine remediation writes stay inside what its sources evidence

Machine remediation SHALL change only register fields its sources already evidence, SHALL keep the citation with
each applied fix, and SHALL never write a human attestation or a stakeholder-confirmed label.

#### Scenario: Every machine fix names its evidence

- **WHEN** a remediation round applies a field fill
- **THEN** the fill is one of the fields the final gate already permits, and its payload carries the sibling-row,
  verified-link or corpus citation it came from

#### Scenario: Machines never speak for humans

- **WHEN** any remediation write lands in the ledger
- **THEN** it is stamped on the engine channel, and no machine path sets a stakeholder-confirmed provenance or a
  human source channel
