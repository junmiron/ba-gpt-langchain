# 11 — Floor re-basing and provenance-instrument baseline

Covers `openspec/changes/instrument-provenance-and-rebase-coverage-floors/`: task 5.1 (this file, the floor proposal),
and placeholders for 6.2 and 8.1 that later tasks fill in place. Everything here is derived from stores already on disk;
no new model leg was run to write it.

## §1. Population and instrument (5.1 input)

Instrument: `scripts/floor_reachability.py --json docs/baseline/10-floor-reachability-all.json $(all ba_agent.db outside .venv)`,
run 2026-12-02 over **35 stores / 215 sessions**. The artifact is committed at `docs/baseline/10-floor-reachability-all.json`.

- **Substantive** sessions (≥ 1 register row in any of FR/NFR/KPI/categories): **100** of 215.
- **Post-floor** substantive sessions (recorded on or after 2026-11-24, when the coverage floors shipped): **20**.
- **Clearing all four floors as currently configured** (FR≥25, NFR≥12, KPI≥5, cats≥8/19, `enforce_targets: false`):
  **3 records / 2 distinct sessions** — `ba-20261201-170611-f4d40c` (36/60/77, 12/19, the Dec-1 corpus-on leg; its
  `deliver` record in `scratch_e2e/diagram_split/rerender_fixed/ba_agent.db` is the same session re-loaded for a re-render,
  not a second clearing leg) and `ba-20261130-203440-1f8f3c` (123/99/117, 9/19, the 2026-11-30 oracle deliverable leg on a
  971-char brief — never in this change's evidence until the 2026-12-02 replay).
- **Finished (`phase: done`) since the floors shipped:** 11 sessions; the 2 clearing sessions above are the only clears among
  them, so `enforce_targets: true` at today's values would have blocked **9 of 11 finished legs**.

This section reproduces the §5.14 reading in `docs/baseline/10-coverage-floors-and-grounded-questions.md`; that document
remains the narrative source, this one is the re-basing working paper.

## §2. Distribution over the 20 post-floor substantive sessions

Values are the counts `floor_reachability.py` replays from each session's `state_json` (`spec.coverage_counts` / the
`nfr_category_census` path). Percentiles below are linear-interpolated over the 20 ordered values.

| floor | current | min | p25 | p50 (median) | p75 | max | under current floor | clear current floor |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `functional` | 25 | 1 | 7.25 | 17.0 | 36.0 | 123 | 14/20 | 6/20 |
| `non_functional` | 12 | 0 | 1.5 | 9.5 | 56.25 | 106 | 12/20 | 8/20 |
| `metrics` | 5 | 0 | 0.75 | 2.0 | 19.25 | 117 | 13/20 | 7/20 |
| `nfr_categories` (of 19) | 8 | 2 | 7.0 | 8.0 | 12.0 | 16 | 8/20 | 12/20 |

Raw distributions (value: count): `functional` {1:1,2:1,4:1,5:2,8:2,10:1,16:1,17:2,20:1,21:1,22:1,36:2,80:1,83:1,115:1,123:1};
`non_functional` {0:5,2:1,5:1,7:1,8:1,9:1,10:1,11:1,12:1,14:1,55:1,60:2,92:1,99:1,106:1};
`metrics` {0:5,1:2,2:5,4:1,6:1,18:1,23:1,77:2,101:1,117:1};
`nfr_categories` {2:1,3:1,4:2,7:4,8:3,9:2,11:1,12:2,14:2,15:1,16:1}.

**The category floor is not a volume floor.** Three legs with 80-115 numbered ids miss *only* `nfr_categories` at 7/19
(`ba-20261127-100910-1744d3` 115/92/23/7, `ba-20261127-184925-8978b1` 83/106/18/7, `ba-20261201-235432-30530a`
80/55/101/7). Two near-empty registers clear categories and nothing else (`ba-20261127-170103-004a03` 1/0/0/16,
`ba-20261127-064608-690046` 2/0/0/14). A volume floor can be passed by padding; a category floor cannot, and 1-2-row
registers already pass it — so the two kinds of floor measure different failures and must not be re-based with the same
percentile rule.

