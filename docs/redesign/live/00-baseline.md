# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-11T22:02:31+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `live`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 1571.47 |
| Model calls | 45 |
| Model time (s) | 1558.12 |
| Prompt chars | 210406 |
| Completion chars | 56100 |
| Total chars | 266506 |
| Est. tokens (chars/4) | 66626 |
| Questions asked | 17 |
| Answers recorded | 16 |
| Approvals | 2 |
| Requirements | 50 |
| Facts | 68 |
| Risks | 58 |
| Assumptions | 66 |
| Ledger items total | 293 |
| Spec size (chars) | 41486 |
| PDF pages | 0 |
| Diagrams | 0 |
| Deliverable bytes | 41604 |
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