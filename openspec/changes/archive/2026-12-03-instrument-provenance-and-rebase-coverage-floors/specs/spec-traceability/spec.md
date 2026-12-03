## ADDED Requirements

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