## §3. Candidate floor sets and how many of the 20 clear them

"Clear" means every kind ≥ its floor. Counts below are **records** in the 20-session population; the distinct-session count
is given in parentheses where a re-render duplicate is present (`ba-20261201-170611-f4d40c` appears twice, once as `done`,
once as `deliver` in the re-render store — it is one clearing session).

| candidate | FR | NFR | KPI | cats | clears (records / distinct) | percentile reading | what it gates |
|---|---:|---:|---:|---:|---:|---|---|
| **current** | 25 | 12 | 5 | 8 | **3 / 2** | FR≈p62, NFR≈p60, KPI≈p65, cat=p50 | blocks 9 of 11 finished legs; reachable but not a quality gate |
| **A — median-volume, keep category at 7** | 17 | 10 | 2 | 7 | **6 / 5** | FR≈p50, NFR≈p52, KPI=p50, cat=p25 | the smallest re-base that keeps category as a breadth gate while letting the volume floors sit at the population median |
| **B — balanced, category at 7** | 15 | 8 | 2 | 7 | **8 / 7** | FR≈p45, NFR≈p40, KPI=p50, cat=p25 | admits two more thin-but-finished legs; cheaper on volume, same breadth bar |
| **C — p25 floor** | 10 | 3 | 1 | 6 | **11 / 10** | ≈p25 on each | a "not-empty" floor; would pass registers that are obviously under-specified |

Sessions clearing **A (17/10/2/7, 5 distinct)**: `ba-20261127-100910-1744d3` (115/92/23/7, done), `ba-20261127-184925-8978b1`
(83/106/18/7, done), `ba-20261201-170611-f4d40c` (36/60/77/12, done; + deliver duplicate), `ba-20261201-235432-30530a`
(80/55/101/7, done, corpus-off), `ba-20261130-203440-1f8f3c` (123/99/117/9, done). The set is exactly the large-register
legs — it excludes the 1-2-row registers that happen to touch many categories, which is the failure mode C would admit.

Sessions clearing **B but not A** (the two B adds): `ba-20261127-013117-d755d4` (16/10/2/7, done) and `ba-20261125-024434-3f7517`
(22/8/2/14, review). One is a genuine near-miss on FR; the other is a review-phase leg with low NFR — B admits review-phase
noise that A filters.

## §4. Proposal (5.1 output) — no config edit yet

**Proposed re-base: candidate A — `functional: 17, non_functional: 10, metrics: 2, nfr_categories: 7`.** `enforce_targets`
stays **`false`**.

Why A, and not the others:

- **It puts each volume floor at the observed median of the 20-session post-floor population** (FR p50=17, NFR p50≈9.5→10,
  KPI p50=2). A median floor is a statement about where this product's finished legs actually land today, not a target
  borrowed from a reference deliverable. The current values sit above p60 on the volume axes, which is why they block 9/11
  finished legs.
- **It keeps `nfr_categories` at 7, one step below current, and treats it as a breadth gate.** Dropping to 6 (candidate C)
  would let through registers whose only virtue is touching categories; keeping at 8 keeps the "1 of 10 → 2 of 20" blocker
  that triggered this work. 7 is p25 on the category axis but it is the value that separates "large register, narrow
  coverage" (the 7/19 misses: 115-id, 83-id, 80-id legs) from "large register, broad coverage" — i.e. it is doing the job
  a category floor is for.
- **It gates 5 of 20 distinct substantive sessions (4 of 11 finished) rather than 2 of 20 or 10 of 20.** That's a real bar
  that most unfinished/thin legs miss and that large finished legs clear — which is the point of a warning floor. A floor
  that 2 sessions clear is a novelty; a floor that 10 clear is decoration.
- **It does not re-classify the December corpus-off twin as "passing".** `ba-20261201-235432-30530a` clears A (80/55/101/7)
  — it has volume and exactly the category floor. That is honest: its problem is category breadth, not emptiness, and a
  breadth floor at 7 names that correctly where a volume floor would have missed it.

