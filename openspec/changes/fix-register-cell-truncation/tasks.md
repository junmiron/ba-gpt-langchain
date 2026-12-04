# tasks — fix-register-cell-truncation

- [x] 1.1 `_cell` call sites in REGISTER tables switch to `limit=None`:
      `_requirement_table` (sections 3.x/4.x), `render_traceability` (appendix: requirement +
      acceptance), id-less requirement table, constraints (body/impact), risks (risk/impact),
      story tables (story/acceptance incl. `_generated_row`), section-10 KPI table (was 120),
      role-summary 5.11 incl. its sources `_role_capabilities` (was 160) and
      `_role_permissions` (was 200), integration-summary 11.7 (was 70/160).
      `_nfr_rows_only` already passed None (precedent). Grid shapes (permission matrix 24 +
      `_compact_action` legend, swimlane 160, state-transition tables, platform chips 90,
      KPI-fill grouping 90, glossary 80/400, decision 60/70) keep their bounds.
- [x] 1.2 `_cell` docstring names the register-vs-grid rule (spec scenario "Grid shapes keep
      bounded cells").
- [x] 1.3 QA report-only `ellipsis_cells` counter in `audit_html` (cells ending `…`);
      does not gate `ok`.
- [x] 1.4 `tests/test_register_full_text.py` (5): section table full body; appendix full
      requirement + acceptance; KPI metric table (was 120); role-summary table 5.11;
      `audit_html` counts 1 ellipsis cell while staying ok.
- [x] 1.5 Layout guard (offline fresh-assembly re-render of the clean leg store,
      final artifact `scratch_e2e/leg_r34_rerender_final.out`): pages **141 -> 167** (taller
      rows), `ok: True`, `split_tails` **[]**, `row_overflow` **[]**, `markdown_leaks` **[]**,
      requirements missing 0, diagram failures []; orphan-fragment flags 9 -> 15 and
      unverified 5 -> 7 (all row-boundary continuations of now-taller tables; report-only
      lane, goldfish #36 confirmed none is a mid-row cut). md ellipsis lines **302 -> 122**,
      composed of 120 permission-matrix action cells (bounded legend shape whose full text the
      Evidence legend prints) + 2 disclosure lines — register-table truncation eliminated
      (~180 cells recovered). First-pass numbers (165 pages / 132 lines, orphan 9) were
      corrected per goldfish #36 F36-1/2 after the 5.11 role-summary and 11.7
      integration-summary sites were also switched to full text.
- [x] 1.6 Full suite + statics + commit; goldfish gate #36 findings closed (1.5 note:
      `_role_capabilities`/`_role_permissions` source truncations fixed, KPI + role-summary
      tests added, docstring population renamed, spec ONLY-clause reworded).
