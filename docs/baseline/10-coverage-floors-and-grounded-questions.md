# 10 — Coverage floors, the checklist, and the spine that judges them

OpenSpec change `ground-interview-questions-and-coverage`, task **6.4**'s record of what the deterministic layer
measures on real data. The machine-readable twin is committed beside this file:
`docs/baseline/10-coverage-spine.json`, written by `scripts/offline_spine_probe.py` (added with this document). The
live-arm tables — what each arm's interview asked, what its register owns, and whether the provenance census moved —
come from the same script run over each arm's own database, and from `scripts/elicitation_measure.py` over each arm's
bundle; those rows are appended below as the arms land. `docs/baseline/09-elicitation-and-coverage.md` is the
corpus-on/corpus-off pair this change inherits; this document is about the floors and the checklist.

## 1. What was measured, and why no model was needed

The spine is deterministic: given a session's ledger, `lint_spec`, `coverage_shortfalls`, `nfr_category_census` and
`claim_provenance` always answer the same way. So the questions this change asks of the spine —

* does flipping `coverage.enforce_targets` actually change a verdict, or only a label?
* how many checklist categories does a real finished run touch?
* does a provenance label ever reach the rendered document?

— can be answered over finished sessions with zero model calls. `scripts/offline_spine_probe.py` opens the session
database `mode=ro` (the `Store` constructor runs `PRAGMA journal_mode=WAL` and the migration, which is a write, and a
probe must not perturb a live arm), replays `state_json` through `SessionState`, and runs each session twice, once per
setting of the knob.

The substrate is `ba-20261123-124713-5958a0`, the only session in the repo database that finished with a full ledger:
**111 ledger rows**, a 27,466-character document, 24 register rows (FACT 54, RISK 22, OPEN 13, ASSUMPTION 11, FR 7,
DECISION 4). The other 112 sessions in that database are test-suite residue with at most 2 ledger rows each.

## 2. The enforcement knob changes verdicts, not just wording

Same session, same document, `corpus/nfr_categories.yaml` (19 categories) supplied both times; the only difference is
`coverage.enforce_targets` (`config.yaml` ships `false`, floors 25/12/5/8):

| | `enforce_targets: false` (ships today) | `enforce_targets: true` |
|---|---|---|
| blockers | `missing_section` ×2, `drafted_identifiers_invented` | those **plus** `functional_shortfall`, `non_functional_shortfall`, `metrics_shortfall`, `nfr_category_shortfall` |
| the four shortfall findings | warning | blocker |

So a run that reaches sign-off today with this register would be **stopped** by the same numbers with the knob on.
The revert path the design promises ("raise every floor to 0") is the same code path: with floors at 0 there is
nothing to shortfall, and the four findings cannot fire.

What the session actually captured against those floors: functional **7 of 25**, non-functional **0 of 12**, metrics
**0 of 5**. A run this thin is what the change is for — today it ships.

## 3. The category census, on a run that shipped

Of the 19 generated categories (`corpus/nfr_categories.yaml`, sha256-guarded by `corpus/manifest.json` and
deliberately **not** indexed for retrieval), this run touched **3**: Availability, Performance, Security. Sixteen were
untouched — Backup & Recovery, Audit & Logging, Accessibility, Localization and the rest — and nothing in the shipped
document said so, because the census only became a lint (`nfr_category_shortfall`) in this change and only a
**blocker** when the knob is flipped.

## 4. Provenance: the label exists, the runs never used it

