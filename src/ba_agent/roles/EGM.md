# ba_agent.roles

## Overview

The interview workflow's role modules — one focused model call each, every one with a
deterministic fallback path so a degraded or offline model still produces a usable run.
Six modules: `analysis` (triage → ledger, gap analysis, summary), `interview` (agenda,
next question, coverage), `diagram` (Mermaid generation, validation, review, repair),
`review` (the LLM critic that runs after the deterministic linter), `writing` (one
section at a time, plus use-case and glossary specialists) and `final_pass` (the
read-only post-assembly fix register). `roles/__init__.py` re-exports the six submodules.

## Interface

`roles/__init__.py` re-exports `analysis`, `diagram`, `final_pass`, `interview`,
`review`, `writing`.

### analysis.py — triage, gap analysis, summary

- `merge_triage(state, result, *, subject_name, q_index, source_channel="human") -> list[LedgerItem]` —
  deterministically folds a `TriageResult` into the ledger: dedup by similarity, `absorb`
  on a restatement, `provenance` taken from the draft's origin. Returns the added items.
- `triage(services, state, subject_name, question_text, answer_text, *, ...) -> list[LedgerItem]` —
  structures one answer through the gateway; on failure the answer is kept verbatim as a fact.
- `analyze_turn(services, state, subject_name, question_text, answer_text, *, ...) -> tuple[list[LedgerItem], ProbeDecision]` —
  structures an answer **and** decides whether the subject needs another question in one
  model call; on failure the answer is kept verbatim and the subject is treated as covered.
- `ingest_transcript(services, state, *, emit) -> tuple[list[LedgerItem], list[str]]` —
  chunks an uploaded transcript and triages each chunk through the same role; returns
  `(added, chunks)`.
- `subject_terms(subject) -> set[str]` and `transcript_covered_subjects(subjects, chunks, threshold) -> list[str]` —
  evidence-based coverage: counts (excerpt × distinct subject term) pairs, subject stays
  open below `threshold`.
- `gap_analysis(services, state, deterministic_gaps, *, ...) -> list[GapItem]` —
  merges the measured gaps with the model's; falls back to the deterministic list when the
  model fails or returns nothing.
- `deterministic_summary(state) -> SummaryDoc` and `summarise(services, state, *, emit) -> SummaryDoc` —
  the ledger projection and the model summary (the model path falls back to the projection).
- `__all__` also re-exports `render_summary_markdown` (defined in `ba_agent.context`).

### interview.py — agenda, questions, coverage

- `make_plan(services, state, *, emit) -> PlanResult` — model agenda clamped to the
  configured bounds, de-duplicated, and topped up from `DEFAULT_SUBJECTS` to `min_subjects`;
  falls back to the standard BA agenda when the model cannot plan.
- `previous_questions(state, limit=QUESTION_WINDOW) -> list[str]` — the anti-repetition
  list; open questions are de-duplicated and kept ahead of the window budget.
- `category_question(category) -> str`, `metric_field_questions(state, limit=...) -> list[str]`,
  `corpus_question_lines(text, *, limit) -> list[str]`,
  `gap_candidate_questions(state, *, checklist=None, corpus_lines=(), limit=...) -> list[str]` —
  the gap-round candidates: untouched checklist categories, missing metric columns and the
  corpus's own questions, minus everything already asked (via `question_is_duplicate`).
- `next_question(services, state, subject_name, *, emit) -> QuestionDraft | None` —
  the next ask for a subject, truncated to 420 characters; `None` marks the subject covered.
- Constants: `DEFAULT_SUBJECTS` (the 8-subject standard agenda), `QUESTION_WINDOW` (14),
  `GAP_CANDIDATE_LIMIT` (6), `CATEGORY_QUESTION_PHRASE`.

### diagram.py — Mermaid generation, validation, review

- `generate_diagrams(services, state, *, emit) -> list[dict]` — generates a `DiagramSet`,
  validates each diagram, auto-repairs (quoted labels / closed blocks) and renders.
- `render_diagram(services, state, item, *, position) -> dict` — renders the final code to
  SVG (and optionally PNG) and stamps `code_sha256`; kept separate from generation so a
  revised diagram is re-rendered before the bundle ships.
- `review_diagram(services, state, diagram, validation_errors, *, ...) -> dict` — model
  review; the previous code is kept when the revision does not validate or is no better.
- `primary_diagram(diagrams) -> dict | None` — the diagram that ships as `process_diagram.mmd`
  (prefers a valid flowchart).

### review.py — the LLM critic after the deterministic linter

