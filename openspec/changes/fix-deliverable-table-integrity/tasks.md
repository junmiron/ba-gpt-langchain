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

- [ ] 2.1 Move the near-duplicate collapse out of `render_open_questions`
  (`spec.py:466-477` fuzzy case-fold dedupe): keep exact-verbatim dedupe at render, and add
  booking-side near-duplicate suppression in `_append_open_question` that REFUSES a booking
  whose normalized body matches an existing open row, while lines citing different register
  ids stay distinct.
- [ ] 2.2 Test: two observations differing only in cited ids (OPEN-009 vs OPEN-012 shapes)
  both survive to §14; a verbatim repeat still books once (`workflow.py:1501` already does
  exact-body dedupe).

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
