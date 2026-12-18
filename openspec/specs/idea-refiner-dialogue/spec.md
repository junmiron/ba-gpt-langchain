# idea-refiner-dialogue Specification

## Purpose

The idea refiner's dialogue phase: it turns a faint idea into a short, confirmed idea brief before the interview — triaging the first message, asking one question at a time about the highest-priority gap, gating on a confirmed hypothesis, running the fresh-context critics, resolving the top objections, and handing the confirmed brief to the interviewer. It is optional and off by default.

## Requirements

### Requirement: The refiner is an optional phase before the interview

The system SHALL offer an idea-refinement phase between intake and interview. The phase SHALL run only when the refiner mode is enabled, and the mode SHALL default to off so a session that does not enable the refiner proceeds from intake to interview unchanged. When the user skips the refiner at the readiness offer, the system SHALL keep whatever was already confirmed and proceed to the interview. A session that already ran the refiner SHALL NOT restart it when resumed.

#### Scenario: Refiner disabled by default

- **WHEN** a session starts with the refiner mode left at its default
- **THEN** the session proceeds from intake to interview without entering a refinement phase

#### Scenario: Skipping keeps confirmed ground

- **WHEN** the user skips the refiner at the readiness offer
- **THEN** the claims already confirmed are kept and the session proceeds to the interview

#### Scenario: A resumed session does not restart the refiner

- **WHEN** a session that already passed through the refiner is resumed
- **THEN** the refiner does not run again

### Requirement: Triage extracts the brief and readiness decides the path

A single model call SHALL extract claims from the user's first message into a typed idea brief, each claim marked confirmed with its source turn, inferred, or unknown. A deterministic readiness check over the confirmed claims SHALL decide the path: a ready brief SHALL offer to skip to the interview while still travelling with the session, and a brief with a required gap SHALL enter the question dialogue.

#### Scenario: Claims carry provenance from the first message

- **WHEN** triage runs on the user's first message
- **THEN** each extracted claim is marked confirmed with its source turn, inferred, or unknown

#### Scenario: A ready brief can skip to the interview

- **WHEN** the readiness check finds every required field confirmed
- **THEN** the user is told the idea already covers the basics, may refine anyway, and the brief still travels with the session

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