# Phase 0b live latency + token baseline — DISCARDED / INVALID

> **Not a valid baseline.** The run exceeded the configured 60-minute deadline and did not reach `phase=done`; it ended at `phase=review`, `status=waiting_user`, with five required deliverables missing. Do not use these measurements as the Phase 0b reference.

Measured 2026-11-12T05:40:04.656561+00:00 on commit `604fbfd`. Run root: `e2e_outputs/v2-baseline-live2`; session: `ba-20261112-043910-01d77b`.

The runner reported exit code 1. It completed an in-flight workflow step after the 60-minute deadline; its recorded wall time is retained as observed, not treated as a successful run.

## Run measurements

| Measure | Observed |
|---|---:|
| Wall time (s) | 3653.69 |
| Gateway model calls | 51 |
| Gateway model failures | 12 |
| Gateway model time (s) | 3268.85 |
| Prompt chars (gateway usage) | 218612 |
| Completion chars (gateway usage) | 48682 |
| Total chars (gateway usage) | 267294 |
| Estimated tokens (total chars / 4) | 66824 |
| Requirements in ledger | 64 |
| Diagrams in session state | 0 |
| PDF pages | Not measured — PDF was not generated |
| Generated deliverable bytes | 44256 |
| QA verdict | Not measured — final QA was not reached |
| Final state | `review` / `waiting_user` / awaiting `answer` |
| Missing required deliverables | 5 of 6 |

Gateway call counts and `model_call` log-event counts are different measurements: the gateway reports all calls, while the role breakdown below includes only events categorized as `model_call`.

## Per-role latency from `model_call` log events

Captured 42 log events. Elapsed time is the sum of each event's recorded `latency_ms`; prompt/completion character counts are copied from that event (a zero completion count is reported as recorded).

| Role | Calls | Elapsed (s) |
|---|---:|---:|
| critic | 2 | 77.968 |
| interview | 16 | 727.076 |
| plan | 1 | 51.724 |
| triage | 23 | 1851.202 |

### Individual model-call events

| Role | Step | Model | Method | Elapsed (s) | Prompt chars | Completion chars |
|---|---|---|---|---:|---:|---:|
| plan | plan | q2_0 | json_schema | 51.724 | 2176 | 3959 |
| interview | question:Objectives & KPIs | q2_0 | function_calling | 132.545 | 3551 | 0 |
| triage | triage:Objectives & KPIs | q2_0 | prompt | 285.026 | 3469 | 4713 |
| interview | probe:Objectives & KPIs | q2_0 | prompt | 82.435 | 5928 | 408 |
| triage | triage:Scope In/Out | q2_0 | json_schema | 191.854 | 1877 | 1778 |
| interview | probe:Scope In/Out | q2_0 | function_calling | 136.514 | 5231 | 0 |
| triage | triage:Users, Roles & Personas | q2_0 | function_calling | 47.220 | 1952 | 0 |
| interview | probe:Users, Roles & Personas | q2_0 | function_calling | 31.647 | 5622 | 0 |
| triage | triage:Users, Roles & Personas | q2_0 | function_calling | 48.191 | 2152 | 0 |
| interview | question:Business Processes | q2_0 | function_calling | 38.626 | 5481 | 0 |
| triage | triage:Business Processes | q2_0 | function_calling | 59.034 | 2063 | 0 |
| interview | probe:Business Processes | q2_0 | function_calling | 100.040 | 6230 | 0 |
| interview | question:Data & Integrations | q2_0 | function_calling | 15.189 | 5850 | 0 |
| triage | triage:Data & Integrations | q2_0 | function_calling | 21.271 | 2147 | 0 |
| interview | probe:Data & Integrations | q2_0 | function_calling | 13.074 | 6331 | 0 |
| triage | triage:Data & Integrations | q2_0 | function_calling | 9.850 | 2267 | 0 |
| interview | question:Non-Functional Requirements | q2_0 | function_calling | 11.934 | 6312 | 0 |
| triage | triage:Non-Functional Requirements | q2_0 | function_calling | 17.002 | 2161 | 0 |
| interview | probe:Non-Functional Requirements | q2_0 | function_calling | 7.214 | 6768 | 0 |
| triage | triage:Non-Functional Requirements | q2_0 | function_calling | 26.180 | 2308 | 0 |
| interview | question:Reporting & Analytics | q2_0 | function_calling | 10.918 | 6646 | 0 |
| triage | triage:Reporting & Analytics | q2_0 | function_calling | 50.194 | 2470 | 0 |
| interview | probe:Reporting & Analytics | q2_0 | function_calling | 9.281 | 7169 | 0 |
| interview | question:Constraints & Assumptions | q2_0 | function_calling | 10.789 | 7014 | 0 |
| triage | triage:Constraints & Assumptions | q2_0 | json_schema | 159.694 | 2694 | 4419 |
| interview | probe:Constraints & Assumptions | q2_0 | json_schema | 43.226 | 7308 | 540 |
| interview | gap_analysis | q2_0 | json_schema | 30.295 | 13849 | 1080 |
| triage | triage:Scope boundary | q2_0 | function_calling | 182.324 | 3022 | 0 |
| triage | triage:Service catalog and pricing | q2_0 | json_schema | 147.770 | 2998 | 2208 |
| triage | triage:Payment methods | q2_0 | function_calling | 170.054 | 2995 | 0 |
| interview | gap_analysis | q2_0 | function_calling | 53.349 | 15417 | 0 |
| triage | triage:Scope boundary | q2_0 | function_calling | 56.838 | 3098 | 0 |
| triage | triage:Payment & refunds | q2_0 | function_calling | 67.342 | 3075 | 0 |
| triage | triage:Roles & permissions | q2_0 | function_calling | 45.560 | 3120 | 0 |
| critic | review:critic | q2_0 | function_calling | 45.433 | 19596 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 58.950 | 3080 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 34.514 | 3047 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 49.415 | 3131 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 37.866 | 3040 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 50.529 | 3065 | 0 |
| triage | triage:Specification review | q2_0 | function_calling | 34.524 | 3108 | 0 |
| critic | review:critic | q2_0 | function_calling | 32.535 | 19794 | 0 |

## Deliverable status

Generated files:
- `functional_specification.md` — 44256 bytes

Missing required files:
- `deliverable.html`
- `functional_specification.pdf`
- `interview.jsonl`
- `metadata.json`
- `requirements_summary.md`

The only generated file was a partial `functional_specification.md`. Diagrams were not present in session state; PDF pages and QA are not measured because the PDF/QA phase was not completed.

The prior failed attempt remains separately labelled in `docs/redesign/v2/00-baseline-live-discarded.md`. This report also remains explicitly discarded; it does not replace that record or the Phase 0 offline baseline.

Raw runner metrics are in `baseline_metrics.json`, including the complete per-event `model_call` breakdown and validity status.
