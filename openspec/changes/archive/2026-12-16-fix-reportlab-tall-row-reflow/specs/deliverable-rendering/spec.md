## ADDED Requirements

### Requirement: The ReportLab fallback reflows table rows taller than the page frame

When the ReportLab fallback renders a table, any row whose laid-out height exceeds the
usable page frame SHALL split into consecutive rows that each fit the frame, carrying
the leading identifier cell on every piece so the row stays readable across the split.
Rows that already fit SHALL render unchanged. The reflow SHALL be language-neutral.

#### Scenario: An over-frame row splits instead of failing the PDF

- **WHEN** the fallback renders a spec whose table carries a row taller than the page
  frame (a narrow column holding a 400+ character cell)
- **THEN** the PDF renders with `ok=True`, the row's full cell text appears in the
  extracted text across consecutive pieces, and no `LayoutError` reaches the
  deliverable gate

#### Scenario: The id column travels with every piece

- **WHEN** a tall row splits into several pieces
- **THEN** each piece shows the row's leading identifier (e.g., `KPI-010`) in the first
  column, mirroring the Typst lane's reflow semantics

#### Scenario: Tables that fit are untouched

- **WHEN** every row of a table fits the frame
- **THEN** the table renders exactly as before the change (no reflow, no column-width
  regression)