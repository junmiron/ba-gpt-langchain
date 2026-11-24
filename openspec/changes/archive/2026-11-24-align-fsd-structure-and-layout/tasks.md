# Tasks

Every box below is written against the code as it landed; where the implementation chose a different
mechanism than the plan first sketched, the box says so and points at the decision in `design.md`.

## 1. Section 3 groups by capability

- [x] 1.1 ~~Add an optional `capability` label to `LedgerItem`~~ — **not built, deliberately** (D1 as built):
      a new field would have migrated stored state to fix 38 rows that title normalisation already handles,
      and the extraction role has no approved label set to fill it from. No schema or `state/ba_agent.db`
      change, so no round-trip migration test is needed.
- [x] 1.2 ~~Have the extraction role assign the label~~ — replaced: the capability name comes from
      `item.subject` through `_capability_name()`, gated by `_CAPABILITY_REJECTS` and `_title_key()` against
      the real section titles (measured: 54 of 92 live subjects already pass unchanged).
- [x] 1.3 `_capability_groups()`/`ensure_functional_tables()` group on that name, fall back to one
      `### Requirements` table when nothing qualifies, and never use a rejected name; the live spine's
      `3.1 Business Processes`, `3.2 Non-Functional Requirements`, `3.3 Scope In/Out`,
      `3.4 Project Scope Boundary` and `3.8 Specification Review` inputs are reproduced in
      `test_a_section_3_heading_copied_from_another_section_never_becomes_a_capability` and
      `test_a_rejected_section_3_heading_keeps_its_prose_and_loses_its_heading`, and none survives.
- [x] 1.4 `_SOURCE_LABEL_SUBJECTS` grew into `_CAPABILITY_REJECTS`; the lint rule is named
      **`capability_headings`** (not `functional_groups`) and reports both a §3 heading copied from another
      section's title and the heading it repaired —
      `test_a_draft_heading_that_repeats_another_section_title_is_reported_as_repaired`.
- [x] 1.5 Drafted prose under a rejected heading is relocated to the group its requirement ids belong to,
      never dropped (D7).

## 2. User stories appear once, under persona roles

- [x] 2.1 The section-8 guidance now reads "…section 9 publishes them grouped by role, so do not write a
      `### User Stories` heading here; the assembler drops it" (spec.py:113-116).
- [x] 2.2 `_drop_duplicate_story_register()` removes the story **bullet lines** from §8 after
      `render_user_stories_by_role()` has read that same body, and the §9 builder takes story lines from both
      drafts (deduped by id) — so nothing is lost and no `user_stories_lost` rule was needed.
      `test_the_duplicated_user_story_register_leaves_section_8_and_stays_in_section_9` counts each `US-` id
      once in the assembled document; `test_a_story_written_only_in_the_section_9_draft_stays_in_the_register`
      covers the §9-only case.
- [x] 2.3 Role headings come from `persona_headings()` (the §5 register — the same source the
      `role_user_stories` contract compares against); unknown roles share one `### Unassigned` table, pinned by
      `test_a_story_role_outside_the_approved_personas_gets_one_unassigned_table`, and the `role_user_stories`
      gap note stays the place a missing persona is named.

## 3. Section 10 metrics own their ids

- [x] 3.1 `ensure_kpi_subsections()` always generates `### Core KPIs`; a drafted block contributes its rows and
      loses its heading. `test_a_draft_metric_row_that_cites_requirements_gets_its_own_kpi_id` feeds a drafted
      borrowed-id table (`| ID(s) | Metric | …`) and asserts the generated register replaces it;
      `kpi_subsections` names the reporting gap when there are none.
- [x] 3.2 The generated row is `ID | Metric | Baseline | Target | How measured | Owner | Cadence | Traces to`
      (`_KPI_COLUMNS`), the ID being the metric row's own `KPI-###` — the ledger row's id when an interview
      answer captured the metric, else a fresh number from `_unused_metric_ids()` — and `Traces to`
      listing the `FR-`/`NFR-`/`INT-` ids in the row's text. A drafted table's identifier column is located
      from its header row (`id_columns`), never by position.
