# ba_agent.roles

## Overview
Role implementations for the interview workflow: planning, interviewing, transcript triage, gap analysis, summary, writing (sections/use cases/glossary), critic review, and diagram generation/repair.

## Interface
- `roles/analysis.py`: `merge_triage(state, result, *, subject_name, q_index, source_channel="human")`, `triage(...)`, `analyze_turn(...)`, `ingest_transcript(...)`, `subject_terms(subject)`, `transcript_covered_subjects(subjects, chunks, threshold)`, `gap_analysis(...)`, `deterministic_summary(state)`, `summarise(services, state, *, emit)`; `__all__` also re-exports `render_summary_markdown` (defined in `ba_agent.context`)
- `roles/diagram.py`: `_save_png(services, state, position, png)`, `generate_diagrams(services, state, *, emit)`, `render_diagram(services, state, item, *, position)`, `review_process_ir(...)` (opt-in semantic review of the process IR, called from `workflow.py`), `_repair(...)`, `review_diagram(...)`, `primary_diagram(diagrams)`
- `roles/final_pass.py`: `run_final_pass(...)`, `fixes_as_dicts(...)`; constants `WRITABLE_FIELDS`, `PLAN_FIELDS`, `PLAN_ITEM_ID`
- `roles/interview.py`: `_fallback_plan(state)`, `make_plan(services, state, *, emit)`, `previous_questions(state, limit)`, `category_question(category, *, language="en")`, `corpus_question_lines(text, *, limit=8, language="en")`, `metric_field_questions(state, limit=GAP_CANDIDATE_LIMIT)`, `gap_candidate_questions(...)`, `next_question(...)`, `QUESTION_WINDOW`, `GAP_CANDIDATE_LIMIT`, `CATEGORY_QUESTION_PHRASE`, `DEFAULT_SUBJECTS` (`probe_coverage` was retired: the merged `turn` call owns the follow-up; `DEFAULT_SUBJECTS` stays the English source of truth but has no production consumer left — `_fallback_plan` and `make_plan`'s top-up go through `_subjects(language)` → `INTERVIEW_STRINGS[language]["subjects"]`; the en catalog entry mirrors `DEFAULT_SUBJECTS`, pinned in `tests/test_spanish_support.py`)
- `roles/review.py`: `issues_from_lint(findings)`, `verdict_from_lint(findings)`, `critic_budget_chars(context_tokens)`, `reset_covered_sections(state, document, section_ids)`, `_spec_for_critic(document)`, `_cap_issues(issues)`, `critique(...)`, `CRITIC_SPEC_BUDGET_CHARS`, `CRITIC_SPEC_HEAD_BUDGET_CHARS`, `CRITIC_SPEC_TAIL_BUDGET_CHARS`, `MAX_REVIEW_ISSUES`
- `roles/writing.py`: `_summary_block(state)`, `write_section(...)`, `write_use_cases(...)`, `write_glossary(...)`, `glossary_corpus(state)`
- `roles/__init__.py`: re-exports the six submodules `analysis`, `diagram`, `final_pass`, `interview`, `review`, `writing` (declared in `__all__`)

## Invariants
- All role calls go through `ModelGateway` structured/text paths; local-model failures are handled by the gateway ladder.
- Roles are stateless functions taking `Services` + `SessionState`; they do not own persistence.
- Transcript coverage counts (excerpt × distinct subject term) pairs.
- Every role's `prompts.render` call carries `state.language`; English renders byte-identically and Spanish strings resolve through the `ba_agent.i18n` catalogs (see `roles/EGM.md` for the full contract).

## Side Effects
- Model calls (chat/structured) via gateway; emits events.
- May write PNGs via `_save_png` (diagram role).
- Reads/writes session state passed in by caller.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
