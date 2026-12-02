# deliverable-rendering delta

## ADDED Requirements

### Requirement: Swimlane lanes are attributed from the stored record, top down

The swimlane summary SHALL attribute each step's actor from the strongest information the run already holds —
first the ledger row verified-link to the diagram node, when that row names a role or a §6.3 system; then a role
named in the node label; then no invented actor: a label-derived phrase that is not a known role or system SHALL
not be printed as an actor. A step the record cannot attribute SHALL stay in the named `Unattributed` lane and be
counted.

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

### Requirement: The canonical status model is only canonical when a human made it so

The status-model subsection SHALL present a state set as canonical only when human-channel record rows define it.
Otherwise it SHALL state the gap explicitly and present the diagram-implied state set under a heading that marks it
proposed, not canonical.

#### Scenario: No human-defined states

- **WHEN** the ledger holds no human-channel rows defining claim lifecycle states
- **THEN** the section names the gap and labels the diagram-derived set as a proposal for the stakeholder to accept
  or replace

#### Scenario: Flow steps are not statuses

- **WHEN** the only structure available is flow-edge adjacency
- **THEN** adjacency is not rendered as the status model
