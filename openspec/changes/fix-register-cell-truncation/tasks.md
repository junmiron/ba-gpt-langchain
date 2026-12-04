# tasks — fix-register-cell-truncation

- [x] 1.1 `_cell` call sites in REGISTER tables switch to `limit=None`:
      `_requirement_table` (sections 3.x/4.x), `render_traceability` (appendix: requirement +
      acceptance), id-less requirement table, constraints (body/impact), risks (risk/impact),
      story tables (story/acceptance incl. `_generated_row`), section-10 KPI table (was 120).
      `_nfr_rows_only` already passed None (precedent). Grid shapes (permission matrix 24,
      swimlane 160, personas 90, glossary 80/400, decision 60/70) keep their bounds.
- [x] 1.2 `_cell` docstring names the register-vs-grid rule (spec scenario "Grid shapes keep
      bounded cells").
- [x] 1.3 QA report-only `ellipsis_cells` counter in `audit_html` (cells ending `…`);
      does not gate `ok`.
- [x] 1.4 `tests/test_register_full_text.py` (3): section table full body; appendix full
      requirement + acceptance; `audit_html` counts 1 ellipsis cell while staying ok.
- [x] 1.5 Layout guard (offline fresh-assembly re-render of the clean leg store,
      `scratch_e2e/leg_r34_rerender.out`): pages **141 -> 165** (taller rows), `ok: True`,
      `split_tails` **[]**, `row_overflow` **[]**, orphan flags 9 (rows verified complete on the
      prior vision pass), unverified 5 -> 6; md ellipsis lines **302 -> 132**, of which 131 are
      the permission-matrix action column (bounded grid whose full text the Evidence legend
      prints) and 1 is an honest disclosure line - register-table truncation eliminated
      (~170 cells recovered).
- [ ] 1.6 Full suite + statics, commit; goldfish gate round before archival.
