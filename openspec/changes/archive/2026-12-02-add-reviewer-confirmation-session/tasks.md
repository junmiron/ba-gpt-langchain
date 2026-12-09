# Tasks

## 1. Offline gap instruments (measure first)

- [x] 1.1 Create `scripts/gap_counters.py` implementing the canonical counters
  (`product_tbd_placeholders`, `word_boundary_tbd`, `lint_snapshot_tbd`;
  `ledger_open`, `rendered_open_items`, `open_issues`; per-class question
  views) and verify by running it over `outputs/ba-20261126-191505-26f6bf/`
  and one autogen sample bundle, printing the numbers recorded in
  `scratch/goldfish/hypothesis_evidence_v2.md` for that run.
- [x] 1.2 Create `scripts/ceiling_postmortem.py` with its preregistered
  criterion in the docstring and verify by running it over all stored
  `outputs/*` sessions; publish the per-session table (asked vs ceiling at
  review close, refusal evidence) as its stdout artifact.
- [x] 1.3 Move the TBD↔open-question census into
  `scripts/tbd_openquestion_overlap.py`, parameterized over bundle dirs, and
  verify it reproduces the 28/40 overlap figure on run B before closing Q3 as
  register-sufficient (or flags a material cell gap for a follow-up change).

## 2. Schema widening (inert, behind no flag)

- [x] 2.1 Add optional `budget_class` to `QuestionState`, `status`/`target` to
  `LedgerItem`, and the optional `ConfirmationState` block on `SessionState`
  in `src/ba_agent/schemas.py` — all with defaults, zero enum/Literal member
  changes — and verify `mypy src` passes and
  `.venv/Scripts/python.exe -m pytest -q` stays green.
- [x] 2.2 Create `tests/test_confirmation_state_compat.py` covering
  legacy-JSON→new-model load (defaults applied), new-JSON→lenient load
  (extras ignored), and store round-trip stability; verify the file passes.

## 3. Config surface (one switch)

- [x] 3.1 Add `confirmation_session` (default `false`),
  `confirmation_max_questions`, `confirmation_max_draft_cycles`,
  `confirmation_deadline_minutes` to `ReviewConfig` and the retired
  `tbd_only_final_round` warn-and-map alias in `src/ba_agent/config.py`;
  mirror the keys in root `config.yaml` in the same edit and verify
  `tests/test_config_audit.py` passes (drift gate).
- [x] 3.2 Create `tests/test_confirmation_migration.py` (alias logs one
  warning, maps to the new switch; `tbd_only_final_round`'s substring filter
  symbol is gone from `workflow.py` after 4.5) and verify it passes once 4.5
  lands, failing only on the filter-absence assertion until then — record
  that interim state in the test docstring.

## 4. The confirmation loop (behavior, behind the switch)

- [x] 4.1 Implement the entry check plus register seeding (unanswered
  `open_question` rows, exact-text dedup vs asked, deterministic order,
  `status="asked"` stamping, `ConfirmationState` init with entry timestamp)
  and verify with new offline tests in `tests/test_confirmation_session.py`
  that seeded count == open rows and ordering is stable across two runs of
  the same state.
- [x] 4.2 Extend the queue choke point: skip the interview-ceiling refusal for
  `budget_class="confirmation"`, enforce the confirmation cap instead, and
  apply the IDF guard only across classes; verify with tests that a
  fully-spent interview ceiling still admits one confirmation question and
  that sibling same-shape questions both survive dedup.
- [x] 4.3 Route confirmation answers without full DRAFT re-entry: mark the
  row `answered`, record affected section ids, accumulate; verify with a test
  that an answer to a seeded question leaves `state.phase == REVIEW` and
  updates row status and affected-section bookkeeping.
- [x] 4.4 Implement the bounded remediation pass (regenerate only touched
  sections, reassemble, one re-lint) and the four stop rules (question cap,
  cycle cap, wall-clock deadline, zero-progress) with resume-preserving
  deadline; verify each stop fires in isolation under tiny-cap fixtures and
  `tests/test_review_loop_termination.py` still passes.