`claim_provenance` counts the claim rows the document renders (constraint / assumption / decision / risk). In the one
rich session the census is `{'said': 37, 'confirmed': 0, 'standard': 0}` over 37 claims, and **no** register row in
any shipped document carries a provenance suffix ("agent-proposed, stakeholder confirmed", "standard practice, not
stakeholder-stated") — 0 counted in the 24 FR-/NFR- register rows of that session. Task 5.1 put the `origin` field on
the requirement, risk and constraint drafts and made `triage.md.j2` ask for it on all three, and task 5.2 gave triage
the fact it needs to choose (how much reference material was in front of the answer). The arm census in §5.2 answers
the live half for now, and its answer is a floor rather than a win: 100 claims, all `said`, because the live harness
answers its own questions outside the engine — which is why `said` is the only label that engine is entitled to give.

## 5. Live arms

_Replayed offline, on the arms' own databases (`mode=ro`, no model call), for the sessions recorded there while the
measured arms were still running._ The `tiny` legs are plumbing: they prove the harness end to end and are excluded
from any comparison.

| plumbing leg | code | state as its own database records it | ledger | register | categories touched | shortfall (fn / nfr / metrics) | claims by provenance |
|---|---|---|---|---|---|---|---|
| `ba-20261125-002021-5b631d` (30-min deadline; the driver aborted at review) | before `23846cb` | `phase=review`, `status=idle` | 177 | 16 | 3/19 — Integration, Performance, Capacity | 2/25, 4/12, 0/5 | said 10, confirmed 0, standard 0 |
| `ba-20261125-005755-f5c704` (45-min leg, still running when read) | `23846cb` | `phase=review`, `status=running` | 135 | 18 | 3/19 — Integration, Performance, Capacity | 6/25, 2/12, 1/5 | said 13, confirmed 0, standard 0 |

Read with §2, this says something the unit tests cannot: on runs made by the current code, the four shortfall findings
are the **only** difference between the verdict they ship and the verdict they would ship with enforcement on, and
both legs sit far below the floors (2–6 of 25 functional, 0 of 5 metrics). It also repeats the negative half of §4 on
new data: a run on the code that *can* assign provenance still assigned `said` to every claim it extracted.

_Pending, appended as they land:_ the six measured runs (two each of `c1` corpus-on/enforce-off, `c2`
corpus-on/enforce-on, `c3` corpus-off), each with its session id, `metrics["corpus"]`, whether the bundle exists on
disk, questions asked, owned register rows, and `spec_stats.claims_by_provenance`.

### 5.1 Where a 45-minute arm actually goes

_Replayed offline from one aborted leg's own event log (`mode=ro`), because the arms' wall-time is a measurement in
its own right._ `ba-20261125-002021-5b631d` recorded 36 `step_end` events before its deadline expired. Summing them by
phase:

| phase | wall time |
|---|---|
| review | 1,562.0 s |
| interview | 45.7 s |
| approval | 30.1 s |
| clarify | 18.3 s |
| summary | 0.1 s |

Review was not doing review. Its own event stream repeated `question budget (4) reached` about thirty times against
the same verdict: when the question ceiling refused a blocker, the step rolled `review_rounds` back — correct, a
refused ask is not a round the stakeholder was asked — and returned. Nothing about the document had changed, so the
next pass re-critiqued it to the same result and recorded the same blockers again. The loop was bounded by nothing
except the deadline, and the same run's open-question register had grown to 236 rows, 45 of them exact duplicates,
from a session that asked four questions.

A fake-gateway reproduction (three assertions in `tests/test_review_loop_termination.py`, no network, ~8 s) shows the
same shape with the budget cut to two questions and the round budget raised to fifty: **52 critic calls, 54 warnings,
ten register rows with one duplicate**, against a document no answer could change. Fixed by making the ceiling a
terminal condition — a review pass that asked nothing and recorded nothing new emits
`question ceiling (N) spent with M unresolved blocker(s) already in the register — review is closing` and falls
through to the internal fixes and then to shipping, so the document reaches approval with its blockers in section 10.
The register now has one writer-side guard (`_append_open_question`) instead of four different ones; the site that was
duplicating was the dropped-gap-question loop, which checked the asked questions and never the ledger.

The same instrument over the first leg run on that fix (`ba-20261125-021959-b1286a`, one 25-minute plumbing leg on the
small config, code `428c132`) is the before/after:

| | review wall | review steps | ceiling warnings | register |
|---|---|---|---|---|
| before (`ba-20261125-014357-5e06be`, 45-min leg, code `da5cdbb`) | 912.2 s | 8 | `question budget … reached` ×30 | 34 rows, 100 claims all `said` |
| after (`ba-20261125-021959-b1286a`, 25-min leg, code `428c132`) | 665.0 s | 2 | each of the five warnings exactly once | 20 rows, 35 claims |

The after-leg's whole event log accounts for 1,032.3 s across seven phases — interview 182.5, review 665.0, draft 57.8,
clarify 52.7, diagram 51.8, approval 22.6, summary 0.1 — and it reached `summary`, which the before-leg never did. Its
review said, once each: `question budget (4) reached — 5 blocker(s) recorded as open questions instead of asked`,
`question ceiling (4) spent with 5 unresolved blocker(s) already in the register — review is closing`,
`review round budget (1) reached — 6 unresolved blocker(s) are listed in the deliverable`. The driver still reported
that leg as a deadline failure: its deadline check fired before its next poll, while the bundle for that session id
exists on disk — so a `FAIL` line from this harness is evidence about the harness's polling, and the session's own
event log is evidence about the run.

### 5.2 The witness marker, counted on a live arm

_Three sessions from the `c1` arm (corpus on, 594 chunks), read read-only from each leg's own SQLite with
`scripts/arm_census.py`; the numbers below are also committed as `docs/baseline/10-arms-live.json`._ Two legs ran on
the revision that carries the review-ceiling fix (`428c132`) and one on the revision before it (`da5cdbb`).

| session | code | reached | questions | `knowledge_chars` | claim rows | claims non-`said` | whole ledger |
|---|---|---|---|---|---|---|---|
| `ba-20261125-014357-5e06be` | `da5cdbb` | review, idle | 28 | 0 on all 28 | 77 | 0 | 224 rows, all `said` |
| `ba-20261125-022823-b9282b` | `428c132` | review, waiting | 24 | 0 on all 24 | 94 | 0 | 224 rows, all `said` |
| `ba-20261125-024434-3f7517` | `428c132` | review, waiting | 20 | 0 on all 20 | 37 | 0 | 165 rows, **2 `confirmed`** |

So `claim_provenance`'s census — the one task 5.2 names — is **still 0/208 non-`said` across three live arms**, and by
the wording of that task's own verify clause that is reported as a failure of the task, not a pass. Two facts say why,
and neither is the marker "not firing".

First, the zero marker is structural. The block of retrieved reference conventions is built by the engine's own
simulated-human path (`_simulate_stakeholder_answer`, reached only when `role("human").model` resolves), and every arm
config leaves the human lane to the harness answering over HTTP. The answerer sits outside the engine, so the engine
genuinely does not know what they read, and `said` is the only label it is entitled to give; reconstructing
`confirmed` afterwards by string similarity is what design decision 3 forbids. A **model-backed human lane**
(`roles.human.model` pinned, `answer_source="simulated"`) is therefore the only configuration in which a live run can
put a convention in front of an answer at all; the unit fixtures that assert `knowledge_chars > 0` are the only place
that path is currently exercised.

Second — and this is the part that changes what to fix next — the live runs did move a label, just not where the census
looks. Session `024434` carries two `confirmed` rows, both in the **requirement** register:

```
NON-SAID [requirement/confirmed]: The system shall support variations within broker, adjuster, and manager
  roles with different permissions.
NON-SAID [requirement/confirmed]: … with different audit visibility.
```

They came from an ordinary stakeholder exchange — the interview asked *"Are there any variations within brokers,
adjusters, or managers…"* and the reply confirmed them — so the extractor used the `origin` field for the reason the
field exists, on a human lane, with no marker in sight. But `_CLAIM_KINDS` is `constraint / assumption / decision /
risk`: requirement rows are outside the census, so a run can be simultaneously "2 rows confirmed" and "0 of 37 claims
confirmed". Two of the four censused kinds are also written by code that cannot label at all:
`workflow.py:486` (assumptions from the brief) and `workflow.py:405` (decisions from the summary review) construct
`LedgerItem` with no `provenance=` argument, so 26 of that session's 37 claims were unlabelable by construction.

### 5.3 Where a provenance label can and cannot reach the page

_Replayed offline by labelling two rows of one finished session by hand and re-assembling its document
(`scratch_e2e/prove_suffix_render.py`, no model call)._ The unit tests prove the renderer prints the suffixes for a
labelled row, and the spine probe counts them in every shipped document — always 0. Those two facts leave one
ambiguity open: is the zero the input's fault or the renderer's?

Taking `ba-20261123-124713-5958a0` (111 ledger rows) as it stands gives the control: suffixes `[0, 0]`, claims
`{'said': 37, 'confirmed': 0, 'standard': 0}`. Setting one existing **risk** row to `standard` and one existing
**assumption** row to `confirmed` moves the run record — `claims_by_provenance` becomes
`{'said': 35, 'confirmed': 1, 'standard': 1}` — and moves the document by **nothing**: suffixes still `[0, 0]`.

So the honest boundary is narrower than "provenance is visible in the document". Two tables print it — the requirement
register and the constraints table, both through `_source_label` — and the risk register has no Source column at all
(`| ID | Risk | Impact | Severity |`), as the assumptions list has none either. Risk and assumption rows can therefore
carry a correct label, be counted correctly in `spec_stats.claims_by_provenance`, and still be invisible to a reader of
the page. They are also the two largest claim kinds in the runs that ship (in this session: 22 risks, 11 assumptions,
against 7 FRs). Closing that would mean adding a Source column to those two tables, which changes the generated
document's layout and is the owner's call, not a midnight edit; the delta text itself only requires that rows carry
provenance and that the run record reports the counts, and both hold.

### 5.4 Enforcement does not add a step at the end; it spends the interview

_Replayed offline from the two `c2` legs' own stores (`scripts/arm_census.py`, numbers in
`docs/baseline/10-arms-c2.json`), against the `c1` legs of §5.1 as the control._

`c2` is `c1` with `enforce_targets: true`. Both `c2` legs ended inside **interview** and never reached draft, review or
sign-off:

| session | phase reached | questions | accounted step seconds | ledger | claims |
|---|---|---|---|---|---|
| `ba-20261125-031421-d9788d` | interview, `waiting_user` | 13 | 293.6 (interview only) | 143 | 58, all `said` |
| `ba-20261125-032939-eb1cc6` | interview, `waiting_user` | 8 | 145.7 (interview only) | 88 | 29, all `said` |

That is the expected shape once the floors are wired to the question budget, and it is worth writing down plainly
because it is the opposite of what "enforcement" suggests. The shortfall does not appear as a blocker at sign-off; it
appears as gap questions during elicitation — `coverage_gap_lines` feeds the repair hints, and `max_gap_questions_per_round`
over `max_gap_rounds` against `max_total_questions = 40` means an enforced run on this single-lane model can spend its
whole wall budget asking about coverage. The offline spine probe (§2) already showed enforce-on adds exactly four
shortfall blockers to the verdict; what the arms add is that those four blockers cost real interview time, and at the
current floors (25 functional / 12 non-functional / 5 metrics / 8 categories) they are not repayable inside 45 minutes.
The knob that keeps a run shippable is therefore not only `enforce_targets` but the ratio of floors to question budget,
and that ratio is the thing to change if enforcement is ever turned on for real.

Both `c2` legs are also marked **contaminated** in the ledger, for a harness reason rather than an engine one: the
driver `scripts/e2e_lmstudio.py` is a child of the chain shell, so killing the chain left the driver and its server
holding the arm's SQLite open. A later leg's `rm -rf` then failed with *Device or resource busy*, and twice two legs
wrote the same arm directory simultaneously. Their sessions remain individually identifiable by `created_at` (which is
how the table above can be stated at all), but they are not clean repeats, and the chain that follows them
(`scratch_e2e/chain6f.sh`) sweeps any surviving driver before every leg.

### 5.4c Control validity, re-measured from the arm configs

`diff` of the four arm configs against shipped `config.yaml`, ignoring comments and YAML flow style, returns exactly the
intended treatments and nothing else: `c1` differs only in `state_dir` / `outputs_dir` / `logs_dir`; `c2` differs from
`c1` by one line (`enforce_targets: true`); `c3` by two (`require_corpus: false`, and `corpus_manifest` aimed at a
deliberately absent `corpus/manifest.arm-off.json`, which the leg logs as `pinned corpus not indexed: no corpus manifest
at …`). The interview budgets are identical across all four arms and match the code defaults
(`src/ba_agent/config.py:206-211`), so the single-variable claim in §5.1 holds: the arms differ in the treatment, not in
the question budget. What does vary leg to leg is the wall cap and — for the 04:48-05:30 window — the lane.

