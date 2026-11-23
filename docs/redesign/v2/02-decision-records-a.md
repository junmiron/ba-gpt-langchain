# Phase 2 Spike A — Decision Records: LangGraph, MCP, Agent Skills, AGENTS.md

Task: `t_020bae19` · Date: 2026-11-12 · Method: every external claim below was fetched directly from the
primary source on 2026-11-12 (URLs in §6). Every internal claim is a line reference in this repo, read
in this run. Claims I could not verify first-hand are labelled **unverified**.

Scope: items 1–4 only. Spikes B and C write their own files; the synthesis card merges them.
This document decides nothing about Phase 3 technology (memory layer, integrations, model lanes, PDF
engine) — it records what each of these four things *is*, what it would change here, and a verdict.

## Summary verdicts

| # | Item | Verdict | One-line reason |
|---|------|---------|-----------------|
| 1 | LangGraph / LangChain `create_agent` | **Adapt** | Its HITL + checkpoint primitives are real and already solve a problem v1 hand-rolled badly, but adopting the whole runtime rewrites the run contract, the SQLite event stream and the architecture tests for a marginal durability gain in a single-user local app. |
| 2 | MCP | **Skip** (v2 core), conditional reopen | Nothing in BA-GPT needs a protocol layer today; MCP is only justified when a *third-party* integration is approved, and then as a thin transport over an in-process interface, never around deterministic export. |
| 3 | Agent Skills (`SKILL.md`) | **Adapt** | The format is an open, governed standard and its progressive-disclosure loader is exactly the right shape for role/phase procedural knowledge; the repo has no skills concept, so adopt the format and write the loader, do not import a runtime. |
| 4 | AGENTS.md | **Adopt** | It is repo hygiene for whoever (human or agent) works on this codebase; it is *not* a substitute for the typed per-step prompt contracts already in `src/ba_agent/`. |

---

## Record A-1 — LangGraph vs the hand-rolled loop

### What it is (verified)

| Fact | Primary source (accessed 2026-11-12) |
|---|---|
| LangGraph is a "low-level orchestration framework for building, managing, and deploying long-running, stateful agents … infrastructure for durable execution, streaming, human-in-the-loop, persistence, memory". Version **1.2.20** on PyPI (page states "Data verified by PyPI on Nov 5, 2026"), MIT license, Python ≥3.10. | https://pypi.org/project/langgraph/ |
| LangGraph's own guidance is explicit about *when not to use it*: use it for "advanced needs … a combination of deterministic and agentic workflows, heavy customization, and carefully controlled latency"; LangChain agents are the pre-built option. | same URL |
| Direct dependencies of `langgraph 1.2.20`: `langchain-core>=1.4.7,<2`, `langgraph-checkpoint>=4.3.0,<5`, `langgraph-prebuilt>=1.1.0,<1.2.0`, `langgraph-sdk>=0.4.6,<0.5.0`, `pydantic>=2.7.4`, `xxhash`. `langchain 1.5.0` (current) depends on `langgraph>=1.2.12,<1.3.0` — the LangChain agent API *is* LangGraph underneath. | https://pypi.org/pypi/langgraph/1.2.20/json · https://pypi.org/pypi/langchain/json |
| Execution advances in **super-steps** (Pregel-style message passing); checkpoints are written at super-step boundaries, "not mid-function"; graph writes from a failed attempt are discarded, and "side effects during the node (payments, emails, external writes) are outside that boundary. Application code must make those effects idempotent." | https://docs.langchain.com/oss/python/langgraph/graph-api.md · https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md |
| **Checkpointers** save graph state per **thread** (`thread_id` in config) and are *required* for HITL, memory, time travel (replay/fork from any checkpoint) and fault tolerance (restart from the last successful super-step, including pending writes from nodes that succeeded in a failed super-step). Durability modes: `exit` (fastest, no intermediate state), `async`, `sync`. SQLite backends exist (`SqliteSaver` / `AsyncSqliteSaver`). A conformance suite (`langgraph-checkpoint-conformance`) exists for custom checkpointers. | https://docs.langchain.com/oss/python/langgraph/checkpointers.md |
| **`interrupt()` / `Command(resume=…)`**: calling `interrupt()` inside a node raises `GraphInterrupt`, pauses the graph indefinitely, and surfaces the payload to the client; it requires a checkpointer. Resuming is `graph.invoke(Command(resume=value), config)`. **Verbatim from the docs:** "Because interrupts work by re-running the nodes they were called from, side effects called before `interrupt()` should (ideally) be idempotent" — i.e. everything in the node before the `interrupt()` call runs again on resume. Multiple `interrupt()` calls in one node match resume values by order, scoped to that task. | https://reference.langchain.com/python/langgraph/types/interrupt · https://docs.langchain.com/oss/python/langgraph/interrupts.md |
| **Stores** persist application-defined key-value data *outside* graph state, scoped to namespaces, accessible across threads; semantic search is available by configuring an embedding index; production backends are `PostgresStore`, `MongoDBStore`, `RedisStore`, `UpstashStore` (`InMemoryStore` for dev). Docs state the Agent Server handles checkpointing/stores automatically. | https://docs.langchain.com/oss/python/langgraph/persistence.md · https://docs.langchain.com/oss/python/langgraph/stores.md |
| **Middleware** is the LangChain 1.x agent extension mechanism: hooks before/after each model call and tool step, built-ins for retries, model fallback, summarization, tool selection, rate limits, PII detection and `HumanInTheLoopMiddleware(interrupt_on={...})`. "Middleware is not a separate runtime: hooks run inside the compiled LangGraph that `create_agent` returns", and the whole agent can be dropped as a node/subgraph in a larger `StateGraph`. | https://docs.langchain.com/oss/python/langchain/middleware/overview |
| Retry policies (`retry_policy=…` on nodes) and error-handler nodes that receive a `NodeError` context and can route with `Command` are part of the runtime; `interrupt()` is deliberately *not* routed to error handlers (it uses `GraphBubbleUp`, bypassing retries and handlers). | https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md |