- `critique(services, state, findings, *, emit, document="") -> CriticVerdict` — the critic
  call; merges lint findings in, re-derives the status so a "complete" verdict cannot pass
  while blockers exist, and stamps `source`/`degraded` itself (the model cannot steer routing).
- `issues_from_lint(findings) -> list[Issue]` and `verdict_from_lint(findings, *, degraded=False) -> CriticVerdict` —
  the deterministic checker's shape, same as critic issues.
- `critic_budget_chars(context_tokens) -> int` — the document budget scaled to the model's
  context window (half of it, floored at 4 000); an unreported window keeps 18 000.
- `reset_covered_sections(state, document, section_ids) -> None` — clears the covered mask
  for sections a re-draft just rewrote, so the next round re-reads them.
- Constants: `CRITIC_SPEC_BUDGET_CHARS` (18 000), `CRITIC_SPEC_HEAD_BUDGET_CHARS` (12 000),
  `CRITIC_SPEC_TAIL_BUDGET_CHARS` (6 000), `MAX_REVIEW_ISSUES` (12).

### writing.py — section, use-case and glossary writers

- `write_section(services, state, section, *, extra_instructions="", emit) -> str` — one
  section (~250 words) with the ledger as its only source of truth; a leading heading is
  stripped so the assembler owns numbering. Returns `""` on an empty result.
- `write_use_cases(services, state, *, emit) -> str`,
  `write_glossary(services, state, corpus, *, emit) -> str` (normalised to a
  `| Term | Definition |` table), `glossary_corpus(state) -> str` (spec + ledger + summary,
  cheapest first).

### final_pass.py — the read-only post-assembly pass

- `run_final_pass(services, state, findings, *, document, emit) -> tuple[FinalPassReport | None, list[str], bool]` —
  one structured call over the assembled document; returns `(report, observations, ok)`.
  Never mutates: applying a fix is the sponsor's decision at the gate.
- `fixes_as_dicts(report) -> list[dict[str, str]]` — the register in its persisted shape.
- Constants: `WRITABLE_FIELDS` (`baseline`, `owner`, `cadence`), `PLAN_FIELDS`
  (`sponsor`, `project_name`, `related_area`), `PLAN_ITEM_ID` (`"PLAN"`).

## Invariants

- Role functions are stateless: they take `Services` + `SessionState` and do not own
  persistence.
- Every model call has a deterministic fallback: an unstructurable answer is kept verbatim,
  a failed plan uses `DEFAULT_SUBJECTS`, a failed summary uses `deterministic_summary`, a
  failed gap analysis uses the measured gaps, a failed critic uses `verdict_from_lint`, and
  a failed question marks the subject covered.
- The linter is authoritative for structure: lint findings merge into the critic's issues
  and every lint blocker survives the issue cap.
- The critic sees whole sections, never a slice cut across one; its budget scales to the
  model's context window, and covered-section rotation lets later rounds read what earlier
  rounds could not reach.
- `final_pass` never mutates the document or the ledger: only `WRITABLE_FIELDS` (and
  `PLAN_FIELDS` carrying `item_id="PLAN"`) survive in the register; a fix that would rewrite
  a signed requirement is dropped, not presented.
- `analyze_turn` structures an answer and decides coverage in a single model call, so the
  two cannot contradict each other.
- Transcript coverage counts (excerpt × distinct subject term) pairs, not ledger entries;
  a subject stays open below the threshold.
- Anti-repetition: `previous_questions` keeps open questions ahead of the window budget,
  and gap candidates drop duplicates through `question_is_duplicate`.

## Side Effects

- Model calls through `ModelGateway` (`structured` / `stream_text`); each role emits events
  (`LEDGER`, `DIAGRAM`, `WARNING`, …) through the caller's `Emitter`.
- Mutates `SessionState`: appends ledger items (analysis) and updates `state.metrics`
  (review records the critic budget, covered mask and seen/omitted section counts).
- Knowledge retrieval (`answer_context` / `context_block`) for the gap, critic, interview
  and writing roles.
- `diagram` renders SVG through the configured validator (or a local renderer) and writes a
  PNG into the deliverable folder when PNG output is enabled.
- `final_pass` is read-only: no mutation and no file writes.

## Verification

- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).
- Roles-specific coverage: `tests/test_roles_fixes.py`, `tests/test_role_recovery_paths.py`,
  `tests/test_diagram_repair.py`, `tests/test_diagram_selection.py`,
  `tests/test_interview_boundaries.py`, `tests/test_review_loop_termination.py`,
  `tests/test_gap_candidates.py`, `tests/test_question_dedup.py`,
  `tests/test_claim_provenance.py`.