- [x] 3.3 `_cadences_mentioned()` has the negation guard (`no`, `not`, `out of scope`, `v1 excludes`); the
      "no real-time analytics in v1" case no longer forms a `**real-time**` group, and a row that was not
      ruled out but states no rhythm keeps its `TBD`.
- [x] 3.4 Section 10 is titled `10. KPIs, Success Metrics, and Reporting Cadence` and its guidance hands the
      identifier to the assembler ("the assembler gives each metric its own KPI- id…"); `lint_spec` still
      flags an unmeasurable section 10 (`kpis`, `kpi_subsections`, `kpi_rows_uncaptured`).
- [x] 3.5 `KPI-###` authorised by the owner (2026-11-24) and implemented as D6: `RequirementCategory.REPORTING`
      issues `KPI` from `new_requirement_id` on the existing shared `requirement_seq` counter; `REP-` stays
      parseable for older bundles, and `_unused_metric_ids()` skips numbers already taken by either prefix.

## 4. Section 11 closes with summary and dependencies

- [x] 4.1 `ensure_integration_subsections()` sorts drafted blocks four ways (register system → its subsection;
      drafted summary → its rows only; dependencies-shaped → last; everything else → its own subsection before
      the summary). `test_section_11_writes_one_subsection_per_named_system_plus_the_summary` and
      `test_a_draft_summary_and_dependency_block_are_folded_into_the_closing_subsections` assert the closing
      pair `11.3 Integration Summary` → `11.4 Integration Dependencies`.
- [x] 4.2 The dependencies block is emitted from the assembler even when the writer never drafted it — with no
      systems at all both headings appear with a `TBD` naming the gap
      (`test_a_section_11_with_no_system_named_points_at_the_hole_it_leaves`); the rule id is
      `integration_subsections`, and the obsolete `integration_summary_last` check was retired.
- [x] 4.3 Numbering follows the order in markdown, HTML contents and the PDF outline —
      `test_a_subsection_carries_one_number_in_markdown_html_and_typst` plus the `11.3`/`11.4` assertions above.

## 5. HTML uses the full reading column

- [x] 5.1 `article` has **no** `max-width`; `main { min-width:0 }` and
      `.layout { grid-template-columns:var(--sidebar-w) minmax(0,1fr) }` let the body fill the track
      (`--sidebar-w: 22rem`, was `268px`). The planned `--wrap` variable is gone rather than raised. CSS-rule
      assertions pin it (`test_the_reading_column_fills_the_page_and_lists_indent_inside_the_measure`); the
      1440 px width measurement rides on 6.2's render.
- [x] 5.2 `ul, ol { margin:1em 0; padding-left:1.4rem }` (the reference value) so lists sit inside the measure
      and share the paragraphs' and tables' right edge.
- [x] 5.3 `table { border-collapse:collapse; width:100% }`, zebra rows, `thead th { position:sticky; top:0 }`,
      and the renderer wraps **every** table in `<div class="table-scroll"> { overflow-x:auto }` —
      `test_a_wide_register_table_gets_its_own_scroll_wrapper` (9-column fixture, one wrapper per table).
- [x] 5.4 Breakpoints re-checked against the uncapped body: `1280px` (narrower sidebar, tighter padding) and
      `900px` (single column, TOC above the article); the print block resets `article { max-width:none;
      padding:0 }`, `.table-scroll { overflow:visible }` and `thead th { position:static }`.
      `uv run pytest -q tests/test_artifact_rendering.py` → 17 passed. The 400 px no-horizontal-scroll check
      rides on 6.2's render.

## 6. Integration check against the live baseline

- [x] 6.1 `uv run ruff check src tests scripts`, `uv run ruff format --check src tests scripts`,
      `uv run mypy src`, `node --check src/ba_agent/web/app.js` and `uv run pytest -q` all pass;
      **672 passed, 1 deselected in 169.66 s** (648 → 672 across the change; 17 tests added, 5 of them by the
      KPI-016/KPI-017/KPI-022/KPI-023 fixes). Re-run after the last edit: ruff "All checks passed", format
      "113 files already formatted", mypy "Success: no issues found in 39 source files".
