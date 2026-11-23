# Phase 2 — Decision records

One record per choice that changes the architecture. Records stay in this file, and each must close
with a decision and the evidence that produced it. A record with `Status: open` is not a decision —
do not build on it.

---

## DR-001 — Orchestration framework (LangGraph: keep out, or adopt)

**Status: OPEN — deliberately unfilled.** Phase 1 parked this (see `01-assessment.md` §9). Do not
resolve it before DR-002.

### Question

Should v2 replace the hand-rolled phase machine in `workflow.py` (1253 lines, 26 bare phase
assignments, no declared transitions) with a `StateGraph`, keep it with an explicit transition table,
or use LangGraph only for checkpointing?

### Prerequisites (must be answered first)

| # | Must be decided before this one | Where |
|---|---|---|
| OP-1 | Is a capability added as code (role module) or data (`skills.md` entry)? | DR-002 |
| OP-2 | Is the phase set a closed enum or a runtime registry? | DR-002 |
| OP-4 | Does the open-spec document drive the pipeline or describe it? | DR-003 |
| OP-5 | Measured migration cost of `runtime.py` (759 lines) and `store.py` (662 lines) | spike |

### Candidate options (recorded, not ranked)

- **A** — hand-rolled engine + explicit transition table + `workflow.py` split by phase.
- **B** — LangGraph for the phase graph only; roles and artefacts stay as they are.
- **C** — LangGraph everywhere, including the agent loop.
- **D** — hybrid: hand-rolled phases, LangGraph checkpointer for incremental state writes.

### Spike plan (bounded: one weekend, per the plan)

Owner decision at Gate 1 (G1.3, G1.4): there is **no performance work in this redesign**, and no
benchmark exists because there is no redesigned code to measure yet. So the spike is a correctness
spike, not a speed race:

1. Build B on the WashLoop brief only, behind a flag, never in `src/`.
2. Prove the two things the current engine hand-builds: resume after a kill mid-`awaiting="answer"`,
   and a checkpoint that survives a process restart.
3. Do **not** compare wall time against `docs/redesign/live2/baseline_metrics.json`. That record is
   the reference point for the benchmark that runs when the redesigned engine is delivered (Phase 5).
4. Report only: what code `runtime.py`/`store.py` would lose, and what the transition table in
   DR-004 would have to become.

### Evidence already gathered

- The bottleneck is model calls, not graph traversal: per-answer triage alone is 22 calls and
  1251.9 s of model time (41% of the run). A framework swap does not touch it.
- The current run reports only 33 of 63 calls and 1604.9 s of 3031.4 s model time, because usage is
  attributed at step boundaries (`workflow.py:1236-1252`). Not a defect to fix now (no performance
  work in scope); it is a warning that the future benchmark must attribute at the call site or it
  will compare half the run.
- Resume-after-restart already works without LangGraph.
- `Phase.PLAN` is declared and never assigned: the closed enum already misdescribes the pipeline.
- `tests/test_architecture_rules.py` currently fails on `langgraph`, `deepagents`, `create_agent`,
  `StateGraph`, `interrupt`, `Command` in `src/`. Adopting B or C means amending that gate, not
  deleting it.

### Decision

_(empty — Phase 2)_

### Consequences

_(empty — Phase 2)_

---

## DR-002 — Extension model (`skills.md`, registry, benchmark agents)

**Status: OPEN.** Blocks DR-001. Question: is a capability added as a role module or as a
`skills.md` entry? Evidence needed: one capability prototyped both ways, counting the files each
route touches.

## DR-003 — Open-specification relationship (`agent.md` + `skills.md`)

**Status: OPEN.** Question: does the spec file drive the pipeline or describe it? Today neither: the
`Phase` enum and the dispatch dict are the pipeline, and the spec is an output.

## Decisions already made at Gate 1

These are settled and should not be re-opened by Phase 2.

| # | Decision | Recorded in |
|---|---|---|
| G1.1 | The 410-ledger / 46,302-char spec is a symptom of an uncapped ledger, not the target | `01-assessment.md` §11 |
| G1.2 | QA must mean complete, not well-formed | `01-assessment.md` §11, recommendation 8 |
| G1.3 | No performance work in this redesign | `01-assessment.md` §11 |
| G1.4 | No benchmark until the redesigned engine exists; then it runs against the Phase 0 record | `01-assessment.md` §11, OP-3 |
| G1.5 | LangGraph stays parked (DR-001 OPEN) | `01-assessment.md` §9 |
| G1.6 | Localhost only for now, so S1 stays severity M | `01-assessment.md` §11, OP-8 |