**What this proposal does not do.** It does not flip `enforce_targets`. It does not claim A is the right long-term floor —
it claims A is the floor set justified by the 20-session population this repo has **today**, and task 5.2 must record that
population in the same commit that edits `config.yaml`. It does not settle 6.3/6.5: those legs are about the corpus
question, not the floor question.

**Decision needed before 5.2 applies anything:** confirm A (17/10/2/7) as the re-base, or pick B/C with a one-line reason.
The recommendation is A. `enforce_targets` remains `false` under any of these.

## §5. Rotation-leg census (6.2)

Source: `scratch_e2e/b3_chain.log`, `scratch_e2e/b3_on_{0,1,2}.log`, `scratch_e2e/b3_off_{0,1,2}.log` (read 2026-12-02).
The chain script wiped each leg's live state dir; no `ba_agent.db` / bundle survives for these six legs, so register counts,
claim provenance, coverage, lint, and retrieval measures are **unrecoverable from stores**. What survives is the phase
timeline, the outcome, and the session id logged by the harness.

| leg | session | brief | outcome | rc | last phase reached | phases logged | recoverable from logs | unrecoverable (store wiped) |
|---|---|---:|---|---:|---|---:|---|---|
| `b3_on_0` | `ba-20261125-123200-2f1af3` | 0 | PASS, full pipeline reached done | 0 | `done` | 31 | session id, phase timeline, PASS marker, 71430-char spec, appendix=True, sections=16 | questions asked, FR/NFR/KPI/category counts, claim_provenance split, lint/gap, retrieval/corpus counters, wall-time breakdown |
| `b3_on_1` | `ba-20261125-134445-aa88bc` | 1 | PASS, full pipeline reached done | 0 | `done` | 25 | session id, phase timeline, PASS marker, 57354-char spec, appendix=True, sections=16 | same as above |
| `b3_on_2` | `ba-20261125-144356-667b7c` | 2 | FAIL, deadline (75 min) | 1 | `review` (running) | 25 | session id, phase timeline through review, deadline failure | same as above; no finished bundle |
| `b3_off_0` | `ba-20261125-155842-a1fcf5` | 0 | FAIL, deadline (75 min) | 1 | `draft` (running) | 38 | session id, phase timeline through draft, deadline failure | same as above; no finished bundle |
| `b3_off_1` | `ba-20261125-171346-b80351` | 1 | PASS, full pipeline reached done | 0 | `done` | 29 | session id, phase timeline, PASS marker, 62657-char spec, appendix=True, sections=16 | same as above |
| `b3_off_2` | `ba-20261125-182310-c21662` | 2 | PASS, full pipeline reached done | 0 | `done` | 29 | session id, phase timeline, PASS marker, 59850-char spec, appendix=True, sections=16 | same as above |

**What this can support.** The rotation harness ran all six brief slots and produced 4/6 completed deliverables (2/3 on, 2/3 off).
The two failures are deadline exits at different phases (`draft` off-0, `review` on-2), so the failure mode is not arm-specific.
The logs prove the rotation question was exercised, not answered: without stores there is no per-arm count/provenance/corpus
comparison, so 6.2 records the evidence gap rather than inventing a measurement.

**What this cannot support.** Any claim about FR/NFR/KPI/category floors, claim-provenance split, retrieval counters, or
corpus-vs-no-corpus effect for these six legs. Those measures require the wiped `state/ba_agent.db` per leg. Task 6.1 is the
harness fix that prevents this loss on future rotation legs (census to `docs/baseline/` before reuse; archive, don't delete,
state dirs).

**Decision (6.3, floors question):** 5.1's re-basing already has a 20-session post-floor population and a defensible A
candidate; re-running the 3×2 rotation as a *floors* measurement is unnecessary. The rotation remains open only as a
corpus/effect question, and it is cheaper to answer that by censusing future legs with 6.1 in place than by replaying the
wiped 2026-11-25 set.

