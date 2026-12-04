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

### Requirement: Front-matter fields are fillable from evidence

A final-pass fix SHALL be accepted for the front-matter fields (`sponsor`, `related_area`, `project_name`)
when the value is quoted from the record (`item_id="PLAN"`). The machine loop fills such a field
only while it is empty and lists a conflict otherwise; only a gate-approved fix may replace a
recorded value.

#### Scenario: Sponsor TBD while the interview named the sponsor

- **WHEN** the header prints `Sponsor: TBD` and the record names "Dana Whitfield"
  (ba-20261204-181552-1ee5a4: three observations booked, no writable path existed)
- **THEN** the remediation loop writes the plan field and the published document's front matter
  shows the name
