# Design

## Context

The FSD spine is code-owned: `src/ba_agent/spec.py` assembles every numbered section, and the model
only supplies prose for the sections the assembler does not claim. Four of the six review findings are
therefore defects in the assembler, not in the prompt or the model. Confirmed against
`outputs/ba-20261124-000624-b79116/functional_specification.md`:

| Finding | Mechanism in the current code |
|---|---|
| §3.1–3.4, §3.8 restate §2/§4 | `_capability_groups()` (spec.py:980) keys on `" ".join(item.subject.split()).title()`; `ensure_functional_tables()` (994) keeps only the drafted intro and replaces every drafted `###` block with one table per **interview topic**. `_SOURCE_LABEL_SUBJECTS` (977) scrubs only source names (`transcript`, `brief`, …), never structural topics such as `Non-Functional Requirements`, `Scope In/Out`, `Project Scope Boundary`, `Specification Review`. |
| User stories twice | §8 is writer prose (`Use cases UC-01… plus user stories with acceptance criteria`); `render_user_stories_by_role()` (827) *parses that prose* with `_USER_STORY_RE`/`_STORY_ROLE_RE` and prints a second copy. Roles come from `As a <role>` matches, which is why `System owner` and `User` (US-04) got headings beside the four §5 personas. |
| KPI ids | `_SECTION10_SUBSECTIONS` (1351) and `_kpi_fills()` (1398) can generate `| KPI | Definition | v1 Target |` from `reporting` rows, but `ensure_kpi_subsections()` keeps a **drafted** block under the canonical heading whenever the writer produced one. The live §10.1 is the writer's 7-column table whose first column is `ID(s)` filled with `FR-/NFR-/INT-/REP-` ids — and the §10 guidance (spec.py:128) explicitly tells the writer to reuse ledger ids. `_cadences_mentioned()` (1389) substring-matches cadence words, so REP-025 ("no real-time analytics in v1") was filed under `**real-time**`. `grep KPI-` across `src/` returns nothing: no metrics register exists. |
| §11 order | `ensure_integration_subsections()` (1979) emits system groups (2011-2014), then `out += ["### Integration Summary", …]` (2015), then appends `leftovers` (2016-2017). The drafted `Email Notification Service` and `Integration Dependencies` blocks matched no register name, so both landed *after* the summary. |

Findings 5–6 are stylesheet values in `src/ba_agent/artifacts/html.py`: `--sidebar-w: 268px`,
`.layout { grid-template-columns: var(--sidebar-w) minmax(0, 1fr) }` and
`article { max-width: 820px; margin: 0 auto; padding: 48px 40px 96px }` cap the body at 740 px of
text inside a much wider column. The AutoGen deliverable the user is comparing against
(`D:/Code/Ba_gpt/TFM_BA_GPT/conversation/sess-20261106143438/functional_specification.html`) sets
`main { padding: 2.5rem 3rem 5rem; min-width: 0 }` with no cap, `table { width: 100% }`,
`thead th { position: sticky }`, zebra rows, and `ul { padding-left: 1.4rem }`.

The table above records the code **as measured before the fix**; its line numbers are the pre-change
positions. Each decision below is written against the code as it now stands, naming the mechanism and the
test that pins it.

## Goals / Non-Goals

**Goals:**

- Section 3 headings are capabilities, and no §3 subsection repeats §2, §4 or §14.
- Each user story id appears exactly once, in a by-role table whose roles are the §5 personas.
- Section 10's metric table is generated, carries the row's own identifier, and never cites another
  register's id in the identifier column.
- Section 11 reads: systems → Integration Summary → Integration Dependencies.
- HTML body, lists, numbering and tables share one right edge at every viewport; PDF geometry does not
  move.
- Every fixed finding is pinned by a unit test and re-checked by one live re-run against
  `docs/baseline/01-live-baseline.md`.

**Non-Goals:**

- Reference sections 15–24 stay parked; nothing from the deleted `docs/redesign` record is revived.
- No change to Typst/PDF page geometry, margins, or the QA thresholds in `artifacts/qa.py`.
- No new elicitation questions and no change to the interview question budget.
- No migration of already-generated bundles under `outputs/`.

## Decisions