### 5.5 No run this project has actually produced would pass the floors

_Replayed offline over every session store on this machine by `scripts/floor_reachability.py --ids`; the per-session
readings are committed as `docs/baseline/10-floor-reachability.json`. No model call._

The question 6.4 has to answer is whether `coverage.enforce_targets` should be promoted to `true`. The answer depends
on a number that had never been written down: how many finished sessions clear the floors as configured
(25 functional / 12 non-functional / 5 metrics / 8 categories)? 119 sessions sit in the shipped store and the three arm
snapshots; 111 of them captured no requirement row at all (aborted stubs, legs stopped in their first minutes), so the
honest denominator is the 8 that captured something:

| session | phase reached | FR | NFR | KPI | categories | floors missed |
|---|---|---|---|---|---|---|
| `ba-20261109-235652-9de2f1` | approval | 36 | 8 | 0 | 4 | NFR, metrics, categories |
| `ba-20261123-124713-5958a0` | **done** | 7 | 0 | 0 | 3 | all four |
| `ba-20261125-014357-5e06be` | review | 17 | 5 | 6 | 9 | FR, NFR |
| `ba-20261125-022823-b9282b` | review | 17 | 9 | 1 | 2 | FR, metrics, categories |
| `ba-20261125-024434-3f7517` | review | 22 | 8 | 2 | 14 | FR, metrics |
| `ba-20261125-031421-d9788d` | interview | 14 | 7 | 1 | 3 | all four |
| `ba-20261125-032939-eb1cc6` | interview | 12 | 6 | 1 | 3 | all four |
| `ba-20261125-032326-8bc8fd` | clarify | 15 | 2 | 6 | 3 | FR, NFR, categories |

**0 of 8 clear the floors, and the one session that ever reached `done` misses all four.** The medians across those
runs are 17 FR / 7 NFR / 1 metrics row / 3 categories, against floors of 25 / 12 / 5 / 8.

**Correction (2026-12-02), and it changes 6.4's argument.** That sentence held for the 119-session store set as of
2026-11-25. The leg preserved in §5.13 — `ba-20261201-170611-f4d40c`, finished end to end — clears all four
(36 / 60 / 77 / 12 of 19, `-> none`), and its corpus-off twin (§5.13b) clears three of four (80 / 55 / 101, categories
7/19), so the refreshed `docs/baseline/10-floor-reachability.json` reads **1 of 10** substantive sessions clearing every
floor, with per-kind misses FR 7/10, NFR 8/10, metrics 6/10, categories 7/10. *(Superseded 2026-12-02 by §5.14: that
denominator is six stores chosen in November; over every store on the machine the figure is **2 distinct clearing sessions
out of 20 substantive sessions recorded since the floors shipped**.)* What does
not change is the shape of the argument: one leg out of nine, on a footing no other session shares, and that leg clears
the floors on row counts its own lint calls 86 near-duplicate pairs (§5.13). Floors 25/12/5/8 are therefore **reachable**,
which retires the "guarantee that every run ends blocked" reading, and they are still not a **quality gate**, because a
volume-heavy run passes them.

Two readings, and they pull in different directions, which is why this is a decision rather than a fix.

* **The conjunction is what blocks, not any single floor.** Per-kind misses: FR 7/8, NFR 8/8, metrics 6/8, categories
  6/8. Each floor is reachable by *some* run — `5e06be` clears metrics, `3f7517` clears categories with 14 — but no run
  clears all four, and relaxing one floor does not admit the population because the runs fail in different places. No
  single-knob tuning (20/10/4/6, 15/8/3/5, 12/5/2/3) let more than 2 of 8 through.
* **The floors are not miscounting the deliverable.** `coverage_counts` counts ledger rows by category and the reader
  sees numbered document rows, so the two could have been different populations — they are not. Distinct numbered ids
  in the re-assembled document against ledger requirement rows: 50/50, 33/33, 33/33, 38/38. The single exception is the
  2026-11-23 `done` session (7 ledger rows, 12 document ids), whose 5 NFR rows were minted inside the drafted section
  without ledger rows behind them — a pre-`mint_id` artifact, so floors applied to an old session under-count what its
  document contains, and never over-count it on a current one.

So the honest verdict on enforcement is: **do not promote it**, and the reason is not that the floors are wrong — it is
that the runs on this lane do not yet reach them. §5.4 showed a 45-minute enforced leg never leaves interview; §5.5b
showed a 75-minute one does get through, spends 83 % of its accounted step time in review, and still never signs off —
so neither the cap nor the floors can be tuned in isolation. Lowering the
floors toward what live runs reach, or raising the question budget and subject count toward what the floors ask for,
are both real options; both change product behaviour for the owner's project, and neither is a midnight edit.

### 5.5b The 75-minute enforced leg does get past interview — and the clock goes to review

_Same instrument, one longer leg: `docs/baseline/10-arms-c2-long.json` (session `ba-20261125-034809-8e177e`, the only
session `scratch_e2e/chain6f.sh` created; the second session in that store, `…034807-eca9a4`, belongs to a leftover
driver from an earlier launcher and is excluded)._

§5.4's 45-minute legs never left interview. With the cap at 75 minutes the same arm reached **review**, so "spends the
whole budget in interview" was an artifact of the cap, not of enforcement:

| accounted step seconds | interview | clarify | approval | summary | review |
|---|---|---|---|---|---|
| 75-min `c2` leg | 277.8 | 129.3 | 79.5 | 0.2 | **2423.3** |

Review is 83 % of the accounted time; the run ended `waiting_user` in review at the deadline (driver exit 1, still no
`Phase.DONE`). 30 questions, 218 ledger rows, 72 claims — all still `said`.

What enforcement actually buys inside interview, from the same store: the warning `x1 gap-round budget (2) exhausted —
5 remaining gap(s) recorded as open questions` says what happened to the generated shortfalls — five of them were parked
as ledger notes instead of asked. All four arm configs carry the shipped budgets (`max_gap_rounds: 2`,
`max_gap_questions_per_round: 5`, `max_total_questions: 40`, identical to `config.yaml` and to the code defaults in
`src/ba_agent/config.py:206-211`), so that parking is shipped behaviour, not an arm artifact. The gap questions that
*were* asked show the mechanism working and mis-targeted at once —
`Which of these quality attributes matter for this system: Backup, Disaster Recovery, Sup…` (eight catalogue categories
in one breath) and `For the metric 'KPI-001': what is the current baseline, the target, who owns it, and how…` (a real
per-metric ask). A single umbrella question cannot satisfy a floor that counts categories per row (§5.5), and these
legs shared the model lane with a leftover driver from 04:48 to 05:30, so their wall-clock columns are contended even
though the accounted seconds are not.

### 5.5c The corpus-off leg reached review, and the register is the same size

_Census `docs/baseline/10-arms-c3-long.json`; requirement counters from `scripts/floor_reachability.py --ids` over the
three live arm stores. The `c3` leg ran 06:01:55 → 06:51:59 (50-minute cap) at rev `5737d7c`, corpus off per §5.4c._

Task 6.2's missing comparison — a corpus-on run and a corpus-off run that both get far enough to have a register worth
counting — finally exists, and it says nothing in the corpus's favour:

| session | arm | corpus | questions | ledger rows | FR | NFR | KPI | categories |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `…014357-5e06be` | c1 | on | 28 | 224 | 17 | 5 | 6 | 9/19 |
| `…022823-b9282b` | c1 | on | 24 | 224 | 17 | 9 | 1 | 2/19 |
| `…024434-3f7517` | c1 | on | 20 | 165 | 22 | 8 | 2 | 14/19 |
| `…034809-8e177e` | c2 | on, floors enforced | 30 | 218 | 20 | 11 | 1 | 8/19 |
| `…050200-15fe4b` | c3 | **off** | 30 | 217 | 21 | 12 | 2 | 4/19 |

The corpus-off leg is not distinguishable from the corpus-on legs on any counter the floors use: 217 ledger rows against
218-224, 21 FR against 17-22, 12 NFR against 5-11, 2 KPI against 1-6. Its one apparently weak number is category spread,
4 of 19, and the corpus-on legs spread 2, 8, 9 and 14 — so 4 sits inside the corpus-on range rather than below it. The
first leg of this pair (`docs/baseline/09-*`, 9 owned rows each side, +1 FR with the corpus) read as noise; at 50 minutes
with 30 questions each, the pair reads as noise again.

