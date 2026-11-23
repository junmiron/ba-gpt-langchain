# Phase 0b live baseline — run 2 — DISCARDED / INVALID

> **Not a valid baseline.** The run hit the configured 60-minute deadline (`wall_seconds = 3869.05 > 3600`), exited with code 1 at `phase = review`, `status = waiting_user`, and 5 of 6 required deliverables are missing (`deliverable.html`, `functional_specification.pdf`, `interview.jsonl`, `metadata.json`, `requirements_summary.md`). Per the Phase 0b rules only `phase == done` with every deliverable is valid. Raw metrics: `baseline_metrics-run2-discarded.json` (copy also kept in `e2e_outputs/v2-baseline-live2/`). Full per-role `model_call` breakdown (36 events, 2621.0 s attributed; triage 17 calls / 1910.26 s, interview 16 / 596.408 s, summary 1 / 61.767 s, plan 1 / 23.699 s, critic 1 / 28.893 s) and the 10-warning timeout timeline are in the run's state DB (`e2e_outputs/v2-baseline-live2/state/ba_agent.db`) and in the Phase 0b status summary. Both live attempts exceeded 3600 s (run 1: 3653.69 s, run 2: 3869.05 s), with 9–12 gateway failures dominated by 120 s rung timeouts in `triage` — a valid live baseline needs a deadline above ~4000 s on a dedicated card.

Measured 2026-11-12T06:56:32+00:00 on commit `604fbfd`. Session `ba-20261112-055202-851745`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `live`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 3869.05 |
| Model calls | 47 |
| Model time (s) | 3492.19 |
| Prompt chars | 236243 |
| Completion chars | 74313 |
| Total chars | 310556 |
| Est. tokens (chars/4) | 77639 |
| Questions asked | 19 |
| Answers recorded | 18 |
| Approvals | 2 |
| Requirements | 90 |
| Facts | 75 |
| Risks | 75 |
| Assumptions | 86 |
| Ledger items total | 377 |
| Spec size (chars) | 51158 |
| PDF pages | 0 |
| Diagrams | 0 |
| Deliverable bytes | 51276 |
| QA verdict | None |

## Where the time went

**brief mode**

## Reference: the AutoGen v1 sample on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.
Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.

## How to read this

Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not
model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration
changes. Run `--mode live` against the provider you intend to ship with when you need latency figures.