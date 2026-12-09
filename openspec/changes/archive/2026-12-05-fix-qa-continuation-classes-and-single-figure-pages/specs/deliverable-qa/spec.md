# deliverable-qa delta — fix-qa-continuation-classes-and-single-figure-pages

## ADDED Requirements

### Requirement: Row-boundary continuations are not suspects

A continuation pair whose shape suggests a break but whose source text ENDS at the break (no
mid-cell junction), and a pair whose header bands neither match each other nor resolve to any
known source table header (a headerless table), SHALL be booked in the report-only
`table_row_boundary_splits` rather than among the unverified suspects. No geometry class is
promoted into a warning or into `ok`.

#### Scenario: Headerless tables are not header mismatches

- **WHEN** a continuation pair's topmost bands neither match each other nor appear among the source
  markdown's table headers (an R1 separator-first table)
- **THEN** the pair is booked in `table_row_boundary_splits`, not in `table_unverified_continuations`

#### Scenario: Known-but-different headers stay suspects

- **WHEN** both bands of a shape pair resolve to known source table headers and those headers differ
- **THEN** the pair remains in `table_unverified_continuations` — headerless is not assumed

### Requirement: Single-page figures are recorded too

A figure rendered on one page — which prints no `page k of m` caption and emits no band cuts —
SHALL still get exactly one `diagram_pages` entry, its `pdf_page` resolved from the printed
`Figure N — <title>` caption, and `pdf_page: 0` stated when the caption cannot be resolved.

#### Scenario: A single-page figure is not invisible

- **WHEN** a figure emits no band cuts (mode `single`)
- **THEN** `diagram_pages` carries one entry for it naming the physical page whose text prints its
  caption, and never zero entries for that figure

## MODIFIED Requirements

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, `table_orphan_rows` (continuation fragments under a repeated
header holding at most one data row) and `table_split_row_tails` (mid-cell split rows) — report-only, never
warnings — SHALL prove pairs by repeated header-band text, not x-extent, SHALL prove a cut only by source-cell
text continuity across the break, and SHALL record the lane state per page (measured / no rules / errored).

#### Scenario: A fresh table is not a continuation

- **WHEN** a different full-width table legitimately starts at a page top below an unrelated fragment
- **THEN** the pair reports no orphan and no split tail, because the header bands do not match

#### Scenario: The orphan is caught before the human eye

- **WHEN** a continuation fragment matches its parent's header band and carries at most one data row
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true

#### Scenario: A floor band alone is not a cut

- **WHEN** a page ends in a floor-clipped rule under a repeated header but the source cell text does
  not continue under the child page's header
- **THEN** the pair is booked in `table_row_boundary_splits` (row-boundary continuation) and never in
  `table_split_row_tails`, while a real cut with a 64pt band is proven by the same text-flow rule

#### Scenario: Geometry absence is honest

- **WHEN** a page's content stream yields no table rules or fails to parse
- **THEN** that page is listed under the geometry page record (`no_rules` or `lane_error`) and no row
  counts are invented