What that does and does not support:

* It does **not** support "the pinned corpus adds nothing". One leg per treatment, with the eleven-reply stakeholder of
  §5.6 answering both, measures an effect ceiling of roughly ±3 FR and ±4 NFR rows; a real corpus effect smaller than
  that is invisible here.
* It does mean the corpus is **not** what has been holding the register down. The gap between this project's runs and its
  quality goal (66 FR / 453 rows in `sample_session`) is not explained by retrieval being on or off, and §5.6 explains
  where the ceiling actually sits.
* Neither leg reached `Phase.DONE`, so `scripts/elicitation_measure.py` still has no `metadata.json` and task 6.2's
  owned-register diff is still not computable as specified. The table above is the substitute, built from
  `arm_census.py` and `floor_reachability.py --ids` instead.

### 5.6 What the arms' stakeholder can say is a nine-rule keyword table

_Read from `scripts/e2e_lmstudio.py` and counted over the six live sessions; the gap-question half is
`scripts/gap_question_grounding.py`, listing in `docs/baseline/10-gap-question-grounding.txt`._

Every arm answer was written by the harness, not the engine: `canned_answer()` picks from `ANSWER_RULES` — nine keyword
rules covering actors, volumes, integrations, attachments, status/workflow, security/auth, reports, notifications and
priority/deadline — falling back to one `DEFAULT_ANSWER` deferral paragraph plus a one-line confirm. That is **eleven
things the test stakeholder can ever say**. Measured over the six sessions: 108 answers, 42 distinct strings, 66
repeats, 16 of them the deferral default. Two different gap questions in `…034807-eca9a4` got the identical
actor-groups paragraph, which is why 0 register rows name backup, retention, availability or security there.

This bounds what the arms can measure, in both directions:

* **Not valid as an absolute:** the category floor (8 of 19) is unreachable by construction, because the scripted
  stakeholder cannot state an availability, backup, DR, retention, scalability, legal or usability target at all —
  the majority of the catalogue. §5.5's 0-of-8 is therefore partly a harness property, not only an engine one.
* **Still valid as a comparison:** both arms face the same eleven replies, so corpus-on/off and enforce-on/off
  *differences* remain comparable; and the register shapes (§5.1, §5.5b) describe the engine's behaviour, not the
  stakeholder's.

The part of task 4.5 that the arms *can* judge is the candidate pool, and it does work: of 37 emitted gap questions,
**0** use the verbatim checklist stem (`What has to hold for …`), but **16 name a catalogue category** and **11 name a
category the register still had not touched at the end of the run**. Those totals are one higher than the first run of
this probe reported (31/14/9) because `_mentions` is case-sensitive and the catalogue titles are capitalised — the
haystack now gets lowered the way `nfr_category_census` lowers ledger text, so `Backup` in a question counts as naming
Backup.

The other half of task 4.5's wording is not met. The delta says a gap question "names that category **and cites the
standard it comes from**" (`specs/interview-elicitation/spec.md`). The catalogue's `sources` are document names and page
numbers (`corpus/nfr_categories.yaml`: `NFRs - Catalogue.doc.pdf`, page 3), so the citing half is checkable: 2 of 37 gap
questions mention a source document in their text or rationale, and 2 do both halves. The asking half of that scenario
ships; the citing half does not reach the stakeholder.

### 5.7 Why every claim row reads `said`: two ceilings, neither about the corpus

_Counted from the same stores with `scripts/arm_census.py`; kind split computed against `spec._CLAIM_KINDS`._

365 claim rows across the live arms break down as constraint 78 / assumption 86 / decision 169 / risk 32. `origin` —
the field that becomes `LedgerItem.provenance` — exists on `RequirementDraft`, `RiskDraft` and `ConstraintDraft` only,
so of the four kinds the census counts, **only constraint and risk (110 rows, 30 %) can ever carry a non-`said` label**;
255 rows are `said` by construction, and decisions — the most numerous kind — are not eligible at all.

The eligible 110 read `said` too, and the reason is visible in the same census: `knowledge_chars = 0` on every question
of every arm session (72 in the `c1` legs, 53 in the 75-minute `c2` leg, 7 in `c3`). That field is written by
`workflow._simulate_stakeholder_answer` when it attaches the witness block, and in these arms the harness answered the
questions instead — so the block never existed, and the extractor was never in a position to call anything
`standard`. §5.3's "0 of 208" is therefore two harness artifacts stacked on a schema gap, not a measurement of what a
corpus does to provenance.

The fix is now in the tool rather than in the engine: `scripts/e2e_lmstudio.py --simulate-stakeholder` creates the
session with `model_overrides["human"]` set — the exact condition `_human_model` tests — so the engine answers its own
questions through the witness path and records `knowledge_chars`. Any future provenance comparison has to use it, and
has to report `claims_by_provenance` **per kind**, because a decision-heavy run cannot move the aggregate ratio no
matter what the corpus does.

### 5.8 What one ask buys: naming a category is worth three to four NFR rows' worth of chance

