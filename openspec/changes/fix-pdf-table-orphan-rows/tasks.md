# Tasks — fix-pdf-table-orphan-rows

## 1. QA sees the orphan before anything is fixed (control first)

- [x] 1.1 Implement the geometry row-counter in `src/ba_agent/artifacts/qa.py`: horizontal stroke rules from the
  page content stream with CTM tracking (stdlib only, no PyMuPDF/pdfplumber); findings `table_orphan_rows`
  (report-only, never a warning) and `table_rows_split_across_pages` (informational); `not measured` when the
  streams yield no rules.
  *Verify (corrected after goldfish #26): on the pre-fix PDFs the checker reports the §7.3 one-row fragment
  (frozen page 40; page 41 on the four re-arm legs) and stays silent on tables that complete inside one page;
  it also surfaces 14-18 sibling-class continuation candidates per document (booked in the baseline, out of
  this change's scope); unit test on a synthetic two-chunk typst table.*
- [x] 1.2 Wire the two keys into `pdf_qa.json` and the `export.py` metadata (wholesale `checks` copy);
  escalation stays `ok:false`-only by ruling, and the e2e driver prints a non-gating geometry census
  line so the findings reach an automated reader.
  *Verify: `tests/test_pdf_export.py` green, including its zero-warnings assertion; the new keys are
  findings, not warnings.*

## 2. Disclosure above the grid (typst lane only)

- [x] 2.1 Export `SWIMLANE_DISCLOSURE_ROW` (the exact four-cell template) from `spec.py`; the typst table
  emitter recognises only that row (fixed shape + anchored sentence regex, which cannot match an
  id-bearing row — a separate id guard was removed as unreachable after goldfish #26), drops it from emitted
  rows, keeps it in `_column_widths`, and renders the md disclosure sentence verbatim in the table's caption
  slot above the grid.
  *Verify: unit tests — template positive match, near-miss `…` rows untouched, id-bearing rows refused by
  shape, caption text
  byte-identical to the markdown line; html/md deliverables hash-identical on the frozen re-render.*
- [x] 2.2 Post-fix offline re-render of the frozen store (original read-only, outputs to a scratch copy):
  *Verify (corrected after goldfish #26): §7.3's pages contain no one-row fragment (measured: the frozen p40
  hit is absent from the rebuilt orphan list; the fresh leg renders caption page 45 = grid start page 45, no
  nearby orphan), the caption sits with the table start, page breaks re-measured, `requirements_expected`
  295/295 (this store's population; the 298 estimate came from an older leg), `pdf_qa.ok` true with zero
  warnings; record before/after in `docs/baseline/11-table-pagination.md`.*

## 3. Landing

- [x] 3.1 Offline gates on each commit: `ruff check`, `ruff format --check`, `mypy src`, full offline
  `pytest -q`, `scripts/doc_link_check.py`, `openspec validate --all --strict`.
