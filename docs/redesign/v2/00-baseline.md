# Phase 0 baseline — the current engine on a fixed sample

Measured 2026-11-12T04:32:22+00:00 on commit `604fbfd`.

## Test suite

```bash
PYTHONPATH= uv run pytest -q
# 590 passed, 1 deselected, 1 warning in 197.09s (0:03:17)
```

Zero failures. This is the regression gate every later slice must satisfy.

Environment trap: `PYTHONPATH` is polluted with a Hermes-managed venv whose `pydantic_core/_pydantic_core` is a stub package directory shadowing the compiled extension. Without the `PYTHONPATH=` prefix the run dies on `ImportError: cannot import name 'ArgsKwargs' from 'pydantic_core._pydantic_core'`.

Sample: the WashLoop laundry-shop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), so the two engines are compared on identical input.

Mode: `offline`. PDF engine: `typst`. No human at the keyboard: stakeholder answers are canned.

| Measure | brief mode | transcript mode |
|---|---|---|
| Wall time (s) | 6.59 | 5.77 |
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
| Deliverable bytes | 535149 | 535863 |
| QA verdict | True | True |

## Where the time went

**brief mode**
- interview: 5 steps, 5.0 model calls, 0.0 s model, 0.4 s wall
- clarify: 1 steps, 0.0 model calls, 0.0 s model, 0.0 s wall
- summary: 1 steps, 1.0 model calls, 0.0 s model, 0.0 s wall
- approval: 2 steps, 1.0 model calls, 0.0 s model, 0.2 s wall
- review: 4 steps, 14.0 model calls, 0.0 s model, 0.9 s wall
- draft: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- diagram: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- deliver: 1 steps, 2.0 model calls, 0.0 s model, 1.7 s wall

**transcript mode**
- interview: 3 steps, 9.0 model calls, 0.0 s model, 0.5 s wall
- clarify: 1 steps, 0.0 model calls, 0.0 s model, 0.0 s wall
- summary: 1 steps, 1.0 model calls, 0.0 s model, 0.0 s wall
- approval: 2 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- review: 4 steps, 14.0 model calls, 0.0 s model, 1.0 s wall
- draft: 1 steps, 1.0 model calls, 0.0 s model, 0.1 s wall
- diagram: 1 steps, 1.0 model calls, 0.0 s model, 0.3 s wall
- deliver: 1 steps, 2.0 model calls, 0.0 s model, 1.2 s wall

## Reference: the AutoGen v1 sample on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates, 1 completion.
Model-call counts and token usage were not recorded by v1, so those columns have no v1 baseline.

## How to read this

Offline numbers measure **structure** (how many steps, calls and artefacts the engine produces) not
model speed — `FakeGateway` returns instantly. They are the right regression baseline for orchestration
changes. Run `--mode live` against the provider you intended to ship with when you need latency figures.

## Live runs (Phase 0b)

Attempt 4 is the first valid live baseline: `phase == done`, exit 0, all six deliverables present, QA
pass, wall 5,545.95 s, 77 model calls, 18 failures, 5,149.93 s of model time. Full figures and the
per-role breakdown are in `docs/redesign/v2/live/00-baseline-live.md`. The three earlier attempts died
at `phase=review` on 45- and 60-minute deadlines and are kept as `*-discarded`.

| Attempt | Session | Deadline | Outcome |
|---|---|---|---|
| 1 | `v2-baseline-live` root | 45 min | died at `phase=review`, discarded |
| 2 | `ba-20261112-043910-01d77b` | 60 min | died at `phase=review`, discarded |
| 3 | `ba-20261112-055202-851745` | 60 min | wall 3,869.05 s, exit 1 at deadline, `phase=review` |
| 4 | `ba-20261112-061954-1f6124` | 120 min | **valid**: wall 5,545.95 s, exit 0, `phase=done`, 77 calls, 18 failures |

**Concurrency is the binding constraint, not the engine.** Both local lanes are
`max_concurrency: 1` (Strata `config.py:145`, LM Studio `config.py:112`), so two live runs started at once
contend for one lane.
Attempt 4 overlapped with attempt 3 from 06:19 to 06:52 UTC:

| Window of attempt 4 | Calls | Model time | Mean call |
|---|---|---|---|
| 06:19-06:52 (contended by attempt 3) | 13 | 1,535.4 s | 118.1 s |
| 06:52 onward (solo) | 34 | 1,532.1 s | 45.1 s |

A 2.6x latency penalty from a second run on the same lane. Any live baseline must be one run at a time;
previous attempts' 45- and 60-minute deadlines were too short for a solo run too (attempt 3 spent 3,869 s
and never reached `draft`).

**Where the model time goes** (attempt 4, final): triage 29 calls / 2,644.1 s, interview 20 calls /
926.8 s, critic 3 / 119.3 s, mermaid_reviewer 2 / 84.1 s, summary 1 / 74.5 s, plan 1 / 47.4 s,
diagrammer 1 / 45.6 s. Triage is 67.1% of logged model time — it runs once per stakeholder answer and
the interview asked 30. Review, which the dashboard names as the slowest phase, is the second cost. Any
Phase 2 redesign of the interview flow has to account for triage before assuming drafting is the
expensive part.