# interview-elicitation delta

## ADDED Requirements

### Requirement: The end of questioning is announced to the stakeholder

When the session's question phase is complete, the engine SHALL record a stakeholder-facing hand-off note stating
that drafting, cross-checking and record-evidenced fixing are starting, that nothing is needed from the stakeholder
until the document is ready, and that they will be notified — the existing readiness notification is unchanged.

#### Scenario: Interview ends, drafting begins

- **WHEN** the last question phase closes and the session moves toward drafting
- **THEN** the event stream carries the hand-off note in the stakeholder channel before any machine-only loop runs

#### Scenario: The note asks for nothing

- **WHEN** the hand-off note is recorded
- **THEN** the session does not enter an awaiting state and no question is implied by the note
