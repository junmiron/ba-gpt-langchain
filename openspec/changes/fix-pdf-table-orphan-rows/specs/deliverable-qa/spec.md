# deliverable-qa delta

## ADDED Requirements

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, continuation-page table fragments that hold at most one data
row under a repeated header (`table_orphan_rows`, report-only findings, never warnings) and rows split mid-cell
across pages (`table_rows_split_across_pages`, informational), counting row bands from page-content-stream
table rules, and SHALL report `not measured` when the streams yield no rules at all.

#### Scenario: The orphan is caught before the human eye

- **WHEN** a shipped PDF's continuation page carries a table fragment of at most one data row under a
  repeated header
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true; each
  continuation is attributed to the bottom-most x-matching fragment on the page above, and one-row
  tables that complete inside one page are not flagged

#### Scenario: Geometry absence is honest

- **WHEN** a PDF's page content streams yield no table rules at all
- **THEN** the audit reports the check as `not measured` for the document and invents no row counts

### Requirement: A truncated table's disclosure travels with the table

In the PDF lane, a truncated table's disclosure note SHALL render bound to the table's start (its caption slot),
never as an unbound line that can strand alone, and the note SHALL repeat the markdown deliverable's disclosure
sentence verbatim; the markdown and HTML deliverables SHALL stay byte-identical.

#### Scenario: Caption with the table, never after the page

- **WHEN** a long table breaks across pages and its final disclosure row is recognised by the emitter's exact
  template
- **THEN** the disclosure sentence renders above the grid on the page where the table starts, the row itself is
  not emitted, its width is still counted in column sizing, and no register identifier is ever dropped
