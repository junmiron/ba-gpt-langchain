# DISCARDED — invalid live baseline attempt

**Invalid reference:** The run did not reach `phase == done`; five required deliverables are missing and QA was not measured. Do not use these values as a baseline. Final recorded state: `phase=review`, `status=waiting_user`.



Measured 2026-11-12T04:30:53+00:00 on commit `604fbfd`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `live`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode |
|---|---|
| Wall time (s) | 3176.17 |
| Model calls | 54 |
| Model time (s) | 3153.37 |
| Prompt chars | 269757 |
| Completion chars | 87066 |
| Total chars | 356823 |
| Est. tokens (chars/4) | 89206 |
| Questions asked | 24 |
| Answers recorded | 23 |
| Approvals | 2 |
| Requirements | 83 |
| Facts | 68 |
| Risks | 106 |
| Assumptions | 110 |
| Ledger items total | 418 |
| Spec size (chars) | 49635 |
| PDF pages | 0 |
| Diagrams | 0 |
| Deliverable bytes | 49762 |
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