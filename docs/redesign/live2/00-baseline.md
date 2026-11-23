# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-11T23:03:06+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `live`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 3061.61 |
| Model calls | 63 |
| Model time (s) | 3031.37 |
| Prompt chars | 282200 |
| Completion chars | 119598 |
| Total chars | 401798 |
| Est. tokens (chars/4) | 100450 |
| Questions asked | 22 |
| Answers recorded | 22 |
| Approvals | 2 |
| Requirements | 84 |
| Facts | 69 |
| Risks | 99 |
| Assumptions | 96 |
| Ledger items total | 410 |
| Spec size (chars) | 46302 |
| PDF pages | 26 |
| Diagrams | 4 |
| Deliverable bytes | 2049033 |
| QA verdict | True |

## Where the time went

**brief mode**
- interview: 6 steps, 6.0 model calls, 82.9 s model, 85.0 s wall
- clarify: 7 steps, 2.0 model calls, 83.2 s model, 84.0 s wall
- summary: 1 steps, 0.0 model calls, 0.0 s model, 0.1 s wall
- approval: 2 steps, 1.0 model calls, 43.8 s model, 44.1 s wall
- review: 15 steps, 20.0 model calls, 1201.3 s model, 1206.2 s wall
- diagram: 1 steps, 1.0 model calls, 52.4 s model, 52.6 s wall
- deliver: 1 steps, 3.0 model calls, 141.3 s model, 144.3 s wall

## Reference: the AutoGen v1 sample on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.
Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.

## How to read this

Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not
model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration
changes. Run `--mode live` against the provider you intend to ship with when you need latency figures.