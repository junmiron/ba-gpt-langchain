# Spec Delta

## MODIFIED Requirements

### Requirement: Triage extracts the brief and readiness decides the path

A single model call SHALL extract claims from the user's first message into a typed idea brief, each claim marked confirmed with its source turn, inferred, or unknown. A deterministic readiness check SHALL decide the path per mode: a required gap opens the question dialogue; under auto a ready brief shows a non-blocking notice with a refine-anyway control and proceeds to the interview; under always the notice is suppressed and the dialogue runs. The brief travels with the session.

#### Scenario: Claims carry provenance from the first message

- **WHEN** triage runs on the user's first message
- **THEN** each extracted claim is marked confirmed with its source turn, inferred, or unknown

#### Scenario: A ready brief can skip to the interview

- **WHEN** the refiner mode is auto and the readiness check finds every required field confirmed
- **THEN** the user is shown a non-blocking notice that the idea already covers the basics, with a refine-anyway control, and the session proceeds to the interview
- **AND** no blocking skip question is asked, and the brief still travels with the session

#### Scenario: A required gap opens the dialogue

- **WHEN** the readiness check finds a required field not confirmed
- **THEN** the dialogue asks the user about that gap

## ADDED Requirements

### Requirement: The auto-mode readiness notice never blocks

Under auto mode a ready brief SHALL show a non-blocking notice that the idea already covers the basics, with a control to refine anyway: the session proceeds to the interview without asking a blocking skip question, and invoking the control re-enters the refiner. Under always the notice is suppressed.

#### Scenario: The notice never waits for an answer

- **WHEN** the auto-mode notice is shown
- **THEN** no question is posed that blocks on the user's answer, and the session moves on

#### Scenario: Invoking refine-anyway re-enters the refiner

- **WHEN** the stakeholder invokes the refine-anyway control after the notice
- **THEN** the refiner re-enters and asks the dialogue questions, keeping whatever was already confirmed

#### Scenario: Always mode shows no notice

- **WHEN** the mode is always and every required field carries a confirmed claim
- **THEN** the notice is suppressed and the dialogue proceeds

### Requirement: A hypothesis-gate correction is extracted with its turn as source

A hypothesis-gate correction SHALL go through the normal claim-extraction path: the correction text is extracted into claims and the gate turn is stamped as the source of the extracted claims. Confirming the hypothesis SHALL NOT change any claim's status. Inferred claims stay inferred unless the stakeholder's own turn addresses them.

#### Scenario: Confirming changes no claim status

- **WHEN** the user confirms the hypothesis at the gate
- **THEN** no claim's status changes, and inferred claims stay inferred

#### Scenario: A gate correction is extracted with its turn as source

- **WHEN** the user corrects the hypothesis at the gate
- **THEN** the correction goes through the normal claim-extraction path and the gate turn is stamped as the source of the extracted claims

#### Scenario: An addressed inferred claim is grounded by the user's turn

- **WHEN** the stakeholder's own gate turn addresses what an inferred claim guessed
- **THEN** the addressed content is grounded by that turn, and unaddressed inferred claims stay inferred

### Requirement: The hypothesis is re-proposed only on material change

When the dialogue ends, the system SHALL re-propose the hypothesis only when the brief changed materially since the last proposal, using a code predicate over claim statuses and objections. When nothing changed materially, the previous draft hypothesis stands.

#### Scenario: A materially changed brief re-proposes

- **WHEN** the dialogue ends and claim statuses or objections changed since the last hypothesis proposal
- **THEN** the hypothesis is re-proposed before the gate

#### Scenario: An unchanged brief keeps its draft

- **WHEN** the dialogue ends with no material change since the last proposal
- **THEN** the gate presents the previous draft without a new proposal call

### Requirement: The handoff dedupe guard never loses open questions or provenance

When the confirmed brief is handed to the interviewer, dedupe against the ledger SHALL never drop an open-question draft and SHALL never change an existing ledger row: an open-question draft mints even when a similar row exists, and minting leaves every pre-existing row's id, kind, body, and provenance untouched.

#### Scenario: An open-question draft is never deduped away

- **WHEN** an open-question draft's body resembles an existing ledger row
- **THEN** the draft still mints, because the guard exempts open-question rows

#### Scenario: Minting never mutates existing rows

- **WHEN** the handoff mints rows beside pre-existing ones
- **THEN** every pre-existing row keeps its id, kind, body, and provenance