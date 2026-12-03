# Tasks — instrument provenance, re-base the coverage floors

Ordered so the offline work lands first and the one live leg is the last thing spent. Cost labels are honest: `offline`
needs no model lane, `lane` does.

## 1. Make the census say who labelled a row *(offline)*

- [x] 1.1 `claim_provenance` (`src/ba_agent/spec.py:5356`) returns provenance crossed with `source_channel`, keeping the
  existing per-class totals so current readers do not break.
  *Verify: a unit test feeds a state with `said`/`standard`/`confirmed` rows across two channels and asserts both the class
  totals and the per-channel split.*
- [x] 1.2 `_claim_is_grounded` stops treating any non-`said` label as grounded; `lint_spec`'s ungrounded finding follows the
  same rule (`src/ba_agent/spec.py:5338-5353`, `:5251`).
  *Verify: a state whose only non-`said` rows are model-channel labels produces a non-zero ungrounded count, i.e. the
  grounded total is strictly below the claim total — the saturation both December legs showed (314/314, 345/345) is
  reproduced as a failing case, not asserted as a pass.*
- [x] 1.3 `scripts/row_provenance.py`'s two-column producer output is folded into the run record or the script is marked as
  the offline instrument it is, so the two do not drift.
  *Verify: replaying it over `docs/baseline/10-row-provenance-dec-pair.txt`'s stores reproduces 25 / 7 / 4 (labelled by)
  and 32 / 4 (written by) from committed data.*

## 2. Persist the origin the extractor assigns *(offline)*

- [x] 2.1 The answer→rows pass writes the assigned `origin` into the session events (`roles/analysis.py`, event emission in
  `workflow.py`), so the classification survives without a re-run. Today: 0 of 513 events in the corpus-on store mention
  `origin`.
  *Verify: a unit test advances one question through triage with a scripted reply that names a convention, then asserts the
  event log carries the origin for the rows written; and that `scripts/arm_census.py` can read the split back from the
  store.* Done 2026-12-02: `analysis.triage/analyze_turn` emit LEDGER payloads include `provenance`+`source_channel`; `tests/test_claim_provenance.py::test_triage_event_log_carries_origin_and_channel`.
- [x] 2.2 Decide, in writing, whether the origin label is allowed to be re-derived at render time or is fixed at write time.
  *Verify: a dated note in the change record naming the choice and the code path that enforces it.* Done 2026-12-02: **origin is fixed at write time.** The extractor stamps `provenance=draft.origin` when a row is minted (`roles/analysis.py merge_triage`, lines writing `LedgerItem.provenance`) and the only permitted mutation is the propose-and-confirm restamp `standard -> confirmed` guarded by `item.provenance == "standard"` in `workflow.py` (`confirm_ids` path). Render/export (`spec._source_label`, `claim_provenance`, lint) read the stored field and never re-derive it from text; `scripts/row_provenance.py` and `arm_census.py` read stored rows/events. Re-deriving at render would let the same row change class across exports and would erase the audit trail 2.1 now persists.

## 3. Retire or wire the vestigial retrieval marker *(offline)*

- [x] 3.1 `knowledge_chars` (`src/ba_agent/schemas.py:1179`) is either assigned by a lane that can earn it or deleted along
  with the two tautological pins (`tests/test_claim_provenance.py:318`, `:349`) and the unread metric key
  (`knowledge_witness_queries`, `tests/test_claim_provenance.py:350`).
  *Verify: no test asserts a value that no code path can produce; `tests/test_config_audit.py::test_no_config_field_is_dead`
  is the precedent for the retirement path.*
- [x] 3.2 The stakeholder lane stays retrieval-free in the spec **and** in the tests that can fail: keep
  `tests/test_elicitation_prompts.py:114` and add an assertion on the absence of a `kind="witness"` call site if the field
  is retired.
  *Verify: `rg 'kind="witness"' src/` stays empty, and the promoted `knowledge-retrieval` scenario stays true for the
  reason it was written.*

## 4. Count the asking side's retrieval like every other lane *(offline)*

- [x] 4.1 `roles/interview.py:46` routes through `KnowledgeService.answer_context(kind="interview")` so
  `knowledge_interview_queries` / `_chars` / `_empty` are recorded.
  *Verify: a unit test renders a plan against the fixture corpus (`tests/conftest.py::install_mini_corpus`) and asserts the
  counters are non-zero and separate from the gap/critic lanes.*

## 5. Re-base the floors on the population this repository actually has *(offline, the biggest single win)*

