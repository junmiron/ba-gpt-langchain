# Tasks — ground-interview-questions-and-coverage

A task is not ticked until its **Verify** line has actually been run. Half-done is written as half-done.

## 1. Build the instrument before the behaviour

- [ ] 1.1 Write `scripts/elicitation_measure.py`: one subprocess per run bundle, each scored against **its own**
  state database, emitting register ids by kind, NFR categories covered, rows with acceptance, answers per session,
  mean answer length, ledger rows and the provenance split. Reuse the column census from
  `scratch/transplant_b_table.py` rather than re-deriving it.
  *Verify: the script reproduces the published four-arm table in `docs/baseline/08-transplant-b-live-corpus-runs.md`
  §3 (30 / 3 / 4 / 9 register ids) from the existing bundles, with no new model calls.*
- [ ] 1.2 Add the corpus-exclusive term set to the same script: terms present in corpus chunks and in the arm's
  answers, absent from every answer of the corpus-free arms and from the session brief. A credited answer needs ≥3
  distinct exclusive terms, as phase 2 required.
  *Verify: exclusive-term sets are printed with their size, and the terms are shown — they must be corpus vocabulary
  (e.g. a NFR catalogue category name), not generic BA prose like "requirements".*
- [ ] 1.3 Falsify the metric before trusting it: score it against the two corpus-free bundles
  (`outputs/ba-20261124-130147-cb396b`, `outputs/ba-20261124-162532-efe6f3`).
  *Verify: both score 0 %. A non-zero score means the term set is not exclusive and the metric is rejected — record
  that outcome in the script's docstring rather than reporting a number.*
- [ ] 1.4 Re-measure the phase-2 arms (`b1`, `b2`) with the new script as the `c0` reference, so the comparison uses
  one instrument.
  *Verify: a `c0` row exists in `docs/baseline/09-elicitation-and-coverage.json` with the same session ids as
  `ba-20261124-154032-29d2b4` and `ba-20261124-160210-cdc158`.*

## 2. Retrieval on the answer side

- [ ] 2.1 `HumanContext`, `GapContext` and `CriticContext` gain `knowledge_context: str = ""`;
  `prompts/human.md.j2`, `prompts/gaps.md.j2` and `prompts/critic.md.j2` render it as a labelled block only when it is
  non-empty; three new config sizes (`knowledge_block_chars_witness: 1200`, `_gaps: 1600`, `_critic: 1200`) are
  written into `config.yaml`.
  *Verify: a unit test renders each of the three prompts against a mini corpus (via `tests/conftest.py::install_mini_corpus`)
  and asserts the block is present and ≤ its configured size; a second assertion with an empty index asserts it is
  absent.*
- [ ] 2.2 Rewrite `prompts/human.md.j2`: the block is labelled as reference conventions, not as this stakeholder's
  facts, and the witness must answer in one of three shapes — accept, reject with a reason, or "not decided" plus the
  trade-off. No fact may be asserted from a convention alone.
  *Verify: the template text is shown in the commit body's diff; the existing witness tests still pass; a new test
  asserts a not-decided answer still produces a ledger row through triage.*
- [ ] 2.3 Raise the gap-round ask budget: `interview.max_gap_questions_per_round` and a per-subject follow-up allowance
  for gap rounds, leaving `interview.max_total_questions: 40` as the absolute ceiling.
  *Verify: a unit test drives a session whose subject exhausted its first-pass budget and shows a gap-round question is
  still asked, and that the 40-question ceiling stops the loop.*
- [ ] 2.4 Keep ledger extraction free of retrieved text.
  *Verify: `"knowledge_context" not in TriageContext.model_fields` asserted in a test, and
  `grep -rn "knowledge" src/ba_agent/roles/analysis.py` shows no block reaching the `render("triage"…)` call at
  `roles/analysis.py:146`.*

## 3. Coverage floors

- [ ] 3.1 New `coverage:` config section — `min_functional: 25`, `min_non_functional: 12`, `min_metrics: 5`,
  `min_nfr_categories: 8`, `enforce_targets: false` — declared in `src/ba_agent/config.py`, written to `config.yaml`,
  and covered by the config-drift test.
  *Verify: the drift test passes, which means every new field is present in `config.yaml`.*
- [ ] 3.2 New lint codes in `src/ba_agent/spec.py` alongside `too_few_requirements` (`spec.py:2763`): a shortfall per
  numbered kind, an NFR-category shortfall naming the uncovered categories, and an incomplete metric row naming the
  missing baseline/target/owner/cadence fields.
  *Verify: offline re-assembly of a saved state (`assemble_spec`) with a scratch ledger shows the new findings and the
  old findings unchanged; severity follows `enforce_targets` in both settings.*
