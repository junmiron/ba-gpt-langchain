# Arm matrix — measured results (2026-11-27)

Instrument: `scripts/e2e_lmstudio.py` per-arm (`scratch/arms/live_config_*.yaml`),
lane `http://127.0.0.1:8080/v1` model `Qwen3.8-Flash-Next NVIDIA-NVFP4`,
`--rag --simulate-all`, 90-min deadline (120 D2), counters via
`scripts/gap_counters.py` (canonical `_TBD_RE`). Personas pinned by sha256 in
`persona_hash.txt`. Deadlines note: first launch used 45 min — tighter than the
reference run itself (47m43s model time) — arms were re-run at 90 min.

| arm | persona | switch | result | TBD (word/product) | rendered open | ledger OPEN | questions (int,conf) | conf close | FR / NFR |
|-----|---------|--------|--------|--------------------|---------------|-------------|----------------------|------------|----------|
| A  | baseline 29985f8e | off | PASS 74m | 128 / 137 | 59 | 35 | 25 / 0 | — | 16 / 10 |
| B  | parity da431a4a* | off | **rerun in flight** (1st attempt died: template `{{ vars }}` bug, fixed) | | | | | | |
| C  | baseline 29985f8e | on  | PASS 59m | 123 / 131 | 43 | 40 | 23 / 32 (asked 8) | confirmation_question_cap | 3 / 7 |
| D  | parity da431a4a* | on  | **rerun in flight** (same template bug) | | | | | | |
| D2 | baseline 29985f8e | off, cap 1000 | PASS 62m | 108 / 114 | 51 | 32 | 24 / 0 | — | 2 / 0 |

\* parity persona hash pinned pre-bugfix file; the fixed file (jinja `{#` comments) keeps the
persona text byte-identical — only the header comment changed; re-runs' `persona_hash.txt` will differ.

Ceiling instrument (D2): interview asked 24 of 1000 — the question ceiling is **not**
the binding constraint on this lane (0 production hits; consistent with
`ceiling_postmortem`). D2's lower TBD (108/114) is single-lane run-to-run spread, not
a ceiling effect.

## Defect found by arm C (blocks the switch shipping ON as-is)

Arm C collected answers and closed them honestly (asked 8/answered 8, close
`confirmation_question_cap`, 32 confirmation-class questions seeded) — **but ran 0
remediation cycles**. Root cause measured on C's state db: **all 40 open-question
ledger rows were written with `target=''`**. The remediation pass only touches
sections via `row.target in SECTION_BY_ID` (workflow.py:352, 1255), and every writer
of open-question rows (`_append_open_question` call sites: coverage 857, clarify
864/928, review ceiling 1095) passes the default empty target. The review path holds
`issue.section_id` at the call site and throws it away; coverage/clarify lines know
their domain only in prose.

Consequence in production today: confirmation answers land in the register (§14
lifecycle rows → answered) but **no section is ever regenerated from them** — the
spec text is unchanged by the session. The C-vs-A TBD delta (131 vs 137) is
review-loop noise, not attributable to the session. The fill probe masked this
because its seeded rows carried hand-fabricated targets.

Fix **APPLIED 2026-11-27 ~11:10Z** (`src/ba_agent/workflow.py`: `_section_for_gap_text` helper +
target plumbed into all four register writers; `_record_unasked_blockers` now takes
`(text, section_id)` pairs) with regression tests (`test_gap_prose_maps…`,
`test_a_refused_review_blocker_keeps_the_section_it_named`,
`test_an_answer_on_a_targeted_row_fires_the_single_remediation_pass`, updated
`test_review_loop_termination` cases). Suite: 4 failed (all pre-existing) / 802 passed.
B, D and C were then re-run on the fixed code (`scratch/arms/rerun_fix.sh`, 150-min deadlines);
**C′ replaces C as the switch-ON baseline cell** — the switch-OFF arms (A, D2) are code-equivalent
across the fix (`row.target` is only read inside the confirmation step). B/D's first-attempt
figures in the table above are void (template bug), their re-runs pending here.

## Arm C′ (fixed code v1, PASS 49 min) — fix_cycles=0 again, fifth writer found

C′ (`ba-20261127-170103-004a03`, 18:00–18:49 local): seeded 27, asked 8/8, **fix_cycles=0**,
tbd_delta=3, close `confirmation_question_cap`. The v1 fix worked for its four writers
(coverage/clarify rows carried targets), but the 8 questions the pass actually asked were all
written by a **fifth writer**: `roles/analysis.py` turns each answer's `coverage_note` into an
open-question row with the question's subject (often a section title, often not) and no target.

Fix v2 (applied 2026-11-27 ~19:40 local, `spec.py` + `analysis.py`): shared
`section_id_for_title` (template-title match, ordinal-prefix tolerant) with prose fallback
`section_for_gap_text` (patterns moved from workflow to spec, single source); the analysis
writer now records `target = section_id_for_title(subject) or section_for_gap_text(note)`.
Tests: title-mapping + fallback (`test_answer_analysis_subjects_map_to_their_sections`);
suite 4 failed (all pre-existing) / 803 passed, mypy + ruff clean.

Arm D's second attempt ran on v1 and was killed at ~1h; **D restarted 19:49 local on v2** with
a 240-min budget (its first two deaths: template bug, then 150-min timeout mid-review at
seeded-40/asked-1 — the parity lane needs ~2.5-3h). If D's pass still shows fix_cycles=0,
the ask-ORDER is suspect (register order = write order; targeted rows sort late) and the
pre-registered fix is a targeted-row-first seed order, not more budget.

## Rule (a) test — resolved by arm B (2026-11-27, PASS on fixed code, 106 min)

Arm B (commitment persona, switch OFF, bundle `ba-20261127-100910-1744d3`):
**word TBD 212 / product 234** (A: 128/137), ledger OPEN 34, FR **115**, NFR **92**,
FACT 350 / ASSUMPTION 107 / RISK 85. The commitment persona does NOT collapse TBDs
toward the autogen anchor (5) — it nearly doubles them vs the escape-hatch persona —
while requirements richness jumps to (past) the anchor (66/59). Rule (a) ("persona
parity alone collapses TBD → ships OFF") is NOT triggered. Reading: autogen's low TBD
count comes from its reviewer/confirmation loop (needs-info → customer → rewrite),
not from the persona alone — which is the exact capability this change adds.

## Notes on run-to-run spread

FR/NFR across these single-seed arms swing wildly (A 16/10, C 3/7, D2 2/0) on
identical persona+config modulo the switch. Any Group 7 quality claim must be made
against the register/TBD counters and the anchored fill-probe result, not FR counts;
writer-lane variance is itself an open baseline fact (autogen anchor: 66 FR / 59 NFR / 5 TBD).
