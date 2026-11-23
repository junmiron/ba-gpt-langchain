# Phase 2 decision records — spike B (items 5–9)

**Task:** t_c1323070 (Phase 2 spike B). **Author:** dev. **Date:** 2026-11-12.
**Record shape** from `docs/redesign/STEP_2_REDESIGN_PROMPT.md` (Phase 2): `Item | What it is (verified, with source) | Fit for BA-GPT v2 | Cost / risk | Verdict | Reason`. Spike A's file did not exist when this run started, so the shape is taken from the plan text rather than from a sibling record.
**Verdict rule:** every external standard, library or pattern gets a record with a reason, including the ones that stay out — *adopt / adapt / skip*.
**Access date for all web sources:** 2026-11-12. Code references are `file:line` at commit `604fbfd` (Phase 0/1 baseline commit).

Baseline numbers used here (measured in Phase 0, not re-run — see `docs/redesign/v2/00-baseline.md` and `docs/redesign/v2/live/00-baseline-live.md`): offline brief 6.59 s wall / 34 model calls, offline transcript 5.77 s wall / 68 model calls (model time 0.0 s because the offline gateway is fake); live session `ba-20261112-061954-1f6124`: 5,545.95 s wall (92.4 min), 77 model calls, 18 failures, 5,149.93 s model time (85.8 min, ≈66.9 s average call). Regression bar: `uv run pytest -q` (590 tests).

| # | Item | Verdict |
|---|---|---|
| 5 | A2A | **Adapt now (export port); adopt later** |
| 6 | AG-UI | **Adapt the vocabulary; skip the SDK and the transport swap** |
| 7 | OpenSpec | **Adopt the convention, not the CLI** |
| 8 | Open Specification | **Skip as a standard; borrow the four-document split** |
| 9 | Elephant-Goldfish Model | **Adopt the pattern as a review stage; skip the plugin** |

---

## 5. A2A — agent-to-agent handoff

