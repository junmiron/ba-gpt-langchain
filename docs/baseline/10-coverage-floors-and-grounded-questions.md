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
the requirement, risk and constraint drafts and made `triage.md.j2` ask for it on all three; whether a live model
answer ever sets it to something other than `said` is a live-run question, and the arm rows in §5 answer it for the
code that has the field.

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

## 6. What is deliberately not claimed

* The spine probe measures verdicts, not elicitation. Whether the interview asks **better** questions because of the
  checklist is a live-arm measurement (§5), and `docs/baseline/09` §3 is the standing warning that a ±1-row delta on
  this model is inside the noise band.
* Retrieval numbers are unchanged by this change and must stay where `docs/baseline/05-*` and `docs/baseline/07-*` put
  them: 21 documents / 594 chunks. The checklist is excluded from the index on purpose, so a category name reaching the
  interview comes from the census, not from a retrieved chunk.
* `metadata.json` still reports `status: running` on finished runs (the defect recorded in `docs/baseline/09` §5). It
  was not touched by this change and the arm rows above read the run's own event log for status instead.
