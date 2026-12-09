# confirmation-session Specification

## Purpose
This capability is how unresolved gaps — TBD placeholders and open-question
register rows — reach the customer after normal review has closed: a bounded
confirmation session that asks them one at a time and closes only what the
answers can prove.

## Requirements

### Requirement: The confirmation session runs only when enabled and there are open items

The session SHALL enter a confirmation pass after normal review rounds close
only when the `review.confirmation_session` switch is enabled, the pass has
not already run for the session, and at least one open gap item exists. With
the switch disabled, review SHALL behave exactly as before this capability.

#### Scenario: Enabled with open items

- **WHEN** normal review closes with the switch enabled and three unanswered
  open-question rows
- **THEN** the confirmation pass begins and its questions reach the stakeholder

#### Scenario: Disabled reproduces prior behavior

- **WHEN** a full session runs with the switch disabled and no retired key set
- **THEN** no confirmation question is ever queued and the run record shows a
  zero confirmation count

#### Scenario: Nothing open

- **WHEN** the switch is enabled but every register row is already answered
- **THEN** the pass is skipped and review closes normally

### Requirement: Open items are asked one at a time

The confirmation pass SHALL present unresolved items to the stakeholder as
individual questions, one per turn, in a deterministic order, and SHALL NOT
present them as a bulk list.

#### Scenario: Four TBD-class gaps and five open questions

- **WHEN** the pass begins with nine seeded open items
- **THEN** the stakeholder receives nine separate question turns, each asking
  about one item, until the item set or a budget bound is exhausted

### Requirement: Questions are seeded from the open-question register

The confirmation pass SHALL seed its questions from open-question register
rows not yet asked in the session, deduplicating against questions already
asked; the same underlying gap SHALL NOT be asked twice.

#### Scenario: Register row already asked during normal review

- **WHEN** a register row's question text matches a question already emitted
  earlier in the session
- **THEN** it is not seeded again

#### Scenario: Sibling items of one section are not silently dropped

- **WHEN** two register rows about the same section are seeded with similar
  phrasing
- **THEN** both remain in the confirmation queue

### Requirement: Confirmation questions answer to their own budgets, not the interview ceiling

Confirmation questions SHALL NOT be refused because the interview question
ceiling is spent; they SHALL each draw on a confirmation question cap, and the
pass SHALL additionally respect a fix-cycle cap and a wall-clock deadline
persisted from the moment the pass starts.

#### Scenario: Interview ceiling already exhausted

- **WHEN** the interview ceiling is fully spent and the pass seeds a question
- **THEN** the question is delivered, charged to the confirmation cap, and
  labeled as a confirmation question in the run record

#### Scenario: Confirmation cap reached

- **WHEN** the pass has asked its configured maximum number of questions
- **THEN** no further confirmation question is queued and the pass stops with
  that cause recorded

#### Scenario: Resume keeps the deadline

- **WHEN** a session is resumed after its confirmation pass started
- **THEN** the deadline is measured from the original start and answered items
  are not re-asked

### Requirement: A pass that closes nothing stops

If a full pass cycle closes zero gaps, the confirmation pass SHALL stop rather
than continue asking or regenerating.

#### Scenario: Zero-progress cycle

- **WHEN** one cycle of asking and remediation produces no closed gap
- **THEN** the pass ends with the no-progress cause recorded

### Requirement: Answers are applied in one bounded remediation pass

Answers collected during the confirmation pass SHALL be applied by
regenerating only the document portions the answers address, once, followed by
a single re-check of the assembled document; the pass SHALL NOT re-enter the
full drafting-and-review cycle per answer.

#### Scenario: Ten answers touching two sections

- **WHEN** the drain finishes with ten answers touching two sections
- **THEN** exactly those two sections are regenerated in one remediation pass
  and the document is re-checked once

### Requirement: A gap counts as closed only when its answer is traceable

An open item SHALL count as closed only when its register row is marked
answered AND the regenerated document no longer carries the corresponding TBD
content. A TBD that disappears with no matching answered item SHALL be
reported as an unexplained change and SHALL NOT be counted as resolved.

#### Scenario: Answered row retires its placeholder

- **WHEN** an answered row's target placeholder is absent from the regenerated
  document
- **THEN** the run record credits exactly one closed gap tied to that question
  and answer

#### Scenario: Placeholder vanishes with no answer behind it

- **WHEN** a TBD is gone after remediation but no answered item targeted it
- **THEN** the run record lists it as an unexplained change, not as resolved

### Requirement: The run record explains how the pass ended

Every run that reaches the confirmation entry point SHALL record the pass's
counts (items seeded, questions asked and answered, gaps closed, remediation
cycles used, TBD delta) and exactly one close cause from a fixed set covering
item-set exhaustion, each budget bound, and no-progress.

#### Scenario: Deadline stop

- **WHEN** the wall-clock deadline expires mid-drain
- **THEN** the run record shows the deadline cause and the counts at stop time

#### Scenario: Backward-compatible question totals

- **WHEN** any finished run's metadata is read
- **THEN** the total questions field keeps its previous meaning and the
  interview/confirmation split appears alongside it

### Requirement: The retired TBD-final-round key maps onto the switch

A configuration containing the retired `tbd_only_final_round` key SHALL load
with a logged warning and behave as if `review.confirmation_session` were
enabled; the retired key's TBD-subset filtering SHALL no longer exist.

#### Scenario: Old config loads

- **WHEN** an operator config still sets `tbd_only_final_round: true`
- **THEN** loading logs a mapping warning and the confirmation pass runs under
  the new budgets

### Requirement: The shipped default is off until the decision record lands

The shipped default for `review.confirmation_session` SHALL be disabled until
the pre-registered decision rules are evaluated against recorded measurement
runs, at which point the default and the budget values SHALL be set to the
measured values in the same commit as the decision record.

#### Scenario: Fresh install before measurement

- **WHEN** a fresh install runs the shipped config
- **THEN** the switch reads disabled and the budget parameters carry
  placeholder values
