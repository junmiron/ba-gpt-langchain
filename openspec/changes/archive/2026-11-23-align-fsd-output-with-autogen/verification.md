# Verification record — `align-fsd-output-with-autogen`

Gate command (run from the repo root, 2026-11-23):

```
python -m ruff check src tests            # All checks passed!
python -m pytest -q                       # 617 passed, 1 deselected, 1 warning in 161.87s
python scripts/e2e_offline.py --keep      # exit 0
```

Bundle inspected: `e2e_outputs/outputs/ba-20261123-181155-23ab9f/`
(`metadata.json → pdf_engine: typst`, `pdf_qa.json → ok: true, warnings: []`).

The comparison is shape-first: instance headings (`UC-07: …`, `Stripe`, `Customer Persona`) are content
the two sessions produced independently, so they are counted, not demanded. Canonical subsections are
compared by title.

## Section spine — ours vs the reference

| Our section | Ref `###` | Ours `###` | Canonical subsections the reference has and we do not |
|---|---|---|---|
| 1. Introduction | 0 | 0 | — |
| 2. Scope | 4 | 4 | — (closed 2026-11-23: In Scope · Out of Scope · Platforms and Systems · Key Business Objectives) |
| 3. Functional Requirements | 5 | 1 | capability grouping is data-driven: 1 group from 1 requirement in this fixture |
| 4. Non-Functional Requirements | 5 | 5 | — (five reference subsections, all present) |
| 5. User Roles & Personas | 4 | 2 | — (closed 2026-11-23: one `### <Role> Persona` subsection per approved role, plus the `Role Summary Table`; the reference splits staff into more personas than this fixture has roles) |
| 6. Assumptions & Constraints | 4 | 4 | — (Assumptions, Constraints, Dependencies, Risks and Mitigations) |
| 7. End-to-End Process Flow and Process Diagram | 4 | 3 | — (closed 2026-11-23: 7.2 holds the figure **and** the Mermaid source; 7.3 Swimlane Summary is read off that source; the reference splits its diagram into two) |
| 8. Use Cases and User Stories | 18 | 2 | — (`UC-NN` shape matches; count follows the interview) |
| 9. User Stories by Role | 4 | 1 | — (role table shape matches; count follows the approved summary) |
| 10. KPIs, Success Metrics, and Reporting Cadence | 3 | 3 | — (closed 2026-11-23: Core KPIs `| KPI | Definition | v1 Target |`, Reporting Cadence, Dashboard Requirements; content follows the REP- rows the interview captured, and this fixture captured none) |
| 11. Integrations and External Systems | 5 | 1 | — (closed 2026-11-23: one `### <System>` subsection per integration row carrying the reference's Purpose / Behaviour / Failure handling / Credential lifecycle fields, plus `Integration Summary`; the reference's four systems come from its longer interview) |
| 12. Acceptance Criteria Summary | 0 | 0 | — |
| 13. Glossary | 0 | 3 | — (ours groups terms; the reference keeps one flat table) |
| 14. Open Questions & Gaps | — | 0 | ref calls this "Open Items Requiring Confirmation" |

Table shapes now shared with the reference: `| ID | Requirement | Priority |`,
`| ID | Requirement | Target |`, `| ID | User story | Acceptance criteria |`, `| Term | Definition |`,
`| Stage | Actor | System Action | Status |`, `| KPI | Definition | v1 Target |`,
`| Integration | Purpose | Key Behaviour | Priority |`,
plus two ours-only shapes the reference writes as prose: `| Constraint | Type | Impact | Source |` and
`| ID | Risk | Impact | Severity |`.

Figure placement: the reference puts a Mermaid fence under `7.3 Process Diagram (Mermaid)`. Ours now emits
the Mermaid fence under `### 7.2 Process Diagram` in the Markdown, an inline `<figure>` in HTML with the
source folded into a collapsed `<details>` below it, and `#figure(image("process_diagram_1.svg", …))`
immediately after the same heading in Typst. Before this check the Markdown had no diagram at all — only a
sentence pointing at the bundle.

## Live gate — 2026-11-23, strata lane, model `iq3_s`

