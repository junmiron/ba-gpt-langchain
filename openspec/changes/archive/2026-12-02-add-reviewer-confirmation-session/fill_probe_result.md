# Fill probe result — Group 5 hard gate

openspec change: `add-reviewer-confirmation-session` · task 5.1/5.2
Ran: 2026-11-27 00:07 UTC · model lane: `Qwen3.8-Flash-Next NVIDIA-NVFP4` @ `http://127.0.0.1:8080/v1`
Instrument: `scripts/fill_probe.py` · verdict JSON: `C:\Users\junmi\AppData\Local\Temp\ba_fill_probe_6sfs6tcw\fill_probe_verdict.json`

## Criterion (pre-registered in the script docstring before the run — not edited after)

A seeded question is **targeted** when its register row names a section holding ≥1 TBD at entry;
it is **closed** when that section's TBD count is strictly lower after the remediation pass.
PASS ⇔ `targeted_closed / targeted >= 0.80` → Group 6 proceeds. Below → the
elimination-at-source follow-up is required instead.

## Setup

Run B (`ba-20261126-191505-26f6bf`, the corpus-ON simulated-stakeholder leg of b3) copied into a
scratch root, rewound to REVIEW close, human-simulator override cleared, confirmation switch ON
with caps **5 questions / 1 remediation cycle / 25 min**. 25 open register rows; the first 5
(ledger order) seeded and round-robin-targeted at the TBD-heaviest sections; one fabricated
concrete answer injected per question (identical fact block, row-specific prefix).

## Result — PASS (0.80, exactly at threshold, no margin)

| metric | value |
|---|---|
| close_cause | `confirmation_question_cap` (caps enforced, loop terminated) |
| seeded / asked / answered / closed | 25 / 5 / 5 / 5 rows retired |
| remediation cycles | 1 (of cap 1) |
| **targeted / targeted_closed** | **5 / 4 → ratio 0.80 = threshold** |
| TBD total (product `_TBD_RE`) | 152 → 113 (−39) |
| sibling duplicate pairs among seeded | 0 (dedup guard did not eat near-identical rows) |
| traceability | 0 answered bodies leaked into §14; 20 rendered items carry `OPEN-` ids |

Per-row (target section TBD before → after):

| row | target | before | after | closed |
|---|---|---|---|---|
| OPEN-001 | kpis | 26 | 14 | ✅ |
| OPEN-002 | non_functional_requirements | 24 | 17 | ✅ |
| OPEN-003 | integrations | 7 | 5 | ✅ |
| OPEN-004 | scope | 7 | 6 | ✅ |
| OPEN-005 | roles_personas | 2 | 5 | ❌ (worsened) |

## Honest caveats (read with the number)

- **No margin**: 4/5 = 0.80 is the criterion floor. One more regressing row flips the gate.
- One target section **regressed** (roles_personas 2→5): answers + regeneration is not
  monotonically improving; the writer can introduce new TBD text.
- **Unrequested churn**: `functional_requirements` went 1→13 TBDs although it was never touched
  by the pass (the draft step's hint mechanism regenerated it during the cycle). The loop's own
  effect is the per-row table; the global Δ includes writer churn.
- `tbd_delta` recorded at close (21) disagrees with the probe's end-of-run assembly count (39) —
  the close stamp measures mid-stream. Telemetry nuance to reconcile, not a gate input.
- n=5 answers, fabricated sponsor content, one brief, one lane. The probe certifies the
  *mechanism fills gaps*, not the shipping decision — that is Group 7's pre-registered rule set
  on the benchmark arms.

## Gate decision

**PASS → Group 6 (benchmark arms A–D + D2) may proceed.** The elimination-at-source follow-up
(open question Q3 census: 63.2% orphan TBDs on run B) remains a separate follow-up change,
unchanged by this result.