_Counted by `scripts/gap_ask_yield.py`; full listing in `docs/baseline/10-gap-ask-yield.txt`. 146 asks across the six
live sessions. Each ask owns a window that runs from its own question event to the next ask (for the last ask, to that
session's last ledger write); rows are attributed to the window they were written in, not provenanced to the answer.
Windows are short — median 62 s, max 1143 s — so triage follows its answer closely, but an early answer whose triage ran
late can be credited to a later question._

Bucketed by how many of the 19 catalogue categories the question text names:

| bucket | asks | of which gap asks | requirement rows per ask | `NFR-…` rows per ask | asks that bought ≥1 requirement | asks that bought ≥1 NFR row |
| --- | --- | --- | --- | --- | --- | --- |
| names no category | 109 | 21 | 1.40 | 0.17 | 58 % | **14 %** |
| names two or more (umbrella) | 24 | 11 | 1.54 | 0.92 | 62 % | **42 %** |
| names exactly one category | 13 | 5 | 1.85 | 1.00 | 69 % | **62 %** |

Two things follow, and both are about the shape of the question rather than its content:

* An ask that names a category at all multiplies the chance that the window produces a floor-relevant row: 14 % → 42 % →
  62 %. That is the strongest argument in this document for the generated checklist reaching the analyst, and it is a
  measurement rather than a plausibility claim.
* The umbrella form is the weaker half of that. An ask that names seven or eleven categories at once bought fewer NFR
  rows (0.92 per ask, 42 % hit rate) than one that names a single category (1.00, 62 %), and it spent no extra question
  budget doing so. With n=13 single-category asks this is directional, not decisive.

The same probe read at session level is the number that decides where the fault lies:

| session | categories named in some ask | categories the register covers | asked about, never landed |
| --- | --- | --- | --- |
| `c1/…5e06be` | 13 | 9 | 8 |
| `c1/…b9282b` | 4 | 2 | 4 |
| `c1/…3f7517` | 16 | 14 | 3 |
| `c2/…eca9a4` | 14 | 11 | 4 |
| `c2/…8e177e` | 12 | 8 | 4 |
| `c3/…15fe4b` | 16 | 4 | 13 |

Over the six runs that is **75 (session, category) pairs named in a question, 36 of them — 48 % — still uncovered when
the run ended**. The interview is not failing to ask: the corpus-off leg named 16 of the 19 categories and landed 4,
while the best `c1` leg named 16 and landed 14. The loss sits after the question is asked, which is what §5.6 and §5.7
describe, and it is now a rate rather than an impression.

Put the measured yield next to the shipped budgets and the 8-category floor becomes arithmetic, not opinion: 62 % is the
best per-ask conversion observed, the gap-round budget is 2 rounds × 5 questions (`src/ba_agent/config.py:206-207`), and
the 75-minute enforced leg used 6 gap asks and parked 5 gaps when the budget ran out (§5.5b). Ten asks at 62 % is about
six categories from gap rounds — short of eight before anything is counted from the interview's own agenda asks, and the
session had already spent 30 of its 40-question ceiling (`max_total_questions: 40`, same file) by the time review began.
Raising floors without raising the gap budget asks the engine for rows it has no questions left to elicit.

One confound has to stay named: under the nine-rule stakeholder of §5.6, an umbrella question invites an off-topic
canned reply, so part of the umbrella penalty may be the answer rather than the question. The `c4` leg
(`--simulate-stakeholder`, started 06:52:33) is the run that separates question form from answer quality, and §5.9 will
carry it. Scope of the tables in this section: the six canned-stakeholder legs. On the two simulated legs (§5.9, §5.11)
the asked-but-never-landed rate is 2 of 22 category-asks (9 %), not 36 of 75 (48 %).

### 5.9 The leg that finished: a simulated stakeholder, and what finishing actually showed

`c4` is `c1` — corpus indexed, floors warn-only — with one driver change: `--simulate-stakeholder`, which sets
`model_overrides["human"]` so the engine's own simulated-stakeholder path answers the questions instead of the driver's
keyword table. It is the only leg on this tree to reach `Phase.DONE`: session `ba-20261125-055312-5a5926`, exit 0,
`E2E RESULT: PASS — full pipeline reached done`, 06:52:33 → 07:22:04 — **29.5 wall minutes**, against 45–75 minutes for
legs that never left review (§5.4, §5.5b). Accounted step seconds: review 884.0, interview 390.1, clarify 155.4,
deliver 108.1, draft 95.6, diagram 55.6, approval 25.1, done 6.3.

The witness path is real and it fires. `knowledge_chars` is non-zero on **15 of 15 questions**, 1,193 each, 17,895
characters total — against zero on all 30 questions of the 75-minute enforced leg and all 72 of the `c1` legs (§5.7).
**That sentence is dated to this tree, and §5.13c supersedes it:** `da5cdbb` put the marker there, `9b6615b` took it back
out.
Every answer carries `answer_source='simulated'`; the canned table never fired, so §5.6's nine-rule ceiling is off this
leg.

Four things this one run settles, and one it does not.

1. **`Phase.DONE` was never a model or engine limit — it was the harness.** Replacing the scripted answerer removed both
   the answer-quality ceiling and the wait, and the pipeline closed in under half the time of the shortest blocked leg.
2. **Provenance still did not move where the spec asks it to.** `claims by provenance: {'said': 54, 'confirmed': 0,
   'standard': 0}` — with the witness block attached to every question, every claim is still labelled `said`. Widening to
   the register rows the census is blind to (the `requirement` rows `_CLAIM_KINDS` excludes, §5.2), the four live stores
   hold **224 requirement rows: 219 `said`, 5 `confirmed`, 0 `standard`** — and the `confirmed` ones are all on the
   canned-stakeholder legs, none on this witness-path leg. So the extractor does use the field when a stakeholder
   explicitly confirms something, and the origin the spec's fourth requirement asks for — a row that came from a
   retrieved reference standard — has never been emitted on any arm, including the one leg where retrieval actually
   reached the stakeholder. Task 5.2's blocker stands, now with a witness-path experiment behind it. (§5.11 adds a
   fifth store: five stores hold 250 register rows — **244 `said`, 6 `confirmed`, 0 `standard`** — so one `confirmed`
   register row does sit on a simulated-stakeholder leg, and `standard` is still zero across all 1,648 live ledger
   rows.) The probe is
   `scripts/row_provenance.py` (`docs/baseline/10-row-provenance.txt`), and it also fixes the row vocabulary: the live
   stores contain `fact` 479, `requirement` 224, `open_question` 213, `decision` 208, `assumption` 104, `constraint`
   102, `risk` 58 — there is **no separate NFR row kind**, so the `NFR-…` ids the floors count ride on `requirement`
   rows, and `claim_provenance` excludes exactly the kind that carries them.
3. **The category floor can be met with no NFR row at all.** This run covers 8 of 19 categories — the first session on
   the machine to satisfy `nfr_categories ≥ 8` (§5.5 said 0 of 8) — while owning **8 FR / 0 NFR / 0 KPI** ids
   (11 requirement rows: FR 8, INT 3). `nfr_category_census` reads mentions in any non-open-question ledger row, so FR
   prose satisfies the category floor while the non-functional row floor (12) misses completely. The two coverage floors
   are not measuring the same thing, and the cheaper one is gameable by wording.
4. **Elicitation loss fell sharply.** Categories named in some ask vs. covered at the end: **9 asked, 8 covered, 2 never
   landed (22 %)**, and on the second simulated leg `ba-20261125-062529-637cb4` it named 13 and lost **none** — 2 of 22
   category-asks lost (9 %) across the two simulated sessions, against 36 of 75 (48 %) across the six canned-stakeholder
   sessions (§5.8, §5.11). The simulated stakeholder
   is the first intervention that moves that number.

What it does **not** settle: this is one session. Its own gap-ask yields are empty — 15 asks, 4 of them gap asks, 0
requirement rows inside any ask window (median window 34.3 s, because the simulated stakeholder answers immediately) —
so the §5.8 per-ask table cannot be compared across the two answerers yet, and the 8 categories this run covers arrived
outside gap-ask windows (agenda questions, clarify, draft). The bundle's own `metadata.json` still says
`status: running / phase: deliver` after a `done` run, the same stale-metadata bug recorded in
`docs/baseline/09-elicitation-and-coverage.md` §5 — which is why the counters above come from
`scripts/arm_census.py`, `scripts/floor_reachability.py --ids` and `scripts/elicitation_measure.py`
(`docs/baseline/10-elicitation-c4.json`) rather than from the bundle metadata.

`c6` (started 07:37, `scratch_e2e/chain6h.sh`) is the same treatment with the corpus **off** — `c6`'s config differs from
`c3`'s only in its three paths, so `c4` against `c6` is the corpus-on/off comparison run under an unblocked harness,
which is the version of task 6.2's comparison that can actually reach sign-off on both sides.

one session per treatment, and it does not undo §5.8 — it shows which side of the exchange the loss sits on.

### 5.10 The one delta clause that passes outright: no emitted question repeats another

`scripts/duplicate_asks.py` runs the engine's own duplicate guard — `schemas.question_is_duplicate`, the same function
`interview.gap_candidate_questions` uses — pairwise over the emitted questions of every session in these stores: **2,647
pairs, 1,214 of them involving a gap ask, zero duplicates**, with or without the catalogue exemption the guard carries.
The probe prints its positive controls in the same file (`docs/baseline/10-duplicate-asks.txt`): the guard flags the
re-ask quoted in its own docstring, and it flags two checklist asks that differ only by category name when the exemption
is off and not when it is on. So the zero is a measurement, not a dead probe.

This is the second half of the delta's live-check scenario: "a queued question names that category and cites the standard
it comes from **AND** the question is not a duplicate of any question already asked in the session" (§1). The first half
fails — of 37 emitted gap asks only 2 mention a source document at all, and of the 11 that name a category the register
never covered, 9 name it without citing anything. The second half holds everywhere measured. Whatever this change is
missing on live runs, repetition is not it: the anti-repetition machinery already works, and the missing property is the
citation.

### 5.11 The corpus-off leg under an unblocked harness: the direction is not what the change assumes

