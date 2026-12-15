# functional-specification-document Specification

## Purpose
Defines the observable content and structure of the Functional Specification Document — its section set, subsection numbering, title-page fields, table shapes, and the coverage checks that keep those sections honest.

## Requirements

### Requirement: Title page identifies sponsor and related area
The FSD title page SHALL show the project sponsor and the related business area alongside project name, version, date, status, and author. The markdown, HTML, and PDF title/cover blocks SHALL render the same values for these fields.

#### Scenario: Sponsor and related area are populated
- **WHEN** a run has a sponsor and related area captured from the session
- **THEN** `functional_specification.md` and `deliverable.html` title blocks each contain a "Sponsor:" and a "Related Area:" line with those values

#### Scenario: Status and version agree across formats
- **WHEN** the same finished run is exported to markdown and PDF
- **THEN** the status label and version string are identical in both

### Requirement: Functional Requirements grouped into per-subsection tables
The Functional Requirements section SHALL group requirements by business capability, each capability
subsection carrying its own requirements table (columns include ID, Requirement, Priority). A
subsection heading SHALL name a capability the requirements belong to — never the elicitation topic
they happened to be gathered under, and never the subject of another section. Requirements with no
capability label are collected into one `Requirements` subsection rather than given an invented
heading.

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

### Requirement: Non-functional requirements expose five subsections
The Non-Functional Requirements section SHALL contain subsections titled Availability and Reliability, Security and Compliance, Performance and Capacity, Usability, and Maintainability and Integration Lifecycle.

#### Scenario: Missing NFR subsection is flagged
- **WHEN** the drafted spec omits any of the five NFR subsections
- **THEN** the spec linter reports that NFR subsection as missing or thin

### Requirement: Scope exposes a Platforms and Systems subsection
The Scope section SHALL contain a Platforms and Systems subsection enumerating the target applications, devices, or portals.

#### Scenario: Platforms subsection present
- **WHEN** the FSD is assembled
- **THEN** the Scope section contains a `N.M Platforms and Systems` subsection listing at least the platforms named in the run

### Requirement: Document includes KPIs, Integrations, and Acceptance Criteria Summary
The FSD SHALL contain a KPIs and Success Metrics section, an Integrations and External Systems section, and an Acceptance Criteria Summary section.

#### Scenario: New sections present after assembly
- **WHEN** a run reaches the deliver phase
- **THEN** the assembled spec contains headings for KPIs/Success Metrics, Integrations and External Systems, and Acceptance Criteria Summary

#### Scenario: Empty new sections fail the linter
- **WHEN** any of those sections is missing or contains no content
- **THEN** `lint_spec` reports it as missing

### Requirement: Process diagram appears inside the document
The FSD SHALL contain a Process Diagram subsection within the document body (not appended only after the footer), with the diagram figure anchored under that heading.

#### Scenario: Diagram heading in body
- **WHEN** a run produces a process diagram
- **THEN** the assembled document contains a Process Diagram heading and the figure is rendered under it in HTML and PDF

### Requirement: Use cases state acceptance criteria
Each use case SHALL include an explicit Acceptance Criteria field.

#### Scenario: Use case lists acceptance criteria
- **WHEN** use cases are written from the ledger
- **THEN** every `UC-` block includes an "Acceptance criteria" entry sourced from the ledger's acceptance data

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

### Requirement: Constraints and risk register use table shapes
The Assumptions and Constraints section SHALL render constraints as a table, and the risk register SHALL present Impact as a text column and add a Severity column valued High, Medium, or Low.

#### Scenario: Constraints render as a table
- **WHEN** constraints exist in the ledger
- **THEN** the Constraints subsection is a table, not an ordered list

#### Scenario: Risk rows carry severity
- **WHEN** risks are rendered
- **THEN** each risk row has a separate text Impact cell and a Severity cell in {High, Medium, Low}

