# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-12T07:52:20+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `live`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 5545.95 |
| Model calls | 77 |
| Model time (s) | 5149.93 |
| Prompt chars | 358341 |
| Completion chars | 99474 |
| Total chars | 457815 |
| Est. tokens (chars/4) | 114454 |
| Questions asked | 30 |
| Answers recorded | 30 |
| Approvals | 2 |
| Requirements | 98 |
| Facts | 82 |
| Risks | 121 |
| Assumptions | 112 |
| Ledger items total | 492 |
| Spec size (chars) | 49435 |
| PDF pages | 27 |
| Diagrams | 4 |
| Deliverable bytes | 2071953 |
| QA verdict | True |

## Where the time went

**brief mode**
- interview: 9 steps, 9.0 model calls, 306.8 s model, 308.1 s wall
- clarify: 6 steps, 2.0 model calls, 20.1 s model, 20.9 s wall
- summary: 1 steps, 0.0 model calls, 0.0 s model, 0.1 s wall
- approval: 2 steps, 1.0 model calls, 74.5 s model, 74.7 s wall
- review: 19 steps, 22.0 model calls, 1272.3 s model, 1277.4 s wall
- diagram: 1 steps, 1.0 model calls, 55.2 s model, 55.4 s wall
- deliver: 1 steps, 3.0 model calls, 129.7 s model, 131.7 s wall

## Reference: the AutoGen v1 sample on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.
Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.

## How to read this

Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not
model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration
changes. Run `--mode live` against the provider you intend to ship with when you need latency figures.