- [ ] 3.3 `deterministic_gaps` (`spec.py:3193`) gains the same floors so an unmet category becomes an OPEN item and a
  candidate question, not only a finding.
  *Verify: a unit test asserts a named uncovered category appears in both the gap list and the queued questions.*
- [ ] 3.4 Section-repair hint carries the uncovered category name through `extra_instructions` (`workflow.py:719`).
  *Verify: a test captures the hint string for a section whose register is missing a category.*

## 4. Evidence-based closure and the category checklist

- [ ] 4.1 Closure checks the ledger: a subject with no new rows attributed to its question stays `pending` with
  `notes = "open gap: N answers, no ledger row"` instead of being set `done` at `workflow.py:578`.
  *Verify: a unit test over a scripted exchange (answer yields no rows) asserts the subject is not closed and the
  marker is present; a second scripted exchange (answer yields a row with `source_q`) asserts it closes.*
- [ ] 4.2 The open-gap list reaches `metadata.json` next to `claim_provenance` (`spec.py:3224`).
  *Verify: an offline re-assembly of a run bundle shows the key and its counts.*
- [ ] 4.3 `scripts/nfr_categories.py` extracts the numbered reference categories from the pinned corpus PDF text and
  writes `corpus/nfr_categories.yaml`, refusing to write when it finds fewer categories than the sources contain.
  *Verify: run it, print the category names and count — the design's claim is at least 11 categories ending in Data
  Management; if the count is lower, stop and report the sources rather than hand-writing the file.*
- [ ] 4.4 `corpus/manifest.json` gains a `checklists` key naming that file; `KnowledgeService.corpus_block_reason()`
  (`knowledge.py:779`) reports a missing checklist. The checklist is not indexed as a document.
  *Verify: the pinned-corpus tests still report 21 documents / 594 chunks, and a tamper test (checklist renamed) makes
  the precondition refuse.*
- [ ] 4.5 Gap-round candidate questions come from the checklist and the corpus question sets minus
  `previous_questions` (`roles/interview.py:102`).
  *Verify: a unit test asserts the candidates name two uncovered categories and contain no duplicate of a question
  already asked.*

## 5. Provenance becomes real

- [ ] 5.1 The triage item schema gains `origin: Literal["said", "confirmed", "standard"] = "said"`, and
  `LedgerItem.provenance` is written from it — the field exists at `schemas.py:731` and is read at `spec.py:1237`,
  `spec.py:1239` and `spec.py:3174` but assigned nowhere.
  *Verify: `grep -rn "provenance=" src/ba_agent/` is no longer empty, and a test shows a convention-derived row lands
  as `standard`/`confirmed` while a stakeholder's own words land as `said`.*
- [ ] 5.2 `claim_provenance`'s census is asserted to be non-trivial on a live run (not all `"said"`).
  *Verify: reported in `docs/baseline/09-elicitation-and-coverage.json`; a run where every row is `"said"` is reported
  as a failure of this task, not as a pass.*

## 6. Gate, live proof, record

- [ ] 6.1 Full gate: `ruff check`, `ruff format --check`, `mypy src`, `openspec validate --all --strict`,
  `python scripts/doc_link_check.py`, `pytest -q`.
  *Verify: each command's exit code 0 and the pytest count recorded, with the deselected ONNX test named.*
- [ ] 6.2 Plumbing check with `--tiny` before spending model time, then ≥2 live `serve` runs for each of `c1`
  (corpus on, `enforce_targets: false`), `c2` (corpus on, `enforce_targets: true`) and `c3` (corpus off).
  *Verify: every arm's session id, `metrics["corpus"]` and `REPO_OUTPUT_EXISTS=True` printed; the `--tiny` run labelled
  plumbing-only and excluded from the table; `c3`'s register ids compared against `c1`'s.*
- [ ] 6.3 Write `docs/baseline/09-elicitation-and-coverage.md` + `.json`: the four-arm table, the exclusive-term
  citation rate, the falsification result, and an explicit verdict on whether the claim held. A negative result is
  written as a negative result.
  *Verify: every path the document cites resolves (the doc-link gate test), and the verdict states the measured delta,
  not an intention.*
- [ ] 6.4 Decide from the measurement: promote the deltas into `openspec/specs/`, commit, and archive the change only
  if 6.2/6.3 were run; if a task is left open deliberately, annotate it with a dated Status note as phase 2's task 1.4
  does.
  *Verify: `openspec archive` exit code, the archive slug, and `openspec validate --all --strict` afterwards.*
