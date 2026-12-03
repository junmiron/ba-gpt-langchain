# Design — fix-pdf-table-orphan-rows

Full evidence: `docs/designs/2026-12-02-pdf-table-orphan-row.md` (+ its Review-25 rulings section) and
`scratch/goldfish/25-orphan-row-review.md`. Decisions are the review's dispositions; they are not restated at
length here.

## Decisions

### D1 — Disclosure renders above the grid, matched by exact template

The truncation row of the §7.3 swimlane table is recognised only when it equals the four-cell template
`spec.py`'s `render_swimlane_summary` writes, exported as a shared constant (`SWIMLANE_DISCLOSURE_ROW`); a
matched row (the anchored sentence regex cannot match around a register id, so an id-bearing row
never matches; a separate id guard was later removed as unreachable — see the post-land note). The emitter (typst lane
only) drops it from emitted rows but keeps it in `_column_widths`, and renders the md sentence verbatim as the
table's caption slot above the grid. Rationale: measured 15.1 pt free below the last rule on p40 vs ~25 pt the
line needs, and Typst has no keep-with-next; a caption binds to the table start.

### D2 — The QA orphan check is content-stream geometry, not text

`pdf_qa` counts table rows from horizontal stroke rules in the page content stream (Typst emits stroked paths,
no `re` operators — measured 90 rules on p40) with CTM tracking, on the existing pure-stdlib extraction path
(no PyMuPDF/pdfplumber). Findings: `table_orphan_rows` (continuation page, exactly one data row between rules —
report-only finding, never flips `ok` nor joins `warnings`) and `table_rows_split_across_pages` (informational; mid-cell splits are a
scoped-out non-goal with a measured instance at pp. 27-28). No rules on a page → `not measured`, never a guess.

### D3 — Positive control before any green claim

The check must (a) flag the known §7.3 fragment on the unmodified pre-fix PDFs (page 40 frozen, page 41 on the
re-arm legs), (b) stay silent on tables that complete within one page (no continuation pair forms — the one-row tables
that complete inside a page stay unflagged), (c) then report `table_orphan_rows: []` scoped to
§7.3's pages after D1. Acceptance re-measures §7.3's page breaks from the post-fix re-render (the old 9/16
split is not assumed) and keeps the disclosure visible on the page where the table starts. All on the frozen
store, zero model calls.

## Verification plan

1. Unit: template-match recognition (positive and near-miss rows, id-regex refusal); caption sentence equals the
   md line byte-for-byte; width math includes the dropped row.
2. QA geometry: on the frozen store's shipped PDF, the checker reports exactly one `table_orphan_rows` hit at
   the §7.3 fragment on the pre-fix PDFs (control) while one-page-complete tables are not flagged.
3. Post-fix offline re-render of the frozen store (read-only original, outputs to a scratch copy): §7.3 table
   pages contain no one-row fragment, the caption renders with the table start, `requirements_expected`/
   footer-counter assertions stay green, `tests/test_pdf_export.py` re-run green (its zero-warnings assertion
   at :270 must keep holding — the new finding is warning-class and must not surface as a warning in that
   carrier).
4. html/md deliverables byte-identical pre/post change (hash compare on the frozen store re-render).

## Post-land correction (2026-12-03, goldfish review 26)

The parent of a continuation fragment is the **bottom-most** x-matching fragment on the page above
(finding 1): with several same-width fragments on a page, the first-listed parent turned real
orphans into "row cuts" — frozen p31→32 is that shape, and the earlier 44-cut count was inflated by
it (measured post-correction: 23 cuts, 18 orphan candidates, the §7.3 hit at p40 unchanged). The
90 pt clustering threshold was re-derived over four shipped PDFs (max intra-fragment rule gap 88.5
pt over 2140 gaps, min inter-table gap 92.0 pt over 86 gaps — finding 2) and is pinned from both
sides by unit tests. The `not measured` honesty check is document-level and now has its own test;
"row(s)" in the finding strings counts ruled bands including the repeated header, so rule-less table
bodies under-count — the findings name pages as continuation candidates, never a row census, and
remain report-only. Corrected control and post-fix numbers: `docs/baseline/11-table-pagination.md`.
The separate id guard in `is_swimlane_disclosure_row` was removed (finding 7): unreachable once the fixed
shape and anchored sentence regex hold. The interpreter now follows PDF path semantics — `m` adds a subpath
and one `S` strokes them all, `re` is a closed rectangle (finding 8: the reset-per-`m` was latent on Typst
output but wrong on the ReportLab fallback) — and `table_stroke_segments` in the checks block reports the raw
measured rule count, keeping a zero distinguishable from a failure to measure (finding 9).

### Binding addendum (same day, design-critic blocker)

The caption is now emitted as `#block(sticky: true)[…]` — Typst's only keep-with-next primitive
(0.12+, vendored 0.15.1). Before this the sentence survived page breaks only because the level-3
heading above it is sticky by default; the e2e test pinned a favourable layout, not the mechanism.
The test now renders two preamble lengths ("no-padding", "padded") and asserts the caption shares
the grid's first page in both. Content-box constants: `qa.py` imports `PAGE_HEIGHT_PT`/
`TOP_MARGIN_PT` from `typst.py` instead of restating 68.0/774.0, and a test pins them to the
template's `margin: (top: 2.4cm, …)` line. Measured and booked for the sibling change: identity
across a break is x-extent only and 114/118 fragments share the full content width, so every hit
is a candidate (header-text identity via `_extract_pages` is the planned discriminator); the
orphan bucket still merges row-boundary breaks with mid-cell tails (`table_split_row_tails` split
planned); `measured` now counts table RULES (not any stroke) and a lane crash books
`not measured (lane error)`, with per-page rule lists planned. `vendor/typst/` is intentionally
untracked, so the layout-pinning tests skip without a local binary — the geometry unit tests do
not.