- [x] 4.5 Delete the `tbd_only_final_round` substring filter and its
  force-complete path; stamp the single close cause and emit the
  confirmation telemetry block via `src/ba_agent/export.py` (with the
  interview/confirmation counter split, total `questions` unchanged); verify
  `tests/test_confirmation_migration.py` is now fully green and exported
  metadata carries the new fields on an offline-spine run
  (`scripts/e2e_offline.py`).
- [x] 4.6 Filter `answered` rows out of `render_open_questions` in
  `src/ba_agent/spec.py`, keeping ids on rendered rows, and add the
  residual-count check to the lint census; verify with a spec-render test that
  an answered row disappears, the rendered count equals unresolved rows, and
  pre-change golden-bundle tests are untouched.
- [x] 4.7 Pass `budget_class` through the server question payload
  (`src/ba_agent/server/app.py`), add the three knobs to the tiny-budget
  fixture in `tests/conftest.py`, create
  `tests/test_confirmation_off_regression.py` (switch off → events and
  exports match current goldens, no new field leaves its default); verify the
  full suite passes: `.venv/Scripts/python.exe -m pytest -q` plus
  `ruff check`, `ruff format --check`, `mypy src`.

## 5. Fill probe (first model calls; hard gate)

- [x] 5.1 Create `scripts/fill_probe.py`: copy run `ba-20261126-191505-26f6bf`
  state into a scratch root, resume, drain with tiny caps, inject one
  fabricated concrete answer per seeded question, run remediation, and diff
  canonical counters; verify the probe emits a machine-readable verdict
  (targeted TBD present→absent per answered row; sibling survival under the
  dedup guard; traceability links) against the live LM Studio server.
- [x] 5.2 Record the probe verdict in the change directory (e.g.
  `fill_probe_result.md`) and verify it states whether Phase 6 may proceed or
  the elimination-at-source follow-up is required instead.

## 6. Benchmark arms (live, last heavy step)

- [x] 6.1 Add `--persona-file` support to `scripts/e2e_lmstudio.py` (persona
  copied into the arm's scratch `prompts_dir`) and create
  `scratch/arms/live_config_{A,B,C,D}.yaml` carrying per-arm budgets; verify
  an arm boots with `BA_CONFIG` pointed at its yaml and the persona hash
  printed in its run record. *(Plus D2; personas: baseline `29985f8e…`,
  autogen-parity `b006c11f…`, hashes in each bundle's `persona_hash.txt`.)*
- [x] 6.2 Run arms A–D (and the labeled no-ceiling instrument D2) on the
  shared pinned brief set with declared lane topology; verify every arm row
  in the report has: brief id, model + quant, persona hash, topology, wall,
  canonical FR/NFR/TBD, traced-resolution % with unexplained-change list,
  question class split, close cause. *(Report: `docs/baseline/11-…-benchmark.md` §2;
  retries/failures logged in §1; C was voided by the `target=''` defect chain (§3)
  and rerun as C′; D needed a 240-min runner budget.)*
- [x] 6.3 Write `docs/baseline/11-confirmation-loop-benchmark.md` with the
  arm table and verify each number recomputes via `scripts/gap_counters.py`
  over the arm's output bundle. *(Census committed as
  `docs/baseline/11-arms-counts.json`, one record per bundle incl. the void C.)*

## 7. Decision and defaults

- [x] 7.1 Apply the pre-registered decision rules to the measured arms, write
  the decision record into the change directory, and set the shipped
  `confirmation_session` default and the three budget values in
  `config.py` + `config.yaml` in one commit; verify the drift gate passes and
  one fresh offline-spine session on the shipped defaults shows confirmation
  telemetry consistent with the recorded default.
  *(Decision: rules (a) not fired, (b) fired ⇒ **ship ON**; budgets
  8 questions / 2 cycles / 60 min (measured, benchmark §4-§5); drift gate
  `tests/test_config_audit.py` green; offline-spine telemetry via
  `tests/test_confirmation_session.py` scripted-gateway DONE-run —
  `scripts/e2e_offline.py` is broken on pristine HEAD, noted in benchmark §5.
  Not committed: the user has not asked for a commit.)*

## Workflow follow-up

- Archive the change after the project's review requirements are satisfied.
- At archive of `ground-interview-questions-and-coverage`, reconcile its
  interview-ceiling wording with the confirmation-class carve-out (see
  proposal.md — Interaction note).
- Persona question (design.md Open Question Q4) proceeds as its own change.