## §6. Human-lane leg (7.1) — *still open after the 2026-12-02 final leg; needs a human-typed note*

The 2026-12-02 final oracle leg (`ba-20261202-151233-5693eb`, `scratch_e2e/final_oracle_review_20261202/`, bundle
`scratch_e2e/live_leg_bundle_ba-20261202-151233-5693eb/`) ran with `--simulate-all`, so all 21 answers are
`source_channel="simulated"`. Its census (`docs/baseline/11-arms-final-oracle-dec2.json`,
`docs/baseline/11-row-provenance-final-oracle-dec2.txt`) does show **2 human-channel claim rows** — DECISION-117/118,
subject `chat` — but they were minted by the **harness's scripted post-delivery chat probe**, whose *content* was
model-authored (the chat agent called `add_ledger_note`, which defaults to the human channel — the channel records
who *typed* the chat lane, and the probe typed on a script's behalf). That is not the human attestation 7.1 asks
for, and the census says so honestly rather than booking it: `row_provenance`'s human-lane line stays 0. 7.1 closes
when a human types a note/answer into the session's chat lane and the re-census (`docs/baseline/11-arms-human-lane.json`)
shows a human-channel row whose content is that person's. **Not faked offline.**

## §7. Before/after census (8.1, offline slices landed 2026-12-02)

### Floors (5.1-5.3, committed `4bbf640`)

| floor | before | after (A) | p-reading (20 post-floor substantive, `10-floor-reachability-all.json`) |
|---|---:|---:|---|
| `functional` | 25 | 17 | p50=17 |
| `non_functional` | 12 | 10 | p50≈9.5→10 |
| `metrics` | 5 | 2 | p50=2 |
| `nfr_categories` (of 19) | 8 | 7 | p25=7, kept as breadth gate |
| `enforce_targets` | false | false | enforcement remains separate choice (FSD spec clarified) |

Effect on the 20-session post-floor substantive population: old floors cleared **3 records / 2 distinct sessions**;
candidate A clears **6 records / 5 distinct sessions** (`ba-20261124-174452-1744d3`, `ba-20261125-191335-8978b1`,
`ba-20261130-203440-1f8f3c`, `ba-20261201-170611-f4d40c`, `ba-20261201-235432-30530a`), per measurement-backed
`tests/test_coverage_floors.py`. Justification: `docs/baseline/11-floors-and-provenance.md` §2-§4 and
`docs/baseline/10-floor-reachability-all.json`.

### Provenance census / grounding (A1, committed `c96d793`)

Before: `claim_provenance` returned class totals only; `_claim_is_grounded` treated any non-`said` row as grounded, so
model-labelled rows saturated grounded counts (Dec pair both legs 314/314, 345/345 under old rule; §5.9/§5.13c context).

After: `claim_provenance` (`src/ba_agent/spec.py`) returns `claims_by_provenance`, `claims_by_provenance_channel`,
`claims_dominant_channel`, `claims_self_labelled`. `_claim_is_grounded` grounds `said` by `source_q` or human/brief/chat/
summary-review source channel; grounds non-`said` only when `source_channel` is human/transcript; model/simulated/engine
self-labels are **not** grounded. `lint_spec` ungrounded message updated. Regression guard: saturation reproduced as
failing case in `tests/test_claim_provenance.py`.

Dec pair re-census via `scripts/row_provenance.py` (offline, A1/A3 instrument; stores `scratch_e2e/arms/c3-oracle-dec1/ba_agent.db`,
`scratch_e2e/arms/c1-oracle-dec1/ba_agent.db`): claim-kinds labelled-by **answer triage (extractor)=25, propose-and-confirm
restamp=7, approval-notes lane=4**; written-by **extractor=32, approval-notes=4**. Class×channel: `said brief=10,
said simulated=613, confirmed simulated=8, standard simulated=28, claims_self_labelled=True`.

### Origin persistence (A2, 2026-12-02, working tree)

`roles/analysis.py` triage/turn LEDGER event payloads now include `provenance` and `source_channel` per added row.
Decision (2.2, dated 2026-12-02): **origin fixed at write time**. Minted by `merge_triage` at extraction; only mutation
is `standard -> confirmed` guarded by `item.provenance == "standard"` in `workflow.py` (`confirm_ids`). Render/export/census
read stored field; never re-derived. `tests/test_claim_provenance.py::test_triage_event_log_carries_origin_and_channel`.

### Retrieval-marker retirement (A3, 2026-12-02, working tree)

`QuestionState.knowledge_chars` removed from `src/ba_agent/schemas.py`; `witness_knowledge_chars` removed from
`src/ba_agent/prompt_context.py`, `prompts/triage.md.j2`, `prompts/turn.md.j2`, and workflow triage call. Stakeholder lane
remains retrieval-free (`rg 'kind="witness"' src/` empty) and is pinned by `tests/test_elicitation_prompts.py` and
`tests/test_claim_provenance.py`. This retires an unread/never-assigned marker rather than fabricating a witness lane (D4).

### Ask-side retrieval accounting (A4, 2026-12-02, working tree)

`roles/interview.py` `make_plan`/`next_question` route through `KnowledgeService.answer_context(kind="interview")`, recording
`knowledge_interview_{queries,chars,empty,refused}` separately from gap/critic lanes. Verified by
`tests/test_pinned_corpus.py::test_interview_plan_records_ask_side_retrieval_counters`.

### Live confirmation (final oracle leg 2026-12-02, `ba-20261202-151233-5693eb`, E2E PASS)

`--persona oracle --simulate-all --brief-index 0 --provider strata`, 16:12→17:39 (86 min wall), log
`scratch_e2e/final_oracle_review_20261202/leg.log`, bundle `scratch_e2e/live_leg_bundle_ba-20261202-151233-5693eb/`.

| A3b item | live observation from this leg | instrument |
|---|---|---|
| A1 class×channel census | claims 312: `said` simulated=287/brief=5/human=2(chat-probe), `confirmed` simulated=3, `standard` simulated=15, `claims_self_labelled=True`; 18 ungrounded | `docs/baseline/11-arms-final-oracle-dec2.json`, `docs/baseline/11-row-provenance-final-oracle-dec2.txt` |
| A1 producer split | claim-kinds labelled-by: extractor=14, propose-and-confirm restamp=2, approval-notes lane=2 | `scripts/row_provenance.py` |
| A2 origin in events | LEDGER payloads carry provenance/source_channel; event log has 19 ledger events | `scripts/arm_census.py` (updated offline: `knowledge_chars` retired, now lane counters) |
| A3 retirement | `arm_census.py` still read the deleted `knowledge_chars` and crashed on this store — fixed to `knowledge_*` metric counters; no product code reads the field | `scripts/arm_census.py` |
| A4 interview counters | `knowledge_interview_queries=3, chars=5779, empty=0` recorded live, separate from gaps(2)/critic(4) | same census JSON |
| floors | 79 FR / 28 NFR / 94 KPI / 7 cats → clears re-based 17/10/2/7 (and old 25/12/5/8) | `scripts/floor_reachability.py` → `scratch_e2e/final_oracle_review_20261202/floor.json` |
| oracle honesty | 21/21 answers committed, 0 undecided-shaped; 2 propose-and-confirm questions both accepted | `interview.jsonl` census |
| deliverable QA | `pdf_qa.json` ok (125p, 295/295 requirements, 0 render failures, 4 bands); html lane ok; vision pass on bands 1-3 + sequence figure: no sliced nodes/labels, no clipped words | `pdf_qa.json`, `scratch_e2e/final_oracle_review_20261202/vision/` |
| honest gaps | 4 blockers + 8 warnings open in the document; 123 TBD gap-notes; review budget closed at 3 rounds; sign-off simulated (3 events) | `metadata.json.open_issues`, leg log `sign-off:` |

## §8. State of the world (2026-12-02)

- **Landed/committed:** A1 class×channel+grounding (`c96d793`), A floor re-base 17/10/2/7 (`4bbf640`), A3b change filed (`0d010c5`),
  archives `2026-12-02-ground-interview-questions-and-coverage` and `2026-12-02-add-reviewer-confirmation-session`.
- **Landed:** A2 origin persistence in LEDGER events, A3 `knowledge_chars` retirement, A4 interview ask-side retrieval
  counters, 8.1 baseline record + FSD strict fix — committed as `b2af36e`.
- **Open (owner/lane):** 7.1 human-sourced answer/note — the only thing still missing for this change. The 2026-12-02
  final oracle leg (`ba-20261202-151233-5693eb`, §7 table) exercised every other A3b instrument live and passed
  end-to-end; the one human-channel row pair it shows is a scripted harness chat probe, not a human attestation (§6).
- **No new model lane spent** for A1-A4, 5.1-5.3, 6.1-6.3, 8.1; the 2026-12-02 final leg was run on the owner's explicit
  instruction for the product test, and it doubles as live confirmation of the offline slices.

## §9. §7.3 swimlane attribution — measure-first, then fix (change `machine-review-loop-and-swimlane-attribution`, tasks 1.0/1.1/1.3/1.4, 2026-12-02, zero model lane)

The owner's review of the §7.3 table ("several actors are `Unattributed` or `Duplicate`, doesn't make sense — if the
information exists it should be corrected") was answered with a measurement before any renderer change:
`scripts/swimlane_probe.py` replays the frozen final-leg store read-only and reports which evidence level answers
each derived step.

| precedence level | frozen store (28 derived steps) |
|---|---|
| captured role/system name in the step's own wording | 6 |
| register row tied by a **verified link** at the step's source node | 12 |
| verified link at the step's target node | 6 |
| leading lane phrase matching a captured name | 1 |
| `Unattributed` (honest residue: the virus-scan trio — that system is nowhere in the register) | **3** |

The shipped renderer before the change: role 3 / wording 10 / **unattributed 15**, with the actor literally
`Duplicate` twice and ten actors the regex invented from node wording. The measurement also reversed the design's
assumed link-first order — a link at either endpoint is weaker than the step's own wording (it demoted
"Claims Desk Officer triages claim in portal" to "Claims system") — and design D1 now carries the measured order.
Link verdicts on this store: 36 emitted, 22 register-referencing, **all 22 verified, `unlinked=0`**.

