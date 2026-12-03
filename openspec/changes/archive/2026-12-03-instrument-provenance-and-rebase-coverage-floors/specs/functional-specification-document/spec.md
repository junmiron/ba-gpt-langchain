## ADDED Requirements

### Requirement: Coverage floors carry the measurement that set them

The configured coverage floors SHALL be reported alongside the run's measured counts wherever a shortfall is reported, and
changing a floor value SHALL record the measurement population that justified the change. A floor whose value has no
recorded population behind it is reported as uncalibrated rather than treated as a quality gate.

#### Scenario: A shortfall names the floor and the measured count together

- **WHEN** a finished session misses a configured floor
- **THEN** the finding reports the floor, the count reached, and the measurement population that set the floor
- **AND** the document still ships, enforcement permitting

#### Scenario: A re-based floor says what it was re-based on

- **WHEN** a floor value is changed
- **THEN** the change records the session population and the reachability reading it was derived from
- **AND** a reader can reproduce that reading offline from committed stores without a model call
