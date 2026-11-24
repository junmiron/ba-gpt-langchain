# Spec Delta

## MODIFIED Requirements

### Requirement: Functional Requirements grouped into per-subsection tables
The Functional Requirements section SHALL present requirements grouped by business capability, each
capability subsection carrying its own requirements table (columns include ID, Requirement,
Priority). A subsection heading SHALL be a capability the requirement belongs to — never the
elicitation topic the requirement happened to be gathered under, and never the subject of another
section. A requirement with no capability label SHALL be collected into one `Requirements`
subsection rather than given an invented heading.

#### Scenario: Two capabilities render two tables
- **WHEN** gathered requirements span two distinct capabilities
- **THEN** the section contains one `N.M` subsection per capability, each with its own requirement table

#### Scenario: An elicitation topic does not become a capability
- **WHEN** a functional requirement was gathered while the interview was discussing scope,
  non-functional concerns, or the review process itself
- **THEN** it appears under a capability subsection (or the single `Requirements` subsection), and the
  section contains no subsection named after that topic

#### Scenario: No subsection repeats another section
- **WHEN** the Functional Requirements section is assembled
- **THEN** no subsection heading repeats or restates the subject of the Scope, Non-Functional
  Requirements, or Open Questions sections, and no requirement row is duplicated between those
  sections and this one

### Requirement: User stories are tabulated per role
The user stories SHALL be presented once in the document, as tables grouped by role — one table per
role with columns for ID, user story, and acceptance criteria. The role headings SHALL be the roles
named in the User Roles & Personas section; a story whose role is not one of them SHALL be listed
under a single `Unassigned` heading. The use-case section SHALL NOT restate those stories as a
separate list.

#### Scenario: One table per role
- **WHEN** user stories exist for two or more roles
- **THEN** the document contains one user-story table per role, each with an ID and acceptance criteria column

#### Scenario: A story appears once
- **WHEN** the use-case section and the by-role section are both assembled from the same stories
- **THEN** each story identifier appears exactly once in the document, in the by-role table

#### Scenario: A story outside the persona set
- **WHEN** a story names a role that the personas section does not define
- **THEN** it is listed under `Unassigned` instead of gaining a role heading of its own

## ADDED Requirements

### Requirement: Metric rows carry their own identifiers
Each row of the Core KPIs table SHALL show the identifier of the ledger row the metric was captured
from, and a separate `Traces to` column SHALL list the requirement identifiers that metric measures.
The identifier column SHALL NOT contain identifiers borrowed from other registers, and the table
SHALL be generated from the ledger rather than accepted as drafted prose.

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

### Requirement: Reporting cadence reflects what the row states
A metric SHALL be grouped under a cadence only when that cadence is what the row commits to. A row
that rules a cadence out, or states none, SHALL NOT be filed under that cadence.

#### Scenario: A ruled-out cadence is not a cadence
- **WHEN** a captured reporting row says a real-time view is out of scope for this release
- **THEN** the row is not listed under a real-time cadence heading, and the section records that no
  review rhythm was agreed for it

### Requirement: Integration subsections close with the summary and dependencies
The Integrations and External Systems section SHALL present one subsection per named external
system, followed by the Integration Summary, with Integration Dependencies as the final subsection.
Drafted content about a named system SHALL be relocated into that system's subsection instead of
being appended after the summary.

#### Scenario: A system never follows the summary
- **WHEN** the drafted section describes one system after its own summary block
- **THEN** the assembled section still lists that system before the Integration Summary

#### Scenario: Dependencies close the section
- **WHEN** integration dependencies are present
- **THEN** `Integration Dependencies` is the last subsection of the section and the summary is
  immediately before it