Back-compat (task 1.4): nine archived stores whose diagrams carry no links re-render with the old table shape —
no link footer, precedence falls through (e.g. `live_state_off3` 19 rows / 15 unattributed; `dbg` 3 rows with the
legacy no-vocabulary path keeping the step's own wording as the actor). `test_state_load_compat` stays green.

## §10. §7.4 status model — the record held it all along (tasks 1.2/1.3, 2026-12-02, zero model lane)

Re-read of the owner's 7.4 defect found the design's own context wrong: DECISION-109 is a maintenance-calendar
decision and DECISION-120 is not in the ledger. The frozen store **does** record its lifecycle —
**FACT-453** ("The claim lifecycle has exactly 9 states: Submitted, Intake Validated, Triage Assigned, Claims Desk
Handoff, Under Review, Exception Held, Decision Recorded, Broker Notified, and Closed") and **FACT-454** ("Only 11
transitions are allowed: …"), codified in FR-074/075/076 — all on the `simulated` channel, because that leg was a
simulated interview. §7.4 printed none of it and dumped 18 rows of diagram adjacency under "Canonical Status Model".

After the change (re-render of the same store, read-only): the §7.4 table is the recorded 9×11 model with entered
from / exits to populated, headed **"Status Model (recorded — awaiting human confirmation)"** and footnoted
"quoted from ledger rows FACT-453, FACT-454, recorded through the simulated channel … confirm or replace these rows
to make the model canonical". One comparison finding line records where the figure disagrees with the recorded
model; adjacency is never the table. A run with nothing recorded gets the proposed heading plus an explicit gap
line; a real `stateDiagram` keeps the canonical heading; a human-channel recording renders as today's
"Canonical Status Model". No `awaiting` state is implied by the heading — the completion flow is untouched.

## 11. The re-arm-copy legs — the remediation loop measured on a real store (2026-12-02)

Task 4.2 of `machine-review-loop-and-swimlane-attribution` could not resume the frozen leg store
(`runtime.resume` refuses `done` sessions by design), so the loop was measured on **backup copies**
(`scratch_e2e/rearm_20261202`, `rearm2_20261202`) rewound to the final step; the original
`ba-20261202-151233-5693eb` was copied, never opened for write. Model lane: local strata, `iq3_s` — no fixtures.

Leg A (rewind to FINAL/awaiting=approval, the gate decision replayed): the loop started, found no open lint
blocker and no open gate item, and stopped at **`rounds=0, stop=clean_first_pass`** — zero model calls, zero
§14 listings. That is the honest shape of this store: its four remediable fields were already filled at the
original leg's gate. `machine_rounds=12` was not the limiter and no-progress did not have to fire; both paths
are pinned offline instead (`test_step_cap_stall` cap case, spine `no_progress`). Artifacts re-rendered from the
copy: the §7.3 table ships label 6 / linked_row 12 / linked_row_target 6 / lane_word 1 / **unnamed 3** —
identical to the probe's derivation — and §7.4 ships the **recorded 9-state / 11-transition table** headed
"awaiting human confirmation". No question or answer event followed the `machine_remediation` event.

Leg B (rewind to the start of FINAL, so the final-gate pass itself re-ran on the live lane):
`knowledge_review_queries=1, chars=1193, empty=0, refused=0` — the review-lane retrieval reached the shipped
prompt (`metadata.json` carries the counters, and the gate block now carries
`machine_remediation: {rounds, applied, stop}`). The critic counters stayed **4q/4772c**, untouched by the new
lane, so the pre/post comparison still reads. The gate pass proposed 6 fills; the replayed decision applied them
(idempotent no-ops on an already-filled register) and the remediation loop again reported `clean_first_pass`.

What this does **not** show, stated plainly: a live spin. No real store in the archive still has machine-closable
fields open at the gate, so the loop's fills-land path is carried by the offline spine (2 evidenced fills in the
**published** document, human-class finding §14-listed on the engine channel, `stop=no_progress`), not by these
legs. And the hand-off card (D6) is emitted by the engine and rendered by the web client's pinned
`session/interview_handoff` branch; a fresh full oracle leg to watch it on screen was not run — the owner's
reuse-existing-runs ruling (E3/E4) stands until they ask for one.

Task 4.3 (the A3b 7.1 human-lane note, recorded honestly): the owner rulings that scoped this change —
"all human review loop should be completed before the machine only loops", "ALL!!! the information collected
available including the RAG", the high cap — are genuine human utterances, but they were addressed to the
**operator's chat**, not to a BA session's chat lane. They are cited verbatim in the change's design.md; they are
deliberately **not** booked as `source_channel="human"` ledger rows in any session store, because no session
asked them and inventing that carriage would be the same falsification 7.1 refused. Closing 7.1 needs a human
posting into a live session, not a transcription after the fact.

## 12. Review 24 remediations, and the crafted live spin (2026-12-02)

Both #24 reviewers (implementation-readiness, design-critic; `scratch/goldfish/24-*.md`) returned the same verdict
shape: safe, bounded, park-proof — but the loop **only wakes on lint blockers**, its triage field was inert
telemetry with an over-promising prompt, the gate pass's own `observations` were discarded, and a fill could
overwrite a recorded value. All four landed as code fixes (commit after 89d85a0):

- **Wake on the thin-row class**: `metric_row_incomplete` is a *warning*, so warning-only register thinness now
  wakes the loop too; acknowledged gate blockers no longer do.
- **Empty-fields-only fills (D7 as reconciled)**: a proposed value for a non-empty field becomes a `conflicts`
  record listed for sign-off — never a machine overwrite. Pinned by
  `tests/test_machine_remediation.py::test_a_recorded_value_is_never_machine_overwritten_and_the_clash_is_listed`.
- **Findings listed**: the passes' `observations`, the conflicts, and an honest exhaustion line
  ("Machine remediation ended without closing every finding (cause: …)") all land as engine-channel §14 rows via
  `_list_loop_findings` — an unasked finding is never a discarded return value.
- **Visibility + bounds**: one `machine_remediation_round` session event per round rendered by the web client, and
  `machine_rounds` is now a bounded pydantic field (1..50).

Leg C (`scratch_e2e/rearm4_20261202`, live local lane, no fixtures) — the crafted spin the reviewers required:
KPI-070/KPI-071 owner+cadence blanked on the copy (the pairs the *original* leg's gate had evidenced — the
evidence rides the shipped document and sibling rows), gate register cleared, re-armed at the approval seam.
Measured: round 1 **applied=4** (both pairs re-filled, values equal to the original gate's: "IT service manager",
"weekly in the weekly claims performance report"), round 2 the live pass restated the same pairs → **no progress**
→ stop at round 2 (`no_progress`, never the cap); `knowledge_review_queries=2, chars=2386, empty=0, refused=0`;
12 §14 rows listed (observations + cause line), `awaiting` never set; doc shipped with the fills present.
A first attempt of the same leg (`rearm3_20261202`) shows the honest variance of the local model: the pass saw
the same blanks, *declined* to fill and filed baseline-semantics observations instead — the loop woke, counted
that round as no-progress and stopped at round 1, listing all five observations for sign-off. Same protocol, two
outcomes, both ends correct.

Carrier caveat (both reviews, nit): the re-arm legs used a script emitter, so their session events live in the leg
logs and `metadata.json`, not in the copy's `events` table (that carrier is the server's manager emitter, exercised
by the API tests). §11/§12 numbers read from state + metadata accordingly.


