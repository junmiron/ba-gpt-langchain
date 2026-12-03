# spec-traceability Specification

## Purpose
The deliverable's identifiers, registers and lint findings are produced by deterministic code rather than
by model prose, so a run can be re-assembled from its saved state and audited without calling a model. This
capability owns identifier allocation at capture, the lints that police structure, and the claim and cost
census recorded with each run.

## Requirements

### Requirement: One owner mints identifiers, at capture, per kind

Every ledger identifier SHALL be allocated by a single owner when the row is committed, from a counter that is
independent per kind. No other code path SHALL allocate, re-allocate or renumber an identifier, at assembly time
or afterwards.

#### Scenario: Two kinds captured in one pass get independent numbers

- **WHEN** a fact row and a requirement row are committed in the same ingestion pass
- **THEN** each carries the next number of its own kind, and neither number consumes the other's sequence

#### Scenario: A drafted identifier with no owner is reported

- **WHEN** drafted section prose contains an identifier that no ledger row owns
- **THEN** assembly keeps the ledger-owned identifier, never mints the drafted one into a register, and records a
  **blocker** naming each drafted id and the section it came from

#### Scenario: A hole inside a register points at a second minting site

- **WHEN** the identifiers of one register skip a number between its lowest and highest
- **THEN** the lint reports the skipped count and the first gap, because one owner per kind cannot leave a hole

#### Scenario: Assembly does not renumber

- **WHEN** a section is rebuilt from the ledger after drafting
- **THEN** every row still shows the identifier it was given at capture, and the registers remain gap-free per
  kind

### Requirement: Deliverable checks use the grammar the code emits

The deliverable's identifier checks SHALL recognise every identifier kind the system mints, in the shape it
mints it, so that a missing or duplicated identifier of any kind is reported rather than overlooked.

#### Scenario: A non-requirement identifier is visible to the checker

- **WHEN** a deliverable contains an assumption, decision, constraint, risk, open-question or fact identifier
  and one of those registers is empty
- **THEN** the check reports the gap instead of reporting nothing, because its pattern covers those kinds

### Requirement: A register row belongs in its own section

A row rendered into a register section SHALL carry an identifier of that section's kind. A row whose identifier
belongs to another register SHALL be reported, because the row is real and only its filing is wrong.

#### Scenario: Functional rows inside the non-functional register are reported

- **WHEN** the non-functional register renders a row whose identifier is `FR-` or `DAT-`
- **THEN** the lint reports each misfiled row with its identifier and the section it was rendered into

### Requirement: Claims state what they are grounded in

Each substantive claim (constraint, assumption, decision, risk) SHALL record which of three classes grounds it —
stated by the stakeholder, confirmed against an artefact, or standard practice — and SHALL be counted per class in
the run metadata. A claim of the first class that names no origin (no interview question and no stakeholder
document) SHALL be reported to the user so the interview can close it. Rendered origin cells SHALL distinguish the
three classes in words.

#### Scenario: A standard-practice recommendation is labelled

- **WHEN** the writer adds a control that the reference material recommends and the stakeholder never mentioned
- **THEN** the row is rendered as a recommendation with its standard-practice class recorded, and it does not
  appear as though the stakeholder asked for it

#### Scenario: An unsourced claim is named and counted

- **WHEN** a claim is recorded as stakeholder-stated but names no interview question and no stakeholder document
- **THEN** the lint names the affected rows for the user, and the run metadata reports the grounded/ungrounded
  split for every claim kind

### Requirement: Generated sections say so

A section whose prose was never drafted but whose rows the assembler rebuilds from the ledger SHALL be reported as
generated, so that model-authored content and ledger-derived content are distinguishable in one run's findings.

#### Scenario: A section left empty by drafting is flagged

- **WHEN** drafting leaves a rebuildable section empty and the assembled document contains rows for it
- **THEN** the lint names that section as shipping without authored prose

### Requirement: The register census is visible in the run record

The run metadata SHALL report the identifier census per register and the claims census, so a reviewer can see an
empty or tiny register without opening the ledger.

#### Scenario: A one-row metrics register is visible next to a forty-row decision log

- **WHEN** run metadata is written for a session whose reporting register holds one row and whose decision log
  holds forty
- **THEN** both counts appear in the metadata under their register names

### Requirement: Model calls report their cost

Every model call, including streaming calls, SHALL record the call site, the prompt size and the completion size,
so that prompt-cost claims about the pipeline can be checked against a run rather than estimated.

#### Scenario: A streamed section is accounted for

- **WHEN** a section body is produced through the streaming path
- **THEN** the usage record for that call carries its prompt and completion sizes and identifies the writer as
  its call site

### Requirement: The claims census says who stands behind a label

The run record's claims census SHALL report each provenance class split by the channel that produced the row, so a
reviewer can tell a label a person stood behind from a label the extraction pass inferred from its own wording. A census
in which every non-`said` row shares one channel SHALL report that fact rather than presenting the class counts alone.

#### Scenario: A self-labelled run reads as self-labelled

- **WHEN** a finished session's claim rows all carry a model-supplied channel with no human-channel row among them
- **THEN** the census reports the split by class **and** channel, and names the dominant channel for each class
- **AND** the run record does not present the class counts as though they were independent attestations

#### Scenario: A human-sourced label is distinguishable

- **WHEN** a claim row is written from a note or answer that arrived through the human channel
- **THEN** the census counts it under that channel separately from the simulated ones

### Requirement: A claim is not grounded merely because it is labelled

A claim SHALL count as grounded only when its origin is a stakeholder statement or a label whose channel is recorded, and
the ungrounded-claim finding SHALL follow that same rule, so that assigning a label cannot by itself silence the check
that questions the label.

#### Scenario: A word-matched label does not silence the check

- **WHEN** a claim row carries `standard` provenance that was coerced from the model's own wording with no recorded
  channel behind it
- **THEN** the claim is not counted as grounded, and the finding names the row
- **AND** the grounded count for that kind is lower than the total for that kind

### Requirement: The origin assigned at extraction is recoverable from the event log

The origin that the answer-to-rows pass assigns SHALL be written into the session's event log, so the classification can be
audited from the persisted record without re-running the leg.

#### Scenario: An audit of labelling behaviour reads the log, not a re-run

- **WHEN** a reviewer asks how a session's claim rows came to carry the origins they do
- **THEN** the events for that session carry the assigned origin for the rows written from answers
- **AND** no model call is needed to answer the question
