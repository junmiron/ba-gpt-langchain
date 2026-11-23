# Tasks

## 1. Root-cause HTML list grouping (fixes items 3 & 19 in HTML)

- [x] 1.1 Rework `artifacts/html.py:markdown_to_html` to merge consecutive list items of the same kind into one `<ol>`/`<ul>` with nested `<li>`s (indent = nesting) and verify a 1.–5. block renders as a single ordered list 1–5 in `deliverable.html`.
- [x] 1.2 Add a `tests/test_artifact_rendering.py` case asserting one `<ol>` with N `<li>`s (not N lists) and that a nested sub-bullet stays inside its parent `<li>`; verify it fails before 1.1 and passes after.
- [x] 1.3 Verify `tests/test_pdf_export.py:481 test_html_contents_links_resolve` and `:493 broken anchor flagged` still pass after the change.

## 2. HTML sidebar / TOC layout (item 1)

- [x] 2.1 Replace the flat in-`<main>` Contents block in `artifacts/html.py:build_html`/`_CSS` with a two-column `.layout` grid + sticky `aside.toc`, per-level indent classes, scroll-spy `.active`, and `@media print`/narrow-viewport rules; verify opening `deliverable.html` shows a persistent sidebar that highlights the current section.
- [x] 2.2 Ensure TOC entries include the numbered subsections (anchors from the numbering pass in group 3) and skip a literal "Contents" entry; verify via `tests/test_artifact_rendering.py:64`/`:86` TOC-anchor QA.

## 3. Deterministic subsection numbering (item 4)

- [x] 3.1 Add a numbering pass in `spec.py:assemble_spec` that assigns `N.M` numbers to `###` subsections under each numbered `##` section, keeping top-level titles as-is; verify `tests/test_units.py:214 test_assemble_spec_owns_heading_levels` is updated and passes.
- [x] 3.2 Keep numbering consistent across Typst (`typst.py:64` heading numbering) and ReportLab bookmarks/outline; verify `tests/test_typst_markup.py` and `tests/test_reportlab_fallback.py` cover the numbered headings.
- [x] 3.3 Confirm `artifacts/qa.py:audit_html` (h1–h3 heading anchors) and `audit_pdf` (outline-title comparison) still validate; verify `tests/test_pdf_export.py:143`/`:174` outline/contents tests pass.

## 4. Title page fields + status/version parity (item 2)

- [x] 4.1 Add `sponsor` and `related_area` backing fields (schemas + capture path) and render `Sponsor:`/`Related Area:` in `spec.py:render_title`, `artifacts/html.py` cover, and PDF cover; verify `tests/test_pdf_export.py:503 cover status readable` still passes and a new assertion shows the two fields.
- [x] 4.2 Reconcile the markdown status/version vs PDF (`spec.py:148` vs `export.py:document_status`/`write_pdf:217`) to one source of truth; verify a finished run prints the same status and version in `.md` and PDF.

## 5. New FSD sections and in-document process diagram (items 5, 7, 8, 13, 17)

- [x] 5.1 Add `Platforms and Systems` to the Scope section (guidance + deterministic render over ledger platforms/integration items); verify the assembled spec has a `N.M Platforms and Systems` subsection (`tests/test_units.py`).
- [x] 5.2 Add LLM sections `KPIs and Success Metrics` and `Integrations and External Systems` to `SPEC_TEMPLATE`, with lint coverage keyed off `REP-`/`INT-` categories; verify `lint_spec` flags them missing when empty and `spec_stats.sections_present` reports them.
- [x] 5.3 Add `Acceptance Criteria Summary` as a static renderer over `LedgerItem.acceptance` registered in `spec.py:STATIC_RENDERERS`; verify `test_pipeline.py:72-76` still passes and the new heading is present.
- [x] 5.4 Emit an in-document `Process Diagram` subsection in `assemble_spec` (figure anchored under it rather than appended after the footer); verify `test_pdf_export.py:86 test_mermaid_fence_is_dropped_not_printed` and the HTML figure placement.
- [x] 5.5 Register every new prompt/subsection template introduced here in `prompt_context.py:PROMPT_CONTRACTS`; verify `tests/test_prompt_contracts.py` passes.

