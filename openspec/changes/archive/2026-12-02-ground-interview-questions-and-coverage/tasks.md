# Tasks — ground-interview-questions-and-coverage

A task is not ticked until its **Verify** line has actually been run. Half-done is written as half-done.

## 1. Build the instrument before the behaviour

- [x] 1.1 Write `scripts/elicitation_measure.py`: one pass per run bundle, each scored against **its own** state
  database, emitting two separate id counts — numbered ids **printed** in `functional_specification.md` by kind, and
  rows the register **owns** (`metadata.json` `spec_stats.registers`) — plus NFR categories covered, rows with
  acceptance, answers per session, mean answer length, ledger rows and the provenance split. The column census comes
  from `docs/baseline/08-transplant-b-measurements.json`; the phase-2 scratch driver is untracked and is not the
  instrument.
  *Verify: the script reproduces both published rows of §3 from the existing bundles with no new model calls — printed
  ids 30 / 3 / 4 / 9 and owned rows 30 / 3 / 4 / **4** — and the corpus-off arm's five extra printed ids are the ones
  its own `drafted_identifiers_invented` blocker rejects.*

  *Done 2026-11-24: run against the four phase-2 bundles, the table prints `30 / 3 / 4 / 9` printed ids and
  `30 / 3 / 4 / 4` owned rows, per-kind `{FR:15,NFR:6,INT:4,KPI:5} / {FR:2,INT:1} / {FR:3,INT:1} / printed
  {FR:2,INT:1,NFR:6} vs owned {FR:2,NFR:1,INT:1}`. The five invented ids are exactly NFR-002…NFR-006 under
  `[blocker/internal] drafted_identifiers_invented`. `--json` writes the same figures to
  `scratch/elicitation_phase3_baseline.json`.*
- [x] 1.2 Add the corpus-exclusive term set to the same script: terms present in corpus chunks and in the arm's
  answers, absent from every answer of the corpus-free arms and from the session brief. A credited answer needs ≥3
  distinct exclusive terms, as phase 2 required.
  *Verify: exclusive-term sets are printed with their size, and the terms are shown — they must be corpus vocabulary
  (e.g. a NFR catalogue category name), not generic BA prose like "requirements".*

  *Done 2026-11-24, and the verify line FAILED as written: with run-prose-only exclusivity the eligible set printed
  1,727 terms led by `above, across, according, accounted, accuracy, achievable` — generic English, not corpus
  vocabulary. `--reference` (default the AutoGen `sample_session` baseline, 2,534 terms from 6 files) was added to
  disqualify BA prose; the eligible set fell to ~1,200 and still leads with `abilities, accomplish, accordance`.
  Recorded in the script's docstring.*
- [x] 1.3 Falsify the metric before trusting it: score it against the two corpus-free bundles
  (`outputs/ba-20261124-130147-cb396b`, `outputs/ba-20261124-162532-efe6f3`).
  *Verify: both score 0 %. A non-zero score means the term set is not exclusive and the metric is rejected — record
  that outcome in the script's docstring rather than reporting a number.*

  *Done 2026-11-24: the control failed this check at **55.6 %** under leave-one-out exclusivity without a BA
  reference (15/27 answers carried ≥1 exclusive term, 9 carried ≥2, mean 0.89 — for a run whose index was empty), so
  the metric as designed was not exclusive and was rejected. With `--reference` both corpus-free arms print 0.0 % and
  so do both corpus-on arms: the threshold is unreachable and the eligible set still admits ordinary English.
  Conclusion recorded in the script's docstring: **the citation column is a diagnostic, not a gate.** Grounding is
  gated instead by the product's own injection telemetry (task 2.1's `metrics["knowledge"]` counters: blocks
  rendered, chars, per prompt kind), which was 0 when this was written because the witness, gap and critic prompts
  carried no block; the counters and the blocks landed with 2.1.*
- [x] 1.4 Re-measure the phase-2 arms (`b1`, `b2`) with the new script as the `c0` reference, so the comparison uses
  one instrument.
  *Verify: a `c0` row exists in `docs/baseline/09-elicitation-and-coverage.json` with the same session ids as
  `ba-20261124-154032-29d2b4` and `ba-20261124-160210-cdc158`.*

  *Done 2026-11-24 for the instrument half: the four phase-2 arms are scored by this script into
  `scratch/elicitation_phase3_baseline.json` (`ba-20261124-130147-cb396b`, `-154032-29d2b4`, `-160210-cdc158`,
  `-162532-efe6f3`). The `docs/baseline/09-*` artefact is written after phase 3's live arms, in task 7.2.*

## 2. Retrieval on the answer side

