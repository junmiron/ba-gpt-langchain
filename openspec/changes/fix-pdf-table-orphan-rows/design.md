# Design — fix-pdf-table-orphan-rows

Full evidence: `docs/designs/2026-12-02-pdf-table-orphan-row.md` (+ its Review-25 rulings section) and
`scratch/goldfish/25-orphan-row-review.md`. Decisions are the review's dispositions; they are not restated at
length here.

## Decisions

### D1 — Disclosure renders above the grid, matched by exact template

The truncation row of the §7.3 swimlane table is recognised only when it equals the four-cell template
`spec.py`'s `render_swimlane_summary` writes, exported as a shared constant (`SWIMLANE_DISCLOSURE_ROW`); a
matched row is additionally refused if any cell matches the QA requirement-id regex. The emitter (typst lane
only) drops it from emitted rows but keeps it in `_column_widths`, and renders the md sentence verbatim as the
table's caption slot above the grid. Rationale: measured 15.1 pt free below the last rule on p40 vs ~25 pt the
line needs, and Typst has no keep-with-next; a caption binds to the table start.

### D2 — The QA orphan check is content-stream geometry, not text

`pdf_qa` counts table rows from horizontal stroke rules in the page content stream (Typst emits stroked paths,
no `re` operators — measured 90 rules on p40) with CTM tracking, on the existing pure-stdlib extraction path
(no PyMuPDF/pdfplumber). Findings: `table_orphan_rows` (continuation page, exactly one data row between rules —
warning class, never flips `ok`) and `table_rows_split_across_pages` (informational; mid-cell splits are a
scoped-out non-goal with a measured instance at pp. 27-28). No rules on a page → `not measured`, never a guess.

### D3 — Positive control before any green claim

The check must (a) flag the known p41 fragment on the unmodified pre-fix PDF, (b) stay silent on the seven
legitimate one-row tables elsewhere in the same document, (c) then report `table_orphan_rows: []` scoped to
§7.3's pages after D1. Acceptance re-measures §7.3's page breaks from the post-fix re-render (the old 9/16
split is not assumed) and keeps the disclosure visible on the page where the table starts. All on the frozen
store, zero model calls.

## Verification plan

1. Unit: template-match recognition (positive and near-miss rows, id-regex refusal); caption sentence equals the
   md line byte-for-byte; width math includes the dropped row.
2. QA geometry: on the frozen store's shipped PDF, the checker reports exactly one `table_orphan_rows` hit at
   p41 (pre-fix control) and the seven one-row tables are not flagged.
3. Post-fix offline re-render of the frozen store (read-only original, outputs to a scratch copy): §7.3 table
   pages contain no one-row fragment, the caption renders with the table start, `requirements_expected`/
   footer-counter assertions stay green, `tests/test_pdf_export.py` re-run green (its zero-warnings assertion
   at :270 must keep holding — the new finding is warning-class and must not surface as a warning in that
   carrier).
4. html/md deliverables byte-identical pre/post change (hash compare on the frozen store re-render).