- [x] 6.2 Re-run the scripted broker-claims scenario live against Strata (`BA_CONFIG` scratch config, model
      `iq3_s`) into a new `outputs/ba-*` bundle; verify the spine shows capability-named §3 subsections, one
      user-story register, an id-bearing §10.1, §11 ending with summary then dependencies, and the same or
      lower `too_many_tbd` count. *Done: session `ba-20261124-051342-4b9832`, log
      `…/cache/scratch/live_gate7.log`, bundle `outputs/ba-20261124-051342-4b9832` (11 artifacts, 23 Q/A pairs).
      §3, the story register, §10.1's ids and §11's closing order all pass on live artifacts; two requirements
      failed and are fixed — see findings `KPI-016` (stray id-less metrics table) and `KPI-017` (one system, two
      subsections) in `docs/baseline/02-gate7-live-verification.md`. The `too_many_tbd` criterion did **not**
      hold: 115 → 132 → 141 (finding `KPI-020`), because the fix surfaces gap labels for metrics the earlier
      document hid in an untracked table.*
- [x] 6.3 Compare the new bundle against `outputs/ba-20261124-000624-b79116` (words, table count, id census —
      including the first `KPI-` ids where the baseline had 0 — PDF pages, `pdf_qa.json` checks, HTML QA
      checks) and record the deltas in `docs/baseline/`; verify the PDF page count and QA warnings did not
      regress. *Recorded in `docs/baseline/02-gate7-live-verification.md`: unique `KPI-` ids 0 → 3 → **11**
      (all 11 present in the PDF text layer), pages 35 → 32 → 29, words ≈flat (11,725 → 11,697), pipe-row leaks
      0 in both, PDF QA `ok: true` with 0 warnings on the fixed rebuild. Before/after is attributed to the
      assembler by re-assembling the same saved state offline (`assemble_spec`, no model calls) and
      re-typesetting it.*

## Workflow follow-up

- **State at the end of the session: 6.1–6.3 are closed** and the failures the live gate surfaced are fixed —
  findings `KPI-016` (stray id-less metrics table), `KPI-017` (one system, two §11 subsections) and
  `KPI-022` (a transport-only name, `REST API`, restating the system beside it) — all in
  `docs/baseline/02-gate7-live-verification.md`. A second live run on the fixed code
  (`ba-20261124-055840-ec94bf`, bundle `outputs/…`, log `…/cache/scratch/live_gate8.log`) finished
  `E2E RESULT: PASS` with 3 §10 subsections, 11 `KPI-` ids in the PDF text layer, `too_many_tbd` 110 (below the
  115 baseline, closing `KPI-020`) and 0 PDF QA warnings; its §11 still showed the `KPI-022` split, which the
  follow-up fix collapses to 5 subsections on that same saved state.
- Archive with `openspec archive align-fsd-structure-and-layout --yes` once a live bundle built with the final
  code shows: 3 §10 subsections, one §11 subsection per named system (Summary then Dependencies last), one
  `KPI-` id per metric row, and no `metrics_table_without_ids` / `kpi_rows_uncaptured` beyond rows the register
  labels as draft-only. **That bundle is `ba-20261124-062828-4ecd92`** (run #9, `E2E RESULT: PASS`, log
  `…/cache/scratch/live_gate9.log`): every criterion holds, 0 lint blockers, 0 PDF QA warnings — recorded in
  `docs/baseline/02-gate7-live-verification.md`. Archive it, then re-validate the promoted specs with
  `openspec validate --strict`.
- Commit per decision group where the edits separate cleanly. As executed they did not: D1–D7 all land inside
  `spec.py`'s shared helpers (`_capability_groups`, `_unused_metric_ids`, `render_user_stories_by_role`) and were
  written as one pass, so they shipped as one assembler commit (`fa234ab`) and the renderer as a second
  (`2bd5f22`). Not pushed or tagged.
