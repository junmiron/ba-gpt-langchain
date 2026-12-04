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

- [x] 3.1 `roles/final_pass.PLAN_FIELDS` + `PLAN_ITEM_ID="PLAN"`: the final-pass filter admits
  `sponsor`/`related_area`/`project_name` only as `PLAN` writes; the machine loop
  (`workflow._remediate`) fills an empty plan field and lists a CONFLICT (never overwrites)
  when one is recorded; an approved GATE fix may replace a value (human decision point).
  `prompts/final_pass.md.j2` discloses the widened surface.
  `tests/test_frontmatter_fills.py` (2): evidenced Sponsor replaces TBD and reaches
  `spec_markdown`; a recorded "Ops Board" stays with a PLAN conflict listed.

## 4. Follow-ups booked, not implemented

- [ ] 4.1 From the archived `fix-live-leg-instrument-defects`: 4.8b remains (cosmetic
  `degraded` still declared in the model json_schema (`schemas.py:868`, `roles/review.py:290`);
  the durability line is a bare `print()` in `scripts/e2e_lmstudio.py:169`, not a per-leg log
  file — location corrected per goldfish #34 F34-10).
- [ ] 4.2 Writer-prompt guard: sections 4/11 templates could state the exact header row once
  deterministically instead of trusting the model to emit it — measure whether the lint
  findings drop to zero before changing prompts (E5: prompts are instruments too).
- [ ] 4.3 QA leak detector is anchored, not wrapped (goldfish #34 F34-7): `qa.py:58` found
  `markdown_leaks: []` while the shipped PDF text layer carried 44 `|` characters — the
  typst/PDF lane's "absorbed with no leak" claim needs a detector that sees wrapped cells.
- [ ] 4.4 Re-render after the headerless change moved `table_unverified_continuations` 4 -> 6
  (new pages 12/14; `ok` stayed True — goldfish #34 F34-9): decide whether the headerless
  grid shape should be exempt from the continuation heuristic or needs a caption.

## 5. Goldfish #34 close-out (this round)

- [x] 5.1 F34-1/F34-2: separator regexes now REQUIRE a dash (`| | |` is a blank header again,
  not a separator) in `html.py`, `typst.py` and `sanitize.py`; CR-09's blank-header path is
  reachable again; two new tests in `test_writer_table_integrity.py`.
- [x] 5.2 F34-3: delta wording now names the verbatim-repeat exception; MODIFIED "Open
  questions are uniquely numbered" reconciles booked vs rendered counts (F34-8 too).
- [x] 5.3 F34-4: gate-replace coverage added (`test_an_approved_gate_fix_may_replace_a_recorded_sponsor`).
- [x] 5.4 F34-5: refused bookings counted in `state.metrics["open_question_duplicates_refused"]`.
- [x] 5.5 F34-6: `FinalFixItem.field` description names the PLAN fields.