### Requirement: Glossary is rendered as a table
The glossary SHALL be rendered as a `| Term | Definition |` table, and the glossary coverage check SHALL count table rows rather than bullet lines.

#### Scenario: Table glossary passes the coverage check
- **WHEN** a glossary of at least the required number of terms is rendered as a table
- **THEN** the linter counts it as adequately populated rather than reporting a thin glossary

### Requirement: Open questions are uniquely numbered

The Open Questions and Gaps section SHALL number its items sequentially and avoid near-duplicate
entries. Since R6 the near-duplicate decision happens at booking (ADDED requirement above), and
the render-time re-check (archived `fix-live-leg-instrument-defects`, task 4.3) closes a booked
gap line whose predicate no longer holds — so the rendered list is a re-checked subset of the
booked rows, not a fuzzy-folded one.

#### Scenario: Sequential unique open questions

- **WHEN** open questions and unresolved issues are collected
- **THEN** the section lists them with distinct sequential numbers and without exact-duplicate
  phrasing

#### Scenario: Residual count reconciles with rendered rows

- **WHEN** the document is assembled after the confirmation pass closed some items
- **THEN** the register row count (what `metadata.json` reports as OPEN) and the rendered §14
  list differ only by (a) lines the render-time re-check closed and (b) verbatim repeats folded
  into their first occurrence — every other booked row renders, and the run record reports the
  booked count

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

#### Scenario: Placeholder rows do not consume the sequence
- **WHEN** a drafted table lists placeholder metrics that no ledger row backs
- **THEN** those placeholders are dropped, and the reporting counter still numbers only the captured rows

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

### Requirement: Diagram labels reach prose as text
The generator SHALL strip diagram line-break markup at the point a label is read out of the diagram code into prose, so
that no reader-visible paragraph or table cell of the document contains that markup.

#### Scenario: a swimlane row
- **WHEN** a diagrammed step's label was wrapped into segments and that step appears in the swimlane table
- **THEN** the cell holds the segments joined with single spaces and no line-break markup

#### Scenario: a status-model row
- **WHEN** a status value or its note comes from a wrapped diagram label
- **THEN** the row holds those segments as text, with pipe characters and whitespace still escaped as before

#### Scenario: a sentence built outside the cell sanitizer
- **WHEN** the status model names the flags kept out of the set in a sentence assembled without the table cell sanitizer
- **THEN** that sentence carries no line-break markup either, because the stripping happens before the sentence is built

#### Scenario: hand-written breaks in model-authored diagram code
- **WHEN** a diagram label uses `<br>` or `<br />` rather than the form the generator emits
- **THEN** prose still carries no line-break markup, and the diagram source is left exactly as written

### Requirement: The diagram and its shown source keep their markup
The generator SHALL leave the diagram source file, the rendered figure and any diagram source shown to the reader
byte-for-byte as they are today, line-break markup included: the fix belongs to the prose, not to the diagram.

#### Scenario: committed diagram fixtures
- **WHEN** a run renders the committed diagram fixtures
- **THEN** the produced diagram source and figure files are byte-identical to the checked-in fixtures, every markup included

#### Scenario: the fenced diagram source in the deliverable
- **WHEN** the document shows a diagram's source inside a fenced block
- **THEN** the markup survives at the counts pinned by the fixtures (16, 35 and 0 for the three committed fixtures), and
  those occurrences are not reported as a defect

### Requirement: The register is checked against coverage floors for every numbered kind

The specification SHALL be checked against coverage floors for each kind of numbered requirement — functional rows,
non-functional rows spread across the reference categories, and metric rows carrying a baseline, a target, an owner
and a cadence — and a shortfall SHALL name the kind and the unmet categories. The floors are configured, and a
finished session reports the shortfall as a warning unless the session asks for enforcement.

#### Scenario: A floor value change is justified, not a quality goal

- **WHEN** a floor value is changed
- **THEN** the change records the population and reachability reading it was derived from
- **AND** `coverage.enforce_targets` remains a separate choice; a floor is a coverage check, not a quality goal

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

