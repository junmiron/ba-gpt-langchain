# idea-refiner-dialogue Specification

## Purpose

The idea refiner's dialogue phase: it turns a faint idea into a short, confirmed idea brief before the interview — triaging the first message, asking one question at a time about the highest-priority gap, gating on a confirmed hypothesis, running the fresh-context critics, resolving the top objections, and handing the confirmed brief to the interviewer. It is optional and off by default.

## Requirements

### Requirement: The refiner is an optional phase before the interview

The system SHALL offer an idea-refinement phase between intake and interview. The phase SHALL run only when the refiner mode is enabled, and the mode SHALL default to off so a session that does not enable it proceeds from intake to interview unchanged. When the user skips the refiner - during the dialogue or via the auto notice - the system SHALL keep whatever was already confirmed and proceed to the interview. A session that already ran the refiner SHALL NOT restart it when resumed.

#### Scenario: Refiner disabled by default

- **WHEN** a session starts with the refiner mode left at its default
- **THEN** the session proceeds from intake to interview without entering a refinement phase

#### Scenario: Skipping keeps confirmed ground

- **WHEN** the user skips the refiner during the dialogue, or by letting the auto notice proceed
- **THEN** the claims already confirmed are kept and the session proceeds to the interview

#### Scenario: A resumed session does not restart the refiner

- **WHEN** a session that already passed through the refiner is resumed
- **THEN** the refiner does not run again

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

### Requirement: Code chooses the question target and the model phrases it

During the dialogue the system SHALL choose the next field to ask about by a fixed priority order and SHALL have the model phrase exactly one open question for that field in the session language. The dialogue SHALL ask no more than the configured question cap and SHALL always offer a skip or "good enough, continue" option.

#### Scenario: The target field is chosen by code, not the model

- **WHEN** the dialogue needs its next question
- **THEN** code selects the highest-priority field that still has a gap and the model phrases one open question for it

#### Scenario: The question cap ends the dialogue

- **WHEN** the configured question cap is reached
- **THEN** the refiner stops asking and offers to continue with what is confirmed

#### Scenario: Skip is always available

- **WHEN** the user chooses to skip during the dialogue
- **THEN** the question loop ends and the refiner proceeds to the hypothesis gate, keeping whatever was confirmed

### Requirement: The user confirms the hypothesis before the critics run

Before the critics run, the system SHALL present a short plain-language hypothesis of two or three sentences and SHALL require the user to confirm or correct it. The system SHALL record the turn that confirmed the hypothesis.

#### Scenario: The hypothesis gate precedes the critics

- **WHEN** the dialogue ends or is skipped
- **THEN** the hypothesis is presented for confirmation and the critics do not run until the user confirms or corrects it

#### Scenario: A correction is applied before the critics

- **WHEN** the user corrects the hypothesis
- **THEN** the correction is applied to the brief before the critics run

### Requirement: The critics object and the user resolves the top objections

After the hypothesis is confirmed, the refiner SHALL run the fresh-context critics and SHALL surface the highest-ranked objections for the user to respond to. Each user response SHALL update the brief, and objections the user does not resolve SHALL remain in the brief as unresolved objections.

#### Scenario: Top objections are surfaced for response

- **WHEN** the critics finish after a confirmed hypothesis
- **THEN** the highest-ranked objections are surfaced and the user is asked to respond

#### Scenario: Unresolved objections remain in the brief

- **WHEN** the objection loop ends with objections still unresolved
- **THEN** those objections stay in the brief as unresolved objections

### Requirement: The confirmed brief is handed to the interviewer

When the user approves the brief, the system SHALL hand it to the interviewer as a structured block: confirmed claims as given and not to re-ask, inferred claims and assumptions to verify, and unknown required fields and unresolved objections as agenda seeds. The system SHALL persist the brief beside the session outputs.

#### Scenario: The interviewer receives the handoff block

- **WHEN** the user approves the brief
- **THEN** the interviewer receives confirmed claims, items to verify, and agenda seeds

#### Scenario: The brief is persisted beside the session

- **WHEN** the refiner completes
- **THEN** the brief is stored as a typed source file and a rendered document beside the session outputs

### Requirement: The auto-mode readiness notice never blocks

Under auto mode a ready brief SHALL show a non-blocking notice that the idea already covers the basics, with a control to refine anyway: the session proceeds to the interview without asking a blocking skip question, and invoking the control re-enters the refiner. Under always the notice is suppressed.