### What BA-GPT does today (verified by reading the code in this run)

| Behaviour | Code |
|---|---|
| Control flow is a deterministic phase loop: `handlers.get(state.phase)` inside `for _ in range(self._step_budget(state))`, capped by `MAX_STEPS_PER_ADVANCE = 40`, halted by `WorkflowHalt`. | `src/ba_agent/workflow.py:59, 62-64, 104-160` |
| Whole `SessionState` is persisted as one JSON blob per save (`state.model_dump_json()`), keyed by session id; resume = re-enter the loop with that state. | `src/ba_agent/store.py:285-291` |
| Crash recovery is a startup sweep, not a checkpoint: every session with status `running` is marked `idle` and logged "run was interrupted by a server restart — press Resume to continue". It scans *all* sessions, so an old interrupted run is still resumable. | `src/ba_agent/runtime.py:143-162` |
| The pause signal is a four-valued enum — `AwaitKind.NONE / ANSWER / APPROVAL / FINISHED` — with the invariant `WAITING_USER ⇔ awaiting ∈ {ANSWER, APPROVAL}` enforced in the loop and tested. | `src/ba_agent/schemas.py:335-343`, `src/ba_agent/workflow.py:109-139` |
| Streaming is a persisted event table plus an in-process fan-out; replay is cursor-based (`events_after(session_id, after_id)`), and the SSE generator subscribes to the fan-out *before* reading the backlog, then drops events with `id <= cursor`. Token events (id 0) are transient and never persisted. | `src/ba_agent/runtime.py:291-314`, `src/ba_agent/server/app.py:435-462` |
| Tool surface: six in-process `@tool` functions and a root-restricted sandbox; `bind_tools(list(tools))` — no registry, no discovery. | `src/ba_agent/tools/chat_tools.py:35,54,71,82,98,126`, `src/ba_agent/tools/sandbox.py` |
| The agent loop is composed from `langchain-core` Runnables; `langgraph`, `deepagents`, `create_agent`, `StateGraph`, `interrupt`, `Command` are forbidden by AST scan and by the dependency manifest. | `tests/test_architecture_rules.py:15-16, 26-60`, `src/ba_agent/agent_loop.py:1` |

### Feature by feature

