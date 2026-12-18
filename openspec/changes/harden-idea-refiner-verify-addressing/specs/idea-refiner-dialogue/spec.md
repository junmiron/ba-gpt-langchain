# Spec Delta

## ADDED Requirements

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
