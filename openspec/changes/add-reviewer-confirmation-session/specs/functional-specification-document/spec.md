# Spec Delta

## ADDED Requirements

### Requirement: Open Questions and Gaps reflects the register lifecycle

The Open Questions and Gaps section SHALL render only register rows still
unresolved at export time. A row closed by a confirmed stakeholder answer
SHALL be removed from the section, and each item that does render SHALL keep
the identifier of its register row so the item can be traced to the question
asked about it, if any.

#### Scenario: Confirmed answer retires its item

- **WHEN** an open-question row is marked answered from a stakeholder reply
  before export
- **THEN** the section no longer lists that item, and the remaining items are
  still numbered sequentially

#### Scenario: Unresolved item survives with its identifier

- **WHEN** a register row is never answered during the session
- **THEN** it still renders in the section with its register identifier
  visible, so the run record can show it was seeded and not closed

#### Scenario: Residual count matches rendered rows

- **WHEN** the document is assembled after the confirmation pass closed some
  items
- **THEN** the section's item count equals the number of unresolved register
  rows, and the run record reports the same number
