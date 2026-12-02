## ADDED Requirements

### Requirement: The register is checked against coverage floors for every numbered kind

The specification SHALL be checked against coverage floors for each kind of numbered requirement — functional rows,
non-functional rows spread across the reference categories, and metric rows carrying a baseline, a target, an owner
and a cadence — and a shortfall SHALL name the kind and the unmet categories. The floors are configured, and a
finished session reports the shortfall as a warning unless the session asks for enforcement.

#### Scenario: Too few non-functional rows for the brief

- **WHEN** a session ends with fewer non-functional rows than the configured floor
- **THEN** a finding names the kind, the count reached and the floor
- **AND** the finding lists the reference categories with no row of their own

#### Scenario: Non-functional rows all in one category

- **WHEN** the non-functional rows all sit in fewer categories than the configured category floor
- **THEN** a finding names the categories that were never covered

#### Scenario: A metric row without its four fields

- **WHEN** a metric register row is missing a baseline, a target, an owner or a cadence
- **THEN** a finding names the row and the fields it is missing

#### Scenario: Enforcement is a choice, not a default

- **WHEN** coverage enforcement is configured off and a floor is missed
- **THEN** the shortfall is reported to the user as a warning and the document ships unchanged
- **AND** when enforcement is configured on the same shortfall enters the blocker path, so it is asked of the
  stakeholder or listed in the deliverable as unresolved
