# functional-specification-document delta — fix-register-cell-truncation

## ADDED Requirements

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