## 6. NFR subsections enforcement (item 9)

- [x] 6.1 Add `usability` and `maintainability` to `spec.py:NFR_TOPICS` and map the five target subsection titles; verify `nfr_topics_mentioned`/`lint_spec.nfr_coverage` flag any omitted subsection in `tests/test_units.py`.
- [x] 6.2 Update the NFR section guidance so the five named subsections are requested; verify a two-NFR-subsection draft fails lint and a five-subsection draft passes.

## 7. Table shapes: FRs, constraints, risks, user stories, glossary, use cases (items 6, 11, 12, 14, 15, 18)

- [x] 7.1 Make Functional Requirements render one table per `N.M` capability subsection (group by `LedgerItem.subject`); verify the assembled §3 has one ID/Requirement/Priority table per subsection.
- [x] 7.2 Render Constraints as a table (`Constraint | Type | Impact | Source`) in §6; verify the §6 constraints block is a table in the deliverable.
- [x] 7.3 Add a risk `severity` field (schemas + `roles/analysis.py:merge_triage` write path) and render the risk register with a text `Impact` column plus a `Severity` ∈ {High,Medium,Low} column; verify each risk row carries both.
- [x] 7.4 Add `Acceptance criteria` to the use-case contract (`prompts/use_cases.md.j2` + `PROMPT_CONTRACTS`) and a deterministic per-`UC-` presence check; verify `lint_spec` flags a UC missing acceptance criteria.
- [x] 7.5 Render User Stories as one table per role (`| ID | User Story | Acceptance Criteria |`) partitioned from `SummaryDoc.stakeholders`; verify two roles produce two tables.
- [x] 7.6 Switch the glossary to `| Term | Definition |` in `prompts/glossary.md.j2`, `roles/writing.py:write_glossary`, and `lint_spec.thin_glossary` together; verify `tests/test_roles_fixes.py` and a table-glossary lint case pass.

## 8. Open questions de-duplication (item 19 secondary)

- [x] 8.1 Dedupe `spec.py:render_open_questions` using `schemas.question_is_duplicate` (not exact match) and cap/segment long lists; verify a near-duplicate set collapses to distinct sequential entries.

## 9. Cross-format integration check

- [x] 9.1 Run `python -m pytest -q` and a scripted end-to-end offline run (`python scripts/e2e_offline.py`) and confirm the assembled `functional_specification.md`, `deliverable.html`, and PDF agree on section set, numbering, and the new tables with no lint/QA regressions.

## Workflow follow-up

- Archive this change after review; `openspec sync specs` folds the two new capabilities into `openspec/specs/`.
- Open a separate follow-up change for the deferred gap-closure-only sections (Revision 1.1, Document Information, Reconciliation of Contradictions, RBAC Matrix, sections 18–24) once the new ledger kinds / approver model are scoped.
## 10. Follow-on from the 9.1 parity check (§2 subsections)

- [x] 10.1 Section 2 gets the reference's four canonical subsections — `2.1 In Scope`, `2.2 Out of Scope`, `2.3 Platforms and Systems`, `2.4 Key Business Objectives` — rebuilt at assembly time from the approved summary (`scope_in` / `scope_out` / `objectives`), with an explicit `_TBD:` line when the evidence is missing, and a `scope_subsections` lint warning naming whatever was filled in.
- [x] 10.2 Generated subsection headings are separated from the text above them by a blank line in every `ensure_*` pass, with a document-wide test holding the invariant.
## 11. Follow-on from the 9.1 parity check (§5 personas)

