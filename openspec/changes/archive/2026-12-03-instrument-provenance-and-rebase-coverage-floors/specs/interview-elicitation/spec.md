## ADDED Requirements

### Requirement: Every prompt that consumes retrieval is counted

Each prompt lane that is handed a retrieved reference block SHALL record the queries and characters it was given, including
the asking side (plan, next question, section writer), so a measurement wave cannot read a lane's silence as evidence that
the lane does not use the corpus.

#### Scenario: The asking side is visible in the run counters

- **WHEN** an interview plan, next question or document section is generated with a non-empty knowledge index
- **THEN** the run records the retrieval query and the size of the block handed to that prompt
- **AND** the counters for that lane are distinguishable from the gap-analyst and critic lanes

#### Scenario: An unused field does not masquerade as a measurement

- **WHEN** a retrieval marker field exists on a question and nothing in the product assigns it a value
- **THEN** the field is either wired to the lane that could earn it or removed with its tautological tests
- **AND** no run record or test asserts a value that no code path can produce
