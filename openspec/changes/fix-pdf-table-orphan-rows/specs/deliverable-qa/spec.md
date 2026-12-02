# deliverable-qa delta

## ADDED Requirements

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, continuation-page table fragments that hold exactly one data
row (`table_orphan_rows`, warning-class) and rows split mid-cell across pages
(`table_rows_split_across_pages`, informational), counting rows from page-content-stream table rules rather
than extracted text, and SHALL report `not measured` where no rules are present instead of guessing.

#### Scenario: The orphan is caught before the human eye

- **WHEN** a shipped PDF's continuation page carries a table fragment of exactly one data row
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true, and legitimate
  one-row tables elsewhere are not flagged

#### Scenario: Geometry absence is honest

- **WHEN** a page exposes no table rules in its content stream
- **THEN** the audit reports the check as `not measured` for that page and invents no row counts

### Requirement: A truncated table's disclosure travels with the table

In the PDF lane, a truncated table's disclosure note SHALL render bound to the table's start (its caption slot),
never as an unbound line that can strand alone, and the note SHALL repeat the markdown deliverable's disclosure
sentence verbatim; the markdown and HTML deliverables SHALL stay byte-identical.

#### Scenario: Caption with the table, never after the page

- **WHEN** a long table breaks across pages and its final disclosure row is recognised by the emitter's exact
  template
- **THEN** the disclosure sentence renders above the grid on the page where the table starts, the row itself is
  not emitted, its width is still counted in column sizing, and no register identifier is ever dropped
