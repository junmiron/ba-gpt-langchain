# deliverable-qa delta

## MODIFIED Requirements

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, continuation-page table fragments holding at most one data
row under a repeated header (`table_orphan_rows`) and mid-cell split row tails (`table_split_row_tails`) — both
report-only, never warnings — counting bands from content-stream table rules, proving each cross-page pair by
repeated header-band text rather than x-extent, and SHALL record per page whether the lane measured, found no
rules, or errored.

#### Scenario: A fresh table is not a continuation

- **WHEN** a different full-width table legitimately starts at a page top below an unrelated fragment
- **THEN** the pair reports no orphan and no split tail, because the header bands do not match

#### Scenario: The orphan is caught before the human eye

- **WHEN** a continuation fragment matches its parent's header band and carries at most one data row
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true

#### Scenario: Geometry absence is honest

- **WHEN** a page's content stream yields no table rules or fails to parse
- **THEN** that page is listed under the geometry page record (`no_rules` or `lane_error`) and no row
  counts are invented

## ADDED Requirements

### Requirement: Over-tall table rows travel whole or the class stays reported

In the typst lane, every over-tall table row SHALL either travel whole — reflowed into consecutive
whole rows instead of splitting mid-cell — or stay reported: a row whose rendered text lands below
the content box SHALL yield a report-only `table_row_overflow` finding, never silence. Markdown and
HTML deliverable content SHALL stay byte-identical either way.

#### Scenario: The §11 tail ships readable

- **WHEN** a register table holds a row taller than a page
- **THEN** the rendered PDF shows whole rows carrying the row's id on each page — unless the id cell
  is itself the over-tall one, in which case every column splits instead of duplicating — and the
  geometry lane reports no mid-cell split tails for that table

#### Scenario: An escaped row is still reported

- **WHEN** a row escapes the reflow estimate (markup-heavy or wordless content) and its text is drawn
  below the content box
- **THEN** `pdf_qa.json` records the page in `table_row_overflow` while leaving `ok` true
