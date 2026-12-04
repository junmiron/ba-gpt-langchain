# tasks — fix-deliverable-table-integrity

## 1. R1 — headerless separator-first tables

- [x] 1.1 Finders in `sanitize.py`: `_table_blocks` (fence-aware), `separator_first_tables`,
  plus the register-id guard `register_id_header_rows`.
- [x] 1.2 Renderers draw separator-first blocks as headerless tables:
  `artifacts/html.py` (no `<thead>`, no raw `<p>|`) and `artifacts/typst.py`
  (blank header of the separator's column count -> CR-09 headerless grid path).
- [x] 1.3 Lint codes `table_without_header` and `register_id_header_row` (warning/internal)
  in `lint_spec`; `tests/test_writer_table_integrity.py` pins render (both lanes), finders,
  fence protection, and the two lint codes.
- [x] 1.4 Proof against the real leg: offline re-render of the store took
  `raw pipes in html` **7 -> 0** (`scratch_e2e/rearm_rerender_after_fix.out`; `ok: True`,
  147 pages) — the shipped html had 11 raw pipe paragraphs, the probe regex counted 7; both
  now zero through the same product export path.

## 2. R6 — dedupe at booking, not at render

- [x] 2.1 Render keeps every booked line (`spec.py` `_BOOKED_LINE_RE` split: booked lines only
  fold on an exact body repeat, free lists keep the old fuzzy fold); booking-side
  `_booking_near_duplicate` in `workflow.py` (0.85 ratio, DIFFERENT cited ids = distinct).
- [x] 2.2 `tests/test_register_dedupe_booking.py` (5): the leg's KPI-071/DAT-018 pair both
  render; verbatim booked repeat renders once; free-list repeat folds; booking refuses the
  same-id near-duplicate and keeps the different-id one.

## 3. R3 — front-matter evidenced fills

- [ ] 3.1 Sponsor (and remaining `render_title` fields) enter the remediation writable
  surface when the ledger evidences a named person; `roles/final_pass.WRITABLE_FIELDS`
  extension + test that a TBD sponsor with an evidenced name is filled by the machine loop,
  and that a conflicting recorded value still only lists an observation (no overwrite).

## 4. Follow-ups booked, not implemented

- [ ] 4.1 From the archived `fix-live-leg-instrument-defects`: 4.8b remains (cosmetic
  `degraded` in the model json_schema; bare `print()` durability line vs per-leg log file).
- [ ] 4.2 Writer-prompt guard: sections 4/11 templates could state the exact header row once
  deterministically instead of trusting the model to emit it — measure whether the lint
  findings drop to zero before changing prompts (E5: prompts are instruments too).
