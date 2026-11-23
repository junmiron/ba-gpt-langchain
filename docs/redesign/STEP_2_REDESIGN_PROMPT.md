# BA-GPT v2: Assessment, Research, Redesign and Migration Plan (Step 2, corrected)

**Read first, in this order:**

1. `BA-GPT_V2_REDESIGN_PROMPT_REVIEW.md` — the scope critique this prompt is built on.
2. `docs/REDESIGN_PLAN.md` — Parts 1–6: the analysis, ecosystem research and decisions that already exist. Do not re-derive them; extend them.
3. `handoff.md` — what is built, what is dropped, what is open.
4. `docs/redesign/00-baseline.md` and `docs/redesign/baseline_metrics.json` — the measured Phase-0 baseline this prompt was supposed to produce.

This is the LangChain implementation (`src/ba_agent/`), not the AutoGen one. The AutoGen project (`D:\Code\Ba_gpt\TFM_BA_GPT`, https://github.com/junmiron/ba-gpt) is the v1 reference: its sample session, its event counts and its deliverables are comparison material, not the code being assessed.

## Objective

Assess the current implementation, research the standards and patterns worth adopting, and produce a redesign and migration plan for an enterprise-ready Business Analysis platform in which business users can adjust behaviour without coding. The redesign may **extend or replace** any part of the current architecture — including the hand-rolled orchestration loop — as long as each replacement is argued with evidence and measured against the Phase 0 baseline.

## As-built facts (verify before relying on them)

These correct assumptions carried over from the AutoGen version:

| Assumption | Actual in this repo |
|---|---|
| "LangChain/LangGraph version" | Orchestration is a hand-rolled async state machine in `src/ba_agent/workflow.py` using `langchain-core` runnables only. **LangGraph is now in scope for the redesign** (see Constraints); the current exclusion is a decision, not a law. |
| "React UI streaming over a WebSocket" | FastAPI backend, vanilla-JS frontend `src/ba_agent/web/app.js`, streaming over **SSE** (`EventSource`, line 493), with per-event-name listener parity enforced by `tests/test_stream_event_types.py`. |
| "ChromaDB vector memory" | `src/ba_agent/knowledge.py` is a self-contained hybrid index: provider embeddings + BM25 + substring fallback, in memory. No vector database dependency. Retrieval degrades to BM25 and reports why. |
| "MCP integration exists" | v1 had `mcp_servers/`. v2 has **no MCP implementation**; `export.py` and `mermaid_utils.py` replaced the v1 MCP pipeline with deterministic code. |
| "The laundry-shop sample is the baseline" | The WashLoop sample belongs to v1 (`examples/sample_session`). v2's baseline is now `scripts/baseline_sample.py`, which runs the same WashLoop brief through the current engine (see Phase 0). |

## Operating rules

1. **Work phase by phase, and stop at every GATE.** At a gate, post the findings, list the decisions that need a call, and stop. Do not write anything outside that phase's deliverables after a gate.
2. **Phases 0–2 change no source, config or public asset** (`src/`, `tests/`, `config.yaml`, README, CHANGELOG, the GitHub repo). Running the gates is expected and writes local artefacts under `state/`, `outputs/`, `e2e_outputs/`, `logs/` — all gitignored, none to be committed.
3. **Evidence over opinion.** Every finding cites a file path and line, a test, or a run output. Separate facts, assumptions and recommendations.
4. **Sources for research.** Cite URLs with access dates. Mark anything unverifiable as "unverified". Do not invent standards, versions or statistics.
5. **Adopt, adapt or skip.** Every external standard, library or pattern gets a decision record with a reason, including the ones that stay out.
6. **Keep it small.** Prefer configuration and open standards over custom code. Summary first, details after. No deliverable over about 3 pages unless a diagram needs more.
7. **Never state anything as shipped** that is not implemented.

## Constraints

- **LangGraph is allowed.** The redesign may replace or augment `workflow.py` with LangGraph (checkpointing, `interrupt()` for human turns, durable resume, stores). Phase 2 must produce a decision record for it, and if the verdict is "adopt", Phase 5 must include changing `tests/test_architecture_rules.py` — which currently fails if `langgraph`, `deepagents`, `create_agent`, `StateGraph`, `interrupt` or `Command` appear in `src/` — plus the dependency in `pyproject.toml`. Document what the hand-rolled loop does today (question queue, approvals, budgets, phase metrics) so the graph version reproduces it.
- Local-first stays. Web access (research, benchmark) is opt-in and off by default.
- Existing outputs keep working: Markdown spec, Typst PDF with ReportLab fallback, HTML deliverable, Mermaid diagrams, Q&A trail, metadata manifest with the QA verdict.
- The regression baseline is `uv run pytest -q` (590 tests) plus `uv run python scripts/baseline_sample.py --transcript` on the WashLoop sample.
- Provider choice stays configurable with per-role model lanes; a real human is the default in the interview lane, and a model-simulated stakeholder is labelled as such.
- Any new file or setting must register in `config.yaml` and pass `scripts/config_audit.py` (no dead keys, no drift).
- Business users can edit agents, skills and templates only through the safe-edit controls defined in Phase 4.

## Phase 0: Baseline (done — extend it, do not re-create it)

`scripts/baseline_sample.py` runs the WashLoop brief (the same goal text as the v1 demo, `TFM_BA_GPT/demo/goal.md`) through the current engine and writes `docs/redesign/baseline_metrics.json` plus `docs/redesign/00-baseline.md`.

Measured offline (deterministic `FakeGateway`, no model, no GPU), commit `604fbfd`:

| Measure | brief mode | transcript mode |
|---|---|---|
| Wall time | 8.86 s | 6.82 s |
| Model calls | 34 | 68 |
| Questions / answers / approvals | 5 / 5 / 2 | 3 / 3 / 2 |
| Ledger items (req / facts / risks / assumptions) | 12 (1 / 3 / 1 / 1) | 16 (1 / 3 / 1 / 1) |
| Spec size | 3,619 chars | 3,618 chars |
| PDF pages | 5 | 5 |
| Diagrams | 1 | 1 |
| Deliverable bytes | 535,113 | 535,896 |
| QA verdict | pass | pass |

Phase metrics (calls, model seconds, wall seconds per phase) are in the JSON.

For model latency and token figures, run `uv run python scripts/baseline_sample.py --mode live` against the provider you intend to ship with — the gateway records per-call role, step, model, method, attempts, elapsed and prompt/completion size. **A live baseline is still outstanding**; no provider was reachable when this was written.

v1 reference for the same brief (`TFM_BA_GPT/examples/sample_session/replay/meta.json`, session `sess-demo-washloop`, 2026-11-08): 2,696 s wall, 115 events, 93 agent messages, 18 stakeholder answers, 2 status updates. v1 recorded no model-call or token counts, so those columns have no v1 comparison.

## Phase 1: Current-state assessment (read-only)

Review the implementation in these areas, each with severity-rated findings and file:line references:

- **Architecture:** layering, dependency direction, scalability, extensibility, maintainability. Where the hand-rolled loop compensates for what LangGraph would provide (durable resume, `interrupt()`, stores), and what it costs.
- **Agents/roles:** responsibilities, prompts (`prompts/*.md.j2`), tool use, termination, budgets, guardrails. What v1 rebuilt and what was lost in the port.
- **LangChain usage:** runnables, structured output, retries, provider routing, the rung ladder for structured calls, degradation paths.
- **RAG:** chunking, embedding selection, hybrid retrieval quality, context construction, hallucination controls, how the knowledge collection (templates and style) and approved-session collection are organised, and how the BM25-only fallback is surfaced to the user.
- **Integrations:** what MCP would replace; the deterministic export pipeline (`export.py`, `artifacts/`, `mermaid_utils.py`) versus the v1 MCP pipeline.
- **UX:** onboarding, the interview experience, the settings page, session history, deliverable discoverability.
- **Code quality:** structure, technical debt, hot paths, test coverage holes.

Deliverables in `docs/redesign/`: `01-assessment.md`, `01-recommendations.md` (effort S/M/L, impact L/M/H), `01-diagrams.md` (Mermaid: current architecture, roles, data flow, RAG flow, deliverable pipeline).

**GATE 1:** the owner reviews the assessment and answers the open questions it lists. Phase 1 can
raise questions the code cannot answer (product intent, risk appetite, where a new capability lives);
those are written in `01-assessment.md` as a numbered decision list, and Phase 2 must not start until
each one is answered or explicitly marked "decide in Phase 2". A gate with no decisions listed is not
a gate.

## Phase 2: Research spikes and decision records

One record per item, this shape:

```text
Item | What it is (verified, with source) | Fit for BA-GPT v2 | Cost / risk | Verdict | Reason
```

Items:

1. **LangGraph** — checkpointing, `interrupt()`/`Command(resume)`, stores, durable execution, middleware. Compare against `workflow.py` + `runtime.py` as they are, feature by feature. Verdict required, "keep the loop" is a legitimate answer.
2. **LangChain agent abstractions** — `create_agent` and middleware (note: in LangChain 1.x `create_agent` compiles to LangGraph), versus the explicit loop in `agent_loop.py`.
3. **MCP** — current adoption, security model, and which v1 MCP servers' jobs belong in MCP versus deterministic code.
4. **Agent Skills (`SKILL.md` per skill folder)** — portability, discovery, on-demand loading; define a `skills/` directory the engine can read and a loader that does not load everything into every prompt.
5. **`AGENTS.md`** — the common convention for agent behaviour; compare with per-role prompt templates already in `prompts/`.
6. **A2A** — agent-to-agent handoff. Is there a real receiving agent today? If not, recommend an export port (file plus webhook) first.
7. **AG-UI** — benefit over the current SSE event stream. The comparison is with SSE, not WebSocket; AG-UI's value is a standardised event vocabulary, and the existing `EventType` list is the asset to map onto it. "Skip" is acceptable.
8. **OpenSpec** (`Fission-AI/OpenSpec`) — change-folder and delta model (proposal, spec delta, design, tasks, archive). Decide what it replaces, what it complements, and whether to adopt the convention without the CLI.
9. **Open Specification** (`open-specification.org`, draft v0.1.0, PRODUCT/ARCHITECTURE/SPECIFICATION/ROADMAP) — a different project from OpenSpec; evaluate only as a mapping of existing outputs, do not build it.
10. **Elephant-Goldfish Model** (`google/elephant-goldfish-model`) — a plugin for coding agents, not a library. Evaluate the pattern: context-holding drafter plus fresh-context reviewers, as a review stage in the graph, not a replacement for the interview. Judge it for business specifications, not only software specs.
11. **Memory** — compare human-editable notes (`memory.md` style, a convention not a standard), the current hybrid index, ADR repositories, and graph memory. Map each kind of knowledge (decisions, lessons, assumptions, patterns, preferences, organisational facts) to a store.
12. **Soul / constitution** — is it a separate file at all? Evaluate folding it into one company style-and-values profile, and decide its scope (global, per company, per project).

Deliverables: `02-decision-records.md`, `02-recommended-standards.md`.

**GATE 2:** owner approves the verdicts before any design work.

## Phase 3: Target architecture (adopted items only)

Design only what Gate 2 approved.

- **Roles:** for each, purpose, inputs, outputs, responsibilities, tools, skills, context and memory needs. Behaviour lives in editable files, not in code.
- **Minimal file set:** the smallest set of markdown files covering behaviour, shared project context, skills, company profile and memory. For each file: what it contains, which roles load it, when, its token budget, and the precedence order when files disagree.
- **Project context:** decide whether `idea.md`, `project.md` and `prd.md` stay separate or merge. Define content (problem, vision, goals, stakeholders, outcomes and metrics; scope, constraints, assumptions, methodology; requirements and acceptance criteria), templates and a guided creation flow. Note the repo already has `IDEA.md`.
- **Skills:** `skills/<name>/SKILL.md`, loaded on demand. Cover elicitation, process improvement, benchmarking, architecture review, competitive analysis, product ownership and Scrum support. Business users can edit them.
- **Memory and RAG:** the hybrid design — what belongs in notes, in the retrieval index, in ADRs, and whether a graph is justified.
- **Review stage:** a fresh-context reviewer node (spec and sources only, no interview history) plus a consistency check after any correction: which sections and requirements changed, conflicts flagged, owner confirms before acceptance.
- **Change management:** proposal, delta, approval, archive for spec changes (OpenSpec convention if adopted), with before/after history and affected-section tracking.
- **Integrations:** which are native and which go through MCP, per the Gate 2 verdict. Start with GitHub for spec storage and versioning; Jira, Confluence, Azure DevOps and SharePoint as later adapters. Writes to external systems need owner confirmation. Define sync and conflict handling.
- **Interoperability:** A2A or export port, per the verdict.

Deliverables: `03-future-architecture.md`, `03-diagrams.md`.

**GATE 3:** owner approves the design.

## Phase 4: UX and configuration for non-technical users

Extend the existing settings page (`tests/test_settings_ui_parity.py` guards parity with the API and CLI), do not replace it. Design:

- Project wizard with idea and project templates.
- Template library.
- Agent configuration, skill manager, company profile.
- Memory behaviour settings, workflow settings, integration manager.

**Safe-edit requirements (mandatory):**

- Great defaults: the app works with no configuration.
- Schema validation of edited files and required sections.
- Per-role tool allow-lists; users cannot grant a tool an agent does not have.
- Preview: run a short test on the WashLoop sample before saving.
- Diff, version history, rollback, reset to defaults.
- Threat model for every user-editable text that reaches a model — prompts, skills, templates, knowledge documents — not just the editing UI. `knowledge.py` already blocks unsafe URLs (`UnsafeURLError`); editable content is a second injection path.

Deliverable: `04-ux-redesign.md`, with wireframes (text or Mermaid) and the AG-UI decision from Gate 2.

**GATE 4:** owner approves the UX direction.

## Phase 5: Migration plan and roadmap

- `05-migration-plan.md` — build in slices, each checked against the Phase 0 baseline. Suggested order: engine core and regression, then config files, then MCP/GitHub, then the editing UI, then the review and change flow. If Gate 2 adopts LangGraph, the first slice is the graph rewrite of `workflow.py` plus the architecture-rule test change.
- `05-roadmap.md` — v2.0 scope, next (1–3 months), later (3–6 months), vision (6+ months), assuming one developer. Mark anything that depends on a gate decision.
- `05-risks-and-debt.md` — risks, technical debt and remediation, each with likelihood and impact.

For every roadmap item:

```text
Business value | Technical value | Effort (S/M/L) | Complexity | Dependencies | Risks | Priority | Expected return (Low/Medium/High, one-line reason)
```

No invented monetary or percentage ROI figures.

## Definition of done

- Every claim has evidence, a source, or is labelled assumption/unverified.
- Every standard has an adopt/adapt/skip verdict with a reason, including LangGraph.
- The target design is comparable to the Phase 0 baseline on the WashLoop sample: same deliverables, and a measured change in calls, wall time, tokens and QA verdict.
- The roadmap separates v2.0 from later work.
- Nothing is described as implemented that is not.
