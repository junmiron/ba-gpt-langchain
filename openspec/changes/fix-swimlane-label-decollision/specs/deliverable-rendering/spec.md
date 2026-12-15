# Spec Delta

## ADDED Requirements

### Requirement: Swimlane edge labels never overlap each other
The swimlane label placer SHALL place every edge label at a candidate spot disjoint from every already-placed label box, every node box, and every other edge's route segments whenever such a spot exists on the label's route; when none exists it SHALL ship its least-scoring candidate and report the relaxation instead of passing it off as clean.

#### Scenario: A dense region ships no label-on-label overlap
- **WHEN** several labels compete for nearby spots on routes that cross a dense region (the live es leg's `process_diagram_1` centre is the regression case)
- **THEN** every placed label box is disjoint from every other placed label box, from all node boxes, and from all other edges' route segments

#### Scenario: Relaxation is reported, not hidden
- **WHEN** no collision-free candidate exists on a label's route within the diagram bounds
- **THEN** the placer ships its least-scoring candidate and the render result reports the relaxation, so audits see the overlap instead of trusting the diagram

#### Scenario: Long labels wrap into available gaps
- **WHEN** a long label's single-line candidate collides but a two- or three-line wrapping fits a clear gap beside its route
- **THEN** the placer considers that wrapping and places the label inside the gap rather than shipping the colliding single-line box