`c6` is `c3`'s treatment (`require_corpus: false`, manifest pointed at the deliberately absent
`corpus/manifest.arm-off.json`) with `--simulate-stakeholder` added, so it differs from the finished `c4` leg in one
substantive setting. Session `ba-20261125-062529-637cb4` — the id is minted in UTC, so it reads 06:25:29 while
`created_at` is `2026-11-25T06:25:29+00:00` = 07:25:29 local — ran 40 wall minutes (chain6h's cap; chain6g used 50) and
was cut at the deadline with the phase at `draft`. 17 of its 19 questions carry `answer_source='simulated'`. The other
two (ids 18 and 19, `purpose='review'`, `kind='open'`) were **never answered**: `answer` is empty, `answered_at` is
`None`, and `'human'` is only the field's default — the state "waiting for a real person", which §5.7 shows the driver
used to reach. The engine left `review` for `draft` at 07:59:27 with both pending, so they were skipped, not scripted.
What the driver *does* still supply on a simulated leg is the sign-off: `POST /approve` at 07:37:25 in the run log.

**The `knowledge_chars` 2×2, now complete.** Override off + corpus indexed → 0 on every question (all `c1`/`c2`/`c3`
legs, §5.7). Override **on** + corpus indexed → 1,193 chars on every one of 15 questions (`c4`, §5.9). Override **on** +
corpus **not** indexed → **0 on all 19 questions** (`c6`). So §5.7's diagnosis — the missing `model_overrides["human"]` —
was necessary but not sufficient: the witness block is retrieved content, and with nothing indexed there is nothing to
show. `knowledge_chars` is a corpus instrument, not a stakeholder instrument.

| leg | corpus | stakeholder | wall | questions | ledger rows | FR / NFR / KPI ids | categories | floors missed |
|---|---|---|---|---|---|---|---|---|
| `c4` `5a5926` | indexed | simulated | 29.5 min, reached `done` | 15 | 167 | **8 / 0 / 0** | 8 of 19 | functional, non-functional, metrics |
| `c6` `637cb4` | **off** | simulated | 40 min, cut in `draft` | 19 | 260 | **5 / 14 / 2** | **15 of 19** | functional, metrics |

Read plainly: in the only corpus on/off pair this lane has produced **under an unblocked harness**, the corpus-**off** arm
carried more of the reference coverage into the register — 14 `NFR-…` ids against 0, 15 of 19 categories against 8 — and
cleared two of the four floors where the corpus-on arm cleared one. Neither clears all four (`floor_reachability.py`,
0 of 2), and `docs/baseline/10-arms-c6-long.json` holds the census.

Two confounds, stated before any conclusion. `c4` finished at 29.5 minutes and stopped eliciting there (15 questions, 390 s
of interview); `c6` was still eliciting when its 40-minute cap fired (19 questions, 454 s), so the corpus-off arm had more
room to accumulate rows. And n = 1 per side. What the pair *does* support is a negative: nothing about the corpus made
coverage better in the one comparison where the harness was not the binding constraint, and the mechanism the change
betting on — grounded questions producing reference coverage — is not visible in the counters. What it does **not** support
is that retrieval is useless: the dense-retrieval baseline in `docs/baseline/05-*` is untouched by this, and the citation
clause still fails on both sides (§5.10 measured 35 of 37 gap asks citing nothing, on arms that had the corpus indexed).

If the corpus question is to be closed rather than parked, the shape that would answer it is two legs per side at the same
deadline with enough cap to finish, and the cheaper mechanism to test first is whether an indexed corpus makes the
interview **shorter for the same register** — the claim the numbers above are silent on.

### 5.12 The last two scripted acts: the sign-off, and the one brief every leg read

§5.11's comparison — and every earlier leg in this file — had two acts authored by the harness rather than the model. The
answers were fixed first (`--simulate-stakeholder`, §5.9). The second was the sign-off: the driver posted
`POST /approve … {"approved": true}` and the `c6` log shows it returning 200 OK at 07:37:25. So "reached `done`" on that leg
measured the harness agreeing with itself, and `--request-changes-first` scripted a rejection the same way. The third was
input-side: every leg from `c1` to `c6` read the same one-paragraph brief, so each arm was also a measurement of that
paragraph.

Both are now closed in code, and **nothing has been measured with them yet**.

*The sign-off is a model lane.* `roles["approver"]` exists (`config.py`, `config.yaml`) with `model` deliberately unset, and
`workflow._approver_model()` reads only `model_overrides["approver"]` — narrower than `_human_model()`, so `"default"` never
activates it and the shipped invariant in `tests/test_human_lane.py::test_selected_human_model_answers_questions_but_keeps_approval_human`
still holds: the product never approves itself. When a leg does name the lane, `_simulate_sponsor_approval` renders the
approval card (`context.render_summary_markdown`, the same document a sponsor would read), puts it to
`prompts/approver.md.j2` with the brief and the rejection count — no reference-library block, mirroring the ledger rule —
and applies the verdict through `_apply_approval(source=…)`, which now stamps `source: "human" | "simulated"` on the
APPROVAL event so the log says who signed. A lane that fails or answers rubbish emits a WARNING and parks the gate for a
real person rather than faking agreement. `tests/test_simulated_approval.py` pins all of it, including that a sponsor who
keeps refusing burns `interview.max_summary_rejections` (2) and ships **unsigned** — `phase: done` alone would not have
proved that.

*The brief rotates.* `scripts/e2e_lmstudio.py` carries `BRIEFS` (three one-paragraph ideas) and `--brief-index N`;
`--simulate-all` turns on both model lanes, and `--request-changes-first` is now rejected together with
`--simulate-approval` rather than quietly overriding the model's verdict. Each leg logs `brief-index=…` and the brief text,
and ends with a `sign-off: approved=… source=…` line. On a `--simulate-all` leg the only scripted product input is that
paragraph: the driver keeps the ports, the artifact downloads and the deadline, which are plumbing, not evidence.

Two costs worth knowing before the legs run. The three briefs stay in the same family — internal insurance process app, a
REST integration with an existing system, a demand peak, regulated data — because the pinned corpus is an NFR checklist for
exactly that shape; an out-of-family brief would measure topic fit rather than the corpus, and a leg series must name which
index it ran. And a critical sponsor is not free: a `changes` verdict costs a clarify→summary round trip, and `c6` spent
1,463.8 s of its 2,400 s in `review`, so legs that model the sign-off need the 50-minute cap, not 40.

### 5.13 The first leg that clears every floor — and the one instrument that cannot see the witness

_Replayed offline from the leg's own store and bundle; no model call. Artifacts moved out of prunable temp to
`scratch_e2e/arms/c1-oracle-dec1/` (`ba_agent.db` + `-wal` + `-shm`, `ba_agent.log`, the leg's `config.yaml`, and the
whole `outputs/` bundle), which is where the two instruments below were pointed._

`ground-interview-questions-and-coverage` task 6.2 stalled for a week on a precondition no arm met: a run that reaches
sign-off and leaves a `metadata.json` for `scripts/elicitation_measure.py` to read. One exists. It is not an arm leg — it
is the deliverable-lane oracle run of `docs/baseline/17-*` — but it meets the footing 6.5 asked for, so it is recorded here
as evidence rather than re-run.

| what | reading |
|---|---|
| session / verdict | `ba-20261201-170611-f4d40c`, `phase=done status=done`, 24 questions, 888 ledger entries |
| footing | provider `strata`, lane `127.0.0.1:47831/v1` serving `iq3_s`; `--persona oracle` (`persona_hash.txt a09f41beeefee1c7`); `--simulate-all --brief-index 0` (brief 186 chars); cap 210 min, wall **8,421.8 s** (140.4 min), `model_seconds` 7,938.1, calls 72, failures 14 |
| the 6.5 test | `model_overrides: {default: iq3_s, human: iq3_s, approver: iq3_s}` — the sponsor lane signed, so the only scripted product input was the brief paragraph. n=1, brief 0 |
| corpus | `metrics["corpus"]`: `required: True, indexed: 21, chunks: 594, promised_chunks: 594, skipped: 0, failed: 0, blocked: False` |
| owned register | `elicitation_measure.py`: **ids printed 180 = ids owned 180** (FR 36 / NFR 60 / KPI 77 / INT 7); `floor_reachability.py --ids`: 192 ledger rows = 192 document ids, the extra 12 being `DAT` rows. The two agree once `DAT` is counted |
| floors | FR 36≥25, NFR 60≥12, KPI 77≥5, categories **12/19 ≥ 8** → **no floor missed**. The first and so far only such session on this machine |
| provenance census | `claim_provenance`: `said 299 / confirmed 4 / standard 11` — 15 of 314 non-`said`. Task 5.2's letter ("a run where every row is `said` is a failure") now passes on a finished run |

Two things the numbers do not mean, and one gap they exposed in the instrumentation:

* **The provenance labels are not witness-origin — and an earlier revision of this bullet named the wrong producers.**
  Corrected 2026-12-02 after two Goldfish lenses re-derived it per row, because the sentence below was repeated into the
  6.4 decision brief and the 5.2 ruling brief before it was checked. Over the pair, in `claim_provenance`'s own scope
  (`_CLAIM_KINDS`), the 36 non-`said` rows are: **24 `standard` from the answer→triage extractor**
  (`roles/analysis.py`, `provenance=draft.origin`, each with a `source_q`), **4 `standard` from the summary-review gate**
  (`workflow.py:713`), **7 `confirmed` from the `confirm_ids` restamp** (`workflow.py:445-446`, upgrade-only: it is
  guarded on `provenance == "standard"`, so it can never overwrite a witness row), and **1 `confirmed` keyword-minted** by
  `_coerce_origin` (`schemas.py:553-554`). `spec.py:2435` contributes **nothing in this scope** — it mints
  `kind="requirement"` rows, which are the 40 register `standard` rows, outside the census. So the triage path **does**
  assign labels, which is what 5.1 shipped and what makes 5.2 tick; what it does not do is source them from the corpus.
  The labels come from word-matching the model's own prose (`_coerce_origin`, `schemas.py:546-555`:
  `standard|convention|policy|regulator|industry|best practice` → `standard`), every one of the 36 carries
  `source_channel="simulated"`, and the **corpus-off leg minted more of them than the corpus-on leg: 17 against 11**, on a
  store with 0 chunks against 594. 5.2's wording passes; what its intent assumed — a retrieved convention becoming a
  labelled row — has never happened, and on the current design cannot (see the bullet above on the retrieval-free answer
  lane).
