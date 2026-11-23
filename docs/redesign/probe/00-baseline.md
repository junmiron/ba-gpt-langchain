# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-11T21:37:42+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `offline`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 180.0 |
| Model calls | 2 |
| Model time (s) | 0.0 |
| Prompt chars | 0 |
| Completion chars | 0 |
| Total chars | 0 |
| Est. tokens (chars/4) | 0 |
| Questions asked | 1 |
| Answers recorded | 0 |
| Approvals | 0 |
| Requirements | 0 |
| Facts | 1 |
| Risks | 0 |
| Assumptions | 1 |
| Ledger items total | 2 |
| Spec size (chars) | 0 |
| PDF pages | 0 |
| Diagrams | 0 |
| Deliverable bytes | 0 |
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