#### Scenario: The notice never waits for an answer

- **WHEN** the auto-mode notice is shown
- **THEN** no question is posed that blocks on the user's answer, and the session moves on

#### Scenario: Invoking refine-anyway re-enters the refiner

- **WHEN** the stakeholder invokes the refine-anyway control after the notice
- **THEN** the refiner re-enters and asks any remaining gap-field questions, keeping whatever was already confirmed

#### Scenario: Always mode shows no notice

- **WHEN** the mode is always and every required field carries a confirmed claim
- **THEN** the notice is suppressed and the dialogue proceeds

#### Scenario: The notice path skips the gate and the critics

- **WHEN** the auto-mode notice is shown and the session proceeds to the interview
- **THEN** the hypothesis gate and the critics do not run on that path, and the handoff carries the brief without them

#### Scenario: Re-entry does not double-seed the handoff

- **WHEN** the refiner re-enters after the notice and completes a second handoff
- **THEN** verify and agenda subjects are reconciled against the first pass's, not appended blind, and ledger rows stay dedupe-guarded

### Requirement: A hypothesis-gate correction is extracted with its turn as source

A hypothesis-gate correction SHALL go through the normal claim-extraction path: the correction text is extracted into claims and the gate turn is stamped as the source of the extracted confirmed claims. Confirming the hypothesis SHALL NOT change any claim's status. Inferred claims stay inferred unless the stakeholder's own turn addresses them.

#### Scenario: Confirming changes no claim status

- **WHEN** the user confirms the hypothesis at the gate
- **THEN** no claim's status changes, and inferred claims stay inferred

#### Scenario: A gate correction is extracted with its turn as source

- **WHEN** the user corrects the hypothesis at the gate
- **THEN** the correction goes through the normal claim-extraction path and the gate turn is stamped as the source of the extracted confirmed claims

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

#### Scenario: A missing draft is proposed fresh

- **WHEN** the dialogue ends and no hypothesis draft exists
- **THEN** the gate proposes fresh instead of presenting an empty prompt

### Requirement: The handoff dedupe guard never loses open questions or provenance

When the confirmed brief is handed to the interviewer, dedupe against the ledger SHALL never drop an open-question draft and SHALL never change an existing ledger row: an open-question draft mints even when a similar row exists, and minting leaves every pre-existing row's id, kind, body, and provenance untouched.

#### Scenario: An open-question draft is never deduped away

- **WHEN** an open-question draft's body resembles an existing ledger row
- **THEN** the draft still mints, because the guard exempts open-question rows

#### Scenario: Minting never mutates existing rows

- **WHEN** the handoff mints rows beside pre-existing ones
- **THEN** every pre-existing row keeps its id, kind, body, and provenance

### Requirement: Gate addressing matches by content, not by field

A hypothesis-gate correction SHALL be acknowledged as addressing an inferred claim only on a high-confidence content match: a normalized similarity ratio at or above 0.85 (the `_booking_near_duplicate` shape). An inferred claim below the threshold SHALL stay unaddressed and keep seeding verify; ambiguity resolves toward re-probing, and the threshold SHALL NOT be loosened for paraphrases.

#### Scenario: An unaddressed sibling stays in verify

- **WHEN** a gate correction grounds one inferred claim on a field and a sibling inferred claim on the same field does not match it at high confidence
- **THEN** the sibling stays unaddressed and remains a verify subject

#### Scenario: A near-identical correction is excluded

- **WHEN** a gate correction's extracted confirmed claim matches an inferred claim's text at or above the high-confidence threshold
- **THEN** the inferred claim is marked addressed and is excluded from the verify subjects

#### Scenario: A paraphrase stays in verify

- **WHEN** the correction paraphrases an inferred claim's text below the high-confidence threshold
- **THEN** the inferred claim stays unaddressed and remains in verify (the safe direction)

### Requirement: A gate-grounded verify subject is retired at re-entry

A verify subject seeded by an earlier handoff SHALL be retired at the re-entry handoff when a later gate correction grounds the claim it probes.

#### Scenario: The grounded subject does not survive the re-entry handoff

- **WHEN** the notice-path handoff seeded a verify subject, a gate correction grounds its claim, and the refiner re-enters
- **THEN** the re-entry handoff removes the grounded subject from the subject channel