* **The split, now printed in two columns instead of argued in prose** (2026-12-02). Three drafts of this attribution
  disagreed — 32, then 24, then 25 — so `scripts/row_provenance.py` now derives it from the fields the engine writes, and
  its run over this pair is committed as `docs/baseline/10-row-provenance-dec-pair.txt`. Over the 36 non-`said` claim rows:
  **labelled by** — answer triage (extractor) 25, propose-and-confirm restamp 7, approval-notes lane 4; **written by** —
  answer triage 32, approval-notes lane 4. Both are right because they answer different questions: the triage pass
  *creates* every row carrying a `source_q`, and a stakeholder acceptance *relabels* 7 of those rows from `standard` to
  `confirmed`. One instrument bug was found getting there: `confirm_ids` holds ledger **identifiers** (`"ASSUMPTION-008"`),
  not database row ids, and an `int` comparison silently charged all seven restamps to the extractor.
* **Clearing the floors is not the same as covering the project.** The same `metadata.json` carries 25 lint findings
  including `near_duplicate_register_rows` — 86 pairs at content-word overlap ≥ 0.80, `KPI-003~KPI-017` and
  `FR-008~FR-020` both at 1.00 — `too_many_tbd` (118 gap notes), `kpi_rows_uncaptured` for five section-10 metric
  groups, and 15 `metric_row_incomplete`. A `true` `enforce_targets` on this population gates volume, not coverage.
* **The witness block is not counted anywhere, so no arm can prove it.** The counted entry is
  `KnowledgeService.answer_context` (`src/ba_agent/knowledge.py:1123`, `prefix = f"knowledge_{kind}"`), and its counters
  are live on this leg: `knowledge_gaps_queries 2 / _chars 3186 / _empty 0 / _refused 0` and
  `knowledge_critic_queries 4 / _chars 4772 / 0 / 0`. But `roles/interview.py:46` builds the ask-side block through
  `services.knowledge.context_block(...)` directly, which records nothing — so `scripts/arm_census.py`'s
  `knowledge_chars` row reads `{questions: 24, zero: 24, nonzero: 0}` on a leg where the corpus was indexed and
  retrieved from. Treat that row as "not instrumented", not as "the interview ran without the corpus".
* **The citation column is a diagnostic, and this row was an artifact.** Measured over the corpus-on leg alone it
  credited 20/24 answers (83.3 %); measured over the pair in one pass (§5.13b) the same leg credits 4/24 (16.7 %). The
  eligible term set fills with ordinary English (`abilities`, `accordance`, `achieved`) and shifts with which arms are in
  the pass. Reported because task 6.2's verify clause asks for the row; never evidence of grounding.

**Corrects one standing bullet in §6.** "`metadata.json` still reports `status: running` on finished runs" no longer
applies to this leg: it ships `status: done` / `phase: done`, which the later `Phase.FINAL` gate work fixed.

### 5.13b The twin landed: the first corpus on/off pair run at one footing

_Corpus-off leg `ba-20261201-235432-30530a`, preserved at `scratch_e2e/arms/c3-oracle-dec1/` (store + WAL, `leg.log`,
`config.yaml`, full `outputs/`). Same `--persona oracle --simulate-all --brief-index 0`, same 210-min cap; its
`config.yaml` differs from the c1 leg's by two treatment lines — `corpus_manifest: corpus/manifest.arm-off.json`
(deliberately absent) and `require_corpus: false` — plus four lines that are the arm's own scratch paths, keeping the
treatment itself single-variable per §5.4c, and it logged c3's
signature verbatim: `pinned corpus not indexed: no corpus manifest at
D:\Code\Ba_gpt\Ba_langchain\corpus\manifest.arm-off.json`. Its store has `kb_chunks = 0`. Both legs reached
`done`; §5.5c's comparison could previously only be made between non-comparable footings._

| measure | c1 corpus **on** | c3 corpus **off** |
|---|---|---|
| session | `ba-20261201-170611-f4d40c` | `ba-20261201-235432-30530a` |
| questions / ledger entries | 24 / 888 | 29 / 1128 |
| owned ids (`elicitation_measure`) | 180 = 180 printed | 251 = 251 printed |
| FR / NFR / KPI / INT | 36 / 60 / 77 / 7 | **80** / 55 / **101** / 15 |
| NFR categories (floor 8 of 19) | **12** ✓ | 7 ✗ |
| floors missed | none | `nfr_categories` |
| claims `said / confirmed / standard` | 299 / 4 / 11 | 324 / 4 / 17 |
| lint blockers | 0 | 1 — `drafted_identifiers_invented: NFR-01 (use_cases)` |
| interview seconds / wall | 4,320.7 / 8,421.8 | 975.0 / 5,537.2 |

What the pair supports, and what it does not:

* **The category axis favours the corpus in this pair, and that direction is not settled.** Category coverage is 12/19
  with the corpus and 7/19 without it, and the only floor either leg misses is the corpus-off leg's category floor —
  categories are what the checklist and the gap candidate bank are for. But §5.11's earlier unblocked pair reads the
  other way: `c4` with the corpus indexed covered **8 of 19** categories and 0 `NFR-…` rows, while `c6` with the corpus
  off covered **15 of 19** and 14 `NFR-…` rows. Two unblocked pairs, one leg per side, opposite directions. What survives
  is *the mechanism fires and the category floor discriminates between finished legs*, not *the corpus raises category
  coverage*. **Withdrawn:** the previous revision of this bullet called the 12-vs-7 reading "the first corpus effect
  measured in the designed direction"; §5.11 is counter-evidence the same document already carried, and this section
  failed to cite it. What separates the pairs is elicitation time — 4,321 s against 975 s here, 390 s of it in `c4`
  there — which is the confound §5.11 named and which task 6.5's brief-index rotation is built to break.
* **Volume moves the other way, and that difference is not attributable to the treatment.** Corpus-off printed more
  owned ids (251 vs 180) and far more FR rows (80 vs 36), but the two legs spent their clocks differently — 975 s of
  interview against 4,321 s — and both finished, so nothing forced that allocation. One leg per arm with that much
  freedom in the middle is a direction, not an effect size; §5.5c's ±3 FR ceiling at one leg per treatment still applies
  to anything this pair says about counts.
* **The citation column is not a signal and is now visibly unstable.** Measured over this pair in one pass
  (`docs/baseline/10-elicitation-oracle-pair.json`), the corpus-**on** leg scores 4/24 = **16.7 %** and the
  corpus-**off** leg 20/29 = **69.0 %** — the same corpus-on leg that scored 83.3 % when it was measured alone
  above. Leave-one-out exclusivity moves with which arms are in the pass, and the eligible set fills with ordinary
  English (`abilities`, `accordance`, `achieved`). Fourth falsification, recorded: this column may be reported, never
  gated on, and never quoted from a single-arm pass.