| LangGraph feature | v1 equivalent | What LangGraph would **replace** | What it would **add** | Cost / risk |
|---|---|---|---|---|
| Checkpointer (`thread_id`, per super-step) | `store.save_state` full-state JSON + startup sweep | The `mark_interrupted` sweep and the manual "save state after every step" calls | Per-step snapshots, replay of prior steps, fork/rollback to an arbitrary checkpoint | Two sources of truth (checkpoint DB vs `sessions` table). v1 already has a documented "two sources of truth" failure mode; a second store must be reconciled with `SessionState`, `RunStatus`, and the UI's resume button. |
| `interrupt()` / `Command(resume=…)` | `AwaitKind` + `WAITING_USER` break in the loop | The awaiting/status bookkeeping and the answer/approval submission path | A standard pause contract; resume value flows back into the paused node | **Node re-execution.** Docs: interrupts work "by re-running the nodes they were called from", so side effects before `interrupt()` must be idempotent. BA-GPT nodes write events, artifacts and ledger entries — replay would duplicate them unless every step is idempotent. That is a redesign, not a swap. |
| Stores (cross-thread memory) | `lessons` table + retriever | Nothing directly | Namespaced long-term memory with embedding-backed semantic search | The repo has no cross-session memory requirement yet (Phase 3 question). Adopting LangGraph stores means adopting its embedding index config, and it competes with the existing BM25 retriever (`rank-bm25` in `pyproject.toml`). |
| Durable execution / fault tolerance | `WorkflowHalt`, per-step try/except, step budget | The ad-hoc error-to-`RunStatus.ERROR` handling | Node-level retry policies, error-handler nodes, restart from last successful super-step, pending-write preservation | The step budget exists precisely because a run can loop. A graph makes the budget a routing property; the *meaning* of "run ended without finishing" has to be re-specified for the UI. |
| Streaming (`values`/`updates`/`messages`) | Persisted event log + SSE fan-out | Nothing — the SSE layer is already replay-correct | Token-level streaming straight from the graph | The event envelope (`id`, `type`, `role`, `step`, `payload`) is the UI contract and the QA artifact source (`pdf_qa.json`). Mapping graph stream modes onto it is adapter work, not a win on its own. |
| Middleware | `prompt_context.PROMPT_CONTRACTS` + explicit budgets in the loop | Nothing | Built-in retries, fallbacks, summarization, PII, rate limits, HITL-on-tool | `create_agent` is the LangGraph runtime; using middleware means abandoning the explicit loop and its tests. The current loop already implements the equivalent guards with fewer dependencies. |
| `create_agent` | Hand-rolled tool loop in `agent_loop.py` | The loop itself | A maintained tool-calling loop, HITL middleware, tested state schema | It "compiles to LangGraph" (the reason `test_architecture_rules.py` forbids it). Replacing a loop the owner can read line-by-line with a factory is a control-flow handover, and it makes the architecture test's premise moot. |
| Subgraphs / `Send` fan-out | Sequential phase handlers | Nothing today | Parallel fan-out with reducers (e.g. several gap analyses at once) | Parallelism changes latency, cost and determinism of the deliverable; only worth it if throughput is a stated requirement (it is not yet). |

### Replace / add / cost, stated plainly

- **Would replace:** `mark_interrupted` (`runtime.py:143-162`), the `AwaitKind` status dance (`workflow.py:109-133`), the manual per-step `save_state` calls, and the tool loop in `agent_loop.py`. Roughly 300–400 lines of hand-written control flow, plus `tests/test_architecture_rules.py` as written.
- **Would add:** standard resume semantics, time-travel debugging, node retries and error handlers, cross-thread stores, and a path to a hosted LangGraph/Agent Server deployment if BA-GPT ever leaves a single laptop.
- **Would cost:** (1) the re-execution/`interrupt()` model forces idempotent steps, which the artifact and event writers are not; (2) a second persistence layer to reconcile with the SQLite `sessions`/`events` tables that the SSE replay and the QA artifacts depend on; (3) six transitive dependency additions and a rewrite of the architecture guard test; (4) a loss of legibility — the phase machine is currently readable in one file and enforced by one test.

### Verdict: **Adapt**

Adopt LangGraph's *semantics* — snapshot-at-boundary resume, an explicit pause/resume primitive, and node-level retry — as design requirements for v2. Do not adopt the runtime wholesale in v2.

Concretely: keep the deterministic phase machine as the top-level graph (that is already the "deterministic + agentic" mix LangGraph is recommended for), and run only the **interview/approval HITL segment** inside a LangGraph subgraph with `AsyncSqliteSaver`, *if and only if* a bounded spike (Spike A1, one session, no test-suite rewrite) proves three things:

1. resume-after-restart is correct without duplicating events or artifacts (idempotent step writers);
2. the existing SSE envelope can carry graph stream events without changing the UI contract;
3. checkpoint state and `SessionState` can be reconciled to one authority.

Flip condition to **adopt**: if v2 needs multi-session durability, cross-thread memory, or a server deployment, then the graph runtime pays for itself and the guard test in `tests/test_architecture_rules.py` should be replaced by a rule that says "control flow lives in one place and every step is idempotent".
Flip condition to **skip**: if BA-GPT stays a single-user local tool, the 400 lines of loop are cheaper to keep than a framework whose durability story is designed for long-running production graphs.

