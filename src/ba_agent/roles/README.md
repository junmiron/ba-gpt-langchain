# ba_agent.roles

## Overview
Role implementations for the interview workflow: planning, interviewing, transcript triage, gap analysis, summary, writing (sections/use cases/glossary), critic review, and diagram generation/repair.

## Interface
- `roles/analysis.py`: `merge_triage(state, result, *, subject_name, q_index)`, `triage(...)`, `ingest_transcript(...)`, `subject_terms(subject)`, `transcript_covered_subjects(subjects, chunks, threshold)`, `gap_analysis(...)`, `deterministic_summary(state)`, `summarise(services, state, *, emit)`
- `roles/diagram.py`: `_save_png(services, state, position, png)`, `generate_diagrams(services, state, *, emit)`, `_repair(...)`, `review_diagram(...)`, `primary_diagram(diagrams)`
- `roles/interview.py`: `_fallback_plan(state)`, `make_plan(services, state, *, emit)`, `previous_questions(state, limit)`, `category_question(category)`, `corpus_question_lines(text, *, limit)`, `gap_candidate_questions(...)`, `next_question(...)`, `QUESTION_WINDOW`, `GAP_CANDIDATE_LIMIT` (`probe_coverage` and `DEFAULT_SUBJECTS` were retired: the merged `turn` call owns the follow-up, and the subject plan comes from `make_plan`)
- `roles/review.py`: `issues_from_lint(findings)`, `verdict_from_lint(findings)`, `_spec_for_critic(document)`, `_cap_issues(issues)`, `critique(...)`, `CRITIC_SPEC_HEAD_CHARS`, `CRITIC_SPEC_TAIL_CHARS`, `MAX_REVIEW_ISSUES`
- `roles/writing.py`: `_summary_block(state)`, `write_section(...)`, `write_use_cases(...)`, `write_glossary(...)`, `glossary_corpus(state)`
- `roles/__init__.py`: (none)

## Invariants
- All role calls go through `ModelGateway` structured/text paths; local-model failures are handled by the gateway ladder.
- Roles are stateless functions taking `Services` + `SessionState`; they do not own persistence.
- Transcript coverage counts (excerpt × distinct subject term) pairs.

## Side Effects
- Model calls (chat/structured) via gateway; emits events.
- May write PNGs via `_save_png` (diagram role).
- Reads/writes session state passed in by caller.

## Verification
- Run: `python -m pytest -q`