* **Neither arm of this pair put a corpus passage in front of an answer — by design.** `knowledge_chars` is 0 on **53 of
  53 questions** (24 + 29), with `answer_source="simulated"` on all 53, even though the corpus-on store holds 21 documents
  and 594 chunks. That is not a broken instrument: `workflow.py:529-540` answers the stakeholder lane from the persona,
  because the factuality fix "is fixed on the persona, not by handing the witness retrieved conventions", and
  `tests/test_claim_provenance.py:318` and `:349` pin both halves — `knowledge_chars == 0` and
  `knowledge_witness_queries == 0` ("design D4 puts [it] out of the lane"). Nothing in `src/` writes a non-zero value
  today. Retrieval reached the other lanes on the corpus-on leg — critic 4,772 characters, gaps 3,186 — so what this pair
  can say about the corpus is about the plan, the next question, the critic, the gap bank and the writer. What it cannot
  say, in **either** arm, is anything about a convention in front of an answer. That is a second, independent reason the
  12-vs-7 category reading is not a corpus effect size, and §5.9's 15-of-15 witness-path result belongs to the tree before
  `9b6615b`.
* **One lever moves two metrics, so the census cannot be read as grounding.** `_claim_is_grounded` (`spec.py:5338-5353`)
  returns True whenever `provenance != "said"`, and `lint_spec`'s ungrounded-claim finding (`spec.py:5251`) reads the same
  rule. Measured from each leg's own `metadata.json` → `spec_stats`: `claims_grounded == claims_total` on **both** legs
  (314/314 and 345/345) and `claims_ungrounded = 0`. The same self-classification that makes the provenance census
  non-trivial also silences the check that would question it. The cheap fix, which needs no leg, is a
  provenance × `source_channel` split in `claim_provenance` (`spec.py:5369`).
* **The 12/19 and 7/19 category readings come from the ledger census, not the bundle instrument.** They are
  `scripts/floor_reachability.py --ids` output, i.e. `spec.nfr_category_census` over the 19 catalogue titles in
  `corpus/nfr_categories.yaml`. `scripts/elicitation_measure.py` has a different category column and it was wrong in
  two ways, now fixed and the committed pair artifact regenerated: it scraped every YAML line containing a colon, so
  the denominator read **167** (the keys `page`, `pdf`, `number` counted as categories), and with the 19 titles read
  the way the engine reads them it reports **19/19 on both arms** — because an FSD template names every category
  somewhere in its headings and glossary. The column is relabelled `named_in_document` with an inline note, and the
  table header reads `cats named in doc`, so it cannot be mistaken for the floor. The floors count ledger rows.

## 6. What is deliberately not claimed
* The spine probe measures verdicts, not elicitation. Whether the interview asks **better** questions because of the
  checklist is a live-arm measurement (§5), and `docs/baseline/09` §3 is the standing warning that a ±1-row delta on
  this model is inside the noise band.
* Retrieval numbers are unchanged by this change and must stay where `docs/baseline/05-*` and `docs/baseline/07-*` put
  them: 21 documents / 594 chunks. The checklist is excluded from the index on purpose, so a category name reaching the
  interview comes from the census, not from a retrieved chunk.
* `metadata.json` still reports `status: running` on finished runs (the defect recorded in `docs/baseline/09` §5). It
  was not touched by this change and the arm rows above read the run's own event log for status instead. **No longer true
  of the 2026-12-01 leg**, which ships `status: done` (§5.13); the defect is fixed downstream of this change, not by it.
* The `c2` legs of §5.4 are evidence for that section and **not** clean 6.2 repeats: a leaked driver from an earlier
  chain left two legs writing one arm store at once. They are censused per session because `created_at` separates
  them, and counted as zero clean repeats for everything else.
* The engine's live store keeps no raw model reply, so on an arm there is no way to tell whether the triage model
  omitted the `origin` key or chose `"said"`. §5.2 leaves that distinction open rather than inferring it, because the
  two causes need different fixes.
* Every absolute coverage number in §5.1-§5.8 is bounded by §5.6: the arms' stakeholder is a nine-rule keyword table, so
  a category floor it cannot speak to is not evidence about the engine.
* The bound in the bullet above no longer applies to one leg. `--simulate-stakeholder` has been run at leg length
  (§5.9, arm `c4`): it reached `Phase.DONE` in 29.5 minutes with `knowledge_chars` non-zero on 15 of 15 questions and
  every answer `answer_source='simulated'`. So the witness path is measured, not pending, and the per-kind provenance
  split on a real witness-path run is `said 54 / confirmed 0 / standard 0` — the §5.7 schema ceiling, reproduced with
  retrieval in front of the stakeholder. What stays unclaimed is the *distribution*: §5.9 and §5.11 are one session per
  side of the corpus on/off pair, taken at different caps (50 min, which `c4` finished inside; 40 min, which cut `c6`
  mid-draft), so the pair says the corpus did not raise coverage there — it does not size the effect either way.*

  ### 5.14 Reachability re-measured over **every** store on the machine — 2026-12-02 (no model call)

  Every floor number in this document so far was measured over a handful of stores picked at the time. The instrument was
  then pointed at **all 35 session stores on this disk**:
  `scripts/floor_reachability.py --json docs/baseline/10-floor-reachability-all.json $(every ba_agent.db outside .venv)`.
  The artifact is committed; 215 sessions, replayed from each store's `state_json`, no model call, nothing re-run.

  | population | sessions | substantive (≥ 1 register row) | clear all four floors |
  |---|---|---|---|
  | every store, any date | 215 | 100 | 3 records / **2 distinct sessions** |
  | recorded since the floors shipped (≥ 2026-11-24) | — | 20 | **2** |
  | finished (`phase: done`) since the floors shipped | — | 11 | **2** |

  The two sessions that clear, and only these two in the repository's history:

  | session | FR | NFR | KPI | cats | brief | corpus | store |
  |---|---|---|---|---|---|---|---|
  | `ba-20261201-170611-f4d40c` (§5.13) | 36 | 60 | 77 | **12/19** | 186 ch | on (21 / 594) | `scratch_e2e/arms/c1-oracle-dec1/` |
  | `ba-20261130-203440-1f8f3c` (**not in this change's evidence before today**) | 123 | 99 | 117 | **9/19** | 971 ch | on (21 / 594) | `scratch_e2e/e2e_oracle_20261130/` |

  The third clearing *record* is `ba-20261201-170611-f4d40c` again, at `phase: deliver` in
  `scratch_e2e/diagram_split/rerender_fixed/ba_agent.db` — the same session re-loaded for the diagram re-render, not a third
  clearing run. Per-kind readings over the 20 post-floor substantive sessions: FR median 17 (14/20 under 25), NFR median 10
  (12/20 under 12), KPI median 2 (13/20 under 5), categories median 8 (8/20 under 8).

  **What that does to the 6.4 argument, in both directions.**

  - The base rate improves and the finished-leg sample more than doubles: 2 of the 11 finished legs since the floors shipped
    clear them, so `enforce_targets: true` would have blocked **9 of 11** — not "every run". That strengthens P1's
    "reachable, but not yet a quality gate" reading and retires the "guarantee that every run ends blocked" reading for
    good.
  - **The binding floor is `nfr_categories`, and it is not a volume problem.** Three legs with large registers miss
    *only* categories: `ba-20261127-100910-1744d3` 115 / 92 / 23 at 7/19, `ba-20261127-184925-8978b1` 83 / 106 / 18 at 7/19,
    and the corpus-off twin (§5.13b) 80 / 55 / 101 at 7/19. Meanwhile the thinnest registers clear categories and nothing
    else: `ba-20261127-170103-004a03` 1 FR / 16 categories, `ba-20261127-064608-690046` 2 FR / 14 categories. A floor set
    whose hardest constraint is breadth, and which a 1-row register can satisfy on breadth alone, is mis-specified — that is
    the case for **P5 (re-base the floors)**, now on a 20-session population instead of 10.
  - **The brief axis is no longer hypothetical.** The two clearing legs read 186-character and 971-character briefs, and the
    stores on disk carry briefs of 46, 59, 186, 655 and 971 characters. Task 6.5's `--brief-index` rotation was designed to
    break the one-brief confound; the legs already run for that rotation are the six of 2026-11-25 in
    `scratch_e2e/b3_on_{0,1,2}.log` and `b3_off_{0,1,2}.log` (sessions `…-2f1af3`, `…-aa88bc`, `…-667b7c`, `…-a1fcf5`,
    `…-b80351`, `…-c21662`) — **logs only**: the chain script wipes its own state directory per leg, so their stores are
    gone, and all six stopped at `summary`, never `done`. They cannot fill a 6.2 cell, and never could; that is the honest
    reason the rotation was ever on the table, and equally the reason a re-run is an *optional* follow-on rather than a
    promote gate.
