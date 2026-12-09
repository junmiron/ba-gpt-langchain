# deliverable-rendering delta

## ADDED Requirements

### Requirement: Swimlane lanes are attributed from the stored record, strongest evidence first

The swimlane summary SHALL attribute each step's actor from the strongest information the run already holds, in
measured order of trust: the step's own wording, then the verified link to its authorising register row, then a
matched leading phrase — and SHALL NOT print a label-derived phrase as an actor when it names no known role or
system. A step the record cannot attribute SHALL stay in the named `Unattributed` lane and be counted.

#### Scenario: A linked row names the doer

- **WHEN** a diagram node is verified-linked to a ledger row that names a role or integration system
- **THEN** the lane for that step reads that role or system, footnoted as derived from the register

#### Scenario: The label regex would invent a doer

- **WHEN** a node label like "Duplicate check result" matches the phrase-before-verb pattern but the phrase is not
  a known role or system
- **THEN** no actor is printed for it, and the step is counted in the `Unattributed` lane instead

#### Scenario: Nothing in the record attributes the step

- **WHEN** a step has no verified link naming an actor and no role in its label
- **THEN** the table shows the `Unattributed` lane and the footnote counts it, stating each such step needs a lane
  owner before delivery

### Requirement: The status model is read from the record, and the channel says how far it goes

The status-model subsection SHALL present the state set and transitions the ledger records, citing the rows it
read, and SHALL call it canonical only when those rows came through a human channel; otherwise it SHALL state
that the recorded model awaits human confirmation. When no ledger row records a lifecycle, it SHALL state the
gap and mark the diagram-derived set as proposed. Flow-edge adjacency SHALL NOT be rendered as the status model.

#### Scenario: The record holds the model, the interview was simulated

- **WHEN** ledger rows state lifecycle states and allowed transitions but were captured through a non-human channel
- **THEN** the section prints that recorded table citing its rows and states plainly that it awaits stakeholder
  confirmation — instead of printing diagram adjacency under a "Canonical" heading

#### Scenario: The figure disagrees with the recorded model

- **WHEN** the run's figure implies states the recorded model does not name, or never reaches recorded states
- **THEN** the section prints the difference as a finding, not as a second status table

#### Scenario: No recorded states

- **WHEN** the ledger holds no rows defining lifecycle states
- **THEN** the section names the gap and labels the diagram-derived set as a proposal for the stakeholder to accept
  or replace

#### Scenario: Flow steps are not statuses

- **WHEN** the only structure available is flow-edge adjacency
- **THEN** adjacency is not rendered as the status model