---

## Record A-2 — MCP

### What it is (verified)

| Fact | Primary source (accessed 2026-11-12) |
|---|---|
| The current MCP specification revision is **2026-07-28**; older published revisions are 2025-11-25, 2025-06-18, 2025-03-26, 2024-11-05 and a draft. MCP is "a client-host-server architecture", **stateless** ("every request is self-contained and carries its own protocol version and capabilities"), built on JSON-RPC. | https://modelcontextprotocol.io/specification/2026-07-28/architecture |
| Design principle 3 is the security boundary: "Servers should not be able to read the whole conversation, nor 'see into' other servers" — each client has a 1:1 relationship with one server, and the **host** enforces consent and isolation. Capability negotiation is per request via `_meta.io.modelcontextprotocol/clientCapabilities`. | same URL |
| Transports: **stdio** (local process) and **streamable HTTP** (remote). Server features: tools, resources, prompts; client features: roots, sampling, **elicitation**. | same URL (nav) · https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation.md |
| **Elicitation** lets a server ask the user for input mid-request, in two modes: *form* (structured data with an optional JSON schema) and *url* (redirect for sensitive interactions). Servers **MUST NOT** use form mode for passwords, API keys, tokens or payment credentials; clients **MUST** show which server is asking and offer decline/cancel. Requests are sent as an `InputRequiredResult` inside a reply (multi-round-trip pattern). | https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation.md |
| Tools are "model-controlled", and the spec says applications **SHOULD** always keep a human able to deny invocations, with visible indicators and confirmation prompts. Servers **MUST** validate all tool inputs, implement access controls, rate-limit invocations and sanitize outputs; clients **SHOULD** confirm sensitive operations, show inputs before calling, validate results, set timeouts and log usage. An optional `annotations` field carries `readOnlyHint`/`destructiveHint`/`idempotentHint`/`openWorldHint`-style metadata — and per the MCP security guidance these are **hints, not authorization**; server-side checks are still required on every call. | https://modelcontextprotocol.io/specification/2026-07-28/server/tools.md · https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices |
| The named security failure mode is the **confused deputy**: an MCP proxy that uses a static client ID with a third-party authorization server, allows dynamic client registration, and relies on a consent cookie can hand out authorization codes without real user consent. Conditions: static client ID + dynamic registration + consent cookie + no per-client consent. | same security-best-practices URL |
| Authorization follows OAuth 2.0 (with RFC 9700 best practices), including authorization-server discovery and client registration; a dedicated "Authorization Security Considerations" section exists in the spec. | https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/index |
| The **MCP Registry** is in *preview* ("breaking changes or data resets may occur before general availability"), backed by Anthropic, GitHub, PulseMCP and Microsoft. It hosts *metadata* (`server.json`) pointing at npm/PyPI/Docker packages; it does **not** host code, does **not** do security scanning of server code, and explicitly **does not support private servers**. Namespace ownership is verified via GitHub/DNS/HTTP challenges, with manual takedown. | https://modelcontextprotocol.io/registry/about.md |
| Live registry: querying `https://registry.modelcontextprotocol.io/v0/servers?count=100` returned 30 rows with a `nextCursor` and no total; servers in the public listing were updated 11/12/2026. **Total number of registered servers: unverified** — the API call I made does not expose a count. | https://registry.modelcontextprotocol.io/ |
| Python SDK: PyPI package `mcp` is at **2.3.0** (73 releases) as of 2026-11-12. MCP itself was donated to the **Agentic AI Foundation (AAIF)** under the Linux Foundation. | https://pypi.org/pypi/mcp/json · https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation |
| Repo state: **no MCP code, dependency, config or history** anywhere (`grep -rn -i "mcp" src/ba_agent` returns two comments describing what v1 *used to* do; `pyproject.toml` has no MCP SDK; no `mcp_servers/` dir; no MCP file in git history). | Phase 1 assessment `docs/redesign/v2/01-assessment.md:327-335` (F-31), re-checked this run |

### Which jobs belong in MCP, and which belong in deterministic code

