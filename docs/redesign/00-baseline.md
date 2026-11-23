# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-11T21:36:14+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `offline`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode | transcript mode |
|---|---|---|
| Wall time (s) | 5.36 | 5.78 |
| Model calls | 34 | 68 |
| Model time (s) | 0.0 | 0.0 |
| Prompt chars | 0 | 0 |
| Completion chars | 0 | 0 |
| Total chars | 0 | 0 |
| Est. tokens (chars/4) | 0 | 0 |
| Questions asked | 5 | 3 |
| Answers recorded | 5 | 3 |
| Approvals | 2 | 2 |
| Requirements | 1 | 1 |
| Facts | 3 | 3 |
| Risks | 1 | 1 |
| Assumptions | 1 | 1 |
| Ledger items total | 12 | 16 |
| Spec size (chars) | 3619 | 3618 |
| PDF pages | 5 | 5 |
| Diagrams | 1 | 1 |
| Deliverable bytes | 535118 | 535830 |
| QA verdict | True | True |

## Where the time went

**brief mode**
- interview: 5 steps, 5.0 model calls, 0.0 s model, 0.4 s wall
- clarify: 1 steps, 0.0 model calls, 0.0 s model, 0.1 s wall
- summary: 1 steps, 1.0 model calls, 0.0 s model, 0.0 s wall
- approval: 2 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- review: 4 steps, 14.0 model calls, 0.0 s model, 0.9 s wall
- draft: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- diagram: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- deliver: 1 steps, 2.0 model calls, 0.0 s model, 1.0 s wall

**transcript mode**
- interview: 3 steps, 9.0 model calls, 0.0 s model, 0.5 s wall
- clarify: 1 steps, 0.0 model calls, 0.0 s model, 0.0 s wall
- summary: 1 steps, 1.0 model calls, 0.0 s model, 0.0 s wall
- approval: 2 steps, 1.0 model calls, 0.0 s model, 0.2 s wall
- review: 4 steps, 14.0 model calls, 0.0 s model, 1.1 s wall
- draft: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- diagram: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- deliver: 1 steps, 2.0 model calls, 0.0 s model, 0.9 s wall

## Reference: the AutoGen v1 sample on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.
Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.

## How to read this

Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not
model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration
changes. Run `--mode live` against the provider you intend to ship with when you need latency figures.