- [x] 2.1 `HumanContext`, `GapContext` and `CriticContext` gain `knowledge_context: str = ""`;
  `prompts/human.md.j2`, `prompts/gaps.md.j2` and `prompts/critic.md.j2` render it as a labelled block only when it is
  non-empty; three new config sizes (`knowledge_block_chars_witness: 1200`, `_gaps: 1600`, `_critic: 1200`) are
  written into `config.yaml`.
  *Verify: a unit test renders each of the three prompts against a mini corpus (via `tests/conftest.py::install_mini_corpus`)
  and asserts the block is present and ≤ its configured size; a second assertion with an empty index asserts it is
  absent.*
  *[Superseded in part 2026-11-28 by `9b6615b`: the **witness** half of this task no longer describes the product. The
  stakeholder lane is retrieval-free by design (design D4 option B), the `knowledge_block_chars_witness` knob was deleted
  (`config.yaml:152-157`), and there is no `kind="witness"` retrieval call site in `src/`. The gaps/critic halves stand.
  The delta requirement was re-cut to promote that prohibition before the archive — see task 6.4's 2026-12-02 note, work
  package A3-pre in `docs/designs/2026-12-02-implementation-plan.md`, and `docs/baseline/10-coverage-floors-and-grounded-questions.md`
  §5.13c. The wording below is left as written because it was true on the tree it measured.]*
  *Done 2026-11-24. `tests/test_elicitation_prompts.py` (8 passed with 2.2's two): block present for witness/gaps/critic against the
  fixture corpus, `len(block)` within the budget asked for, the reference-library label present, and both block and
  label absent when `knowledge.corpus_manifest` points at a missing file. Retrieval is called from the three role
  sites (`roles/analysis.py:368`, `roles/review.py:86`, `workflow.py:297`) through
  `KnowledgeService.answer_context` (`src/ba_agent/knowledge.py:1064`), which also counts
  `knowledge_<kind>_queries` / `_chars` / `_empty` into `state.metrics` — that is 1.3's second half, and the counters
  were 0 when section 1 was written; they are live now.*
- [x] 2.2 Rewrite `prompts/human.md.j2`: the block is labelled as reference conventions, not as this stakeholder's
  facts, and the witness must answer in one of three shapes — accept, reject with a reason, or "not decided" plus the
  trade-off. No fact may be asserted from a convention alone.
  *Verify: the template text is shown in the commit body's diff; the existing witness tests still pass; a new test
  asserts a not-decided answer still produces a ledger row through triage.*
  *[Superseded in part 2026-11-28 by `9b6615b`: the labelled block and its three answer shapes left the witness prompt
  with it — `tests/test_elicitation_prompts.py:114` now asserts `knowledge_context` is **not a field** of the `human`
  prompt contract, and `tests/test_claim_provenance.py:318`/`:334-352` assert the lane receives nothing even with a corpus
  indexed. The no-invention duty and the "not decided" exit survive in the **base** persona (`prompts/human.md.j2:12-17`),
  which is what task 6.4's re-cut requirement promotes.]*
  *Done 2026-11-24.* The system card separates the project's own facts from library material ("do not quote it and do
  not present it as your own situation"), the block moved into the **user** turn directly above the question, and the
  instruction demands one of the three shapes in two to four sentences. `tests/test_human_lane.py` +
  `tests/test_prompt_contracts.py` + `tests/test_elicitation_prompts.py`: 27 passed. The two new assertions are
  `test_the_witness_card_offers_the_three_shapes_and_the_honest_exit` (all three shapes plus "unknown and needs
  confirmation" plus the unchanged no-invention sentence are in the rendered prompt) and
  `test_a_not_decided_answer_still_becomes_a_ledger_row` (a "not decided … the trade-off is …" answer survives
  `merge_triage` as a row with `provenance == "said"`).
- [x] 2.3 Raise the gap-round ask budget: `interview.max_gap_questions_per_round` and a per-subject follow-up allowance
  for gap rounds, leaving `interview.max_total_questions: 40` as the absolute ceiling.
  *Verify: a unit test drives a session whose subject exhausted its first-pass budget and shows a gap-round question is
  still asked, and that the 40-question ceiling stops the loop.*
  *Code landed 2026-11-24, test not written — box left open on purpose.* `max_gap_questions_per_round` 3 → 5 and
  `max_questions_per_subject` 2 → 3 in both `config.yaml` and `src/ba_agent/config.py`, ceiling untouched at 40
  (10 subjects x 3 + 2 gap rounds x 5 = 40, still inside it). `tests/test_config_audit.py::test_the_interview_budgets_are_the_raised_ones_and_still_fit_the_ceiling`
  pins the two shipped defaults and that arithmetic; `test_config_yaml_matches_code_defaults` keeps `config.yaml`
  agreeing with them. `tests/test_api.py:128` was briefly edited to expect 3 and is back to 2: `/api/health` reports
  the **effective** config, and `tests/conftest.py:285` pins the per-subject cap at 2 for determinism. The
  gap-round-still-asked and ceiling-stops-the-loop assertions are still to be written, modelled on
  `tests/test_step_cap_stall.py`, which drives a whole session through `manager.resume()`; the gap round itself is the
  single call at `workflow.py:658` (`analysis.gap_analysis`), so the test can drive `gap_analysis` directly with a fake
  `services.llm` instead. Duplicate-asking is already policed elsewhere (`tests/test_question_repeat.py`: related but
  distinct survives, adjacent duplicates get suppressed), and no test pins the numeric caps
  (`grep -rn max_questions_per_subject tests/` is empty) — so the 2.3 claim that 5/3 lands **more distinct ledger rows**
    than 3/2 remains untested.
    *Done 2026-12-02 — `tests/test_gap_round_allowance.py` (3 tests, 21 s; full suite 887 passed / 1 deselected).* The
    verify clause is met behaviourally, offline against `FakeGateway`, driving the pipeline through `WorkflowEngine`:
    (1) `test_a_spent_subject_does_not_end_the_asking` — one subject, one question each, so the first-pass allowance is
    spent immediately, and a `purpose="gap"` question with `round >= 1` is still recorded; (2)
    `test_the_gap_round_spends_the_raised_allowance_not_the_old_one` — same fixture at `max_gap_questions_per_round` 3
    versus 5, asserting the 5 setting records **strictly more** gap questions and that every extra one is distinct, so the
    assertion fails if the knob does nothing; (3) `test_the_total_ceiling_still_stops_the_gap_loop` — with the ceiling at
    3 the run never exceeds it, the ceiling bites with a `budget` warning, the asks it refuses land in the
    `open_question` ledger, and clarify is exited rather than looped. Scope limit, stated rather than papered over: these
    exercise the round allowance, which bounds both the analyst's own list (`roles/analysis.py:586`) and the deterministic
    fallback (`_deterministic_items` with the same cap), but they say nothing about whether a *live* analyst spends the
    allowance — the 4.5 note above (`16 of 37` name a category, `2 of 37` cite a source) is still the live evidence, and
    the citation half of the elicitation scenario is a separate, known failure being handled at 6.4.
  than 3/2 remains untested.
- [x] 2.4 Keep ledger extraction free of retrieved text.
  *Verify: `"knowledge_context" not in TriageContext.model_fields` asserted in a test, and
  `grep -rn "knowledge" src/ba_agent/roles/analysis.py` shows no block reaching the `render("triage"…)` call at
  `roles/analysis.py:146`.*
  *Done 2026-11-24.* `tests/test_elicitation_prompts.py::test_ledger_extraction_still_gets_no_corpus_block` asserts the
  triage contract has no such field while the three answer-side contracts do; the grep over `roles/analysis.py` shows
  `knowledge_context=` only at the `render("gaps"…)` call (`roles/analysis.py:368`).
- [x] 2.5 A closed store must not crash the retrieval path. Observed in the WP1 chunk-size sweep: two of three legs
  died inside `KnowledgeService._embed` (`knowledge.py:846`) → `_enforce_single_embedding_model` (`knowledge.py:826`,
  called at `knowledge.py:856`) → `SQLiteStore.get_setting` (`store.py:620`) with
  `sqlite3.ProgrammingError: Cannot operate on a closed database`,
  while the third leg on the same state dirs passed — so the guard depends on whether the store is still open, and the
  phase-3 answer-side call sites (`workflow.py:297`, `roles/analysis.py:368`, `roles/review.py:86`; the shared entry
  is `KnowledgeService.answer_context` at `knowledge.py:1064`, counters at `knowledge.py:1075`) now inherit that
  path from the interview loop.
  *Verify: a unit test closes the store (or drives a `KnowledgeService` whose store was closed) and asserts the
  retrieval precondition/refusal is reported as a recorded outcome, not a `ProgrammingError` traceback; the sweep legs
  that failed then pass on a re-run without the state dir being deleted first.*
  *Half-done 2026-11-24 — the unit gate landed, the sweep re-run has not.* `Store` now raises a typed
  `StoreClosedError` (`store.py:193`) from its nine knowledge/settings methods via `_require_open()`
  (`store.py:230`), and `close()` is idempotent (`is_open` at `store.py:227`). `KnowledgeService` turns the
  condition into a recorded outcome instead of a traceback: `_load_index` (`knowledge.py:926`), `search`
  (`knowledge.py:995`) and `status()` catch it and set `_retrieval_refusal` (`knowledge.py:546`),
  `_enforce_single_embedding_model` refuses to write or delete on a closed connection (`knowledge.py:855`), and
  `metrics["knowledge_<kind>_refused"]` **separately from** `..._empty`, so a closed store
  can never be read as "the corpus had nothing to say". Four tests in `tests/test_pinned_corpus.py` (retrieval,
  search, the embedding-model guard, double close) fail 4/4 against the pre-fix `store.py` — confirmed by stashing
  the two source files — and 13/13 pass with the fix. Outstanding: re-run the WP1 chunk-size-sweep legs without
  deleting the state dir first, and record the outcome here.*
  *Status 2026-12-02 — checked rather than ticked, and left open on purpose.* The **unit half of the verify clause is met**:
  `tests/test_pinned_corpus.py::test_retrieval_on_a_closed_store_is_counted_as_a_refusal` and its three siblings pin the
  typed `StoreClosedError` (`store.py:193`), `_require_open()` (`store.py:230`), and the refusal counter kept separate from
  `..._empty` — and `tests/test_pinned_corpus.py` names this box in its header. The **sweep half is not met**: it needs the
  WP1 chunk-size legs re-run without deleting the state dir, which is ~3 legs of the single reserved model lane (owner
  budget, see `docs/designs/2026-12-02-implementation-plan.md` A4). The box stays unticked on that ground alone; it does
  **not** gate the 6.4 promote decision, because the guard ships regardless and the failure it prevents is a crash
  (`ProgrammingError` killing 2 of 3 legs), not a coverage claim.*
  *Closed 2026-12-02 — ticked, with the sweep half now actually re-run.* The outstanding re-run needed no model lane: it is
  `scripts/corpus_audit.py` at three `chunk_size`s over the pinned corpus, whose embedder is the CPU ONNX producer, not the
  chat provider. Three sizes (900/140, 700/110, 500/80) ran against **one** state directory,
  `scratch_e2e/wp1_sweep_20261202/state`, created by the first size and reused untouched by the other two — the condition
  the note above asked for. Exit 0 at each size, no `Cannot operate on a closed database`, and every recall/MRR cell
  reproduced the 2026-11-24 table in `docs/baseline/07-corpus-indexed-measurement.md` §4 to the third decimal (the rows are
  reprinted in that document's new §4b). The manifest-promise mismatch at 700 and 500 is now reported as a NOTE rather than
  compared silently, which is §5 defect 2 of the same document staying closed. Committed evidence:
  `docs/baseline/07-corpus-indexed-measurement.md` §4b; the per-size JSONs are scratch-only, and the committed pins
  `corpus/audit-summary-*.json` read by `tests/test_corpus_quality.py` were left untouched on purpose.*

## 3. Coverage floors

- [x] 3.1 New `coverage:` config section — `min_functional: 25`, `min_non_functional: 12`, `min_metrics: 5`,
  `min_nfr_categories: 8`, `enforce_targets: false` — declared in `src/ba_agent/config.py`, written to `config.yaml`,
  and covered by the config-drift test.
  *Verify: the drift test passes, which means every new field is present in `config.yaml`.*
  → `CoverageConfig` (`config.py`) + the `coverage:` block in `config.yaml` with the reason written next to the
  numbers. `test_config_audit.py` (drift and dead-fields) passes, which also proves every one of the five fields is
  read somewhere: the linter, the gap detector and the severity switch each take them through
  `WorkflowEngine._coverage_kwargs()`, so the two cannot drift apart.
- [x] 3.2 New lint codes in `src/ba_agent/spec.py` alongside `too_few_requirements` (`spec.py:2763`): a shortfall per
  numbered kind, an NFR-category shortfall naming the uncovered categories, and an incomplete metric row naming the
  missing baseline/target/owner/cadence fields.
  *Verify: offline re-assembly of a saved state (`assemble_spec`) with a scratch ledger shows the new findings and the
  old findings unchanged; severity follows `enforce_targets` in both settings.*
  → Five codes: `functional_shortfall`, `non_functional_shortfall`, `metrics_shortfall`, `nfr_category_shortfall`,
  `metric_row_incomplete` (`spec.coverage_shortfalls`, `spec.nfr_category_census`, `spec.metric_row_gaps`). Counts come
  from the ledger, never from rendered rows; the metric finding names the row and the columns left as TBD.
  `tests/test_coverage_floors.py` covers both severities and asserts `too_few_requirements` still fires beside them.
  **Deviation:** the category axis measures the `NFR_TOPICS` stand-in until 4.3 writes `corpus/nfr_categories.yaml`;
  when a checklist is supplied it is used instead, and the finding says which universe it measured, so a stand-in
  count is never mistaken for the catalogue's.
- [x] 3.3 `deterministic_gaps` (`spec.py:3193`) gains the same floors so an unmet category becomes an OPEN item and a
  candidate question, not only a finding.
  *Verify: a unit test asserts a named uncovered category appears in both the gap list and the queued questions.*
  → `spec.coverage_gap_lines()` produces the sentences; `deterministic_gaps` puts them **first** because the clarify
  phase asks only `interview.max_gap_questions_per_round` per round and the shortfall was otherwise the first thing
  truncated (caught by test, not by reading). `_step_clarify` also writes an `open_question` row per shortfall with
  `subject="coverage"`, whether or not question budget is left, deduplicated by body so the two clarify rounds cannot
  double-book it. `nfr_category_census` deliberately ignores `open_question` rows: writing down "availability,
  performance, scalability are untouched" was making the next census read those categories as touched.
- [x] 3.4 Section-repair hint carries the uncovered category name through `extra_instructions` (`workflow.py:719`).
  *Verify: a test captures the hint string for a section whose register is missing a category.*
  → `WorkflowEngine._coverage_hint_for`, prepended inside `_fix_hint_for`: section 4 gets
  "Coverage: 0 of 12 non-functional requirements captured — 12 still missing" plus the untouched category names, §3 and
  §10 get their own kind's shortfall, and nothing leaks into a section that is not missing it. It is prepended rather
  than appended because the hint is capped at 600 characters and the critic's prose was eating the part that named the
  gap. `tests/test_coverage_floors.py` pins all three, including a 1,400-character critic hint.

## 4. Evidence-based closure and the category checklist

- [x] 4.1 Closure checks the ledger: a subject with no new rows attributed to its question stays `pending` with
  `notes = "open gap: N answers, no ledger row"` instead of being set `done` at `workflow.py:578`.
  *Verify: a unit test over a scripted exchange (answer yields no rows) asserts the subject is not closed and the
  marker is present; a second scripted exchange (answer yields a row with `source_q`) asserts it closes.*
  → `workflow._after_agenda_answer` (the line the task named has since moved). "Attributed to its question" is
  measured as a change in the ledger *footprint* — rows plus acceptance criteria — because `merge_triage` folds a
  restatement into the row it repeats (`LedgerItem.absorb`), which adds no row; counting rows alone would call a
  real refinement an empty answer. When the per-subject budget is what ends the pressing the subject still closes,
  carrying the same marker, so the interview cannot spin re-asking it. `tests/test_open_gap_closure.py`; the marker
  itself (`schemas.open_gap_note`) is what `spec.subject_open_gaps` reads back.
- [x] 4.2 The open-gap list reaches `metadata.json` next to `claim_provenance` (`spec.py:3224`).
  *Verify: an offline re-assembly of a run bundle shows the key and its counts.*
  → `spec.subject_open_gaps(state)` is spread into `spec_stats`, so `open_gaps` / `open_gaps_total` sit beside
  `claims_by_provenance` in the same block. Verified both ways: a unit test drives a real gap to a count of 1, and
  re-assembling both retained phase-3 bundles (`scratch_e2e/live_state_on3`, `_off3`) through `spec_stats` prints the
  keys with `open_gaps_total: 0` — correct for those runs, which predate the rule (all 8 subjects read `done`).
  A non-zero count on a live bundle needs the next arm pair, not this one.
- [x] 4.3 `scripts/nfr_categories.py` extracts the numbered reference categories from the pinned corpus PDF text and
  writes `corpus/nfr_categories.yaml`, refusing to write when it finds fewer categories than the sources contain.
  *Verify: run it, print the category names and count — the design's claim is at least 11 categories ending in Data
  Management; if the count is lower, stop and report the sources rather than hand-writing the file.*
  → **Measured 19, not 11**: Availability, Backup, Disaster Recovery, Supportability, Reliability, Maintainability,
  Integration, Interoperability, Compatibility, Portability, Performance, Capacity, Scalability, Elasticity, Data
  Management, Data Integrity, Security, Usability, Legal & Regulatory — the list ends in Legal & Regulatory (p30 of
  `NFRs - Catalogue.doc.pdf`), not Data Management (15th). `NFRs Checklist.doc.pdf` agrees at 19; the RFP catalogue
  prints 15 because it merges Performance and Capacity into "Performance & Capacity", which is recorded as an alias
  and **not counted**, because unioning the documents would inflate the denominator every floor is measured against.
  The refusal guard is not decorative: it fired twice while the heading rule was being written — once losing category
  16 ("Data integrity", printed lower-case, so a title-case rule dropped it) and once stopping at 3 because a heading
  wraps across two PDF lines ("3. Disaster" / "Recovery"). Both are now captured; the rule distinguishes a category
  from a numbered sub-clause by function words, not case, because these documents number their clauses too.
- [x] 4.4 `corpus/manifest.json` gains a `checklists` key naming that file; `KnowledgeService.corpus_block_reason()`
  (`knowledge.py:779`) reports a missing checklist. The checklist is not indexed as a document.
  *Verify: the pinned-corpus tests still report 21 documents / 594 chunks, and a tamper test (checklist renamed) makes
  the precondition refuse.*
  → `checklists: [{kind: checklist, path: corpus/nfr_categories.yaml, sha256, count: 19, generated}]`, emitted by
  `scripts/corpus_manifest.py build` (hand-editing the manifest would lose the key on the next rebuild) and enforced by
  its `check`: a renamed checklist is a problem, a hand-edited one is drift ("a checklist that was hand-edited is not
  the checklist the floors were sized against"), and a manifest with no checklist at all fails. `check` on the pinned
  corpus: **22 sources, 1 checklist, 594 chunks, 0 problems**, and the rebuild touched nothing but the new key
  (`git diff` on `corpus/manifest.json`: 10 insertions, 0 deletions). `corpus_block_reason()` refuses when the manifest
  lists a checklist the disk does not hold, and the repair names `scripts/nfr_categories.py`. `WorkflowEngine` now
  measures with the 19 catalogue categories instead of the topic stand-in, and says how many it measured against; the
  untouched list in that sentence is capped at 8 names because with 19 categories it had outrun the ask it was part of.
  `tests/test_pinned_corpus.py` covers the 21/594 invariant, the refusal on a scratch root whose checklist is absent,
  and the two manifest-checker refusals.
- [x] 4.5 Gap-round candidate questions come from the checklist and the corpus question sets minus
  `previous_questions` (`roles/interview.py:102`).
  *Verify: a unit test asserts the candidates name two uncovered categories and contain no duplicate of a question
  already asked.*
  *Done 2026-11-25.* `interview.gap_candidate_questions(state, checklist=…, corpus_lines=…, limit=…)` builds the
  round's pool: one question per untouched checklist category (`category_question`, which asks for the requirement,
  who signs it off and how it would be measured — a floor met by an unmeasurable NFR is `docs/baseline/09` §2's
  failure), then the pinned corpus's own question lines (`corpus_question_lines`, which is why the corpus documents
  being question lists matters), with anything already asked removed via `previous_questions`. `analysis.gap_analysis`
  appends them to the deterministic gaps — the list that is both the analyst's seed set and the fallback the round
  uses when it has nothing else to ask — so an untouched category reaches the stakeholder instead of staying a line
  in a review report; the engine supplies the generated checklist through the `nfr_categories=` argument added for 4.4.
  **The test caught a real defect, in the phase-1 anti-repetition guard.** Ten untouched categories produced **one**
  candidate: `question_is_duplicate` compares wording, and "What has to hold for Availability in this system…" and
  "What has to hold for Backup in this system…" share ~93 % of their characters, so nine of ten asks were suppressed
  as repeats. Fixed with a `distinct_subjects=` exemption in `schemas.py:274`: when each text names one checklist
  entry and they name *different* entries they are not the same ask; naming the same entry, or neither, leaves the
  original signals in charge. `workflow._already_asked` gets the same exemption, so a model's Backup question is not
  thrown away because an Availability question was already asked. `test_the_duplicate_guard_still_catches_a_real_rewording`
  pins the other side: the live-run Q1/Q2 re-wording pair from the schemas docstring is still caught, as is a
  same-category repeat. 9 tests in `tests/test_gap_candidates.py`; suite 764 passed, 1 deselected
  (`tests/test_provider_profiles.py::test_strata_chat_and_structured_ladder`, marked `live`), 158.75s.*
  *Live check of the same claim (2026-11-25, `scripts/gap_question_grounding.py`, listing in
  `docs/baseline/10-gap-question-grounding.txt`):* of 31 emitted gap questions across the six live arm sessions, **0**
  carry the verbatim checklist stem, **14** name a catalogue category under the census's own matcher, and **9** name a
  category the register still had not covered at the end of the run. The pool therefore shapes what the analyst asks
  without the engine's wording surviving to the stakeholder — and the categories still do not become rows, because the
  arms' scripted stakeholder cannot answer for them (§5.6 of `docs/baseline/10-*`). The unit tests are evidence that a
  category ask is possible; on live arms it is asked, and not landed. Re-measured 2026-11-25 with the haystack lowered
  the way `nfr_category_census` lowers ledger text — `_mentions` is case-sensitive and the catalogue titles are
  capitalised — over the six sessions (37 gap asks): **0** verbatim stem, **16** name a category, **11** name an
  uncovered one. The scenario's other half fails: the delta asks the question to *cite the standard it comes from*, and
  only **2 of 37** mention a source document (`corpus/nfr_categories.yaml` sources are PDF names and pages) in text or
  rationale.
  *And the scenario's third clause passes, measured 2026-11-25.* `scripts/duplicate_asks.py`
  (`docs/baseline/10-duplicate-asks.txt`) runs the engine's own `schemas.question_is_duplicate` — the guard
  `gap_candidate_questions` uses — pairwise over the emitted questions of eight sessions: **2,647 pairs, 1,214 involving a
  gap ask, zero duplicates**, with or without the catalogue exemption, and with the guard's positive controls printed in
  the same artefact (it flags the re-ask in its own docstring, and flags two category asks when the exemption is off). So
  "not a duplicate of any question already asked in the session" holds on live runs; the citation half does not. §5.10.
  *Follow-up the same day — the sentence about the fallback was not yet true at engine level.*
  `test_the_clarify_round_asks_a_category_from_the_checklist_file` installs a checklist at the path
  `WorkflowEngine._coverage_kwargs` reads, drives `_step_clarify` with invented category names, and asserts one of
  them is asked out loud. It found the round asked **nothing**: `gap_analysis` fell back to the deterministic list
  only when the model call failed to *parse*, so a successful answer of `gaps: []` cancelled the checker's shortfalls
  and the clarify phase went straight to SUMMARY with an untouched checklist. An empty answer now falls back too,
  with a WARNING naming how many measured gaps would otherwise be dropped, and the fallback reserves a slot for one
  named category — the leading coverage lines are aggregates ("3 of 19 categories touched") that name nothing a
  stakeholder can answer. That in turn exposed a second hole: the review step recorded only the *extra* blockers the
  question ceiling refused, so the round's first blocker never reached section 10 —
  `test_question_queue::test_budget_dropped_blockers_survive_in_the_deliverable` caught
  `'How many claims arrive per month?'` missing. Gate at that state: ruff 0, `ruff format --check .` 0 (190 files),
  mypy 0 (40 source files), `openspec validate --all --strict` 0 (5 passed), doc-link check 0 (18 documents, 0 broken
  citations); suite **772 passed, 1 deselected** in 151.84s. `interview.CATEGORY_QUESTION_PHRASE` is now a named
  constant so the tests recognise the ask without copying the sentence, and the happy-path pipeline test pins 3 gap
  questions including one category ask.*

## 5. Provenance becomes real

- [x] 5.1 The triage item schema gains `origin: Literal["said", "confirmed", "standard"] = "said"`, and
  `LedgerItem.provenance` is written from it — the field exists at `schemas.py:731` and is read at `spec.py:1237`,
  `spec.py:1239` and `spec.py:3174` but assigned nowhere.
  *Verify: `grep -rn "provenance=" src/ba_agent/` is no longer empty, and a test shows a convention-derived row lands
  as `standard`/`confirmed` while a stakeholder's own words land as `said`.*
  *Done 2026-11-25.* `RequirementOrigin` is now one shared type used by the producers (`RequirementDraft.origin`,
  `RiskDraft.origin`, `ConstraintDraft.origin`) and the record (`LedgerItem.provenance`), so the vocabulary cannot
  drift; `merge_triage` writes `provenance=draft.origin` on all three paths, and `prompts/triage.md.j2` gained a
  "Where each entry came from" block plus the `origin` key in all three JSON shapes — a field no prompt mentions stays
  at its default, which is exactly how 5.2 failed. **The task's premise was incomplete and the test caught it:**
  `spec._CLAIM_KINDS` is `constraint / assumption / decision / risk` — requirements are not claims — so an `origin`
  on `RequirementDraft` alone would have left `claims_by_provenance` reporting 0/0/0 for the kinds it actually
  counts. Assumptions and decisions arrive as bare `list[str]`, so they structurally cannot carry an origin and stay
  `said`; that limit is stated in the schema comment rather than papered over. `_coerce_origin` maps the prose small
  models write ("industry standard", "user confirmed", "regulatory requirement") onto the three buckets, defaulting to
  the conservative `said`. The label also reaches the requirement register now: `render_traceability`'s Source column
  printed `Q7` for a standard practice and for the stakeholder's own words alike, so `_provenance_suffix` (one helper,
  used by the constraints table and the requirement table) appends "standard practice, not stakeholder-stated" /
  "agent-proposed, stakeholder confirmed". Verify clause kept as a test — `test_provenance_is_actually_assigned_somewhere`
  greps `src/ba_agent/` for `provenance=`, because three phases of consumers survived with zero producers and nothing
  in the suite noticed. 7 tests in `tests/test_claim_provenance.py`; `tests/test_units.py` and
  `tests/test_elicitation_prompts.py` (which already asserted `row.provenance == "said"` for an undecided answer)
  still pass.*
- [x] 5.2 `claim_provenance`'s census is asserted to be non-trivial on a live run (not all `"said"`).
  *Verify: reported in `docs/baseline/09-elicitation-and-coverage.json`; a run where every row is `"said"` is reported
  as a failure of this task, not as a pass.*
  *Verify amended 2026-12-02: the artifact named above is `elicitation_measure.py`'s corpus A/B table and has never held
  this census (the 2026-11-25 note below already relocated the report). The census is reported in
  `docs/baseline/10-arms-c1-oracle-dec1.json`, `docs/baseline/10-arms-c3-oracle-dec1.json` and each leg's `metadata.json` →
  `spec_stats.claims_by_provenance`. The rule itself is unchanged and was applied: a run where every row is `"said"` was
  reported as a failure twice, not as a pass.*
  *Measured 2026-11-24 on both phase-3 arms: `ba-20261124-221602-a0a6be` 61/61 and `ba-20261124-223458-449791` 90/90
  rows `"said"`, 0 `confirmed`, 0 `standard` — so **this task fails as specified**. Nothing in the shipped path sets
  `origin`, and 5.1 is untouched.*
  *Re-measured 2026-11-25 on three live `c1` arms after 5.1 and the witness-marker commit, read read-only from each
  arm's own store with `scripts/arm_census.py` (numbers also in `docs/baseline/10-arms-live.json`):
  `ba-20261125-014357-5e06be` 77 claim rows 0 non-`said`; `ba-20261125-022823-b9282b` 94 / 0;
  `ba-20261125-024434-3f7517` 37 / 0. **Still fails as specified — 0 of 208 censused claim rows carries anything but
  `said`** — and the artifact carrying the report is this change's `docs/baseline/10-*` pair rather than the phase-3
  `09-*` file named above, because that one is `scripts/elicitation_measure.py`'s corpus A/B table and mixing a
  provenance census into it would blur two changes.*
  *The reason is now narrower than "nothing sets origin". Two of the four censused kinds cannot be labelled at all:
  `workflow.py:405` (decisions from the summary review) and `workflow.py:486` (assumptions from the brief) build
  `LedgerItem` with no `provenance=` argument, which is 26 of that session's 37 claims. And the runs did move a label
  where the census does not look: session `024434` carries two `confirmed` **requirement** rows ("variations within
  broker, adjuster, and manager roles", from an answer that confirmed them), and requirements are outside
  `_CLAIM_KINDS`. So the extractor uses the field when a stakeholder explicitly confirms something, and the metric that
  was supposed to notice is blind to exactly that kind. Three separate decisions follow, none of them taken overnight:
  whether `claim_provenance` should count register rows (or gain a sibling key), whether the two unlabelled writers
  should be allowed to say anything inside the three-bucket vocabulary, and whether to persist the raw triage payload —
  without it, the arms cannot distinguish "the model omitted `origin`" from "the model chose `said`", and the fix for
  each is different.*
  *Made countable 2026-11-25: `scripts/row_provenance.py` reports the provenance split for **every** ledger kind, not
  just the four the census looks at (`docs/baseline/10-row-provenance.txt`). Over the four live arm stores: 224
  `requirement` rows — 219 `said`, 5 `confirmed`, **0 `standard`** — and 1,383 ledger rows overall with only those two
  labels ever used. It also settles the vocabulary question raised above: there is no `non_functional` row kind, so the
  `NFR-…` ids the coverage floors count ride on `requirement` rows, which is precisely the kind `_CLAIM_KINDS` excludes.*
  *Ruled 2026-12-02 — Goldfish wave on `scratch/goldfish/22-task-5.2-provenance-ruling.md`, resolved under `egm-resolve`:
  **passes, with the limitation named** (reading R2), and the instrument gap filed as its own box (R5). In this census's own
  scope (`_CLAIM_KINDS`) the December pair reads **36 of 659 rows not `said`** — 15 of 314 on the corpus-on leg
  `ba-20261201-170611-f4d40c`, 21 of 345 on the corpus-off leg `ba-20261201-235432-30530a` — against 0 of 208 on the
  2026-11-25 arms. What those labels are, measured per row (three lenses re-derived it, and so did the author, twice, each
  time correcting the previous claim): **25** written by the answer→triage extractor (`roles/analysis.py`,
  `provenance=draft.origin`), **7** by the `confirm_ids` restamp (`workflow.py:445-446`, upgrade-only — guarded on
  `provenance == "standard"`, so it can never erase a witness row), **4** by the summary-review gate (`workflow.py:713`),
  **0** by the export mint (`spec.py:2435` mints `kind="requirement"` rows, outside this scope), and **0** from a
  human-sourced answer: every one of the 36 carries `source_channel="simulated"`. They are **word-matched, not
  corpus-derived** — `_coerce_origin` (`schemas.py:546-555`) maps `standard|convention|policy|regulator|industry|best
  practice` onto the bucket — and the corpus-**off** leg minted **more** `standard` claim rows than the corpus-on leg
  (**17 against 11**), on stores of 0 chunks against 594. One lever moves two metrics: `_claim_is_grounded`
  (`spec.py:5338-5353`) calls any non-`said` provenance grounded and `lint_spec`'s ungrounded finding (`spec.py:5251`)
  reads the same rule, which is why both legs report `claims_grounded == claims_total` (314/314, 345/345). Filed to the
  follow-on change (work package list in `docs/designs/2026-12-02-implementation-plan.md` A3b): a provenance ×
  `source_channel` split in `claim_provenance` (`spec.py:5369`, one dict, no leg needed), persisted triage `origin`
  (0 of 513 events in the corpus-on store mention it), one leg with a human-sourced answer, and a decision on the vestigial
  `knowledge_chars` field (`schemas.py:1176-1179` still describes a writer that `9b6615b` removed). **R4 — counting
  `requirement` rows — was proposed by the author and rejected on review**: 37 of those 40 `standard` rows are export
  mints, so widening the census would measure only the exporter. Trace: `scratch/goldfish/22-goldfish_review_report.md`.
  **Printed, 2026-12-02:** the split is no longer prose — `scripts/row_provenance.py` now derives it and the run over this
  pair is committed as `docs/baseline/10-row-provenance-dec-pair.txt`, in two columns: *labelled by* 25 / 7 / 4 (extractor
  / propose-and-confirm restamp / approval-notes lane) and *written by* 32 / 4. That closes the bookkeeping question the
  review left open — the two circulating conventions were answering different questions, not contradicting each other.*
  A separate promote blocker surfaced here and lives with 6.4, not with this box: two `interview-elicitation` delta
  requirements describe a witness lane that design D4B removes by construction (`workflow.py:529-545`,
  `tests/test_elicitation_prompts.py:114`, `tests/test_claim_provenance.py:334-352`) — see plan A3-pre.*

## 6. Gate, live proof, record

- [x] 6.1 Full gate: `ruff check`, `ruff format --check`, `mypy src`, `openspec validate --all --strict`,
  `python scripts/doc_link_check.py`, `pytest -q`.
  *Verify: each command's exit code 0 and the pytest count recorded, with the deselected ONNX test named.*
  *Done 2026-11-25 on `23846cb`, with a clean working tree afterwards. Exit codes: `ruff check src tests scripts` 0
  ("All checks passed!"); `ruff format --check .` 0 ("190 files already formatted");
  `.venv/Scripts/python.exe -m mypy src` 0 ("Success: no issues found in 40 source files");
  `openspec validate --all --strict` 0 ("Totals: 5 passed, 0 failed (5 items)"); `scripts/doc_link_check.py` 0
  ("checked 18 document(s), 2 allow-listed pattern(s) … 0 broken citation(s)"); `pytest -q` exit 0 —
  **772 passed, 1 deselected in 151.84s**. The task text calls the deselected test "the ONNX test"; the one test the
  default `addopts = "-m 'not live'"` (pyproject.toml:61) drops is the `live`-marked
  `tests/test_provider_profiles.py::test_strata_chat_and_structured_ladder` — it exercises the served-model ladder,
  and `pytest -m live --collect-only` collects exactly 1 of 773, so there is no second one. The count moved from the
  764 recorded under task 4.5 because of the tests added since (the engine-level checklist test and the provenance
  census test).*
- [ ] 6.2 Plumbing check with `--tiny` before spending model time, then ≥2 live `serve` runs for each of `c1`
  (corpus on, `enforce_targets: false`), `c2` (corpus on, `enforce_targets: true`) and `c3` (corpus off).
  *Verify: every arm's session id, `metrics["corpus"]` and `REPO_OUTPUT_EXISTS=True` printed; the `--tiny` run labelled
  plumbing-only and excluded from the table; `c3`'s **owned** register rows compared against `c1`'s, never its printed
  ids.*
  *In progress 2026-11-24 — `c1` run to completion, `c2`/`c3` not yet run, so this box stays open. Caveat on evidence:
  the `c1` numbers below were read from that run's stdout while it was live, and its scratch state/logs/bundle dirs are
  no longer on disk, so nothing here can be re-verified from an artefact. The re-run must write the bundle and the
  measure JSON somewhere durable (6.3). A second completed e2e from the same day is in the logs
  (`ba-20261124-130147-cb396b`, E2E RESULT: PASS, 76,964-char spec with an appendix and 16 sections, 8 unresolved
  blockers at the review-round cap) — its arm identity was never recorded, so it is not counted as an arm here.*
  Plumbing ran first
  and was labelled plumbing-only. `c1` = scratch `live_config10.yaml` (local-embed producer `nomic-embed-text-v1.5`,
  pinned manifest), `enforce_targets: false`, `scripts/e2e_lmstudio.py --provider strata`:
  **session `ba-20261124-183223-8e0e59`**, `REPO_OUTPUT_EXISTS=True`, `LIVE_EXIT=0`, bundle
  `scratch/.../live_bundle10`. The model-gate fallback fired mid-run (`step 'critic' fell back to json_text after
  function calling failed`) — no crash. `metrics["knowledge"]` counters are **live**:
  `witness 9 queries / 6,916 chars`, `gaps 2 / 2,631`, `critic 3 / 2,470`, 0 empty — against
  *(the `witness` counters in this line are dated to the pre-`9b6615b` tree; that lane has retrieved nothing since, and
  `knowledge_chars` now reads 0 on every question of every measured leg — `docs/baseline/10-coverage-floors-and-grounded-questions.md`
  §5.13c)*
  `metrics["corpus"]` 21 documents / 594 chunks / 594 embedded, producer `local_onnx`
  (`fallback_reason: null`, `reason: null`), model `iq3_s`.
  `scripts/elicitation_measure.py` on that bundle: **printed ids 29 / 2 / 2 / 1** and **owned register rows
  29 / 2 / 2 / 1**; `--citation` 0.0 %; 1 invented id (`NFR-002` under `drafted_identifiers_invented`).
  Lint totals: 12 findings — `drafted_identifiers_invented` [blocker], `drafted_section_thin` ×4,
  `metrics_table_without_ids` ×3, `metrics_rows_incomplete` ×3, `requirements_section_thin`,
  `non_functional_section_thin`. **The gate failed** (`spec_validation: failed`, 8 unresolved blockers), and the
  register is *below* the section-3 floors (functional 29 ≥ 25 but non-functional 2 ≪ 12, metrics 1 ≪ 5) — so this
  arm does not yet show the coverage lift the change promises; the section-3 floors and the section-4 checklist are
  the parts that would produce it, and only 2.x has landed.
  *Updated 2026-11-24 — the durable pair, on strata (`iq3_s`; LM Studio was not running) and on the current tree, so
  with WP1, WP2, WP5 and **three** review rounds. `on3` corpus on = session `ba-20261124-221602-a0a6be`; `off3`
  corpus off = `ba-20261124-223458-449791`. Both reached `status=done` per their own event log, both have
  `outputs/ba-…` verified on disk directly, and — unlike the `c1` above — their bundles and state databases were kept
  and are re-verifiable. A `--tiny` leg ran first (`ba-20261124-220346-5b51f2`) and is excluded from the table.
  Retrieval telemetry fired on both sides of the toggle: A 22 queries / 27,046 characters of corpus evidence, B
  24 queries / 0 characters recorded as `knowledge_*_empty`, `_refused` 0 in both. WP5's `critic_covered_mask`
  reached 2¹⁷−1 in both arms — all 17 sections shown whole at least once.
  Owned register rows: A **9** (FR 5, NFR 2, INT 2), B **8** (FR 4, INT 2, KPI 2) plus `DAT-001`, which the
  instrument's `KINDS` list does not count. The only gate-relevant delta is the +1 FR (B trips
  `too_few_requirements`, A does not), and that is inside the same-config noise band the phase-2 `b1`/`b2` pair
  measured (2 vs 3 FR). Verdict and full table: `docs/baseline/09-elicitation-and-coverage.md` §2-§4.
  **The box stays open**: one run per arm (6.2 asks ≥2), and `c2` (corpus on, `enforce_targets: true`) has never run.*
  *Updated 2026-11-25, arms on the current tree (`428c132` and later), all against strata `iq3_s`. The plumbing leg ran
  first and is excluded from any table: `ba-20261125-021959-b1286a` on the small config, labelled plumbing-only, which
  drove the whole spine to `summary` (1,032.3 s accounted, review 665.0 s in 2 steps) and so proved the harness and the
  review-ceiling fix at once. `c1` then has **three** sessions, two of them post-fix
  (`ba-20261125-022823-b9282b`, `ba-20261125-024434-3f7517`) plus `ba-20261125-014357-5e06be` on the previous
  revision; `c2` has two (`ba-20261125-031421-d9788d`, `ba-20261125-032939-eb1cc6`) and `c3` has one
  (`ba-20261125-032326-8bc8fd`). Censuses: `docs/baseline/10-arms-live.json` (c1), `10-arms-c2.json`, `10-arms-c3.json`,
  all produced by `scripts/arm_census.py` from the live stores. None of the six reached `Phase.DONE`, so none has a
  `metadata.json` and `scripts/elicitation_measure.py` returns `{"error": "no metadata.json"}` on every one — the
  owned-register comparison this task asks for (`c3` against `c1`) therefore **cannot be made yet**, and no `metrics["corpus"]`
  line was printed for these legs; the boxes stay open on that point rather than being read off the offline spine.*
  *Two things the six legs do settle.* (1) **`enforce_targets: true` moves the cost into the interview.** Both `c2`
  legs spent their entire budget inside `interview` — 293.6 s and 145.7 s of accounted step time, 13 and 8 questions,
  still `waiting_user` after 45 wall minutes — while the `c1` legs with the same question budget got to review. The
  floors turn each shortfall into a gap question and the budget is 40 questions, so an enforced run on this lane spends
  its hour asking about coverage instead of finishing. (2) **The harness leaks its driver.** `scripts/e2e_lmstudio.py`
  is a child of the chain shell: killing the chain leaves the driver and its server running, holding the arm's SQLite
  open, so a later leg's `rm -rf` fails with *Device or resource busy* and — twice — two legs wrote one arm directory
  at once. Those sessions are still attributable by `created_at`, but the two affected `c2` legs and the affected `c3`
  leg are marked contaminated and are not counted as clean repeats. `scratch_e2e/chain6f.sh` now sweeps surviving
  drivers before every leg, which is the first chain this night that enforces one driver at a time.*
  *Status 2026-11-25 06:52 — `c3` ran again, to 50 wall minutes, and the corpus-on/off comparison this task asks for now
  exists.* `c3` (corpus off, floors warn-only) reached review with 30 questions, 217 ledger rows, 21 FR / 12 NFR / 2 KPI
  and 4 of 19 categories; the `c1` legs (corpus on, warn-only) produced 20–28 questions, 165–224 rows, 17–22 FR / 5–9 NFR
  / 1–6 KPI and 2–14 categories; the enforced `c2` leg reached 30 questions, 218 rows, 20 FR / 11 NFR / 1 KPI. Artefacts:
  `docs/baseline/10-arms-c3-long.json`, `docs/baseline/10-arms-c2-long.json`, counters from
  `scripts/floor_reachability.py --ids`; write-up §5.5c of `docs/baseline/10-*`. It reads as a null — the corpus-off
  register is not distinguishable from corpus-on on any counter the floors use, with an effect ceiling near ±3 FR at one
  leg per treatment. `Phase.DONE` was still never reached, so `elicitation_measure.py` still reports no `metadata.json`
  and the diff above is built from `arm_census.py` plus `floor_reachability.py` instead of the specified path. Two or
  more clean `c3` legs have not been run, so the box stays open.*
  *Status 2026-11-25 08:05 — the corpus on/off pair under an unblocked harness has run, and its direction is opposite to
  the change's premise (n = 1 per side).* `c6` = `c3`'s corpus-off treatment plus the driver's `--simulate-stakeholder`,
  cut by its 40-minute cap while still in `draft` (`arm_census`: 19 questions, 260 rows, `said 83 / confirmed 3 / standard
  0`); the `c4` leg below had corpus indexed, finished, at 15 questions and 167 rows. Counters
  (`scripts/floor_reachability.py`, `docs/baseline/10-arms-c6-long.json`): corpus **off** 5 FR / **14 NFR** / 2 KPI / **15
  of 19** categories against corpus **on** 8 FR / **0 NFR** / 0 KPI / 8 of 19 — neither clears all four floors (0 of 2). The
  `knowledge_chars` 2×2 closes too: with the human override on and the corpus unindexed, `knowledge_chars` is 0 on all 19
  `c6` questions, so that field measures the corpus, not the stakeholder. §5.11. Box stays open: one leg per side, taken at
  different caps (50 min, finished inside; 40 min, cut mid-draft).
  *Status 2026-11-25 07:22 — that precondition is met for the first time, and the blocker was the harness, not the model.*
  The `c4` leg ran `c1` conditions with the driver's new `--simulate-stakeholder` and reached **`Phase.DONE`** in 29.5
  wall minutes (exit 0, `E2E RESULT: PASS — full pipeline reached done`), with `knowledge_chars` non-zero on 15 of 15
  questions and every answer `answer_source='simulated'`. `scripts/elicitation_measure.py` has now been run on a real arm
  bundle — 11 ids printed against 11 owned (FR 8, INT 3), 8 rows with acceptance text, 0 blockers — in
  `docs/baseline/10-elicitation-c4.json`, written up as §5.9 of `docs/baseline/10-*`. `c6` (same treatment, corpus off:
  its config differs from `c3`'s only in three paths) is running as the unblocked pair. The box stays open: one session
  per side so far, and the finished bundle's own `metadata.json` still says `status: running`
  (`docs/baseline/09-elicitation-and-coverage.md` §5), so counters come from the probes, not the bundle.
- [x] 6.3 Write `docs/baseline/09-elicitation-and-coverage.md` + `.json`: the four-arm table, the exclusive-term
  citation rate, the falsification result, and an explicit verdict on whether the claim held. A negative result is
  written as a negative result.
  *Verify: every path the document cites resolves (the doc-link gate test), and the verdict states the measured delta,
  not an intention.*
  *Done 2026-11-24. Both artefacts are committed: the markdown, and the JSON written by `scripts/elicitation_measure.py`
  over **six** arms in one pass — the four phase-2 arms (the requested four) plus the phase-3 pair `on3`/`off3`. The
  verdict (§3) is a negative result: 9 owned requirement-family rows on each side once B's `DAT-001` is counted,
  +1 FR in the corpus arm, and that delta sits inside the same-config noise band. §4 records what the pair does prove,
  §5 a defect it exposed in the exported `metadata.json` (`status: running` on a finished run, in all seven bundles
  examined).*
- [x] 6.4 Decide from the measurement: promote the deltas into `openspec/specs/`, commit, and archive the change only
  if 6.2/6.3 were run; if a task is left open deliberately, annotate it with a dated Status note as phase 2's task 1.4
  does.
  *Decided and executed 2026-12-02 — option **P1: promote, with prerequisite edits, keeping
  `coverage.enforce_targets: false` as the shipped default, and archive with dated waivers on the cells of 6.2 that were
  never filled.* The decision was taken through an EGM Goldfish wave over a decision brief (`scratch/goldfish/21-*`: five
  lenses on v1, `egm-resolve`, then the one allowed re-audit against v2, whose replacements are in
  `scratch/goldfish/21-task-6.4-promote-decision-v3-amendments.md`), and the owner said go.*

  *What the promote rests on.* Shipped code and its tests: the checklist-driven candidate bank, subject closure on
  evidence, the gap-round ask allowance (3 tests in `tests/test_gap_round_allowance.py`), the store-refusal guard
  (`tests/test_pinned_corpus.py`), the machine-readable checklist and its precondition, and the provenance labelling
  **as a labelling mechanism only** — 5.2 is ticked with its limitation named, because the labels come from the model
  classifying its own draft, never from a retrieved convention, and no measured leg has a human-sourced label
  (`docs/baseline/10-row-provenance-dec-pair.txt` prints the attribution in two columns). A `coverage.enforce_targets`
  replayed over **every session store on the machine** — 35 stores, 215 sessions, 100 substantive, 20 recorded since the
  floors shipped, **2 distinct sessions clearing all four floors** (`docs/baseline/10-*` §5.14 with
  `docs/baseline/10-floor-reachability-all.json`) — shows the floors are reachable but the wrong gate: enforcement would
  have blocked **9 of the 11 finished legs**, and the binding floor is `nfr_categories`, which three legs with 80-115
  numbered ids miss (7 of 19) while 1-2-row registers clear it at 14-16 of 19. Re-basing the floors is filed to the
  follow-on change rather than fixed here, because the floors' values are configuration and the promoted requirement is a
  check-and-warn contract.*

  *The one session doing three jobs, stated once.* `ba-20261201-170611-f4d40c` is at once the clearing session, the
  corpus-on side of the December pair (§5.13b) and the only finished leg in `c1`'s cell of 6.2's matrix — and §5.13 records
  it as "not an arm leg — it is the deliverable-lane oracle run of `docs/baseline/17-*` … recorded here as evidence rather
  than re-run". Nothing in the promoted set depends on it being an arm leg; nothing in the promoted set is claimed to be
  sized by it.*

  *Waivers, deliberately left open rather than smoothed over.* **6.2** asked for 3 arms × ≥ 2 finished legs; 2 of the 6
  cells have a finished leg and one of those is the borrowed session above. `c2` (floors enforced) has **never** reached
  `done` at any cap or footing (§5.4, §5.5b), and the six rotation legs of 2026-11-25 — briefs 0/1/2 × corpus on/off,
  `scratch_e2e/b3_on_{0,1,2}.log`, `b3_off_{0,1,2}.log`, sessions `-2f1af3`, `-aa88bc`, `-667b7c`, `-a1fcf5`, `-b80351`,
  `-c21662`) survive only as logs because the chain script wipes each leg's state directory, and all six stopped at
  `summary`. **6.5**'s n=3-per-arm rotation is not run; its first work package is moved to the follow-on change as "make
  rotation legs survive and census the store before the wipe", which is a harness defect, not a missing measurement.
  **2.3**'s live half (does a real analyst spend the raised allowance) and **2.5**'s sweep half: 2.5 was closed the same day
  at zero model cost — `scripts/corpus_audit.py` at 900/140, 700/110 and 500/80 over one reused state directory, exit 0 at
  each size, every cell reproducing `docs/baseline/07-*` §4 to three decimals (§4b of that document).*

  *Prerequisite edits applied before the archive, as delta edits under `specs/`, not as later edits to `openspec/specs/`.*
  **(a)** the `functional-specification-document` requirement is renamed "The register **is checked against** coverage
  floors for every numbered kind" — its body was always check-and-warn, and the title was not. **(b)** the gap-question
  clause is narrowed to "names the uncovered category": 0 of 37 live gap asks carried the catalogue stem and 2 of 37 cited
  a source, so the removed words were a promise nothing kept. **(g)** the failing requirement was this change's
  **`knowledge-retrieval` delta**, which listed the stakeholder witness as a reference-block recipient while the tree has
  no `kind="witness"` retrieval call site, ships no `_witness` block size (`config.py:310-311`) and documents the knob's
  deletion (`config.yaml:152-157`); the recipient list is now the gap analyst and the critic, with a scenario pinning the
  witness lane's emptiness. **(h)** the provenance requirement's "a **retrieved** reference standard" became "a reference
  standard the extraction pass **labelled as such**", and its accept-or-defer scenario now names the real transition
  (`workflow.py:943-979` offers, `:440-447` restamps, upgrade-only) — the earlier plan to re-cut that requirement away from
  the stakeholder was withdrawn after the re-audit showed it is the only stakeholder-judged provenance event the product
  has. **(E5)** the witness requirement no longer commands an answer shape the measurement persona is instructed to
  suppress: the owner ruled that `prompts/personas/human_oracle.md.j2` is an instrument for end-to-end legs and demos and
  **does not change**; the honest exit is the base witness contract's (`prompts/human.md.j2:12-17`), and the oracle persona
  is named out of that requirement's scope. **(j)** the candidate bank is described as checklist-driven with the question
  sets conditional on the index, matching `config.py:304-307` ("a measuring stick, not content to retrieve"). **(i)** dated
  supersession lines were added to tasks 2.1 and 2.2, to the `witness 9 queries / 6,916 chars` metrics line, and to
  `design.md` Decisions 1-2, so the archived record cannot read as though the witness block still ships. The census
  scenario was dropped as a duplicate of the promoted `spec-traceability` requirement (`openspec/specs/spec-traceability/spec.md:60-78`, `:90-99`).
  *Verify: `openspec archive` exit code, the archive slug, and `openspec validate --all --strict` afterwards.*
  *Status (2026-11-25, deliberately left open):* **not archived, and the promote decision is taken as "do not promote".**
  `openspec archive` was therefore not run and this change has no archive slug. Three measured reasons. (1) 6.2's
  precondition is live runs that reach sign-off: the three live arm stores hold six sessions (`c1` ×3, `c2` ×2,
  `c3` ×1 — earlier legs survive only in the `saved_6bc` snapshots) and **none reached `Phase.DONE` with the shipped
  scripted stakeholder**, so `scripts/elicitation_measure.py` had no `metadata.json` to read. That precondition has since
  been met once (2026-11-25 07:22, `c4` with `--simulate-stakeholder`, §5.9), and it makes the case stronger rather than
  weaker: the one finished run owns **8 FR / 0 NFR / 0 KPI** ids and misses three of the four floors. The
  `c3`-against-`c1` owned-register comparison has since been built another way (2026-11-25, task 6.2 status and
  `docs/baseline/10-*` §5.5c): corpus off reached 217 ledger rows / 21 FR / 12 NFR / 2 KPI against corpus-on `c1`'s
  165–224 rows / 17–22 FR / 5–9 NFR — a null, with an effect ceiling near ±3 FR at one leg per treatment. So the
  corpus claim is not so much unproven as measured and negative at this budget, which is itself a reason not to promote
  the elicitation delta on the strength of live runs. (2) Enforcement must not be promoted: `scripts/floor_reachability.py`
  counts every session
  store on this machine and **0 of the 8 sessions that captured any requirements clear the floors as configured**
  (25/12/5/8), including the one session that ever reached `done` — `docs/baseline/10-coverage-floors-*` §5.5, readings
  in `docs/baseline/10-floor-reachability.json` — and §5.4/§5.5b show what enforcement costs on live legs: at a 45-minute
  cap an enforced leg never leaves interview, and at 75 minutes it reaches review but still never reaches sign-off, with
  review alone accounting for 2423 s of 2910 s of accounted step time. (3) The mechanism this change adds is not what is
  costing coverage: `scripts/gap_ask_yield.py` (`docs/baseline/10-*` §5.8) finds **36 of the 75 (session, category) pairs
  the six runs asked about were still uncovered at the end of the run — 48 %** — while an ask that names a category buys
  an `NFR-…` row in 42–62 % of windows against 14 % when it names none. Asking is happening; landing is not, and the
  answer path (§5.6, §5.7) is where the loss is — a suspicion that became a measurement at 07:22, when changing only the
  answerer (`--simulate-stakeholder`, §5.9, §5.11) cut the asked-but-never-covered rate from 36 of 75 (48 %) to 2 of 22 (9 %)
  over the two simulated legs (`c4` lost 2 of its 9 category-asks, `c6` lost 0 of 13) on
  that one session. One session is directional, not a distribution, which is why `c6` is running. So `coverage.enforce_targets` stays `false`, and the floors move only
  with an owner decision about the question budget. 5.2 stays unticked for the reason written in it (0 of 208 censused
  claim rows carry anything but `said`), which is another reason an archive would be wrong. *[Superseded 2026-12-02: 5.2
  was ruled and ticked the same day — the census now reads 36 of 659 claim-kind rows not `said`, with the limitation named
  in that box's note — so this particular reason no longer stands. The other two reasons in this note are bounded rather
  than withdrawn: see `scratch/goldfish/21-task-6.4-promote-decision-v2.md` and the stage-8 replacements in
  `scratch/goldfish/21-task-6.4-promote-decision-v3-amendments.md` — the recommendation is to promote with prerequisite edits
  **(a)-(k)**, none of which needs a model leg, and it awaits the owner's decision.]*
  `openspec validate --all --strict` with these annotations: 5 passed / 0 failed.
- [ ] 6.5 Take 6.2's repeat legs on a footing where the only scripted product input is the brief. *Added 2026-11-25 after
  the owner asked why the live test was scripted; built, gated, and **not yet run against a model**.*
  *Why: §5.9's and §5.11's legs — the pair 6.2 rests on — had the driver post the sign-off (`POST /approve` 200 OK at
  07:37:25 on `c6`), and every leg from `c1` to `c6` read the same paragraph, so half of "reached `done`, 8 FR / 0 NFR /
  0 KPI" was authored by the harness and all of it was authored against one brief.*
  *Built: `roles["approver"]` + `prompts/approver.md.j2` + `ApproverContext` + `workflow._simulate_sponsor_approval`, inert
  by default (`model` unset in every profile; `_approver_model()` reads only `model_overrides["approver"]`, so the shipped
  "approval stays human" invariant in `tests/test_human_lane.py` is untouched), with `source: "human" | "simulated"` stamped
  on the APPROVAL event; `tests/test_simulated_approval.py` (7 tests, including a persistently refusing sponsor burning
  `interview.max_summary_rejections` and shipping unsigned, and a failing lane parking rather than faking agreement); and on
  `scripts/e2e_lmstudio.py` `--simulate-approval` / `--simulate-all`, `BRIEFS` + `--brief-index N` (three in-family briefs),
  the rejection of `--request-changes-first` alongside `--simulate-approval`, and a per-leg `sign-off: … source=…` log line.
  `docs/baseline/10-*` §5.12.*
  *Open: run the pair as `--simulate-all --brief-index {0,1,2}` n=3 per arm, one arm at a time, 50-minute cap, and re-measure
  §5.11's direction under legs the harness did not sign. The rotation is inside-family on purpose — the corpus is an NFR
  checklist for that project shape — so it bounds brief-choice variance without claiming a domain-wide sample. Awaiting the
  owner's go.*