`scripts/e2e_lmstudio.py --model iq3_s --rag --deadline-minutes 45` against a copy of `config.yaml` whose
`state_dir`/`logs_dir` point at scratch (the repo store keeps a saved `provider = lmstudio` choice, which
overrides `config.yaml` for every entry point; LM Studio was not running, so the first two attempts died at
`backend_unreachable`). Session `ba-20261123-194920-99cb29`, in the gitignored `outputs/` folder: reached
`done` with 25 question/answer pairs, 41 ledger rows, 5 review findings rounds, two diagrams
(5 PDF bands, 2 inline HTML SVGs), 58 LLM calls, ~17 min of model time, wall clock 25 min.

| measure | reference | live run | offline fixture |
| --- | --- | --- | --- |
| sections (h2) / subsections (h3) | 25 / 86 | 16 / 66 | 16 / 29 |
| tables / table rows | 40 / 389 | 33 / 212 | 11 / 28 |
| words (whole doc / prose) | 13,861 / 8,349 | 10,711 / 6,234 | 1,182 / 960 |
| FR / NFR / UC / US / KPI ids | 66 / 59 / 26 / 24 / 7 | 21 / 7 / 7 / 18 / 5 REP | 1 / – / 1 / 1 / – |
| `TBD` placeholders | 5 | 73 | 24 |

`pdf_qa.json` on the live document: `ok: true`, 35 pages, 92,154 extracted chars, 35 requirements expected and
0 missing, no markdown leaks, 83 outline entries with 83 Contents links, 5 diagram bands, 0 render failures;
HTML check `ok: true`, 81 TOC links / 83 headings, 0 unresolved links. Every subsection spine this change
added is present and populated: `2.1–2.4`, `5.1–5.6` (five personas + summary table), `7.1–7.3`, `10.1–10.3`,
`11.1–11.10`. The boilerplate writer paragraph that the offline fixture repeated verbatim appears **0** times
in the live document, so gap 3 below was a fixture artefact rather than a writer defect.

What the live run exposed, in the order that needs fixing:

1. **The three renderers disagree about the diagram.** `state.diagrams` is filled by the `diagram` phase, which
   runs after `draft`/`review`; `write_deliverables` renders the Markdown from `state.spec_markdown` (assembled
   before the diagrams existed) and then injects the figures separately into HTML and Typst. The live Markdown
   therefore says `_No process diagram was produced for this run._` under `7.2` — and `7.3` inherits that — while
   the HTML and the PDF of the same session carry the figures. The Markdown deliverable is the one document in
   the bundle that does not show the process. **Fixed the same day:** the diagram phase now re-assembles the
   document through `WorkflowEngine._publish_spec` (assembly is deterministic, no model call), so `7.1`, `7.2`
   and `7.3` are built from the diagrams the run actually produced. The offline e2e had been masking this: its
   post-delivery ledger edit rebuilds the document afterwards, which is why the fixture Markdown had the fence
   while a normal run did not. `tests/test_pipeline.py::test_the_markdown_deliverable_shows_the_diagram_the_other_renderers_show`
   reproduces the failure in 2 s without the fix.