- [x] 11.1 Section 5 gets one `### <Role> Persona` subsection per role from the approved summary (falling back to the roles named in the user stories), each with **Persona:**, **Capabilities:** and **Permissions:** sourced from the ledger, followed by the reference's `| Role | Primary Responsibility | Access Scope | Key Actions |` summary table. Roles come from the same helper section 9 partitions by, and a role with no permission evidence states the gap instead of implying none exists.
- [x] 11.2 `role_personas` lint warning names the personas the assembler had to write.
## 12. Follow-on from the 9.1 parity check (§7.3 Swimlane Summary)

- [x] 12.1 Section 7 gains `### Swimlane Summary`, generated by reading the run's own Mermaid source (node labels, edges, branch labels, state-transition triggers) into the reference's `| Stage | Actor | System Action | Status |` table — so the table cannot contradict the figure above it. Steps the diagram does not attribute to a role show TBD with a note naming the count; a diagram that cannot be read says so instead of printing an empty table.
- [x] 12.2 `swimlane_actors` lint finding reports how many process steps are missing a lane owner.
## 13. Follow-on from the 9.1 parity check (§10 and §11 subsections)

- [x] 13.1 Section 10 gains `Core KPIs` (`| KPI | Definition | v1 Target |`), `Reporting Cadence` (metrics grouped by the cadence words the ledger actually uses, naming the ids that state none) and `Dashboard Requirements`, all generated from the reporting rows.
- [x] 13.2 Section 11 gains one `### <System>` subsection per integration row, filled by sorting that row's own sentences into the reference's Purpose / Behaviour / Failure handling / Credential lifecycle fields, closed by `| Integration | Purpose | Key Behaviour | Priority |`; a drafted block about a system is relocated under it. The same integration rows feed section 2.3, so the two sections cannot disagree.
- [x] 13.3 `kpi_subsections` and `integration_subsections` lint findings name the subsections the assembler had to write.

## 14. Live-gate follow-on (findings of session ba-20261123-194920-99cb29)