| Job in BA-GPT | Belongs in MCP? | Why |
|---|---|---|
| Deliverable assembly (doc → diagram → PDF → `pdf_qa.json`) | **No — keep deterministic code** | `export.py:1` explicitly calls itself "the deterministic replacement for v1's `terminate_agent` MCP pipeline", and `mermaid_utils.py:3` records why the v1 MCP + `xelatex` route was abandoned (absolute Linux paths baked into YAML, broken on Windows). The QA contract (`pdf_qa.json`, `metadata.json`) is asserted by tests; an MCP-rendered deliverable cannot guarantee it. (F-35) |
| Knowledge retrieval / BM25 + embeddings over local corpus | **No** | It is local, measurable, and already tested. Wrapping it in a protocol adds latency and a transport failure mode for no capability gain. |
| Interview/approval pause (human-in-the-loop) | **No, not as MCP** | MCP elicitation is a *server→client* request for input. BA-GPT's pause is *engine→UI* in the same process. Elicitation would only matter if a third-party server needed user input mid-call. |
| External-system adapters (GitHub, Jira, Confluence, SharePoint) | **Yes, conditionally** | This is the only real gap MCP fills (F-34). Define an in-process `Integration` protocol with read/write methods and tests *first*; MCP becomes a thin transport that lets third-party or vendor servers implement that contract. If the in-process interface is not clean, an MCP server just moves the mess out of the repo. |
| User-supplied tool plugins | **Maybe, later** | Only if the product decision is "users can install third-party integrations". Then MCP is the correct interface — with a pinned SDK version, per-server tool prefixing, allow-listing, and a consent layer, because MCP's own docs warn that annotations are hints and servers are untrusted code paths. |
| Model access | **No** | MCP *sampling* lets a server ask the client to run a model. BA-GPT's gateway already owns model routing and cost measurement; delegating model calls to servers would break the token/latency accounting that Phase 0b measured. |

### Cost / risk

- **Security surface is real and not optional.** Adding MCP means adding a trust boundary the codebase does not have today: input validation, access control, rate limiting, output sanitization (all MUST per spec), plus OAuth if remote servers are used. The confused-deputy class applies to any proxy server we write.
- **Version churn.** Four published revisions plus a draft; registry is preview. Pinning one revision and one SDK version is mandatory, and the repo currently has neither (F-36).
- **No demand.** F-31..F-37 establish that nothing in the running product talks to an external system; the only external I/O is httpx to the model gateway and web fetch (`knowledge.py:330-370`, `models.py`) (F-33).
- **Prior drafts overstate it.** `docs/redesign/v2/_out_of_order/03-diagrams.md:145-156` diagrams "native core, MCP periphery" with servers that do not exist in `src/` (F-37). Do not treat that as an implemented boundary.

### Verdict: **Skip** (for v2 core)

Reason: MCP solves a problem BA-GPT does not yet have. The deterministic pipeline is the product's strongest asset and the v1 failure mode being avoided was *caused* by an MCP-based pipeline. Adopt MCP only when Phase 3 approves a concrete external integration, and then under three preconditions: (1) an in-process `Integration` protocol exists with tests; (2) a pinned SDK + protocol revision is recorded; (3) every MCP tool call is server-side-authorized, not merely annotated. If none of those hold, an adapter class in `src/ba_agent/services.py` is cheaper and safer than a protocol.

---

## Record A-3 — Agent Skills (`SKILL.md` per skill folder)

### What it is (verified)

| Fact | Primary source (accessed 2026-11-12) |
|---|---|
| A skill is **a directory containing at minimum a `SKILL.md`**, with optional `scripts/`, `references/`, `assets/` and any other files. | https://agentskills.io/specification |
| `SKILL.md` is YAML frontmatter + Markdown. Required fields: `name` (1–64 chars, unicode lowercase letters, digits and hyphens only, no leading/trailing or consecutive hyphens, **must match the parent directory name**) and `description` (1–1024 chars, non-empty, should say both *what* it does and *when* to use it). Optional: `license`, `compatibility` (1–500 chars, environment requirements), `metadata` (string→string map), `allowed-tools` (space-separated pre-approved tools, explicitly marked **experimental**). | same URL |
| **Progressive disclosure** is the loading model, with three tiers: (1) metadata (`name` + `description`, ~100 tokens) loaded at startup for *all* skills; (2) the full `SKILL.md` body (<5,000 tokens recommended) loaded only when the skill is activated; (3) bundled resources (`scripts/`, `references/`, `assets/`) loaded only when needed. The spec advises keeping `SKILL.md` under 500 lines and referencing files **one level deep** from the skill root. | same URL |
| A reference validator exists: `skills-ref validate ./my-skill` (library in the `agentskills/agentskills` repo), which checks frontmatter and naming conventions. | same URL |
| Governance: on **2026-10-22** Anthropic donated the Agent Skills name, logo, GitHub organization and `agentskills.io` domain to the **Agentic AI Foundation (AAIF)** under the Linux Foundation — the same body that holds MCP — with Anthropic, Google, OpenAI and other engineers maintaining it as individuals, and a proposed roadmap of versioned releases, a formal proposal process and security guidance. | https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation |
| Adoption, per Anthropic's own announcement: 70+ agent platforms (ChatGPT, Cursor, GitHub Copilot, VS Code), ~1 million skills published, ~280 million installs since the December 2025 open-standard publication. **These are Anthropic's figures; I could not independently verify the counts.** | same URL |
| Individual-harness discovery paths (`.claude/skills`, `.agents/skills`, `.cursor/skills`, Codex disabling via `~/.codex/config.toml`) — **unverified**: reported by secondary sources; I did not fetch each vendor's own docs in this run. The only cross-cutting fact I verified first-hand is the format itself. | — |
| Repo state: no `skills/` directory, no `SKILL.md`, no loader, no skill references anywhere in `src/ba_agent` (grep for `skill` returns nothing). Verified this run. | `src/ba_agent/` |

