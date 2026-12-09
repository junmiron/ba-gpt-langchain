# tasks — fix-qa-continuation-classes-and-single-figure-pages

- [x] 1.1 `_pagination_findings` gains the report-only `splits` class: a pass-1 pair with
      floor-clip + flush-top shape whose source text does NOT continue across the break is a
      row-boundary continuation (the pixel sweeps of 2026-12-04/05 proved every flow-absent
      flag sits on complete rows); a pair whose header bands neither match nor resolve to any
      known source header (headerless R1 table) books there too, via `_headers_unresolvable`.
      Known-but-different real headers stay in `unverified` (measured: pages 10/42 of the
      full-text re-render do resolve to different known headers - honest suspects).
- [x] 1.2 Single-mode figures (#37-F1): one `diagram_pages` entry with `pdf_page` resolved
      from the plain `Figure N — <title>` caption line; `0` stated when unresolved.
- [x] 1.3 `tests/test_qa_continuation_classes.py` (5): flow-absent -> splits not unverified;
      proven mid-cell cut still tails; headerless pair -> splits; known-but-different headers
      -> unverified; `_headers_unresolvable` needs source headers. First direct unit tests of
      `_pagination_findings`.
- [x] 1.4 Real-content numbers (offline `audit_pdf`/`_table_pagination_audit`, current tree,
      clean-leg store read-only):
      - full-text re-render (167 pages): was `unverified 7, splits absent` ->
        **`unverified 2, splits 5`** (pages 8/12/19/76/146 row-boundary; pages 10/42 remain,
        their bands ARE different known source headers), orphans 15, tails 0, `ok: True`;
      - shipped 141-page PDF: was `unverified 5` -> **`unverified 2, splits 3`**
        (row-boundary pages 7/8/19; suspects pages 10/78), orphans 9, tails 0, `ok: True`;
      - `diagram_pages`: Figure 1 bands `pdf_page 41/42` (shipped) / `43/44` (re-render);
        the single-mode figure now records **one entry with pdf_page 43** (shipped) / **45**
        (re-render) where it previously emitted zero records.
- [x] 1.5 Targeted + full suite, statics, commit; goldfish gate before archival.

## Goldfish #38 (ADOPT) close-out

- F38-2 (LOW, booked as follow-up): the single-figure record has exhibit-level proof only
  (both shipped PDFs + pypdf caption location); a dedicated unit test would need a
  `prepare_diagrams` fixture — left open, harmless.
- F38-4 (INFO): the e2e census line prints the old three classes, not `splits` yet —
  additive follow-up for the next harness touch.
- Note on the reviewer's suite number: 966 = 962 + 4 tests from the NEXT queued change
  (`test_instrument_durability.py`), which sat uncommitted in the working tree during the
  round — #38 attributed them to this commit; measurement stayed valid and green either way.
