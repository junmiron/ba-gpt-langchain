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
  open below `threshold`. Tokens are Unicode word characters of four or more, accent-folded
  (`i18n.fold_accents`) and filtered by `_STOPWORDS_ALL` (the English `_STOPWORDS` unioned with
  `i18n.STOPWORDS_ES`); `transcript_covered_subjects` folds each chunk the same way, so an
  accented Spanish term matches an accented excerpt without a per-language code path.
- `gap_analysis(services, state, deterministic_gaps, *, ...) -> list[GapItem]` —
  merges the measured gaps with the model's; falls back to the deterministic list when the
  model fails or returns nothing. The fallback (`_deterministic_items`) takes a `language`
  keyword and localizes the subject/why through `ROLE_STRINGS[language]`; the prompt render
  carries `language=state.language`.
- `deterministic_summary(state) -> SummaryDoc` and `summarise(services, state, *, emit) -> SummaryDoc` —
  the ledger projection and the model summary (the model path falls back to the projection).
  `deterministic_summary` recognizes the Spanish stakeholder role words (`rol`, `usuario`,
  `equipo`, `administrador`) alongside the English ones and localizes functional-requirement
  lines through `ROLE_STRINGS[state.language]`; `summarise` threads `language` into the render
  and the `transcript_lines` excerpt.
- `__all__` also re-exports `render_summary_markdown` (defined in `ba_agent.context`).

### interview.py — agenda, questions, coverage

- `make_plan(services, state, *, emit) -> PlanResult` — model agenda clamped to the
  configured bounds, de-duplicated, and topped up from the session-language agenda
  (`_subjects(state.language)`; for `en` that is `DEFAULT_SUBJECTS`); falls back to the
  standard BA agenda when the model cannot plan (`_fallback_plan`, whose subject names,
  `why` and untitled-project name come from `INTERVIEW_STRINGS` / `WORKFLOW_STRINGS`).
  The prompt render carries `language=state.language`.
- `previous_questions(state, limit=QUESTION_WINDOW) -> list[str]` — the anti-repetition
  list; open questions are de-duplicated and kept ahead of the window budget.
- `category_question(category, *, language="en") -> str`, `metric_field_questions(state, limit=...) -> list[str]`,
  `corpus_question_lines(text, *, limit=8, language="en") -> list[str]`,
  `gap_candidate_questions(state, *, checklist=None, corpus_lines=(), limit=...) -> list[str]` —
  the gap-round candidates: untouched checklist categories, missing metric columns and the
  corpus's own questions, minus everything already asked (via `question_is_duplicate`).
  The `en` defaults reproduce the historical strings byte-for-byte (`CATEGORY_QUESTION_PHRASE`
  stays the recognisable stem); an `es` round maps canonical category tokens through
  `NFR_CATEGORY_ES` display labels, `metric_field_questions` reads `state.language`
  internally to pick phrasings/templates from `INTERVIEW_STRINGS`, and
  `corpus_question_lines` — when called with `language="es"` — filters with the Spanish
  starters, strips the leading `¿`/`¡` and prefix-matches multi-word starters.
- `next_question(services, state, subject_name, *, emit) -> QuestionDraft | None` —
  the next ask for a subject, truncated to 420 characters; `None` marks the subject covered.
  Its render carries `language=state.language`; because the `question` contract does not
  declare `language`, `prompts.render` uses the field only to append the language directive
  to the system half.
- Constants: `DEFAULT_SUBJECTS` (the 8-subject standard agenda; stays the English source of
  truth — the private `_subjects`/`_agenda_why` helpers serve the catalog per language),
  `QUESTION_WINDOW` (14), `GAP_CANDIDATE_LIMIT` (6), `CATEGORY_QUESTION_PHRASE`.

### diagram.py — Mermaid generation, validation, review

- `generate_diagrams(services, state, *, emit) -> list[dict]` — generates a `DiagramSet`,
  validates each diagram, auto-repairs (quoted labels / closed blocks) and renders. Every
  prompt render and the IR helpers (`enforce_process_width_budget`, `to_mermaid`) carry
  `language=state.language`; an IR-authored process diagram takes its `kind_label` from
  `RENDERER_STRINGS[state.language]`.
- `render_diagram(services, state, item, *, position) -> dict` — renders the final code to
  SVG (and optionally PNG) and stamps `code_sha256`; kept separate from generation so a
  revised diagram is re-rendered before the bundle ships. Passes `language=state.language`
  to `build_renderer_chain`, `build_dot` and `render_with_chain`, so swimlane lane names and
  renderer labels follow the session language.