### Fit for BA-GPT

BA-GPT's real knowledge today lives in two places: 14 Jinja templates in `prompts/` (one per model step:
`question.md.j2`, `critic.md.j2`, `section.md.j2`, `mermaid_review.md.j2`, …) rendered with typed context
contracts (`PROMPT_CONTRACTS`, `src/ba_agent/prompt_context.py:181, 227`), and prose in `docs/`. What is
missing is **procedural, per-domain knowledge that should only appear when it is relevant**: how to phrase
follow-up questions for a specific methodology, the Mermaid conventions that survive review, the PDF QA
checklist, how to triage gaps for a regulated industry. That is exactly what a skill folder is for, and
the progressive-disclosure tiering is exactly the mechanism that avoids putting all of it in every prompt.

### Proposed design (engine-readable, not a dependency)

```
skills/
├── interview-question-quality/
│   ├── SKILL.md
│   └── references/follow-up-patterns.md
├── mermaid-diagrams/
│   ├── SKILL.md
│   └── references/layout-rules.md
├── gap-triage/SKILL.md
├── pdf-deliverable/SKILL.md
└── domain-manufacturing/SKILL.md
```

Loader contract (`src/ba_agent/skills.py`):

1. **Discover once at startup.** Scan `skills/*/SKILL.md`, parse frontmatter, validate against the spec
   constraints (name charset/length, name == directory, description non-empty ≤1024, optional fields).
   Cache the index like `prompts.py` caches the Jinja environment (`@lru_cache(maxsize=1)`).
2. **Tier 1 only in every prompt.** Inject a compact `name — description` list, bounded by a hard cap
   (skill count × ~100 tokens). With 12 skills that is ~1,200 tokens; loading all bodies would be tens of
   thousands. Phase 0b measured 77 model calls and 5,149.93 s of model time on one live run
   (`docs/redesign/v2/live/00-baseline-live.md`), so unbounded prompt growth is the specific thing this
   design must prevent.
3. **Tier 2 on activation.** Add one tool, `load_skill(name)`, to the existing six in `chat_tools.py`. It
   returns the body of the matching `SKILL.md` and records a `SKILL_LOADED` event, so loading is visible in
   the trace and testable. Enforce a per-session budget (max skills per phase) so a run cannot load
   everything anyway.
4. **Tier 3 on demand.** Reference files are read through the existing root-restricted sandbox
   (`tools/sandbox.py`), one level deep from the skill root, per the spec's own advice.
5. **Phase binding.** `config.yaml` maps skill names to phases/roles, so a skill only appears in the
   metadata list of the phase that can use it. This is the "does not load everything into every prompt"
   requirement, and it keeps the existing role templates untouched.
6. **Guard tests.** Mirror `test_architecture_rules.py`: a validator test that rejects a skill whose name
   does not match its directory or whose description exceeds 1024 chars; a body-length test (<500 lines);
   a test that asserts the metadata block injected into a prompt is bounded.

### Cost / risk

- **Skill bodies are untrusted instructions.** A skill is data the model reads as authority. Any bundled
  `scripts/` must not execute without an explicit allow-list; the spec's own `allowed-tools` field is
  flagged experimental and is *not* an authorization mechanism. Skills shipped with the repo are trusted;
  skills uploaded by a user need a trust flag and a review step.
