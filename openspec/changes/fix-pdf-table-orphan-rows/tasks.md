# Tasks — fix-pdf-table-orphan-rows

## 1. QA sees the orphan before anything is fixed (control first)

- [x] 1.1 Implement the geometry row-counter in `src/ba_agent/artifacts/qa.py`: horizontal stroke rules from the
  page content stream with CTM tracking (stdlib only, no PyMuPDF/pdfplumber); findings `table_orphan_rows`
  (warning) and `table_rows_split_across_pages` (informational); `not measured` when a page has no rules.
  *Verify: on the frozen store's shipped (pre-fix) PDF the checker reports exactly the p41 one-row §7.3
  fragment and zero hits on the seven legitimate one-row tables; unit test on a synthetic two-chunk typst
  table.*
- [x] 1.2 Wire the two keys into `pdf_qa.json` and the three warning surfaces (qa carrier,
  `export.py` metadata, e2e escalation — only `ok:false` escalates).
  *Verify: `tests/test_pdf_export.py` green, including its zero-warnings assertion (:270); the new keys are
  findings, not warnings.*

## 2. Disclosure above the grid (typst lane only)

- [x] 2.1 Export `SWIMLANE_DISCLOSURE_ROW` (the exact four-cell template) from `spec.py`; the typst table
  emitter recognises only that row, refuses any row whose cell matches the QA id regex, drops it from emitted
  rows, keeps it in `_column_widths`, and renders the md disclosure sentence verbatim in the table's caption
  slot above the grid.
  *Verify: unit tests — template positive match, near-miss `…` rows untouched, id-regex refusal, caption text
  byte-identical to the markdown line; html/md deliverables hash-identical on the frozen re-render.*
- [x] 2.2 Post-fix offline re-render of the frozen store (original read-only, outputs to a scratch copy):
  §7.3's pages contain no one-row fragment, the caption sits with the table start, page breaks re-measured,
  `requirements_expected` (298/298) and the §7.3 footer-counter assertions green, `pdf_qa` scoped result
  `table_orphan_rows: []` for §7.3 pages; record before/after in `docs/baseline/11-*`.

## 3. Landing

- [x] 3.1 Offline gates on each commit: `ruff check`, `ruff format --check`, `mypy src`, full offline
  `pytest -q`, `scripts/doc_link_check.py`, `openspec validate --all --strict`.