- `review_diagram(services, state, diagram, validation_errors, *, ...) -> dict` — model
  review; the previous code is kept when the revision does not validate or is no better. The
  default and repair-pass titles come from `RENDERER_STRINGS[state.language]`.
- `review_process_ir(services, state, diagram, *, emit, step) -> dict` — opt-in semantic
  review of a `ProcessDiagram` IR with grounded findings and atomic patches; carries
  `language=state.language` into the review render and re-renders the revised code with
  `to_mermaid(..., language=...)`.
- `primary_diagram(diagrams) -> dict | None` — the diagram that ships as `process_diagram.mmd`
  (prefers a valid flowchart).

### review.py — the LLM critic after the deterministic linter

- `critique(services, state, findings, *, emit, document="") -> CriticVerdict` — the critic
  call; merges lint findings in, re-derives the status so a "complete" verdict cannot pass
  while blockers exist, and stamps `source`/`degraded` itself (the model cannot steer routing).
  The prompt render carries `language=state.language`.
- `issues_from_lint(findings) -> list[Issue]` and `verdict_from_lint(findings, *, degraded=False) -> CriticVerdict` —
  the deterministic checker's shape, same as critic issues.
- `critic_budget_chars(context_tokens) -> int` — the document budget scaled to the model's
  context window (half of it, floored at 4 000); an unreported window keeps 18 000.
- `reset_covered_sections(state, document, section_ids) -> None` — clears the covered mask
  for sections a re-draft just rewrote, so the next round re-reads them. An `es` document
  carries Spanish display headings, so the mask forgets both the English and the `SECTION_ES`
  spelling of every rewritten section.
- Constants: `CRITIC_SPEC_BUDGET_CHARS` (18 000), `CRITIC_SPEC_HEAD_BUDGET_CHARS` (12 000),
  `CRITIC_SPEC_TAIL_BUDGET_CHARS` (6 000), `MAX_REVIEW_ISSUES` (12).

### writing.py — section, use-case and glossary writers

- `write_section(services, state, section, *, extra_instructions="", emit) -> str` — one
  section (~250 words) with the ledger as its only source of truth; a leading heading is
  stripped so the assembler owns numbering. Returns `""` on an empty result. An `es` session
  shows the model the `SECTION_ES` display title and guidance, and the heading strip removes
  both the English and the Spanish spelling.
- `write_use_cases(services, state, *, emit) -> str`,
  `write_glossary(services, state, corpus, *, emit) -> str` (normalised to a
  `| Term | Definition |` table), `glossary_corpus(state) -> str` (spec + ledger + summary,
  cheapest first). Every writer's render carries `language=state.language`, and the summary
  blocks (`_summary_block`, `glossary_corpus`) render through
  `render_summary_markdown(..., language=state.language)`.

### final_pass.py — the read-only post-assembly pass

- `run_final_pass(services, state, findings, *, document, emit) -> tuple[FinalPassReport | None, list[str], bool]` —
  one structured call over the assembled document; returns `(report, observations, ok)`.
  Never mutates: applying a fix is the sponsor's decision at the gate. The prompt render
  carries `language=state.language`.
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
- Every role `prompts.render` call carries `language=state.language` (static guards:
  `tests/test_spanish_support.py::test_render_calls_carry_session_language` and
  `::test_all_role_modules_thread_language_into_render`); `language` is only declared on the
  nine format-branching prompt contracts — elsewhere `render()` uses it solely to append the
  language directive to the system half.
- English stays byte-identical: `category_question`'s `en` default reproduces the historical
  sentence, `DEFAULT_SUBJECTS` remains the English source of truth, and the directive is
  appended only when non-empty, so an `en` session renders exactly as before the change.
- Language handling is catalog-driven, never ad-hoc strings: display headings (`SECTION_ES`),
  NFR category labels (`NFR_CATEGORY_ES`), diagram labels (`RENDERER_STRINGS`), agenda and
  elicitation phrasing (`INTERVIEW_STRINGS`, `WORKFLOW_STRINGS`) and fallback gap/summary
  wording (`ROLE_STRINGS`) all resolve through `ba_agent.i18n`.
- Subject-term matching folds accents on both sides (`subject_terms` and
  `transcript_covered_subjects`), so coverage is language-agnostic: an accented Spanish term
  matches an accented transcript chunk, and the stopword filter is the English ∪ Spanish union.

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
  `tests/test_claim_provenance.py`, `tests/test_spanish_support.py` (per-role language
  threading, es/en elicitation branching and the render-call static guards).