- [x] 14.1 The Markdown deliverable shows the diagram the HTML and the PDF show. The diagram phase re-assembles the document through `WorkflowEngine._publish_spec`, so `7.1 Process Flow Narrative`, `7.2 Process Diagram` and `7.3 Swimlane Summary` are built from the diagrams the run produced instead of denying them. Regression test: `tests/test_pipeline.py::test_the_markdown_deliverable_shows_the_diagram_the_other_renderers_show`.
- [x] 14.2 Section 11 titles its subsections after the external system named in the row, and files every row that names the same system in one subsection: `policy system`, `policy REST API` and `policy system REST API` collapse into one `### Policy system REST API` (Purpose, `Used for:` across the rows, one `Behaviour` per row, the gap line for whatever the interview never covered), while disjoint names such as `order api` and `order database` stay two integrations.
- [x] 14.6 A restated requirement refines the ledger row it repeats instead of becoming a twin. The live interview recorded `INT-014`/`INT-021` and `INT-015`/`INT-022` (and `FR-004`/`FR-011`) as separate rows from two subjects, so §2.3 repeated the same use and §11 listed the same behaviour twice. The guard `SessionState.has_similar` compared the candidate only against `item.body or item.title` — the body, whenever one existed — and the twins restate the verb (*validate against the REST API* vs *call the system over REST*), so no measure caught them although the titles differed by three words. `find_similar` now also compares titles inside one category, and `merge_triage` folds the restatement into the row: fuller title adopted, acceptance criteria unioned, body left as first captured. Across categories the body rule stands, so a rule that is both an integration constraint and a non-functional target stays in both registers. Replaying the live 41 rows keeps 38. Regression tests: `test_a_restated_requirement_refines_the_row_it_repeats_instead_of_joining_the_ledger`, `test_the_same_rule_recorded_under_two_categories_stays_two_rows`.
- [x] 14.10 A requirement recorded from chat carries a category and takes the same duplicate guard. `add_ledger_note` wrote `LedgerItem(category=None)`, and no register prints an uncategorised row — §3's capability tables take functional rows, §4's quality tables non-functional and data, §11 integration — so the id reached Appendix A and nowhere it was used, and every such session reported an untraceable row. The tool now takes `category` (unknown words read as functional) and issues `FR-`/`NFR-`/`INT-`/`DAT-`/`REP-` ids. Regression tests: `test_a_chat_requirement_carries_a_category_so_a_register_prints_it`, `test_a_chat_requirement_that_restates_a_ledger_row_refines_it_instead_of_doubling`.
- [x] 14.3 Section 5 gives one persona to one role. Role labels, drafted §5 headings, §9 story tables and the ledger evidence searches are compared with the trailing plural folded, so a summary that says `Managers` adopts a drafted `Manager` block instead of printing a second persona next to it, and a role spelled two ways still gathers the evidence recorded under either spelling. Distinct actor groups stay distinct (`On-duty adjuster` is not folded into `Internal claims adjusters`). Regression tests: `test_one_role_spelled_two_ways_in_the_summary_gets_one_persona`, `test_a_drafted_heading_that_differs_only_by_plural_is_adopted_not_duplicated`, `test_a_story_role_takes_the_summary_spelling_instead_of_a_second_table`.
- [x] 14.4 The post-delivery chat call runs on the model the session pinned. `SessionManager._chat_step` read `model_overrides["chat"]` — a key the session pin never writes, because the UI stores the pin under `"default"` — so chat fell through to the provider default and died on `400 Choose a loaded model ID`. It now resolves through `session_model(state, "chat")`, the same lane rule every role uses (per-role pick, then session pin, then provider default). Regression test: `tests/test_server_fixes.py::test_chat_lane_honours_the_model_pinned_for_the_session`.
- [ ] 14.7 `config.yaml`'s `strata.default_model: q2_0` is not loaded on the Strata instance that runs here, so any call that falls through to the provider default fails. Which id to write is the operator's: it depends on what that instance has loaded, and a pinned session no longer needs it.
- [x] 14.5 Traceability is measured against the document the reader gets, and section 11's register carries its ledger ids. `lint_spec` compared requirement ids against pre-assembly section bodies, so rows printed with their ids by the assembler's own registers (`10.2 Reporting Cadence`, `10.3 Dashboard Requirements`) were reported as unreferenced — eleven false findings on the live run. The check now reads the assembled document minus the static registers. Section 11 tags each `Used for:` line with its `INT-` row and the summary table gains a `Ledger rows` column. Re-run on the live session the finding drops to the three rows that really have no narrative home. Regression tests: `test_a_row_the_assembler_prints_with_its_id_is_not_reported_untraceable`, `test_lint_requires_traceability_and_acceptance_criteria`.
- [x] 14.8 A drafted quality subsection registers the rows its topic covers instead of swallowing them, and data rows reach section 4 at all. On the live session `NFR-034` (session inactivity timeout), `NFR-036` (broker user population capacity) and `DAT-035` (claim state change audit log) appeared only in the acceptance summary and Appendix A: the writer had drafted all five quality subsections, `ensure_nfr_subsections` keeps a drafted subsection's prose verbatim, and those three rows matched no quality needle (`scalability` was not a needle of the subsection titled *Performance and Capacity*; `audit`, `session`, `timeout`, `retention` were not needles of *Security and Compliance*), while the register builder filtered `category == non_functional` and so ignored data rows entirely. Now a kept subsection gets the table of its topic's rows that its prose did not already cite, data rows are in scope, and those needles exist — the live session re-assembles with zero `untraceable_requirements`. A data row that names no quality attribute is still reported, deliberately: that is the lint naming a needle the register does not know, not a hole to paper over with a catch-all. Regression tests: `test_a_drafted_quality_subsection_still_registers_the_rows_it_omitted`, and `test_lint_requires_traceability_and_acceptance_criteria` retargeted onto a row with no quality wording at all.
- [ ] 14.9 `lint_spec` judges `state.spec_markdown` when a session has already shipped a document, so a re-lint of an old session reports rows that a fresh assembly of that same session places correctly. That is the right thing for a shipped artifact and the wrong thing for "what would this session produce now"; the two need separate entry points (or the finding should name which document it measured).
