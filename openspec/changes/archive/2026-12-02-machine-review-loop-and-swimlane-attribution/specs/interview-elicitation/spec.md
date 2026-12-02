# interview-elicitation delta

## ADDED Requirements

### Requirement: The end of questioning is announced to the stakeholder

When the session's interview question phase is complete, the engine SHALL record a stakeholder-facing hand-off note
stating that the questions are done, that summary and scope confirmation may still follow, and that drafting,
cross-checking and record-evidenced quality work will then run without the stakeholder until the document is ready
to review — the existing readiness notification is unchanged.

#### Scenario: Interview ends, drafting path begins

- **WHEN** the last interview question phase closes and the session moves toward drafting
- **THEN** the event stream carries the hand-off note in the stakeholder channel before any machine-only loop runs

#### Scenario: The note asks for nothing

- **WHEN** the hand-off note is recorded
- **THEN** the session does not enter an awaiting state and no question is implied by the note