## §13. 7.1 closed 2026-12-03 — the human channel finally has an observation

Leg: `ba-20261203-013347-1471dc` (oracle e2e on the repo-root config store; `E2E RESULT: PASS`, and the
driver's new loop gate recorded `machine loop: rounds=1 applied=5 conflicts=0 stop=green
knowledge_review=2.0q/2386c` — the first fresh leg through the machine-only loop). Census:
`scripts/arm_census.py --arm human-lane --db state/ba_agent.db --json docs/baseline/11-arms-human-lane.json`.

The human sentence is the owner's, typed verbatim in the operator chat and posted through the product's own
human channel: `POST /api/sessions/{id}/chat` → the chat agent recorded **DECISION-099** (`provenance=said`,
`source_channel=human`, `subject=chat`, its own wording) and **FR-067** (requirement, same stamps, agent
paraphrase), then the finished-run edit path (`POST /api/sessions/{id}/ledger/FR-067`) restamped FR-067's body
to the owner's verbatim text (typos preserved) and rebuilt the deliverables. Carrier disclosed: operator chat
-> API chat lane by the agent, never model-authored intent.

`claim_provenance` split for that session, before -> after:
`said: {brief: 6, simulated: 223}` -> `said: {brief: 6, human: 1, simulated: 223}`
(the human claim is DECISION-099; FR-067 is a requirement row, outside `_CLAIM_KINDS`, visible in the ledger
census instead). `claims_by_provenance.said` 229 -> 230. This is the non-zero human-channel count 7.1 asked
for, from a real human and no fixture.

Lane lesson booked: `scripts/e2e_lmstudio.py` resolves config through `get_config()` (repo-root `config.yaml`);
`BA_CONFIG` does not redirect it. The first two attempts (55-min cap) left abandoned sessions
(`ba-20261202-223446-687a3f` clarify, `ba-20261202-233035-543bb2` interview) in the repo store, and the leg
artifacts land under `outputs/`, not the scratch dir. The orphan-row geometry lane ran on this fresh leg's PDF
with its own disclosure line (`truncated at 25 of 30 steps`): §7.3 carries no orphan fragment; one sibling
2-row continuation remains at p56 (§11-class long-cell table, the informational split class, out of that
change's scope).
