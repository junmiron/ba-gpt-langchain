## Purpose

This capability is how the interview decides what to ask next, when it may stop asking about a subject, and what the
simulated stakeholder is allowed to say. It exists because the register's size — not the renderer — is what separates
the current product from its quality goal, and because phase 2's live runs showed the elicitation loop closing
subjects on its question budget while the witness answered "Unknown; the brief does not state" to nearly every
question.

## ADDED Requirements

### Requirement: A subject closes on evidence rather than on the question budget

The interview SHALL close an agenda subject only when its answers produced ledger rows for that subject. When a
subject runs out of question budget without producing any, the session SHALL record it as an open gap rather than as
covered, and the gap SHALL reach the next round of questions.

#### Scenario: Budget exhausted with nothing captured

- **WHEN** a subject's question budget is exhausted and none of its answers added a row to the requirements ledger
- **THEN** the subject is recorded as an open gap, not as `done`
- **AND** the open gap is visible in the run record for that session

#### Scenario: A coverage probe that cannot be parsed stops claiming coverage

- **WHEN** the coverage probe fails to parse or returns an unusable decision
- **THEN** the subject is not marked covered on that basis
- **AND** the degradation is still recorded as a warning event

#### Scenario: An answer that yields rows closes the subject

- **WHEN** an answer to a subject's question adds at least one ledger row attributed to that subject
- **THEN** the subject may be closed as covered

### Requirement: Gap rounds get the budget the gap needs and the ceiling still holds

The interview SHALL allow more questions per subject during gap rounds than during first-pass coverage, while an
absolute per-session ceiling on questions asked remains enforced.

#### Scenario: A gap round asks past the first-pass budget

- **WHEN** a subject has already spent its first-pass budget and a coverage shortfall names it
- **THEN** a further question about that subject is asked
- **AND** the total number of questions asked in the session does not exceed the configured ceiling

#### Scenario: The ceiling is reached

- **WHEN** the session ceiling on questions is reached
- **THEN** no further question is asked, at any budget
- **AND** the unmet categories remain recorded as open gaps

### Requirement: Uncovered reference categories become candidate questions sourced from the corpus

The interview SHALL derive candidate questions for a gap round from the pinned corpus — its reference-category
checklist and its question sets — minus the questions already asked, and SHALL ask at least one question that names
the uncovered category and the standard behind it.

#### Scenario: A category the register never mentions

- **WHEN** a reference category present in the corpus checklist has no corresponding ledger row
- **THEN** a queued question names that category and cites the standard it comes from
- **AND** the question is not a duplicate of any question already asked in the session

#### Scenario: A category already settled is not asked again

- **WHEN** the ledger already carries a row for a reference category
- **THEN** that category contributes no further candidate question

### Requirement: The stakeholder witness answers on reference conventions without inventing project facts

The stakeholder simulator SHALL receive the retrieved reference conventions as conventions, not as project facts, and
where the brief and captured facts do not choose between them it SHALL state that the stakeholder has not decided and
name the trade-off instead of asserting a fact.

#### Scenario: Reference conventions reach the witness

- **WHEN** the simulated stakeholder is asked a question whose subject matches a corpus chunk
- **THEN** the rendered witness prompt carries a labelled reference-conventions block

#### Scenario: The brief is silent on a convention

- **WHEN** the retrieved conventions describe a practice the brief neither states nor implies
- **THEN** the answer states that the stakeholder has not decided and names the trade-off
- **AND** no ledger row is created from the convention alone as though the stakeholder had stated it

### Requirement: A standard the stakeholder confirmed enters the ledger marked as a standard

A ledger row that originates from a retrieved reference standard rather than from the stakeholder's own words SHALL
carry provenance naming that origin, and the run record SHALL report how many rows came from each origin.

#### Scenario: A confirmed convention

- **WHEN** the witness confirms a retrieved reference convention
- **THEN** the resulting ledger row records its provenance as confirmed or standard, not as said

#### Scenario: The census reports the split

- **WHEN** a finished session's run record is read
- **THEN** it reports the count of claims by provenance class
