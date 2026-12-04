# deliverable-qa delta — fix-deliverable-table-integrity

## ADDED Requirements

### Requirement: Mangled writer tables render with content preserved and are named

A Markdown table block that opens with the separator row (no header written) SHALL render as a
headerless table in every export lane, never as raw pipe paragraphs, and no header text SHALL
be invented. A block whose header row begins with a register id (`NFR-020 | Target | …`) SHALL
be reported by a lint finding, because that row was a data row consumed as the header.

#### Scenario: Separator-first block from the leg

- **WHEN** section 4 contains `| --- | --- | --- |` followed by NFR rows and no header
  (ba-20261204-181552-1ee5a4, four such blocks, 11 leaked paragraphs in HTML)
- **THEN** HTML and Typst both render a table with the data rows and no `<th>`/header line,
  the QA "unrendered markup" list stays empty, and `table_without_header` names the block

#### Scenario: Register-id header row

- **WHEN** a table header is `| NFR-020 | Target | Traces to |`
- **THEN** the lint reports `register_id_header_row` naming the row (content repair is not
  invented; Appendix A keeps the row)

### Requirement: Register lines dedupe at booking, not at render

Near-duplicate suppression for open-question/register lines SHALL happen when the line is
booked into the ledger; section 14 SHALL render every booked line, so two lines citing
different ids can never be content-dropped at presentation time.

#### Scenario: Two observations differing only in cited ids

- **WHEN** final pass observes "Section 10 / KPI-071 …" and "Ledger / DAT-018 …" for the same
  theme (the leg's OPEN-009/012/020 collapse)
- **THEN** both lines stay booked and BOTH render in §14
