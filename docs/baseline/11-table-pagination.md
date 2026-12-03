# 11 — Table pagination geometry: the pre-fix control and the post-fix re-render

Covers `openspec/changes/fix-pdf-table-orphan-rows/` tasks 1.1 (control) and 2.2 (post-fix
re-render). Everything here is measured by the new geometry lane
(`src/ba_agent/artifacts/qa.py`, `_table_pagination_audit`) over PDFs already on disk plus one
offline Typst re-render of the frozen December store. No model leg was run to write it.
Numbers were re-derived 2026-12-03 after goldfish #26 finding 1 (parent-fragment misattribution);
the first version of this document carried the pre-fix detector's numbers.

## Instrument

Stroke-rule geometry over the PDF content streams (hand-written CTM-tracking interpreter, no
PyMuPDF/pdfplumber), classifying adjacent-page fragment pairs. A continuation fragment's parent is
the **bottom-most** x-matching fragment on the page above — a page can carry several same-width
fragments, and the first-listed one mislabels real orphans as row cuts (frozen p31→32).

- `table_orphan_rows` — a continuation fragment (repeated header flush with the content top) with
  an x-matching parent reaching near the page bottom, holding **≤ 2 ruled bands incl. the header**,
  i.e. at most one data row under a repeated header.
- `table_split_row_tails` (was `table_rows_split_across_pages` before the class split) — the table
  continues at the page top while the parent's last rule sits ≥ 150 pt above the bottom: a row whose
  cell text Typst split mid-cell. Measured regimes: row-boundary breaks leave 0–42 pt slack, split
  rows 220–676 pt.
- `table_unverified_continuations` — shape says continuation, repeated header text says no (the
  identity rule of `harden-table-pagination-instrument`); and `table_geometry_pages` records
  measured / no_rules / lane_error per page.
- `table_geometry: measured | not measured` — document-level: no rules in any stream means
  *not measured*, never a silent zero.

Calibration, re-measured over four shipped PDFs: widest intra-fragment rule gap **88.5 pt**
(n = 2140), narrowest inter-table gap **92.0 pt** (n = 86) — the 90 pt clustering threshold sits in
a 3.5 pt window, pinned from both sides by
`test_the_fragment_gap_threshold_sits_inside_the_measured_window`.

Known limits, honestly booked: `row(s)` counts ruled bands, so a body drawn without interior rules
(the RACI matrix style) reads as one short fragment on a continuation page — findings name pages,
not a row census; and a fresh table starting at a page top under a previous table that ran to the
bottom is a continuation *candidate*, not a proof. Findings are report-only, never warnings, and
`pdf_qa.ok` is untouched by them.

Page model: A4 841.89 pt, template margins 2.4 cm → content box y ∈ [68, 774] (top-down). If the
template margins change, `_PAGE_TOP_PT`/`_PAGE_BOTTOM_PT` must be re-derived with it.

## Control — the check sees the defect before anything is fixed (task 1.1)

On the shipped, pre-fix PDFs the checker reports the review-25 vision finding (the §7.3 swimlane
`…` disclosure row orphaned under a repeated header), plus the sibling-class candidates:

| pre-fix PDF | §7.3 orphan reported | orphan candidates total | mid-cell cuts |
|---|---|---|---|
| `scratch_e2e/final_oracle_review_20261202` (frozen leg) | **page 40: 2 rows** | 18 | 23 |
| `scratch_e2e/rearm_20261202` | **page 41: 2 rows** | 14 | 29 |
| `scratch_e2e/rearm2_20261202` | **page 41: 2 rows** | 14 | 29 |
| `scratch_e2e/rearm3_20261202` | **page 41: 2 rows** | 15 | 29 |
| `scratch_e2e/rearm4_20261202` | **page 41: 2 rows** | 14 | 29 |
| `e2e_outputs/baseline/…/ba-20261111-221203` (37 pp) | n/a (no swimlane grid) | 2 | 0 |

Tables that complete within one page form no continuation pair and were manually confirmed silent;
that silence claim covers this class only. The sibling orphan candidates and the mid-cell cuts are
the long-cell register-table class (§2/§10–§11 rows taller than a page) — review 25 measured the
same physical class at p27 ("row [70] … 66 pt"); explicitly out of this change's scope.

## Header identity proven (filed as `harden-table-pagination-instrument`, tasks 1.1–1.3, landed 2026-12-03)

Continuation pairs now require a matching repeated-header-band text (`_page_words` visitor +
`table_orphan_rows` / `table_split_row_tails` / `table_unverified_continuations` + per-page
`table_geometry_pages`). Re-measured over the same corpus, orphans collapse to the strands a human
also sees, and the shape-only candidates move to `unverified`:

| PDF | proven orphans (pages) | split tails | unverified |
|---|---|---|---|
| frozen pre-fix | **1 — page 40 (the §7.3 fragment vision QA photographed)** | 23 | 21 |
| rearm/rearm2/rearm4 | 2 — p32, **p41 (§7.3)** | 29 | 16 |
| rearm3 | 3 — p32, **p41**, p121 | 29 | 15 |
| rebuilt post-fix | 2 — p50, p81 (the §11 tail vision saw at p80/p81) | 23 | 22 |
| fresh leg3 | 1 — p56 (§11-class tail; swimlane caption/grid clean) | 20 | 25 |

## Post-fix offline re-render (task 2.2)

Same store read-only, Markdown rebuilt with `own_table_ids(state, state.spec_markdown or
assemble_spec(state))` exactly as `write_deliverables` does, rendered offline through Typst into
`scratch_e2e/orphan_fix_20261202/`:

- md sha256 `003c2cc6…29b3` **identical** before and after the change (spec.py pre-change stashed
  and re-measured) — the `…` row stays in the Markdown lane byte-for-byte.
- html sha256 `ad69f039…6897` **identical** between `1772777` (pre-land) and the current tree with
  the goldfish fixes, re-derived 2026-12-03 via `scratch_e2e/orphan_fix_hashonly.py` (the earlier
  `1e4eba1e…43e9` figure came from the first parity script's different `build_html` call form and
  is superseded by this reproducible one).
- render: typst, 125 pages; `pdf_qa ok: true`, warnings 0;
  `requirements_expected: 295`, `requirements_missing: 0` (this store's id population is 295, not
  the 298 the change text estimated from the older leg).
- disclosure sentence `truncated at 25 of 28 steps` now renders once, as the caption **on page 38 —
  the swimlane grid's first page** (grid pages 38–39).
- `table_orphan_rows`: the §7.3 fragment **gone** (frozen hit at page 40; the rebuilt list is
  12,15,17,18,21,22,25,27,32,50,51,52,55,56,58,60,62,70,72,81 — 20 candidates, with reflow moving
  sibling-class hits downstream; page 81 is a §11 tail fragment).
  `table_rows_split_across_pages`: 23, the sibling class, unchanged in kind.

## Fresh-leg confirmation (oracle leg `ba-20261203-013347-1471dc`, rendered with the fix)

Caption `truncated at 25 of 30 steps` on **page 45 = the swimlane grid's first page** (grid 45–46),
no orphan candidate near it; 13 orphan candidates + 25 cuts document-wide, all sibling class.
Vision QA of the rebuilt frozen PDF (2026-12-03, `scratch_e2e/orphan_fix_20261202/vision/`): p38
caption above the grid, p39 healthy continuation (repeated header + 16 rows), p80/p81 show the
§11 long-cell strands the geometry lane also reports.

Raw run records: `scratch_e2e/orphan_fix_measure.py` (scratch, re-runnable offline).