- **Duplication with prompts.** Role templates are per-step system prompts; skills are opt-in knowledge.
  If both try to carry the same rules, we recreate v1's "two sources of truth" bug. Rule to write down:
  *prompt templates define the contract; skills add domain procedure; neither duplicates the other.*
- **Discovery fragility.** Vendor paths differ (`.claude/skills` vs `.agents/skills`); keep one canonical
  repo path and treat external folders as read-only imports.
- **Low cost otherwise.** No new runtime, no protocol, no network: it is a filesystem convention plus a
  ~150-line loader.

### Verdict: **Adapt**

Adopt the *format* (it is an open, governed standard with a public validator, so a skills folder in this
repo stays portable to Claude Code, Codex, Cursor or any other harness) and implement the loader in the
engine. Do not adopt any third-party skill runtime or vendor-specific discovery paths. Start with three
skills — `interview-question-quality`, `mermaid-diagrams`, `pdf-deliverable` — because those map onto
phases that already have tests and a measurable QA contract.

---

## Record A-4 — AGENTS.md

### What it is (verified)

| Fact | Primary source (accessed 2026-11-12) |
|---|---|
| AGENTS.md is "the extra, sometimes detailed context coding agents need: build steps, tests, and conventions that might clutter a README", kept separate from README to give agents "a clear, predictable place for instructions" and to keep human-facing docs concise. | https://agents.md/ |
| **No required fields**: it is plain Markdown with any headings; "the agent simply parses the text you provide". Conflict rule: "The closest AGENTS.md to the edited file wins; explicit user chat prompts override everything." Nested files per subproject are supported and the nearest one takes precedence. | same URL |
| Recommended sections: project overview, dev environment tips, testing instructions, PR instructions, security considerations, "anything you'd tell a new teammate". Agents will attempt to execute programmatic checks listed in the file and fix failures before finishing. | same URL |
| It is an open format stewarded by the **Agentic AI Foundation (AAIF)** under the Linux Foundation, emerged from OpenAI Codex, Amp, Google Jules, Cursor and Factory, and is supported by a long list of agents (Codex, Cursor, Gemini CLI, opencode, Windsurf, GitHub Copilot coding agent, Aider, Zed, RooCode, JetBrains Junie, VS Code, Devin, and others). Example projects with AGENTS.md include `openai/codex` and `apache/airflow`; the main OpenAI repo reportedly has 88 AGENTS.md files (that count is the site's claim — **unverified** by me). | same URL |
| Repo state: no `AGENTS.md` and no `CLAUDE.md` exists in this repository today (verified: `find . -maxdepth 2 -iname "AGENTS.md" -o -iname "CLAUDE.md"` → empty). Agent-facing guidance currently lives in `handoff.md`, `CHANGELOG.md` and `docs/`. | verified this run |

### AGENTS.md vs the per-role prompt templates already in the repo

| Dimension | AGENTS.md | `prompts/*.md.j2` + `PROMPT_CONTRACTS` |
|---|---|---|
| Audience | A coding agent (or human) **working on the repository** | The **product's** model calls: interviewer, critic, writer, diagram, reviewer |
| Lifetime | Session of repo work; read once by the harness | Every phase step, rendered per run |
| Shape | Free Markdown, no schema | Jinja templates with `StrictUndefined` + typed Pydantic context contracts (`prompt_context.py:181, 227`) |
| Enforcement | None; the agent "parses the text you provide" | Fail-fast: a prompt rendered with a context that violates its contract raises `PromptContextError` before any model sees it |
| Scoping | Nearest file wins, chat prompts override | Selected per phase/role in code (`roles/*.py` → `render(...)`), 12 call sites across five role modules |
| What it can guarantee | That an agent knows the commands and conventions | That a given model step receives exactly the fields it needs |

They are not alternatives. AGENTS.md is a **developer contract for the repo**; the role templates are a
**runtime contract for the model**. The one thing AGENTS.md can do that no current file does is make the
gate machine-readable for whatever agent is next in the repo: CI today runs `mypy src`,
`python scripts/config_audit.py`, `node --check src/ba_agent/web/app.js`, `pytest -q` and
`python scripts/e2e_offline.py` (`.github/workflows/ci.yml:42-58`), and none of that is stated in a
single predictable file.

### Cost / risk

- **Risk of dilution.** If AGENTS.md starts carrying BA role behaviour ("ask open questions, avoid leading
  questions"), those rules leave the tested prompt contracts and become unenforceable prose. Keep it to
  repo-level facts: commands, architecture rules, what not to break, where decisions live.
- **Drift.** A living file needs a owner; `handoff.md` already shows how a stale status document misleads
  ("Phases 0–3 are complete … Phase 4 is dropped", which is now being reopened). Put a "last verified"
  line in AGENTS.md and update it with each phase.
- **No cost otherwise.** One file, no runtime, no dependency.

### Verdict: **Adopt**

Add `AGENTS.md` at the repo root, containing: the gate commands (the five CI steps above), the invariant
list the tests already encode (no LangGraph without a decision record; control flow in `workflow.py`;
`WAITING_USER ⇔ awaiting ∈ {ANSWER, APPROVAL}`), the "ask before adding a dependency or changing the
schema" rule, and pointers to `docs/redesign/v2/` for decisions. Explicitly state what it is *not*: it
does not define role behaviour, and it must not duplicate `prompts/`.

---

## 6. Sources

All accessed **2026-11-12**, primary pages fetched directly (not via search snippets where the claim
matters).

1. LangGraph package + positioning — https://pypi.org/project/langgraph/ (v1.2.20)
2. LangGraph dependency graph — https://pypi.org/pypi/langgraph/1.2.20/json ; LangChain umbrella — https://pypi.org/pypi/langchain/json (v1.5.0 → `langgraph>=1.2.12,<1.3.0`)
3. Graph API / super-steps — https://docs.langchain.com/oss/python/langgraph/graph-api.md
4. Checkpointers, threads, durability modes, conformance suite — https://docs.langchain.com/oss/python/langgraph/checkpointers.md
5. Interrupts and resume semantics — https://docs.langchain.com/oss/python/langgraph/interrupts.md ; https://reference.langchain.com/python/langgraph/types/interrupt
6. Fault tolerance, retry, error handlers, idempotency warning — https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md
7. Persistence: checkpointer vs store table — https://docs.langchain.com/oss/python/langgraph/persistence.md
8. Stores / semantic search — https://docs.langchain.com/oss/python/langgraph/stores.md
9. Middleware overview, HITL middleware, subgraph composition — https://docs.langchain.com/oss/python/langchain/middleware/overview
10. MCP architecture & design principles (rev 2026-07-28) — https://modelcontextprotocol.io/specification/2026-07-28/architecture
11. MCP tools spec (HITL requirement, MUST/SHOULD security list, optional annotations) — https://modelcontextprotocol.io/specification/2026-07-28/server/tools.md
12. MCP elicitation (form/url modes, sensitive-data rule) — https://modelcontextprotocol.io/specification/2026-07-28/client/elicitation.md
13. MCP security best practices (confused deputy) — https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
14. MCP registry (preview, namespace auth, no private servers) — https://modelcontextprotocol.io/registry/about.md ; live API https://registry.modelcontextprotocol.io/v0/servers
15. MCP Python SDK version — https://pypi.org/pypi/mcp/json (2.3.0)
16. Agent Skills specification (fields, constraints, progressive disclosure, validator) — https://agentskills.io/specification
17. Agent Skills governance + adoption figures — https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation
18. AGENTS.md convention (format, precedence, ecosystem, AAIF stewardship) — https://agents.md/
19. Repo facts — `src/ba_agent/workflow.py:59, 104-160`; `runtime.py:143-162, 291-314`; `schemas.py:335-343`;
    `store.py:285-291`; `server/app.py:435-462`; `tools/chat_tools.py:35-126`; `prompt_context.py:181, 227`;
    `prompts.py:1-45`; `tests/test_architecture_rules.py:15-60`; `.github/workflows/ci.yml:42-58`;
    `docs/redesign/v2/01-assessment.md:327-355` (F-31..F-37); `docs/redesign/v2/live/00-baseline-live.md`.

**Explicitly unverified in this spike:** total MCP registry server count; Anthropic's 1M skills / 280M
installs / 70+ platforms figures (vendor-reported); per-harness skill discovery paths; the "88 AGENTS.md
files in the main OpenAI repo" claim.

## 7. What these records hand to Phase 3

| Handoff | Question Phase 3 must answer |
|---|---|
| A-1 | Is multi-session durability or a server deployment a v2 requirement? If yes, LangGraph adoption (not adaptation) becomes the default. |
| A-2 | Which concrete external integrations, if any, are approved — and is an in-process `Integration` protocol sufficient? |
| A-3 | Which three skills carry real procedural knowledge, and who owns them? |
| A-4 | Who maintains AGENTS.md, and what happens to `handoff.md`, which currently duplicates it informally and is stale? |