### Requirement: Register lines dedupe at booking, not at render

Near-duplicate suppression for open-question/register lines SHALL happen when the line is
booked into the ledger; section 14 SHALL render every booked line EXCEPT an exact verbatim
repeat of a line already booked under an earlier id (the first occurrence carries the content),
so two lines citing different ids can never be content-dropped at presentation time. A refused
booking SHALL be counted in the run metrics (`open_question_duplicates_refused`), so the
suppression is not silent.

#### Scenario: Two observations differing only in cited ids

- **WHEN** final pass observes "Section 10 / KPI-071 …" and "Ledger / DAT-018 …" for the same
  theme (the leg's OPEN-009/012/020 collapse)
- **THEN** both lines stay booked and BOTH render in §14

#### Scenario: A verbatim repeat booked under a second id

- **WHEN** the identical body is booked again with a fresh id (an earlier run carried 45 such
  rows)
- **THEN** §14 renders the first occurrence only, once

### Requirement: Register tables carry the record, uncut

Every code-generated register table (per-section requirement tables, the traceability appendix
including acceptance criteria, constraints, risks, user stories, the KPI metric table) SHALL
render the full ledger text in its cells. Truncating a commitment mid-word with `…` in a
document the sponsor signs is content loss; row height is a layout problem, not an editing one.
The QA lane reports the count of `…`-terminated table cells (report-only) so a regression is
visible.

#### Scenario: A 188-character requirement prints whole

- **WHEN** FR-007's ledger body is 188 characters and lands in the section 3.2 table
  (ba-20261204-210952-2b9ac6 printed it as `…satisfied or an ap…`)
- **THEN** the table cell contains the complete sentence and `pdf_qa`'s report-only
  `ellipsis_cells` counter (cells ending `…`) stays low: only deliberate disclosure markers
  and bounded grid legends may land in it, and a rise there is triaged, not gated

#### Scenario: A tall row still paginates

- **WHEN** the full acceptance-criteria text makes a traceability row taller than the column
- **THEN** the existing row-reflow/orphan machinery splits it at a row boundary (no mid-row cut,
  `split_tails` and `row_overflow` stay 0)

#### Scenario: Grid shapes keep bounded cells

- **WHEN** a cell belongs to a grid/summary shape whose geometry needs bounds — permission-matrix
  headers, swimlane stage cells, persona previews
- **THEN** its length limit stays, and the `_cell` docstring names that population

### Requirement: Authoring mode configuration selects process IR or Mermaid
The system SHALL expose `diagram.authoring` (`mermaid` or `ir`) defaulting to `mermaid`, keeping Mermaid output unchanged by default while enabling `ProcessDiagram` IR authoring when set to `ir`.

#### Scenario: Default mermaid authoring preserves legacy path
- **WHEN** `diagram.authoring` is `mermaid` (default)
- **THEN** the diagram generator authors raw Mermaid via `prompts/diagram.md.j2` and emits no `process_diagram.json`

#### Scenario: IR authoring emits canonical JSON and derived Mermaid
- **WHEN** `diagram.authoring` is `ir`
- **THEN** the author produces a validated `ProcessDiagram` JSON payload with plain-text labels
- **AND** the pipeline derives Mermaid compatibility source deterministically via `to_mermaid` and writes `process_diagram.json` beside `process_diagram.mmd`

### Requirement: Deterministic IR node budget and fidelity ledger
When an IR diagram exceeds the node budget cap (`24`), the system SHALL deterministically collapse excess tail tasks instead of silently dropping detail and SHALL record a structured fidelity ledger entry naming the collapsed ids and reason.

#### Scenario: Over-budget IR collapsed with ledger entry
- **WHEN** a `ProcessDiagram` contains more than `24` nodes
- **THEN** `enforce_node_budget` reduces the graph to at most `24` lint-clean nodes
- **AND** a `collapse` entry naming every collapsed node id is appended to `fidelity_ledger` and exported in `metadata.json`

### Requirement: Opt-in bounded semantic review with grounded patches
When `diagram.authoring` is `ir` and `diagram.semantic_review` is `true`, the system SHALL run `process_review` for up to bounded rounds, drop findings lacking resolvable spec citations via `grounded()`, and apply typed patches atomically.

#### Scenario: Ungrounded findings dropped and lint-breaking patches rejected
- **WHEN** a reviewer emits a finding with no valid spec id citation, or a patch batch whose result fails `lint_process_diagram`
- **THEN** ungrounded findings are dropped before patching
- **AND** an invalid patch batch is rejected atomically, leaving the prior valid IR intact

#### Scenario: Unresolved findings ship after bounded rounds
- **WHEN** review rounds reach the configured cap without approval
- **THEN** the diagram ships with `review_status` set to `unresolved` and open findings recorded in metadata

### Requirement: Process diagram uses BPMN-style subset without conformance claim
When `diagram.authoring` is `"ir"`, process diagrams SHALL render using the BPMN-style symbol subset (`start` thin circle, `end` thick circle, `task` rounded box, `xor` diamond `X`, `and` diamond `+`, dashed conditional edges) labelled `"process flow (BPMN-style)"` with no BPMN 2.0 conformance claim and without bundling `bpmn-js`.

#### Scenario: Process figure disclosure labels BPMN-style subset only
- **WHEN** an IR-authored `process` diagram is rendered to HTML
- **THEN** its figure caption or metadata carries `"process flow (BPMN-style)"` and makes no conformance claim

### Requirement: Calibrated process natural-width budget and ledger collapse
A `ProcessDiagram` whose Graphviz own-grid natural width exceeds `737.0 pt` (below `7.0 pt` effective node font at `469 pt` content width) or whose node count exceeds `24` SHALL collapse detail deterministically and record each omitted step in a `FidelityLedgerEntry` rather than silently shrinking typography or using landscape pages.

#### Scenario: Over-wide swimlane collapses with fidelity ledger entry
- **WHEN** a `ProcessDiagram` measures wider than `737.0 pt`
- **THEN** `enforce_process_width_budget` reduces the graph until `natural_w <= 737.0 pt` (when structurally possible) and emits a non-empty `FidelityLedgerEntry` list

### Requirement: C4 architecture diagrams authored as JSON IR
When `diagram.authoring` is `"ir"` and the specification brief warrants system or container context, diagram planning SHALL support including a C4 diagram (`c4_context`, `c4_container`, or `c4_component`) selected from the closed kind set within `max_diagrams`, authored strictly as `C4Diagram` JSON IR with a `9`-element budget and deterministic `to_mermaid_c4()` emission.

#### Scenario: C4 over-budget collapses via ledger
- **WHEN** a `C4Diagram` contains more than `9` elements
- **THEN** `enforce_c4_element_budget` retains at most `9` elements and records omitted elements in `FidelityLedgerEntry` rows

### Requirement: Spanish Functional Specification assembly and static sections
In Spanish sessions, FSD assembly and static-section generators SHALL emit localized section/subsection headings, cover fields, status labels, summary, tables, acceptance prose, notation rows, open questions, fixed chrome, and cell fallbacks, while parsing Spanish stories, acceptance criteria, register and glossary headers. Spanish sessions ship one canonical section-2 set (model-drafted English headings normalized onto the Spanish i18n keys) and receive guidance naming headings in Spanish.

#### Scenario: Spanish FSD renders localized headings, cover fields, status, and summary
- **WHEN** a Spanish session builds its requirements summary and assembles its functional specification
- **THEN** all 15 section headings, title-page metadata labels (`Versión`, `Fecha`, `Estado`, `Autor`, `Patrocinador`, `Área relacionada`), status strings, and summary headings render in neutral formal Spanish

#### Scenario: Spanish user stories and use cases parse role and acceptance criteria
- **WHEN** a Spanish session captures user stories phrased as `Como <rol>, quiero <objetivo>, para <beneficio>` and use cases with `Criterios de aceptación:`
- **THEN** story-by-role grouping assigns stories to their matching Spanish persona tables instead of `Sin asignar` and use-case validation accepts the Spanish acceptance block without appending English boilerplate

#### Scenario: Spanish register tables receive ledger-owned IDs and localized headers
- **WHEN** Spanish section drafts contain tables headed `| Requisito | Objetivo |` or `| ID | Requisito | Prioridad |` with Spanish MoSCoW or severity labels
- **THEN** table ID ownership mints/aligns ledger IDs cleanly and static registers emit localized column headers and priority/category/severity display labels

#### Scenario: Spanish glossary skips localized header row and injects Spanish notation
- **WHEN** a Spanish glossary table uses `| Término | Definición |`
- **THEN** the header row is not counted or emitted as a glossary term and the notation subsection uses Spanish `Notación` and RFC-2119 Spanish definitions

#### Scenario: An assembled Spanish FSD carries no fixed English chrome
- **WHEN** a Spanish session assembles its functional specification
- **THEN** no inventoried fixed English subsection heading, assembler chrome literal, or table-cell fallback appears in the markdown, and the English assembly output remains byte-identical to its pre-fix behaviour

#### Scenario: Section 2 ships a single canonical set
- **WHEN** a Spanish session's model-drafted scope headings arrive in English
- **THEN** they normalize onto the Spanish i18n keys and merge into the ledger-driven set: one heading set ships, no English/Spanish duplication, and the model's bullets survive under the Spanish headings

#### Scenario: Spanish drafting guidance names Spanish headings
- **WHEN** drafting guidance is presented for a Spanish session
- **THEN** the heading names it instructs the model to write come from the Spanish i18n entries, and the English guidance text remains unchanged

### Requirement: Bilingual deterministic linting, title-block stripping, and consistency normalization
The deterministic spec linter, title-block stripper, and consistency diff engine SHALL recognize both English and Spanish headings, table headers, placeholder tokens, and cover fields so Spanish FSDs pass linting without false-positive English defects and diff cleanly across rebuilds.

#### Scenario: Spanish FSD passes lint_spec without English-heading false positives
- **WHEN** `lint_spec` validates a complete Spanish FSD with Spanish §2, §4, §5, §6, §8, §10, §11, and §13 subsections and Spanish KPI/NFR tables
- **THEN** section lookup, subsection checks, KPI trace checks, NFR topic matching, and coverage census succeed without flagging missing English headings or columns

#### Scenario: Spanish placeholder cells and missing KPI trace are flagged by lint_spec
- **WHEN** a Spanish FSD table cell contains Spanish placeholders (`Por definir`, `Pendiente`, `Ninguno`) or a Spanish KPI table lacks trace IDs in `Traza a`, while normal Spanish prose may contain domain words like `pago pendiente`
- **THEN** `lint_spec` flags the table placeholder/trace defects with Spanish stakeholder `question` text (without false-positive `TBD` prose blockers on `pago pendiente`, keeping internal diagnostic `message` canonical English)

#### Scenario: strip_title_block strips Spanish cover heading and objective quote
- **WHEN** `strip_title_block` processes a Spanish FSD beginning with `## Documento de Especificación Funcional` and `> **Objetivo.**`
- **THEN** the title table and objective block are stripped cleanly so HTML and PDF renderers do not duplicate the cover

#### Scenario: consistency_review splits Spanish sections and masks Spanish cover date and status
- **WHEN** consistency comparison splits two Spanish FSD revisions whose cover `**Fecha**` or `**Estado**` changed across days
- **THEN** each Spanish `##` heading maps to its canonical section ID and cover-only date/status changes are masked rather than reported as body changes