2. **Section 11 names the interview subject, not the system.** The `INT-` rows carry `subject`
   (`Users, Roles & Personas`, `Business Processes`, `Data & Integrations`, `Policy-system integration failure
   handling`) and a distinct `title`. `_integration_name` took the subject, so seven rows became seven
   subsections including two pairs of identically titled ones, none of them naming the policy-system REST API
   the interview actually described. **Fixed the same day:** `_integration_name` now reads a system phrase out of
   the row's title and body (a qualified head noun — `policy system REST API` — never a bare `system`, a protocol
   word like `REST`, or the subject), and `_integration_systems` files every row under its system, folding a name
   whose words sit inside another name's ("policy system" into "policy system REST API") while disjoint word sets
   stay separate ("order api" vs "order database"). Re-rendered against the live session's own seven rows from
   the run's state DB, section 11 collapses to one `### Policy system REST API` subsection — Purpose, a `Used
   for:` list of all seven uses, seven `Behaviour` sentences, and the gap line naming the two fields the
   interview never reached — plus a one-row summary and the writer's drafted blocks relocated after it.
   Regression tests: `test_section_11_names_the_system_the_row_describes_not_the_interview_subject`,
   `test_one_system_named_loosely_and_precisely_is_one_subsection_but_two_products_are_two`.
3. **Near-duplicate personas.** §5 emitted `Managers Persona` **and** `Manager Persona` for one actor group, and
   the lint finding `role_personas` stayed open for `Managers`. **Fixed the same day.** The summary was not the
   culprit — the live session's approved summary lists exactly four stakeholders (`Insurance brokers`, `Internal
   claims adjusters`, `Managers`, `On-duty adjuster`). The writer drafted a §5 block headed `Manager`, and
   `_role_matches_heading` intersected raw word sets, so `manager` never met `managers`: the drafted block counted
   as unclaimed and was relocated as a fifth persona beside the generated one. Role words are now compared with
   the trailing plural folded (`_role_word`), the same fold keys `_stakeholder_roles`, `_persona_needs`, the §9
   story tables and the evidence searches in `_role_capabilities` / `_role_permissions`, so a role spelled two ways
   contributes one subsection and keeps evidence recorded under either spelling. Re-rendering the live session's
   own §5 from its state DB takes the shipped six headings
   (`Insurance brokers / Internal claims adjusters / Managers / On-duty adjuster / Manager / Role Summary Table`)
   down to five, with the drafted line — "Internal manager monitoring claims via dashboards." — adopted under
   `Managers Persona` instead of standing alone. `On-duty adjuster` deliberately stays separate: folding plural
   spellings is not the same as deciding two named actor groups are one. Regression tests:
   `test_one_role_spelled_two_ways_in_the_summary_gets_one_persona`,
   `test_a_drafted_heading_that_differs_only_by_plural_is_adopted_not_duplicated`,
   `test_a_story_role_takes_the_summary_spelling_instead_of_a_second_table`.
4. **The chat lane ignores the session model.** The session pinned `iq3_s` through `model_overrides`, the
   interview used it, but the post-delivery chat call ran on `default_model: q2_0` — not loaded on the running
   Strata instance — and failed with `400 Choose a loaded model ID`. That was the only non-zero exit in the run
   (`e2e_lmstudio.py` exit 1 despite `phase=done`). **Fixed the same day:** `_chat_step` looked up
   `model_overrides["chat"]`, a key nothing writes — the UI stores the session pin under `"default"` — so the
   pin was dropped exactly where the reference's chat channel would need it. Chat now resolves through
   `session_model(state, "chat")`, the helper all ten role lanes already use. Proven red before the fix
   (`assert None == 'gemma3-e4b-it'`) and green after: `test_chat_lane_honours_the_model_pinned_for_the_session`.
   The stale `strata.default_model: q2_0` in `config.yaml` is left to the operator (14.7): which id is loaded
   depends on the running instance, and a pinned session no longer reaches that fallback.
5. **Traceability and gap debt.** Lint reported 11 ledger rows as unreferenced (`REP-037…REP-040` among them),
   and `too_many_tbd` at 73 placeholders; 7 blockers stayed open because the interview's gap-round budget (2),
   question budget (40) and review-round budget (2) ran out — they are listed in §14 rather than asked.
   **The traceability half was a measurement bug, fixed the same day.** `lint_spec` built the "body" out of
   `resolved_section_body` — each section as the writer left it, *before* the assembler inserts the ledger-generated
   registers inside it — and then compared those ids against the document. Every one of the eleven rows was printed
   with its id in the shipped file, most of them in `10.2 Reporting Cadence` and `10.3 Dashboard Requirements`. The
   check now reads the assembled document with the static registers removed (Appendix A lists every id by
   construction, so it stays out), which cut the eleven ids to three real ones — `NFR-034` (session inactivity
   timeout), `NFR-036` (broker population capacity) and `DAT-035` (claim state-change audit log) — and those closed
   the same day (14.8): a drafted quality subsection keeps its prose but no longer swallows the rows its topic
   covers, `Performance and Capacity` claims capacity/scalability wording, `Security and Compliance` claims audit,
   session, timeout and retention wording, and the section 4 register includes `data` rows. Re-assembling the live
   session now reports **no** `untraceable_requirements` at all. Section 11 also prints its ledger ids
   (`Used for: … (INT-014)` plus a `Ledger rows` column), so a register line traces back to the interview row that
   produced it. Tests: `test_a_row_the_assembler_prints_with_its_id_is_not_reported_untraceable`,
   `test_a_drafted_quality_subsection_still_registers_the_rows_it_omitted`, and
   `test_lint_requires_traceability_and_acceptance_criteria` retargeted onto a row with no quality wording at all.
6. **Duplicate rows in the ledger, and a chat row no register prints.** The same interview fact reached the ledger
   twice from two different subjects — `Policy number validation on claim open` (`INT-014`) and
   `Policy number validation on claim open via REST` (`INT-021`), and likewise `FR-004`/`FR-011` and
   `INT-015`/`INT-022` — because the near-duplicate guard compared only bodies. The twins restate the verb
   (*validate against the REST API* versus *call the system over REST*) while their titles differ by three words, and
   the guard never looked at titles for a row that has a body. A restatement inside one category now refines the row
   it repeats — the fuller title is adopted, acceptance criteria are unioned — instead of becoming a second row; across
   categories the body rule stands, so a rate limit recorded both as an integration constraint and as a
   non-functional target keeps its place in both registers. Replaying the live session's 41 requirement rows through
   the guard keeps 38 and grows `FR-004` from one acceptance criterion to three, so the attachments requirement that
   arrived as `FR-011` survives the deduplication rather than being dropped. Separately, the chat tool
   `add_ledger_note` wrote requirement rows with no category, and no register prints an uncategorised row: the id
   appeared in Appendix A and nowhere it was used, so every session with a chat-captured requirement carried an
   untraceable row. It takes a category now (`FR-`/`NFR-`/`INT-`/`DAT-`/`REP-` ids) and applies the same guard.
   Tests: `test_a_restated_requirement_refines_the_row_it_repeats_instead_of_joining_the_ledger`,
   `test_the_same_rule_recorded_under_two_categories_stays_two_rows`,
   `test_a_chat_requirement_that_restates_a_ledger_row_refines_it_instead_of_doubling`,
   `test_a_chat_requirement_carries_a_category_so_a_register_prints_it`.
7. **Which document lint measures.** `lint_spec` judged `state.spec_markdown`, assembled at the end of the draft
   phase, while the review step appends ledger rows of its own — that is how the live session's `NFR-034`, `NFR-036`
   and `DAT-035` arrived — so every re-lint of that session called those rows unreferenced even though the code
   running now places them in a register. `lint_spec(..., document=)` lets a caller name the text it wants judged,
   and `_step_review` passes `assemble_spec(state)`: a review round is now measured against the document its own
   ledger would ship. Re-linting the shipped bundle still names those three ids, correctly — they are absent from the
   file that was actually delivered. Test: `test_lint_can_measure_the_document_the_current_ledger_would_produce`.

8. **The lane shipped a model id the backend does not run.** Both `config.yaml` and `AppConfig` pinned `strata.default_model: q2_0`, and the Strata instance on this machine serves exactly one model, `iq3_s` (`GET /v1/models`): a completion posted with `model: q2_0` returns `400 invalid_request_error`, "Choose a loaded model ID.", while `iq3_s` answers. Because `resolve_model` handed back the config default without consulting the server, a session with no pin passed the preflight check and died on its first drafting call. Writing this box's id into code would move the failure, not fix it, so the default is now unset: `resolve_model` already knew how to ask a backend what it serves, and it does. Because `build_metadata` recorded `profile.default_model`, an unset default would have shipped bundles with `null` provenance, so the gateway keeps the id it discovered (`served_default_model`) and the bundle records that. Live: `resolve_model(None) == iq3_s`, config audit reports no drift and no dead fields. Tests: `test_the_strata_lane_takes_the_id_the_backend_serves`, plus the three assertions that used to carry `q2_0`.

## Remaining gaps (not part of this change)

1. **Reference sections 15–24** (Document Information, Reconciliation of Contradictions, RBAC Matrix,
   Revision 1.1 gap-closure addenda) — deferred by the user on 2026-11-23 ("Agree lets park it for later").
2. **Content volume** — measured by the live run above: 10,711 words against the reference's 13,861 (77%),
   21 functional requirements against 66, 7 use cases against 26. The gap is interview depth, not structure: the
   scripted fixture holds one answer per subject, and the live run still hit its gap-round (2), question (40) and
   review-round (2) budgets. Raising depth means raising those budgets or lengthening the interview, which is a
   product decision rather than a parity fix.
3. **The five live-run findings listed above** — the Markdown renderer losing the diagram, §11 naming the
   subject instead of the system, near-duplicate personas, the chat lane ignoring the session model, and the
   untraceable `REP-`/`INT-` rows. These are the next parity work; the first three are code-owned structure, so
   they belong to this change's follow-on.