**What it is (verified).** Agent2Agent (A2A) Protocol, an open standard for communication between independent agent systems, originally from Google, now hosted by the Linux Foundation. Latest released version **1.0.0** (first stable, released 2026-03-12), previous 0.3.0 / 0.2.6 / 0.1.0. Three layers: canonical data model (normative source is `spec/a2a.proto`), abstract operations (Send Message, Send Streaming Message, Get Task, List Tasks, Cancel Task, Get Agent Card), and protocol bindings (JSON-RPC 2.0, gRPC, HTTP/REST). Core objects: `AgentCard` (JSON metadata at the well-known URI `https://{domain}/.well-known/agent-card.json`), `Task` (stateful unit of work), `Message`/`Part` (text, file references, structured data), `Artifact` (agent output), streaming via SSE, and **push notifications** — asynchronous task updates delivered by HTTP POST to a client-provided webhook URL. v1.0 added multi-protocol support, multi-tenancy, Signed Agent Cards for cryptographic identity. Sources: [a2a-protocol.org/latest/specification/](https://a2a-protocol.org/latest/specification/), [a2a-protocol.org/latest/blog/2026-03-12/...v10...](https://a2a-protocol.org/latest/blog/2026-03-12/a2a-protocol-ships-v10-production-ready-standard-for-agent-to-agent-communication/), [Linux Foundation press release, 2026-04-09](https://www.linuxfoundation.org/press/a2a-protocol-surpasses-150-organizations-lands-in-major-cloud-platforms-and-sees-enterprise-production-use-in-first-year) (150+ supporting organisations, SDKs in five languages, official Python SDK).

**Is there a real receiving agent today?** No. In this repo there is no peer system to hand off to:
- `grep` for `webhook` across `src/` returns no outbound webhook code; the only outbound HTTP is `httpx` GETs in `knowledge.py:343` (research fetch) and the model gateway in `models.py`.
- The output side is file-shaped: `export.py:60` `write_deliverables()`, `export.py:114` `build_metadata()`, `export.py:176` `build_html()`, `export.py:197` `write_pdf()` — Markdown spec, Typst/ReportLab PDF, HTML deliverable, Mermaid diagrams, Q&A trail, metadata manifest with the QA verdict.
- Adoption is real in enterprise platforms (Google, Microsoft, AWS, IBM, Salesforce, SAP, ServiceNow per the LF release), but A2A's own roadmap lists "consolidation of efforts for registry" as *future* work — there is no consolidated public registry of counterpart agents a BA-GPT user could point at in 2026-11. Discovery is "Direct Configuration: pre-configured Agent Card URLs" (spec §8.2).

**Fit for BA-GPT v2.** The only handoff that exists today is a document handoff to a human or a downstream tool. The right shape is an **export port**: a stable artifact manifest (the metadata JSON already built by `build_metadata()`) plus a webhook POST that fires on `phase=done` with the bundle. Design the payload so an A2A server can wrap it later without a re-design: manifest = `AgentCard`-adjacent identity + task id; bundle = `Artifact` composed of `Part`s (text, file references); status = task lifecycle states already present in `SessionState.phase`.

**Cost / risk.** Implementing an A2A *server* means an Agent Card, a task state machine, JSON-RPC bindings, auth, and SSE streaming — the task lifecycle would duplicate `workflow.py`'s phase machine (`intake → interview ⇄ clarify → summary → approval → draft → review ⇄ fix → diagram → deliver → done`, `workflow.py:15`). A new dependency (`a2a-python`) needs owner sign-off under SPEC §12. Building the protocol layer with no counterpart agent is dead weight: nothing exercises it, so drift goes unnoticed.

**Verdict: Adapt (export port now), adopt A2A later.**
**Reason:** the standard is mature and the vocabulary (Task/Artifact/Agent Card/push-notification webhook) is a good fit, but there is no receiving agent in the user's environment today. Ship a file + webhook export whose payload is already shaped like an A2A Artifact and Task, and gate A2A adoption on a named receiver. **Gate 2 question:** name the first receiving system (Jira? Confluence? a partner agent?). If nobody can name one, the export port stands as the deliverable and A2A stays out of the architecture until a partner exists.

---

## 6. AG-UI — standardised agent↔frontend event vocabulary

**What it is (verified).** AG-UI ("Agent User Interaction Protocol", docs.ag-ui.com) is a streaming event-based standard for the agent↔frontend boundary. Specification **1.0 (current)**, with a 1.1 draft. Transports listed in the spec: **HTTP + Server-Sent Events** and HTTP + Protobuf — not WebSocket. Events share base properties (`type`, optional `timestamp`, `rawEvent`, `metadata`; most accept `subagentRunId`). Categories: lifecycle (`RunStarted`, `RunFinished`, `RunError`, optional `StepStarted`/`StepFinished`), text messages (`TextMessageStart`/`TextMessageContent`/`TextMessageEnd`, deltas keyed by `messageId`), tool calls (`ToolCallStart`/`ToolCallArgs`/`ToolCallEnd`/`ToolCallResult`), reasoning (`ReasoningMessageStart`/`ReasoningMessageContent`/`ReasoningMessageEnd`), state (`StateSnapshot`, `StateDelta`, `MessagesSnapshot`), activity (`ActivitySnapshot`, `ActivityMessage`), subagent events, `Raw` and `Custom` passthrough, and draft events (generative UI, meta events). `RunFinished` carries an outcome union: omitted (legacy), `{type:"success"}`, or `{type:"interrupt", interrupts:[…]}` — the client resumes by starting a new run whose `RunAgentInput` includes a `resume` array. Sources: [docs.ag-ui.com/concepts/events](https://docs.ag-ui.com/concepts/events), [docs.ag-ui.com spec 1.0 transports](https://docs.ag-ui.com/spec/1.0/basic/transports/http-sse), [PyPI `ag-ui-protocol`](https://pypi.org/project/ag-ui-protocol/) (Python SDK: `ag_ui.core` types + `ag_ui.encoder` for HTTP streaming, Pydantic-based).

**The transport in the code, determined before comparing.** The current UI is **SSE, not WebSocket**:
- `src/ba_agent/server/app.py:414` `GET /api/sessions/{session_id}/stream` → `StreamingResponse(..., media_type="text/event-stream")` with `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no` (app.py:458-462).
- Frame envelope, `app.py:658` `_sse()`: `{id, ts, type, role, step, payload}`; the `id:` line is the `Last-Event-ID` cursor, deliberately omitted for transient events (id 0).
- Resume semantics: `max(?after=, Last-Event-ID header)` (app.py:421-423), keyset replay in pages of `REPLAY_PAGE_SIZE = 1000` (app.py:41, 431) before switching to the live fanout queue, with overlap skipped by cursor; a 20 s timeout emits a `: keep-alive` comment.
- Live delivery is an in-process per-session pub/sub, `EventFanout` (`events.py:53-62`), 5000-frame buffer; overflow drops the oldest frames and **emits a `warning` event with the count lost** so the UI can tell the user to reload.
- Frontend: vanilla JS `src/ba_agent/web/app.js:483` `STREAM_EVENT_TYPES` (18 names, identical to `EventType` in `events.py:12-30`), one `addEventListener` per type (app.js:495-499). Parity is enforced by `tests/test_stream_event_types.py` — two tests: every server-publishable type has a client listener, and the listener list invents no types.
- Persisted alongside the stream: every non-transient event is written to the event log (`store.py:404`), so a reconnect replays from the last id.

**Mapping the 18 existing event types onto AG-UI 1.0.**

| Existing `EventType` (events.py:12-30) | Payload today | AG-UI 1.0 equivalent | Gap / note |
|---|---|---|---|
| `session` | created/status/phase changed | `RunStarted`, `RunFinished` (with `outcome`), `RunError` | AG-UI runs are request-scoped; a BA session spans many runs. Map session↔`threadId`, each phase transition↔`StepStarted`/`StepFinished`. |
| `step_start` | engine entered a step | `StepStarted` (`stepName`) | 1:1. |
| `step_end` | step finished, with metrics | `StepFinished` | 1:1; metrics go in `metadata` (AG-UI explicitly allows token usage/trace ids there). |
| `token` | streamed model text chunk | `TextMessageStart` / `TextMessageContent` / `TextMessageEnd` | Today a bare chunk with no `messageId` and no start/end markers. Adopting the vocabulary requires emitting the triple. |
| `reasoning` | streamed reasoning (gpt-oss style) | `ReasoningMessageStart` / `…Content` / `…End` | Same triple problem as `token`. |
| `status` | transient notice ("model may be loading…") | no first-class event | `Custom`, or `ActivitySnapshot` if it has a progress state. |
| `question` | question on screen, awaiting the user | `RunFinished` with `outcome: {type:"interrupt", interrupts:[…]}` | This is the strongest fit: AG-UI 1.0 has an interrupt/resume contract. |
| `answer` | user answer recorded | not an event — `RunAgentInput.resume` on the next run | Direction reverses: the client sends, the agent emits. |
| `approval` | approval requested/granted | `RunFinished` interrupt outcome + resume | Same contract as `question`. |
| `ledger` | requirements/facts/risks/assumptions added or updated | `StateSnapshot` / `StateDelta` | Fit is good: the ledger is agent state the UI renders. |
| `spec` | spec section / document updated | `StateDelta` (structured) or `TextMessage*` (rendered text) | Pick one and be consistent. |
| `diagram` | Mermaid produced/updated | `Custom` today; generative UI is draft | No standard artifact event in 1.0. |
| `review` | lint/critic verdicts | `Custom` (or `ToolCallResult` if the critic is modelled as a tool) | No standard equivalent. |
| `tool_call` | agent loop invoked a tool | `ToolCallStart`/`ToolCallArgs`/`ToolCallEnd`/`ToolCallResult` | 1:1, but today it is one frame, not a lifecycle. |
| `artifact` | file written, downloadable | `Custom`; A2A has `Artifact`, AG-UI does not | Note the asymmetry: AG-UI standardises UI events, not deliverables. |
| `warning` | recoverable problem (schema repair, degraded mode) | `Custom` | `RunError` is wrong — the run continues. |
| `error` | step/session failure | `RunError` (`message`, `code`) | 1:1. |
| `log` | free-form debug line | `Raw` | 1:1 by design. |

Coverage: **7 of 18 map 1:1** (`step_start`, `step_end`, `tool_call`, `error`, `log`, `ledger`→state, `reasoning`), 3 map to the interrupt contract (`question`, `approval`, `answer`), 4 map only as `Custom` (`status`, `warning`, `diagram`, `artifact`), 4 need the start/content/end triple the current stream does not emit (`token`, `spec`, plus lifecycle boundaries).

**Fit for BA-GPT v2.** The value is the vocabulary, not the transport — and the transport is already the one AG-UI recommends (HTTP + SSE). Adopting the names gives a frontend that can be swapped for an AG-UI-compatible client, and a stream that other agent products can consume. The interrupt/resume model is a genuine upgrade over the current hand-rolled question queue: it is a defined contract for "the run paused for human input, resume with these answers", which is exactly what `workflow.py:274` (`review follow-up → re-draft … then re-review`) and the approval dialog do today.

**Cost / risk.**
- A full AG-UI adoption means replacing the session-scoped GET stream with a run-scoped POST `/run` + SSE response, and rewriting `app.js`'s 18 listeners and the two parity tests. The current stream supports reconnect-replay from a persisted log and multi-subscriber fanout — AG-UI's request-scoped run model does not carry those, so they stay custom either way.
- 4 of 18 event types have no AG-UI equivalent, so `Custom` events are unavoidable; the standardisation benefit is partial.
- Adding `ag-ui-protocol` as a dependency needs owner approval (SPEC §12). It pulls Pydantic models; the repo already uses Pydantic (`schemas.py`), so the footprint is small.
- Spec 1.0 is current, 1.1 is draft — the vocabulary is still moving (`ReasoningStart`/`ReasoningEnd` names appear alongside `ReasoningMessageStart`/`End`).

**Verdict: Adapt — adopt the AG-UI event names and the interrupt contract, skip the SDK and the transport swap.**
**Reason:** the transport is already SSE and the session-replay/fanout design is load-bearing; the win is naming and the interrupt/resume semantics. Rename `EventType` constants to AG-UI spellings where a 1:1 mapping exists, emit the start/content/end triple for `token`/`reasoning`, and keep `status`, `warning`, `diagram`, `artifact` as documented custom types. Do not add the dependency unless a real AG-UI client is on the roadmap — the mapping table above is the deliverable; a type-name change plus the triple is a small diff, a new SDK is not.

---

## 7. OpenSpec (Fission-AI/OpenSpec) — change-folder and delta model

**What it is (verified).** MIT-licensed spec-driven-development framework for AI coding assistants: TypeScript CLI, `npm install -g @fission-ai/openspec@latest`, **v2.0.0** released 2026-11-11 ("Skills in `.agents/skills`, `/opsx` commands removed"), 1,046 commits, 151 contributors, 74.7k GitHub stars. The workflow is `/opsx: explore → propose → apply → verify → archive` (openspec.dev). Structure (openspec.dev/docs/quickstart, github.com/Fission-AI/OpenSpec/blob/main/docs/concepts.md):

```text
openspec/
├── specs/<capability>/spec.md          # main spec = current agreed behaviour
└── changes/<change-name>/              # one folder per unit of work
    ├── .openspec.yaml                  # change metadata (schema, created, x-* keys)
    ├── proposal.md                     # why + what
    ├── specs/<capability>/spec.md      # delta spec, ONLY under ADDED / MODIFIED / REMOVED / RENAMED headers
    ├── design.md                       # how (only when the change needs one)
    └── tasks.md                        # implementation checklist
```
Requirements are written as `### Requirement: X` / `The system SHALL …` with `#### Scenario: …` WHEN/THEN cases. **Archive** merges each delta into the main spec (ADDED appends, MODIFIED replaces the old requirement, REMOVED deletes) and moves the whole change folder — delta included — to `changes/archive/YYYY-MM-DD-<name>/`. The CLI enforces it: `openspec validate` and `openspec archive` reject delta sections written anywhere other than `specs/<capability>/spec.md`, because archive never merges stray files. Vendor adoption claims on openspec.dev ("a new spec every two seconds", "265,000 developers a month") are **self-reported and unverified** — treat them as marketing, not evidence.

**Fit for BA-GPT v2.** Phase 3 of the plan requires "change management: proposal, delta, approval, archive for spec changes (OpenSpec convention if adopted), with before/after history and affected-section tracking". OpenSpec is the closest existing convention, and its parts map cleanly onto what BA-GPT already produces:
- `proposal.md` ↔ the change intent captured in the summary/approval step (`workflow.py` approval phase; ledger entries of kind `decision`, `workflow.py:349`).
- delta spec with ADDED/MODIFIED/REMOVED ↔ requirement-level changes in the spec deliverable — this is the piece BA-GPT genuinely lacks today: the spec is regenerated as a whole, and the ledger tracks items but not *requirement-level diffs*.
- `design.md` ↔ the architecture/decision content in the spec and `01-diagrams.md`.
- `tasks.md` ↔ the acceptance checklist a business user can read.
- `archive/` ↔ the audit trail a business-analysis deliverable needs (who changed which requirement, when, with what rationale).

**What it replaces:** an ad-hoc change log; the current practice of overwriting the spec deliverable wholesale; "before/after" tracking invented from scratch.
**What it does not cover (complements, not replaces):** the interview, the stakeholder Q&A trail, the ledger's facts/risks/assumptions taxonomy, deliverable rendering (Typst PDF, HTML, Mermaid), and the QA verdict. OpenSpec's specs describe a *system's behaviour*; BA-GPT's specs describe a *business problem and its requirements*. The requirement/scenario format transfers; the "capability tree" framing does not.

**Cost / risk.**
- The CLI is a Node binary. The project is a `uv` Python project with no Node in the toolchain; adding one means a second runtime in CI and in every user's setup.
- Any new file layout must register in `config.yaml` and pass `scripts/config_audit.py` (no dead keys, no drift). A hand-rolled convention is easier to audit than an external tool that writes files the engine does not know about.
- v2.0.0 is 30 hours old at the time of writing and removed `/opsx:*` slash commands — the API surface is moving fast; pinning to a convention is safer than pinning to a tool.
- Adoption is high (stars, commits, 151 contributors), so the convention itself is not fringe.

**Verdict: Adopt the convention, skip the CLI.**
**Reason:** the change-folder + delta model is exactly the change-management shape Phase 3 needs, and it can be implemented in 3–4 files inside the existing spec module (`spec.py` has `SECTION_BY_ID` at `:116`, `assemble_spec` at `:224`, `lint_spec` at `:305`; `deterministic_gaps` is a prompt-contract field in `prompt_context.py:104` consumed by `roles/analysis.py:320`, not a `spec.py` function) with no external dependency. Adopt the *shape* — `changes/<name>/proposal.md`, delta under `ADDED/MODIFIED/REMOVED/RENAMED`, `design.md`, `tasks.md`, dated `archive/` — and the requirement/scenario writing format, because it is a good fit for acceptance criteria. Do not add the Node CLI: the engine can write and validate these folders with the tests it already has, and a dependency the user's environment cannot install is worse than a convention the engine enforces.

---

## 8. Open Specification (open-specification.org, draft v0.1.0)

**What it is (verified — a different project from item 7).** A standard for "defining software in written language", hosted at open-specification.org (repo `davidgibsonp/open-specification`). **Current version 0.1.0 (Draft)**, licensed CC BY 4.0. An Open Specification project is four documents: **PRODUCT.md** (vision, users, success criteria), **ARCHITECTURE.md** (components, relationships, design decisions), **SPECIFICATION.md** (functional requirements, interfaces, edge cases), **ROADMAP.md** (phased milestones v0.1 → v1.0), technology-agnostic by design — "specify outcomes and constraints, not implementation steps". Plus a runtime methodology **OPENSPEC.md** (GitOps loop: Issues → Branches → PRs → CI verification → human review → compound learning; bootstrap protocol; agent operating model; verification contract), issue templates, a writing guide, and language template repos — the Python template is marked **In Development**. Its quality checklist is concrete: Immediate Start Test (can a builder begin within 30 minutes), Multiple Paths Test (2+ valid implementations per component), Equivalence Test, Decision Clarity Test, Milestone Test (v0.1 in a focused session), Agent Test (could an agent write acceptance tests from the spec alone).

**Fit for BA-GPT v2 — as a mapping of existing outputs only.**

| Open Specification document | BA-GPT v2 output that already exists | Gap |
|---|---|---|
| PRODUCT.md | intake + project context (problem, vision, goals, stakeholders, outcomes/metrics) — Phase 3 spec | Already covered by the spec's front sections; no new file needed. |
| ARCHITECTURE.md | `01-diagrams.md` (Mermaid: current architecture, roles, data flow, RAG flow, deliverable pipeline) + system-model sections | Covered. |
| SPECIFICATION.md | the spec deliverable (`assemble_spec`, `lint_spec`, `min_functional_requirements`) | Covered; OpenSpec's SHALL/Scenario format is sharper than the current template. |
| ROADMAP.md | nothing today — deliverables stop at requirements and acceptance criteria | Real gap: BA-GPT has no phased-delivery output. |
| OPENSPEC.md (runtime) | the engine's workflow phases and QA verdict | Different domain: Open Specification's runtime is GitHub Issues + CI; BA-GPT's runtime is the interview. |

**Cost / risk.** The name collides with item 7: OpenSpec's file is `openspec/…`, Open Specification's runtime file is `OPENSPEC.md` — two unrelated standards with near-identical names in the same document set is a confusion hazard for business users. It is a draft (v0.1.0) with no tooling and one in-development template. Its target audience is software builders ("any AI coding agent can build their own implementation"), not business analysts producing a specification for an organisation.

**Verdict: Skip as a standard. Borrow two ideas.**
**Reason:** nothing to build — there is no implementation path for a BA deliverable that assumes GitHub Issues + CI as the execution channel. Worth borrowing: (1) the **four-document split** as a naming convention for the deliverable bundle (vision / architecture / requirements / roadmap), which makes the deliverable discoverable for non-technical readers; (2) the **quality checklist** as lint rules — "Multiple Paths Test" and "Decision Clarity Test" are checkable requirements and belong in `lint_spec`, alongside the existing `min_functional_requirements` gate. Explicitly do **not** create an `OPENSPEC.md` in this repo; it would be confused with the OpenSpec convention adopted in item 7.

---

## 9. Elephant-Goldfish Model (google/elephant-goldfish-model)

**What it is (verified).** An open-source **plugin for coding agents** (Apache-2.0, "not an officially supported Google product"), not a Python library: install into Antigravity (`agy plugin install …`), Claude Code (`claude plugin marketplace add google/elephant-goldfish-model && claude plugin install egm@egm`), Codex CLI, Claude Cowork, ChatGPT Work. Latest release **EGM v0.1.1** (2026-11-06), 194 commits, 41 contributors, 17.9k stars. The model, per the README:

| Role | Context | Responsibility |
|---|---|---|
| **Elephant** | your project, requirements, earlier decisions | explore the problem and draft the specification |
| **Goldfish** | the document and its referenced source material, **without the earlier conversation** | find missing assumptions, unclear requirements, implementation risks |
| **You** | goals and constraints | resolve trade-offs, approve the design, decide what to build |

Skills: `egm-brainstorm` (fresh-reviewer swarm stress-tests the idea → `concepts_brief.md`), `egm-draft` (section-by-section `design_draft.md` with pauses for feedback), `egm-review` (multi-stage review in a "fresh, zero-context session", validates completeness, clarity, self-containment, readiness), `egm-review-loop` ("run a configured group of reviewers for a specific review task" — the README states the built-in draft/design-review workflow targets *software* specifications, and for other documents you choose reviewers and standards here), `egm-drift-report` (compare checked-in documents with current source, weekly cadence recommended), `egm-bootstrap` (recursive README generation for codebase context). Hard dependency: "Goldfish reviews require fresh subagent contexts. If your agent cannot create them, EGM stops the review." Human review via a pull request is an explicit step in the loop; "A review does not replace tests or human judgment." Source: [README](https://github.com/google/elephant-goldfish-model), [docs/getting_started.md](https://github.com/google/elephant-goldfish-model/blob/main/docs/getting_started.md), original essay by Dave Rensin.

**What the code already does (checked before judging).** Phase `REVIEW` is `workflow.py:756-800`: deterministic `lint_spec()` first, then `roles/review.critique()`, with `state.review_rounds` bounded by `config.review.max_review_rounds = 2` (`config.py:216`), and a `REVIEW` event carrying the round and lint report. The critic's prompt (`prompts/critic.md.j2`, 34 lines) receives only `project_name`, the deterministic checker report, the list of section ids, and the draft document — **no interview transcript, no ledger, no answer history**. So the "fresh eyes" half of EGM is already implemented; the critic is a single-shot Goldfish today. What is missing versus EGM: multiple reviewers with distinct lenses in parallel, an explicit concepts brief as a separate artifact, a post-correction consistency check (the loop re-runs lint + critic but never reports *which sections and requirements changed*), and a drift report against a source of truth. There is already one specialist reviewer role (`mermaid_reviewer`, `config.py:192`), so the multi-lens idea has a home in the config.

**Fit as a review stage, not an interview replacement.** The interview (`intake → interview ⇄ clarify → summary → approval`) is where stakeholder context is *acquired*; EGM's Elephant is exactly that context-holding role. The pattern EGM adds sits after the draft: reviewers who see only the document plus its cited sources. For a business specification this is the right shape — an FSD full of unstated assumptions is precisely what a fresh-context reviewer catches — but EGM's built-in standards are software design-doc standards (implementation risk, code fit). The transferable part is the **loop and the isolation rule**, not its document standards.

**Cost / risk.**
- Model calls: the live baseline ran 77 calls / 5,149.93 s model time ≈ 66.9 s per call. Three extra fresh reviewers per round costs ~200 s of model time per round; over the two review rounds that is ~400 s, i.e. **7.8% more model time** on a run whose model time is already 5,149.93 s (85.8 min) inside a 5,545.95 s wall (92.4 min) — and that baseline already carries 18 failed calls. Reviewer count must be a config knob, defaulting to 2, not 5.
- Context isolation is an engineering requirement, not a plugin install: it means building a reviewer call that takes only `spec_markdown` + lint report + cited sources. That is a few lines in `roles/review.py` and a new prompt template, plus tests — no new dependency.
- EGM itself cannot be installed here: it is a plugin for Antigravity/Claude Code/Codex/ChatGPT harnesses. There is nothing to `pip install`. Importing its personas would mean vendoring prompts from an Apache-2.0 repo (permitted with attribution).
- Reviewer noise: "This will provide *a lot* of feedback by design. Take what you think is relevant. Ignore the rest." An FSD for a business user cannot absorb unbounded findings — the existing cap of 8 issues per verdict in `critic.md.j2` is the right constraint to keep.

**Verdict: Adopt the pattern (as a review stage); skip the plugin.**
**Reason:** BA-GPT already has the isolation half of the model in the critic. Adopt three concrete pieces: (1) **parallel fresh-context reviewers** with distinct lenses (completeness, assumption/ambiguity, traceability to FR/NFR ids, feasibility) as configured roles in `config.yaml` under `review`, replacing the single critic while keeping the deterministic lint first; (2) a **consistency check after correction** that diffs the spec against the previous round's spec and reports changed requirements plus conflicts, with owner confirmation before acceptance — this is the "which sections changed" requirement Phase 3 asks for, and it pairs with the OpenSpec delta model from item 7; (3) a **drift report** later, comparing the accepted spec against the actual implementation or against a knowledge-collection source, run on a cadence rather than inside a session. Do **not** replace the interview with the EGM brainstorm stage: the interview is the source of the context the drafter needs, and EGM's own loop assumes a human supplies the goals.

---

## What Gate 2 has to decide (from items 5–9)

1. **A2A:** name the first receiving system. If none can be named, approve the export port (file bundle + webhook on `phase=done`) and leave A2A out of the architecture.
2. **AG-UI:** approve the vocabulary rename and the `interrupt`/`resume` semantics; reject the SDK and the run-scoped transport unless a third-party AG-UI client is actually planned.
3. **OpenSpec:** approve the convention (change folder, ADDED/MODIFIED/REMOVED deltas, dated archive) implemented inside the engine; reject the Node CLI.
4. **Open Specification:** approve borrowing the ROADMAP output (missing today) and two lint rules; reject the standard and its `OPENSPEC.md` naming.
5. **EGM:** approve multi-lens fresh-context reviewers with a config cap (default 2), a post-correction consistency diff, and a later drift report; reject the plugin and reject any change to the interview stage.

**Sources, all accessed 2026-11-12:** A2A spec and blog (a2a-protocol.org), Linux Foundation press release 2026-04-09; AG-UI docs (docs.ag-ui.com) and PyPI `ag-ui-protocol`; OpenSpec (openspec.dev/docs/quickstart, openspec.dev/docs/glossary, github.com/Fission-AI/OpenSpec incl. release v2.0.0 dated 2026-11-11); Open Specification (open-specification.org, draft 0.1.0, CC BY 4.0); EGM (github.com/google/elephant-goldfish-model README, docs/getting_started.md, release v0.1.1 dated 2026-11-06). Code references are file:line in this repo at commit `604fbfd`.