**D1 (as built) — capability names come from the subject, gated by a rejection list.** No schema change:
`_capability_name()` in `spec.py` accepts `item.subject` as a capability when it is short enough, is not
in `_CAPABILITY_REJECTS` (structural topics such as `Non-Functional Requirements`, `Project Scope
Boundary`, `Specification Review`, …) and is not another section's title; otherwise the requirement's
own title is used through the existing title normalisation. `_capability_groups()` keeps the `subject`
fallback when a run labels nothing. Rejected here: an added `LedgerItem.capability` field (measured first —
54 of 92 live subjects already pass the gate, so the field would have migrated state to fix 38 rows that
title normalisation handles, and the extraction role has no approved label set to fill it from). The
comparator is `_title_key()` (case-folded, punctuation-light, `_DEFAULT_STOPWORDS`), the same normaliser
`_ensure_contents` and the TOC checks use, so the §3 gate and the §11 anchor test cannot drift apart.
Lint: `capability_headings` reports a §3 heading that repeats another section's title.

**D2 (as built) — §9 is the only story register; §8 loses only the duplicated bullets.**
`_drop_duplicate_story_register()` strips the `- **US-###** …` **lines** from §8's `### User Stories`
heading and leaves any other prose the writer put there in place — the bullets are read out of that same
body to build §9, so only the second copy goes away. `render_user_stories_by_role()` reads story lines from
**both** the use-case draft and the §9 draft, deduped by id, so a story written only in §9 survives the
rebuild. Role headings are seeded from `persona_headings()` (the §5 `###` headings — the same source the
`role_user_stories` contract compares against, so the two cannot disagree); any other role collects in one
`### Unassigned` table rather than inventing a persona heading, and the missing persona is named by that
gap note. Pinned by tests: `test_the_duplicated_user_story_register_leaves_section_8_and_stays_in_section_9`,
`test_a_story_written_only_in_the_section_9_draft_stays_in_the_register` and
`test_a_story_role_outside_the_approved_personas_gets_one_unassigned_table`. Rejected for now: promoting
stories to their own `US-` ledger register — honest, but wider (register, prompts, lint, Appendix A) and not
needed while every id resolves once.

