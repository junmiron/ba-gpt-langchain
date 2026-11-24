# functional-specification-document — delta spec

## MODIFIED Requirements

### Requirement: Metric rows carry their own identifiers
Each row of the Core KPIs table SHALL show the identifier of the ledger row the metric was captured
from, and a separate `Traces to` column SHALL list the requirement identifiers that metric measures.
The identifier column SHALL NOT contain identifiers borrowed from other registers, and the table
SHALL be generated from the ledger rather than accepted as drafted prose. Metric identifiers SHALL come
from the reporting kind's own counter, so the rows of one run read `KPI-001`, `KPI-002` … with no gap
shared with any other register.

#### Scenario: A metric traces without stealing an id
- **WHEN** a captured metric measures the behaviour described by three notification requirements
- **THEN** its row shows its own metric identifier and lists those three requirement identifiers only
  in the `Traces to` column

#### Scenario: A drafted metrics table is replaced
- **WHEN** a drafted metrics table cites identifiers from other registers in its first column
- **THEN** the assembled section shows the generated table with correct identifiers and the linter
  records the section as rebuilt

#### Scenario: Nothing was captured to measure
- **WHEN** no metric was captured during elicitation
- **THEN** the subsection states the gap instead of showing rows, and no identifier is invented

#### Scenario: Placeholder rows do not consume the sequence
- **WHEN** a drafted table lists placeholder metrics that no ledger row backs
- **THEN** those placeholders are dropped, and the reporting counter still numbers only the captured rows

## ADDED Requirements

### Requirement: Registers number contiguously within a kind
Each generated register (functional, non-functional, integration, data, reporting) SHALL present its rows under
identifiers that are contiguous within that kind for the run, and SHALL NOT interleave identifiers allocated to
another kind.

#### Scenario: A functional register shows only functional identifiers
- **WHEN** the functional requirements register is assembled from a ledger that also holds risks, decisions and
  metrics
- **THEN** every row shows a `FR-` identifier, the numbers are gapless, and no identifier of another kind
  appears in that table

### Requirement: Auto-filled subsections say so
When assembly fills a subsection from ledger data because drafting produced nothing for it, the deliverable
SHALL present that subsection as a gap-filled entry and the linter SHALL report which subsections were filled
this way.

#### Scenario: An empty drafted section is rebuilt visibly
- **WHEN** a drafted section body is empty and the ledger holds rows for it
- **THEN** the section renders the generated rows, and the lint names the section as auto-filled rather than
  passing silently