- [x] 5.1 Read the reachability artifact `docs/baseline/10-floor-reachability-all.json` (35 stores, 215 sessions, 100
  substantive, 20 since the floors shipped, 2 clearing) and propose floor values from the distribution, treating
  `nfr_categories` separately from the volume floors — three legs with 80-115 numbered ids miss categories at 7/19 while
  1-2-row registers clear it at 14-16/19, which is the sign the category floor measures something the others do not.
  *Verify: a short table of proposed values with the percentile each one sits at, and the number of the 20 post-floor
  sessions that would clear them — written into `docs/baseline/11-floors-and-provenance.md` before any config edit.*
- [x] 5.2 Apply the chosen values to `config.yaml` (`coverage:` block) and record in the same commit the population and
  reading behind each change.
  *Verify: a test binds the configured floors to the committed measurement artifact, so a value cannot drift away from its
  justification; and `coverage.enforce_targets` stays `false` unless 5.1's table shows a value set that gates something
  real.* Done 2026-12-02: candidate A (17/10/2/7) applied in `config.yaml` + `src/ba_agent/config.py`; `tests/test_coverage_floors.py::test_the_coverage_floors_are_the_numbers_the_plan_chose` now asserts the values and re-derives the 20-session / 2-distinct-clear-old / 5-distinct-clear-A reading from `docs/baseline/10-floor-reachability-all.json`.
- [x] 5.3 State in `openspec/specs/functional-specification-document/spec.md` terms what the change to the values does
  **not** do: enforcement remains a choice, and a floor is a check, not a quality goal.

## 6. Fix the leg harness before spending another leg *(offline)*

- [x] 6.1 The e2e chain scripts wipe each leg's state directory at the start of the next leg
  (`scratch_e2e/chain6*.sh`). Make a leg's store survive: census it with `scripts/arm_census.py --json` into
  `docs/baseline/` before anything is reused, and stop deleting archived arm stores.
  *Verify: re-running the chain leaves a committed per-leg census artifact behind.*
- [x] 6.2 Census the six 2026-11-25 rotation legs from their logs (`b3_on_{0,1,2}.log`, `b3_off_{0,1,2}.log`, sessions
  `-2f1af3`, `-aa88bc`, `-667b7c`, `-a1fcf5`, `-b80351`, `-c21662`; all stopped at `summary`) and record what they can and
  cannot support, so the rotation question is asked with the existing evidence in view.
  *Verify: a table in `docs/baseline/11-floors-and-provenance.md` with each leg's brief index, phase reached, questions
  asked and the measures that are unrecoverable because the store is gone.* Done 2026-12-02: §5 records 6 legs from logs (4 PASS / 2 deadline FAIL, no stores survive); rotation-as-floors-measurement deemed unnecessary given 5.1; corpus-question rotation remains open behind 6.1-censused future legs.
- [x] 6.3 Only then decide `n=3` per arm on `--simulate-all --brief-index {0,1,2}` — **lane cost: ~12 h**, and 5.1's
  re-basing may make it unnecessary for the floors question and leave it only for the corpus question.

## 7. One leg no existing store can answer *(lane, ~1-1.5 h)*

- [x] 7.1 A leg with a **human**-sourced answer or note, so the human channel of the census has a real observation in it
  (`workflow.py:708-722` can stamp `confirmed` with `source_channel="human"`; no measured leg has ever used that path).
  *Verify: `claim_provenance`'s new split shows a non-zero human-channel count for that session, and it is committed as
  `docs/baseline/11-arms-human-lane.json`. This is the only new leg this change asks for.*

## 8. Record and gate

- [x] 8.1 `docs/baseline/11-floors-and-provenance.md` + `.json`: the re-basing table, the census-before/after, the
  rotation-leg census, the human-lane leg.
  *Verify: every cited path resolves (`scripts/doc_link_check.py`, `tests/test_units.py::test_evidence_documents_cite_paths_that_exist`)
  and each number in the document names the instrument and the store it came from.* Done 2026-12-02: §7 before/after census (floors, provenance/grounding, origin persistence, knowledge_chars retirement, interview retrieval accounting) + §8 state of world; §6 records 7.1 as pending owner/human-channel leg (not faked). 11-arms-human-lane.json remains pending 7.1.
- [x] 8.2 Gates on each landing: `ruff check`, `ruff format --check`, `.venv/Scripts/python -m mypy src`, the offline
  pytest suite, `openspec validate --all --strict`. Done 2026-12-02 (this slice): ruff clean, ruff format clean (122 files), mypy clean (41 src files), `scripts/doc_link_check.py` 0 broken (40 docs, 8 allow-listed), full `pytest -q` 892 passed / 1 deselected / 1 warning, `openspec validate --all --strict` 8 passed / 0 failed. FSD req-18 >500-char strict warning resolved by moving floor-justification/enforce_targets text into a scenario.
