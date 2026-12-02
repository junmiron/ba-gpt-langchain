# 11 — Table pagination geometry: the pre-fix control and the post-fix re-render

Covers `openspec/changes/fix-pdf-table-orphan-rows/` tasks 1.1 (control) and 2.2 (post-fix
re-render). Everything here is measured by the new geometry lane
(`src/ba_agent/artifacts/qa.py`, `_table_pagination_audit`) over PDFs already on disk plus one
offline Typst re-render of the frozen December store. No model leg was run to write it.

## Instrument

Stroke-rule geometry over the PDF content streams (hand-written CTM-tracking interpreter, no
PyMuPDF/pdfplumber), classifying adjacent-page fragment pairs:

- `table_orphan_rows` — a continuation fragment (repeated header flush with the content top,
  x-extent matched to a fragment on the page above) holding **≤ 2 rows**, i.e. at most one data
  row under a repeated header.
- `table_rows_split_across_pages` — the table continues at the page top while the previous page's
  last rule sits ≥ 150 pt above the bottom: a row whose cell text Typst split mid-cell. Measured
  regimes: row-boundary breaks leave 0–42 pt slack, split rows leave 220–676 pt.
- `table_geometry: measured | not measured` — no rules in any stream means *not measured*, never a
  silent zero.

Page model: A4 841.89 pt, template margins 2.4 cm → content box y ∈ [68, 774] (top-down).

## Control — the check sees the defect before anything is fixed (task 1.1)

On the shipped, pre-fix PDFs of the frozen December legs the checker reports the vision-QA
finding of review 25 (the §7.3 swimlane `…` disclosure row orphaned under a repeated header):

| pre-fix PDF | §7.3 orphan reported | other orphan hits |
|---|---|---|
| `scratch_e2e/final_oracle_review_20261202` (frozen leg) | page 40: 2 rows | none |
| `scratch_e2e/rearm2_20261202` (the leg whose p41 vision-QA saw it) | page 41: 2 rows | page 32: 2 rows |
| `scratch_e2e/rearm3_20261202` | page 41: 2 rows | pages 32 (2 rows), 121 (1 row) |
| `scratch_e2e/rearm4_20261202` | page 41: 2 rows | page 32: 2 rows |

Zero hits on the one-row tables that live complete on one page (they are not continuations, so no
pair forms). `table_rows_split_across_pages` fires 44× on the frozen leg: the long-cell register
tables (§10–§11 rows taller than a page) genuinely split mid-cell with a repeated header on every
page after the split — the same physical class review 25 measured at p27 ("row [70] … 66 pt");
informational, not fixed by this change.

## Post-fix offline re-render (task 2.2)

Same store read-only, Markdown rebuilt with `own_table_ids(state, state.spec_markdown or
assemble_spec(state))` exactly as `write_deliverables` does, rendered offline through Typst into
`scratch_e2e/orphan_fix_20261202/`:

- md sha256 `003c2cc6…29b3` **identical** before and after the change (spec.py pre-change stashed
  and re-measured) — the `…` row stays in the Markdown lane byte-for-byte.
- html sha256 `1e4eba1e…43e9` **identical** before and after.
- render: typst, 125 pages; `pdf_qa ok: true`, warnings 0;
  `requirements_expected: 295`, `requirements_missing: 0` (this store's id population is 295, not
  the 298 the change text estimated from the older leg).
- disclosure sentence `truncated at 25 of 28 steps` now renders once, as the caption **on page 38 —
  the swimlane grid's first page** (grid pages 38–39).
- `table_orphan_rows`: §7.3's fragment **gone**. One orphan remains at page 81 — the tail of a
  §11 integration row that was split mid-cell pre-fix (pre-fix recorded a cut at 80→81 there):
  the caption shifts downstream breaks by one row. That sibling belongs to the long-cell split
  class (45 cuts post-fix on this document), explicitly out of this change's scope.

Raw run record: `scratch_e2e/orphan_fix_measure.py` → `orphan_fix_measure.out`,
`orphan_fix_rerender2.py` (both scratch, re-runnable offline).
