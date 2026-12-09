# fix-register-cell-truncation

## Why

The first clean leg (`ba-20261204-210952-2b9ac6`, docs/baseline/14-clean-leg-20261205.md §5, R7)
and its vision pass found **silent content loss in code-generated register tables**: the assembler
renders each cell through `_cell(text, limit=160)` (`spec.py:548`), which cuts the text mid-word
and appends `…`. Measured on shipped documents: 302 lines carrying `…` in this leg's md (330
occurrences), 270 lines in leg 13. Example: the ledger's FR-007 body is complete (188 chars) while
the section 3.2 table prints `…satisfied or an ap…` — the cell is byte-exactly `_cell(body, 160)`
(proven by probe; the writer is prose-only for these tables, so the truncation is the assembler's).

No instrument names it: lint, pdf_qa and the register all stay silent while the sponsor signs a
document whose requirement text is cut off. It also poisons the QA continuation checks (truncated
cells stop matching the source text across page breaks — the p7/p8/p19 "unverified" flags).

## What changes

- Register tables render the **full ledger text** — the row-reflow and orphan-row machinery
  already paginates tall rows, so the layout is handled: per-section requirement tables
  (`_requirement_table`), the traceability appendix (`render_traceability`, incl. acceptance),
  constraints, risks, and the stories tables.
- `_cell`'s 160-char default stays ONLY for grid/summary shapes whose geometry needs bounded
  cells (permission-matrix role headers and its legend-cited action column, swimlane stage
  cells, state-transition tables, platform chips, KPI-fill grouping labels, glossary,
  decision rows); the docstring names that population exactly.
- pdf_qa gains a report-only `register_ellipsis_cells` count so any future truncation in a
  register table is visible even if the fix regresses.

## Impact

- Affected specs: `functional-specification-document` (register tables carry the record).
- Affected code: `src/ba_agent/spec.py` (`_cell` call sites, docstring), `src/ba_agent/artifacts/qa.py`
  (report-only counter), tests.
- Page counts will grow slightly where rows get taller; the pagination instruments
  (split_tails, row_overflow, orphan rows) are the guard, verified by an offline re-render of
  the leg store before archival.
