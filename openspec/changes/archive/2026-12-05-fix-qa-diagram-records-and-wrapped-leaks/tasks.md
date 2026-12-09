# tasks — fix-qa-diagram-records-and-wrapped-leaks

- [x] 1.1 `qa.py`: band-caption map (`_FIGURE_CAPTION_RE` -> `(title, figure-local page) ->
      physical page`), attached as `pdf_page` to every `diagram_cuts` and `diagram_pages`
      entry; unresolved caption reports `0`.
- [x] 1.2 `_PIPE_ROW_RE` de-anchored: a pipe-delimited row (>=2 cells) inside a wrapped line
      lands in `markdown_leaks`/`text_leaks`; isolated prose pipes stay legal.
- [x] 1.3 `tests/test_qa_page_and_leak_truth.py` (3): wrapped row caught; prose legal;
      caption resolver extracts title + figure-local page.
- [x] 1.4 Real-content proof (offline, current tree):
      - `audit_pdf` on leg ba-20261204-181552-1ee5a4's shipped PDF: `markdown_leaks` **0 -> 7**
        (the wrapped rows #34 counted 44 `|` characters for);
      - `audit_pdf` on the clean leg's PDF: **0** leaks (no false positives), `ok: True`;
      - `audit_pdf` with the clean leg's stored diagrams: `diagram_pages` now carry
        `pdf_page: 41 / 42` beside `page: 1 / 2`; `diagram_cuts` likewise.
- [x] 1.5 Targeted + full suite, statics, commit; goldfish gate before archival.

Follow-ups booked (not implemented here):

- 4.4 of `fix-deliverable-table-integrity` (headerless blocks vs the continuation heuristic) —
  needs design.
- #37-F1: single-mode figures print no `page k of m` caption, so they get no
  `diagram_pages`/`diagram_cuts` record at all and their physical page stays unrecorded;
  record single figures' page via the plain caption line too.
- #37-F2: the band->page map is exact-title-keyed — a caption whose title wraps would fall to
  `pdf_page: 0`. Wording fix on my earlier commit message: leg-13's QA was already ok:false at
  leg time (diagram failures + html leaks); the wrapped-row detector adds findings, it flipped
  nothing True -> False.
