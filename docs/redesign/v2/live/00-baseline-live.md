# Phase 0b — live latency baseline (valid)

Run `ba-20261112-061954-1f6124`, commit `604fbfd`, measured 2026-11-12 06:19:54 → 07:52:20 UTC.

```bash
PYTHONPATH= uv run python scripts/baseline_sample.py --mode live --deadline-minutes 120 \
  --keep --root e2e_outputs/v2-baseline-live3 --out docs/redesign/v2/live
```

Provider: Strata `q2_0` (`http://127.0.0.1:47831/v1`), `max_concurrency: 1` (`config.py:145`),
`request_timeout_s: 120.0` (`config.py:143`). PDF engine `typst` (available). Sample: the WashLoop
laundry brief, canned stakeholder answers.

**Validity: `phase == done`, `status == done`, exit 0, no missing deliverables, QA verdict ok.**
This is the first of four live attempts that qualifies as a reference. The three earlier attempts
(`v2-baseline-live`, `ba-20261112-043910-01d77b`, `ba-20261112-055202-851745`) all died at
`phase=review` on a 45- or 60-minute deadline and are kept as `*-discarded`.

## Headline numbers

| Measure | Value |
|---|---|
| Wall time | 5,545.95 s (92.4 min) |
| Model calls (gateway) | 77 |
| Model failures | 18 |
| Model time | 5,149.93 s (92.8% of wall) |
| Prompt chars | 358,341 |
| Completion chars | 99,474 |
| Total chars | 457,815 |
| Estimated tokens (chars/4) | 114,454 |
| Questions asked / answered | 30 / 30 |
| Approvals | 2 |
| Ledger items | 492 (82 fact, 112 assumption, 98 requirement, 121 risk, 49 decision, 30 open question) |
| Spec size | 49,435 chars |
| PDF pages | 27 |
| Diagrams | 4 |
| Deliverable bytes | 2,071,953 |
| Missing deliverables | none |
| QA verdict | pass (`pdf_qa.json.ok = true`) |

Average call: 71.6 s (5,149.93 / 77). Slowest single call: 312.6 s, a `triage:3. Functional Requirements`
prompt-rung call.

## Where the model time actually went

From the 57 `model_call` log events, grouped by role:

| Role | Calls | Model time | Share of logged time | Mean call |
|---|---|---|---|---|
| triage | 29 | 2,644.1 s | 67.1% | 91.2 s |
| interview | 20 | 926.8 s | 23.5% | 46.3 s |
| critic | 3 | 119.3 s | 3.0% | 39.8 s |
| mermaid_reviewer | 2 | 84.1 s | 2.1% | 42.1 s |
| summary | 1 | 74.5 s | 1.9% | 74.5 s |
| plan | 1 | 47.4 s | 1.2% | 47.4 s |
| diagrammer | 1 | 45.6 s | 1.2% | 45.6 s |

**Triage is the cost centre, not review.** It runs once per stakeholder answer (30 answers) and takes
67% of logged model time. The dashboard's `run_summary` says "Model calls: 38 · Model time: 30m 58s ·
Slowest phases: review 21m 17s (22 calls)" — that is wrong by 39 calls and 3,291 s, because
`_record_metrics` (`workflow.py:1236`) only diffs the gateway counter inside the step loop and never
sees the REST-path triage calls. This is Phase 1 finding F-05, now quantified live rather than inferred.

## The rung ladder is the second cost centre

Successful calls by structured-output method: `function_calling` 37, `json_schema` 12, `prompt` 8.
Logged rung timeouts: 16 individual rung-timeout lines (8 `json_schema`, 6 `function_calling`, 2 `prompt`)
plus one "every rung timed out (3 attempt(s))" event. At the 120 s per-chunk read timeout that is
**19 failed attempts = 2,280 s, 44.3% of total model time, spent on attempts that produced nothing.** The
gateway's failure counter reads 18, so one failed attempt is not attributable to a logged timeout line.

Two silent degradations were logged: one answer "could not be structured — stored verbatim as a fact",
and section "3. Functional Requirements" "came back empty — writing a plan stub". Both produced output
that the QA verdict then passed.

## Contamination caveat

Attempts 3 and 4 overlapped from 06:19:54 to 06:52 UTC. Within attempt 4's own log:

| Window | Calls | Model time | Mean call |
|---|---|---|---|
| 06:19-06:52 (attempt 3 running concurrently) | 13 | 1,535.4 s | 118.1 s |
| 06:52 onward (solo) | 34 | 1,532.1 s | 45.1 s |

The solo mean is the number to carry forward: **45.1 s per call**. The 71.6 s run average includes the
contended window. Any future live run must be one run at a time.

## Offline vs live, same commit

| Measure | offline brief | live |
|---|---|---|
| Model calls | 34 | 77 |
| Wall time | 6.59 s | 5,545.95 s |
| PDF pages | 5 | 27 |
| Diagrams | 1 | 4 |
| Ledger items | 12 | 492 |
| Deliverable bytes | 535,149 | 2,071,953 |
| QA verdict | pass | pass |

Offline measures structure, live measures latency. The call-count difference is real: the live path
exercises the ladder retries and the triage loop that `FakeGateway` short-circuits.

## Reference: AutoGen v1 on the same brief

From `TFM_BA_GPT/examples/sample_session/replay/meta.json` (session `sess-demo-washloop`, 2026-11-08):
2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers. v1 recorded no model-call counts
or token usage, so there is no v1 latency or cost baseline.

## Environment note

The run's stderr contains repeated `ConnectionResetError: [WinError 10054]` tracebacks from
asyncio's `_ProactorBasePipeTransport._call_connection_lost` during socket teardown on Windows. These
are raised inside asyncio's own cleanup callback, outside the gateway's `try/except`, so they are **not**
counted in the 18 model failures and did not affect the exit code (0) or the QA verdict. Do not read
them as evidence of provider instability; they are a Windows proactor-loop artifact of closing a
connection the remote already closed.

## What this baseline is and is not

It is a **reference record** for comparison once the redesigned engine exists. It is not a performance
target, and the 92.4-minute wall is not a defect to fix during Phase 1. Performance work belongs to the
phase where the new engine exists and can be measured against this record.