**D3 (as built) — §10's metric table is generated, always, and reserves no id for anyone else.**
`ensure_kpi_subsections()` replaces a drafted Core-KPIs block instead of keeping it (the writer's table is
where the borrowed ids came from). The generated row is
`| <metric id> | Metric | Baseline | Target | How measured | Owner | Cadence | Traces to |`, the identifier
being the metric row's own id and `Traces to` naming the reporting/requirement ids that row cites. A
drafted table's identifier column is found **from its header row** (`id_columns`), never assumed to be
first — the live §10.1 header put `ID(s)` first while other drafted tables lead with a metric name.
`_unused_metric_ids()` reserves only `KPI`/`REP` numbers, so a borrowed `FR-`/`NFR-`/`INT-` id is never
"kept" by accident. `_cadences_mentioned()` gained the negation guard (`no`, `not`, `out of scope`,
`v1 excludes`) so a ruled-out cadence cannot group a row — measured: REP-025 ("no real-time analytics in
v1") was filed under `**real-time**` and disappears from that group with the guard, at zero cost to the
other rows. Lint: `kpi_rows_uncaptured` reports metric rows the generated table dropped.

**D6 (as built) — the metrics register issues `KPI-###` ids (owner-authorized 2026-11-24).** Measured
first: `REP-025` in the live run is not a borrowed id, it is the **reporting register's own number**
(baseline ledger: 3 reporting rows `REP-023/024/025`; `KPI` appears 0 times in the document), so "reuse the
reporting row's id" leaves no id space for a metric. No new category was needed: `RequirementCategory.REPORTING`
keeps its role and its prefix becomes `KPI` in `new_requirement_id` (schemas.py:910), while the number still
comes from the one shared `requirement_seq` counter — so `KPI-026` continues after `REP-025` and can never
collide with a number used by another prefix. Section 10 is titled `10. KPIs, Success Metrics, and Reporting
Cadence` and its guidance tells the writer to name the measure, not to invent ids. Readers of older bundles
are not stranded: `_METRIC_ID_RE` and `_ENTITY_SUBSECTION_RE` still accept `REP-` alongside `KPI-`, and
`_unused_metric_ids()` skips any number already used by either prefix before issuing a new `KPI-###`. A chat note
filed under the `reporting` category picks the prefix up automatically, so `add_ledger_note` needed no change.

**D4 (as built) — §11 leftovers are relocated, then ordered.** `ensure_integration_subsections()` sorts
the writer's drafted `###` blocks four ways: a heading that matches a register system joins that system's
subsection (generated fields first, writer prose below); a drafted summary block contributes its **rows**
without becoming a second summary; a dependencies-shaped heading (`_INTEGRATION_DEPENDENCIES_HEADING_RE`)
is held for last; anything else is relocated as its own subsection **before** the summary — written content
moves, it is never dropped. The emitted order is systems → `### Integration Summary` →
`### Integration Dependencies`, and `integration_subsections` reports the case where a run never produced
the dependency list (with no systems at all, both headings are emitted with a `TBD` naming the gap). Lint:
the old `integration_summary_last` check is retired, because the order is now an assembler invariant pinned
by `test_section_11_writes_one_subsection_per_named_system_plus_the_summary` (which asserts the last two
headings are `11.3 Integration Summary` then `11.4 Integration Dependencies`),
`test_a_draft_summary_and_dependency_block_are_folded_into_the_closing_subsections` and
`test_a_section_11_with_no_system_named_points_at_the_hole_it_leaves`; numbering under each renderer stays
with `test_a_subsection_carries_one_number_in_markdown_html_and_typst`.

**D5 (as built) — the HTML measure is uncapped, and list indent moves inside it.**
`article { padding:2.5rem 3rem 5rem; min-width:0; overflow-wrap:break-word }` with **no** `max-width`,
`main { min-width:0 }` and `.layout { grid-template-columns:var(--sidebar-w) minmax(0,1fr) }`, so the body
fills the grid track at any viewport; `table { width:100% }`, zebra rows, `thead th { position:sticky }`,
and `ul, ol { padding-left:1.4rem }` so bullets and numbering sit inside the measure instead of hanging
outside it. The renderer wraps **every** table in `<div class="table-scroll">`, and the print block resets
the sticky header and the wrapper (`overflow:visible`). Rejected: `width: min(100%, 1100px)` — the reference
sheet the owner is comparing against is uncapped, and the sidebar already bounds the line length at the
breakpoints that exist (1280/900 px). Typst/PDF geometry untouched.

**D7 — a rejected §3 heading loses the heading, never the prose.** When a drafted §3 block's title is a
structural topic or another section's title, its body is relocated into the capability group its requirement
ids belong to (or parked under the neutral group) instead of being discarded, and `capability_headings`
reports the repair by naming the heading it removed. Pinned by
`test_a_rejected_section_3_heading_keeps_its_prose_and_loses_its_heading`,
`test_a_section_3_heading_copied_from_another_section_never_becomes_a_capability` and
`test_a_draft_heading_that_repeats_another_section_title_is_reported_as_repaired`.

## Risks / Trade-offs

- [An uncapped measure gives ~120-character lines on a very wide window] → the sidebar bounds the track at
  the existing breakpoints, and the owner's comparison target (the AutoGen sheet) is uncapped; the live
  re-run is checked at 1440 px, and adding a `max-width` later is one CSS line with no spec effect.
- [Capability names come from `item.subject`, so a badly-worded subject yields a weak heading] →
  `_CAPABILITY_REJECTS` plus `_title_key()` against the real section titles keep structural words out of the
  heading position; the fallback single `Requirements` table and the `functional_groups` warning keep the
  failure visible instead of silent. 54 of 92 live subjects already pass the gate unchanged.
- [§8 loses drafted lines] → only the story bullets, and only after `render_user_stories_by_role()` has read
  that same body; any other prose under `### User Stories` stays where it was.
- [§10's generated table can lose detail a drafted table invented] → a drafted table's six columns are merged
  into the generated row rather than dropped, its identifier column is located by header, and
  `kpi_rows_uncaptured` reports a row the generator could not place.
- [Removing the 820 px cap changes every rendered page's line breaks] → the PDF comes from Typst, not this
  stylesheet, so page count stays comparable; the HTML-only QA checks (`toc_links`, `headings`, `inline_svg`)
  are unaffected.
- [The `REP-` → `KPI-` prefix change renames ids in older bundles' terms] → readers of old output are not
  stranded: `_METRIC_ID_RE` and `_ENTITY_SUBSECTION_RE` still parse `REP-`, and stored sessions keep their
  existing ids (the prefix applies to ids issued from now on).

## Migration Plan

1. D1–D4 and D6–D7 land in `spec.py` + `schemas.py` + prompt guidance, each with its unit tests; D5 lands in
   `artifacts/html.py` with the renderer tests. One commit per decision, so any one can be reverted alone.
2. Re-run the scripted broker-claims scenario live against Strata (`BA_CONFIG` scratch config, model `iq3_s`)
   and diff the section spine, user-story id counts, §10 identifiers and §11 order against
   `outputs/ba-20261124-000624-b79116`; record the numbers in `docs/baseline/`.
3. Rollback is per-decision. Nothing here changes the stored session schema: no new column, no new table, and
   `requirement_seq` keeps its existing meaning, so an older session replays unchanged apart from the prefix
   its next reporting row would receive.

## Open Questions

None open. The one question this change carried — whether the §10 identifier column should reuse the
reporting register's `REP-###` ids or issue its own `KPI-###` — was answered by the owner on 2026-11-24
("Authorize, use KPI-###") and is recorded as D6.
