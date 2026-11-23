# Phase 1 assessment (v2) — consolidated

Roll-up of three read-only audits of the current engine, all performed on commit `604fbfd` in `D:\Code\Ba_gpt\Ba_langchain` on 2026-11-12.

| Part | Card | Sections | Findings |
|---|---|---|---|
| 1a | `t_d4959a02` | 1 Architecture · 2 Agents and roles · 3 LangChain/LangGraph | 16 |
| 1b | `t_c980a4ae` | 4 RAG · 5 MCP | 21 |
| 1d | `t_eea68b1b` | 6 UX · 7 Code quality | 23 |

No source file was changed by this assessment. This document supersedes `01-assessment-part-b.md` and `01-assessment-part-c.md`, which stay on disk for provenance. Finding IDs were renumbered `F-01`..`F-60` so they are unique across the document; the part-local IDs (`F-A1`, `F-D3`, `F-F1`, …) are mapped in Appendix B. Each finding's evidence line is carried over verbatim from its source audit.

**Scope of this document.** Phase 1 is an assessment of what exists, not a decision log. No technology is excluded going into the redesign: the LangGraph guard test in `tests/test_architecture_rules.py` describes the current codebase, not a v2 constraint. Items marked **recommendation** are candidates for Phase 3, not approved work. Labels: **fact** (read in code or observed in a run), **assumption** (inferred, with the check that would confirm it), **recommendation** (proposed change). Severity: **Critical** (silently corrupts output or blocks the redesign), **Major** (structural risk or real gap), **Minor** (edge case or cleanup), **info** (verified, no defect — recorded so the coverage map is honest).

**Rollup: 1 Critical · 22 Major · 36 Minor · 1 informational = 60 findings.**

## Baseline numbers this assessment uses (Phase 0, `t_85a50e0d`)

```bash
PYTHONPATH= uv run pytest -q          # 590 passed, 1 deselected, 197.09 s
uv run python scripts/e2e_offline.py  # brief mode: 34 model calls, 6.59 s wall, 5 PDF pages, QA ok, exit 0
```

Phase 1a re-ran the suite in its own session (590 passed, 1 deselected, 175.83 s) plus a 45-test orchestration slice (45 passed, 13.64 s). `uv run python -c "import langgraph"` → `ModuleNotFoundError`. **Parts 1a, 1b and 1d measured no live model latency and no real embedding behaviour**: every run they performed used the fake/toy gateway, and `data/` holds a single document. The live figures, measured separately in Phase 0b (`t_e382e90a`) after these parts were written, are in `live/00-baseline-live.md`: wall 5,545.95 s, 77 model calls, 18 failures, 5,149.93 s model time, 27 PDF pages, 4 diagrams, QA pass. Anything below that says "not measured" still stands as unmeasured at the time of writing.

## Commands actually run (outputs read, not assumed)

| Command | Result | Part |
|---|---|---|
| `PYTHONPATH= uv run pytest -q` | 590 passed, 1 deselected, 175.83 s | 1a |
| `PYTHONPATH= uv run pytest tests/test_architecture_rules.py tests/test_agent_loop.py tests/test_langchain_core.py tests/test_retriever.py tests/test_question_queue.py tests/test_gap_budget_leak.py tests/test_pipeline.py -q` | 45 passed, 13.64 s | 1a |
| `uv run python scripts/e2e_offline.py` | full offline interview → deliverables, all QA checks ok, exit 0 | 1a |
| AST import scan of `src/ba_agent` (Appendix A) | no cycles; dependency direction one-way | 1a |
| `PYTHONPATH= uv run pytest tests/test_chunking.py tests/test_retriever.py tests/test_knowledge_vector_index.py tests/test_knowledge_url_indexing.py tests/test_embedding_selection.py -q` | 24 passed, 1.21 s | 1b |
| `grep -rn -i "mcp" src/ba_agent --include="*.py" tests --include="*.py"` | 2 hits, both comments | 1b |
| `uv pip list \| grep -i -E "mcp\|modelcontext"` | empty | 1b |
| `git log --all --diff-filter=A --name-only \| grep -i mcp` | empty | 1b |
| `find . -iname "*mcp*" -not -path "./.venv/*" -not -path "./.git/*" -not -path "*/__pycache__/*"` | empty | 1b |
| `uv run ruff check src tests scripts` | All checks passed! | 1d |
| `uv run ruff format --check src tests scripts` | 105 files already formatted | 1d |
| `uv run mypy src` | exit 1 — `ModuleNotFoundError: No module named '6ec57f84c680d3a3778b__mypyc'` | 1d |
| `PYTHONPATH= uv run pytest --collect-only -q` | 590/591 collected (1 deselected) in 0.60 s | 1d |
| `grep -rcE "^(async )?def test_" tests/*.py` (summed) | 538 test functions | 1d |
| `grep -rn "except Exception" src/ba_agent --include="*.py" \| wc -l` | 46 | 1d |
| `grep -c "focus-visible" src/ba_agent/web/styles.css` | 1 | 1d |
| `grep -n "panel" src/ba_agent/web/app.js` | 2 hits, both prose (app.js:326, app.js:642) | 1d |
| `git ls-files \| grep -c "^scratch_e2e/"` and `^vendor/` | 0 each | 1d |
| `ls scratch_e2e \| wc -l` | 199 | 1d |

---

## 1. Architecture

### 1.1 What the system actually is

**Fact — the engine is a deterministic phase state machine owned by code, not an agent loop.** `WorkflowEngine.advance` runs a bounded `for` loop over a phase→handler dict (workflow.py:76-88) and stops when a human is needed, the run is `DONE`, or the step budget is exhausted (workflow.py:104-188). The model never decides who speaks next; roles only produce content for the phase the engine chose (workflow.py:3-4). Phases: `intake → interview ⇄ clarify → summary → approval → draft → review ⇄ fix → diagram → deliver → done` (workflow.py:15).

**Fact — dependency direction is clean and acyclic.** Top-level edges (from the Appendix A scan):

```
config, schemas, events, jsonx, sanitize        (foundation — no internal deps except jsonx)
        ↑
store, models, mermaid_utils
        ↑
knowledge, retriever ── services (DI container: services.py:26-33)
        ↑
context, prompts, prompt_context, spec, tools, artifacts
        ↑
roles/{analysis,interview,review,diagram,writing}
        ↑
workflow  (imports roles + spec + export + context)
        ↑
runtime, agent_loop
        ↑
server/app, cli, export
```

No module higher in this stack is imported by a lower one, and the AST scan found no cycles. Reproduce: Appendix A, or `grep -rn "import ba_agent.workflow" src/ba_agent/roles` (0 hits — roles never reach back into the engine).

**Fact — the decision "no LangGraph, code owns control flow" is a pinned architectural rule with a guard test.** `tests/test_architecture_rules.py:26` forbids importing `langgraph`/`deepagents` and names `create_agent`/`StateGraph`/`interrupt`/`Command`; :46 asserts `langgraph` and the umbrella `langchain` package are not dependencies. Both pass (45-test run above). `pyproject.toml:15-17` pins only `langchain-core`, `langchain-openai`, `langchain-text-splitters`.

**Fact — persistence is SQLite-side and per-step.** Every engine iteration writes the whole `SessionState` (`workflow.py:123, 166, 196` → `store.save_state`, store.py:308). A server restart re-marks interrupted runs as resumable (`runtime.py:143-162`), and `/resume` re-schedules `advance` (runtime.py:418-427).

### 1.2 Findings

**F-01 · Major · fact + recommendation — the chat endpoint blocks the HTTP request on model calls, contradicting the runtime's own contract.**
`runtime.py:4-5` states "HTTP handlers never wait on the model"; `POST /api/sessions/{id}/chat` awaits the whole agent loop inline (server/app.py:400-405 → runtime.py:450-519 → up to 6 model iterations, agent_loop.py:260-271). With a 30B local model that is minutes of a hung request. Reproduce: start `uv run python scripts/demo_offline.py --port 8769` and time `curl -X POST localhost:8769/api/sessions/<id>/chat -d '{"message":"hi"}'` against a live gateway. Fix direction: route chat through `schedule(session_id, "chat")` like `answer`/`approve` do (runtime.py:411, 416) and stream the reply over the existing SSE channel.

**F-02 · Major · fact + recommendation — `workflow.py` fuses five concerns in one 1253-line module.**
The state machine (workflow.py:76-197), budget arithmetic (:1041-1058), the question queue and dedup (:1060-1202), artifact writing (:1220-1231) and metrics attribution (:1233-1253) all live in one class. This is not merely size — the concerns are unrelated (queue semantics vs. cost accounting). It makes the engine hard to extend: e.g. adding a new question *source* requires touching three separate helper families. Split direction: `questions.py` (queue + dedup + budget), `metrics.py`, keep `workflow.py` as the transition table. Severity is Major rather than Critical because the seams are already internal methods with clean signatures.

**F-03 · Minor · fact + recommendation — the agent loop bypasses the `Services` container.**
`agent_loop.py:25` imports `ModelGateway` directly while every role receives `services.gateway` via the DI container (services.py:26-33). Harmless today; it means a test harness or a second config instance has to wire two different ways of reaching the gateway.

**F-04 · Minor · fact — usage accounting has dead fields.** `ModelGateway.usage` defines `tokens_in`/`tokens_out` (models.py:198-199) and nothing ever writes them — `grep -rn tokens_ src/ba_agent` returns only those two lines. All accounting is char-based (models.py:488-489). Either populate from the provider's usage payload or drop the fields; a token budget that reads `tokens_in` would silently see 0.

**F-05 · Minor · fact + recommendation — module-level singletons for the manager and gateway.**
`get_manager` (runtime.py:752-759) and `get_gateway` (models.py:845-852) cache one global instance. `get_gateway(config)` rebinds only when passed a *different* config object (models.py:850), so hand-built `AppConfig`s (CLI `--provider`, test harnesses) can silently share the first gateway created. Reproduce: `uv run pytest tests/test_provider_switch.py -q` passes, but a two-config test would expose the aliasing. Recommendation: inject services explicitly, keep the singleton only at the server entry point.

**F-06 · Minor · fact — every inner loop is budgeted, including the stall path.** Question ceiling (workflow.py:473, 1174-1176), gap rounds (:599-627), review rounds (:782, 875-885), summary rejections (:355-368), diagram revisions (:899), and the outer step budget derived from all of them (:1041-1058). When the derived budget is exhausted the session is set `IDLE` with a "press Resume" error rather than left as a phantom "running" (:168-187) — verified by the stall-handling comments and the e2e_offline run reaching `phase==done` (exit 0). This is load-bearing complexity; do not simplify.

**F-07 · Minor · assumption — whole-state writes per step.** Each `advance` iteration serializes and saves the full `SessionState` (workflow.py:123, 166, 196; store.py:308). For a 40-question interview this is negligible (offline run: 6.59 s wall, Phase 0 baseline), but with long transcripts it is O(state) per step. Confirm with Phase 0b live numbers before changing anything.

---

## 2. Agents and roles

### 2.1 Role inventory (what "agents" are in v1.0.0)

Twelve named roles exist (config.py:181-194). Eleven are single structured/prompt calls — they are **call sites, not agents**: a prompt template, an output schema, and a degradation path. Only the chat channel runs a tool loop.

| Role | Prompt | Output | Where it is called | Degradation on failure |
|---|---|---|---|---|
| `plan` | prompts/plan.md.j2 | `PlanResult` | interview.make_plan (interview.py:39) | static 8-subject agenda (interview.py:13-26, 63-74) |
| `interview` | question/probe/gaps.md.j2 | `QuestionDraft`, `ProbeDecision`, `GapAnalysis` | interview.py:125, 188; analysis.py:319 | close subject / deterministic gaps only (interview.py:229-239; analysis.py:344-358) |
| `triage` | triage.md.j2 | `TriageResult` | analysis.triage (analysis.py:100) | answer stored verbatim as a fact (analysis.py:127-142) |
| `summary` | summary.md.j2 | `SummaryDoc` | analysis.summarise (analysis.py:400) | deterministic ledger projection (analysis.py:364-397) |
| `writer` | section.md.j2 | markdown | writing.write_section (writing.py:35) | empty section → lint blocker (writing.py:68-78; spec.py:309-316) |
| `use_cases`, `glossary` | use_cases/glossary.md.j2 | markdown | writing.py:85, 135 | shape normalised in code (writing.py:130-178) |
| `critic` | critic.md.j2 | `CriticVerdict` | review.critique (review.py:75) | lint-only verdict (review.py:28-38, 99-109) |
| `diagrammer`, `mermaid_reviewer` | diagram/mermaid_review.md.j2 | `DiagramSet`, `MermaidReviewResult` | diagram.py:33, 150 | keep validator verdict (diagram.py:186-191) |
| `human` | human.md.j2 | `StakeholderAnswer` | workflow._simulate_stakeholder_answer (workflow.py:287-327) | fall back to a real person (workflow.py:310-319) |
| `chat` | chat_agent.md.j2 | tool loop | runtime._chat_step (runtime.py:455-519) | plain no-tools answer (agent_loop.py:229-247) |

**Fact — prompts are single-source Jinja templates with typed contracts.** `render()` validates the context against a per-template pydantic model before any model call (prompts.py:45-61; prompt_context.py docstring lines 1-10, `_Contract` :26 with `extra="forbid"`), so a wrong variable name fails offline in milliseconds. Guard test: `tests/test_prompt_contracts.py` (in the 590-test pass).

**Fact — anti-repetition is enforced in code, not by prompt.** `_already_asked` + `question_is_duplicate` (workflow.py:1060-1077; schemas.py:265) reject rephrased questions before they reach the stakeholder, and queued-but-unaffordable blockers are recorded as open questions rather than lost (workflow.py:828-849). Tests: `test_question_repeat.py`, `test_question_queue.py`, `test_gap_budget_leak.py` (all pass).

**Fact — critic status is re-derived from blockers.** A critic claiming "complete" while blockers exist is overridden (review.py:119-123); lint blockers are never crowded out of the issue list (review.py:62-72).

### 2.2 Findings

**F-08 · Major · fact + recommendation — the chat agent has no conversation memory.**
`run_agent` accepts `history` (agent_loop.py:206) but the runtime never passes it: the `_chat_step` call at runtime.py:492-500 supplies only `system_prompt`, `user_message`, `tools`, `gateway`, `model`. Each chat turn therefore starts a fresh transcript; the model cannot see what it said or what tools it already called in a previous turn. Reproduce: in a live session, chat "list requirements", then "what did you just show me?" — the second turn has no prior messages in its input. Fix direction: persist per-session chat messages in the store and pass them as `history`.

**F-09 · Minor · fact + recommendation — the chat iteration budget is a hard-coded default, unlike every other budget.**
`max_iterations: int = 6` (agent_loop.py:208) is not config-backed and not UI-settable (the settable sections are listed at runtime.py:588-604). All interview/review/diagram budgets are config values with bounds (config.py:197-234; runtime.py:608-628). Recommend moving it into config for symmetry and tunability.

**F-10 · Minor · fact + recommendation — tool descriptions are one-line docstrings.**
The six chat tools are defined with `@tool` and a single-sentence docstring (chat_tools.py:35-143); none states when *not* to use it or expected error shapes. LangChain's own guidance is explicit descriptions (see §3). Minor, because the chat prompt compensates ("Before claiming anything … call a tool", chat_agent.md.j2 line 5-6).

**F-11 · Minor · fact + recommendation — simulated stakeholder answers reach the ledger unlabelled.**
`QuestionState.answer_source` records `"human"`/`"simulated"` (schemas.py:676), but triage merges the answer text into ledger items without provenance (workflow.py:265; analysis.py:33-97 — `LedgerItem` carries `source_q`, not answer source). The simulator is only active when the human lane is explicitly bound to a model (`_human_model`, workflow.py:281-285) and the prompt labels its output as synthetic (prompts/human.md.j2 line 1, 6). Recommendation: carry `answer_source` into the QA report and the open-questions section so a demo-generated spec is distinguishable from an elicited one.

---

## 3. LangChain / LangGraph usage

### 3.1 What is actually imported

Verified by grep (`grep -rn "from langchain" src/ba_agent`), 7 files only:

| Feature | Where | Notes |
|---|---|---|
| `ChatOpenAI` + `bind_tools` + `astream` + `with_structured_output` | models.py:24, 306-330, 804-806, 742, 471 | the gateway is a thin wrapper over these |
| Messages (`System/Human/AI/ToolMessage`) | agent_loop.py:23, models.py:23 | |
| `Runnable`, `RunnableLambda`, `RunnableParallel` | agent_loop.py:24, 98-199 | the chat pipeline |
| `BaseTool`, `@tool`, `Tool(...)` | chat_tools.py:14, models.py:343 | |
| `BaseRetriever`, `Document` | retriever.py:18-19, 52 | adapter over the SQLite BM25+vector index |
| `RecursiveCharacterTextSplitter` | knowledge.py:59-81 | optional; paragraph fallback exists |
| Callback manager types | retriever.py:14-17 | signatures only — `run_manager` is never used |

LangGraph: imported nowhere, not installed (`uv run python -c "import langgraph"` → `ModuleNotFoundError`), and forbidden by the guard test (test_architecture_rules.py:26, 46). LangSmith/LangChain callbacks: absent; observability is the custom event emitter (events.py:53-99, runtime.py:274-311).

### 3.2 Feature-by-feature, checked against official docs (accessed 2026-11-12)

**Fact — the agent loop is a hand-rolled Runnable pipeline.** `build_agent_chain` composes `context_policy | RunnableParallel({"reply": llm, "messages": identity}) | tool_executor` (agent_loop.py:179-198), and `run_agent` re-invokes it until a turn has no tool calls (agent_loop.py:260-272). The official docs define an agent as "a model calling tools in a loop" and prescribe `create_agent` with middleware as the standard harness: https://docs.langchain.com/oss/python/langchain/agents (accessed 2026-11-12). The project's own test calls this pattern the thing it rejects (test_architecture_rules.py:56).

**Fact — structured output uses `with_structured_output(schema, method=..., include_raw=True)` across a three-rung ladder** `json_schema → function_calling → prompt+repair` (models.py:364-388, 412-695). The reference confirms `ChatOpenAI.with_structured_output` supports exactly `function_calling`, `json_mode`, `json_schema` and `include_raw`: https://reference.langchain.com/python/langchain_openai/chat_models/base/ChatOpenAI/with_structured_output (accessed 2026-11-12). **Fact:** `json_mode` is never used. **Assumption:** with OpenAI-compatible local servers (LM Studio, Strata) `json_mode` is often the most reliable middle rung for weak models that reject strict schemas; the check that would confirm this is a live A/B on the Strata lane (Phase 0b hardware). **Recommendation:** add `json_mode` between `function_calling` and `prompt` in `_ladder` (models.py:374-381).

**Fact — the "prompt" rung is bespoke, not framework.** Schema JSON is injected into the system prompt and the reply is repaired via `extract_json` + a correction message appended to the transcript (models.py:454-467, 613-622), with one final uncapped attempt (models.py:626-684). **Assumption:** this is the load-bearing part of the gateway for small quantised models; `probe_tools` (models.py:332-360) exists because OpenAI-compatible servers do not always declare tool capability. It is essential complexity, not incidental — keep it in v2 but factor it out of `models.py` (see F-02).

**Fact — the retriever follows the documented `BaseRetriever` pattern** (`_get_relevant_documents` / `_aget_relevant_documents`, retriever.py:67-73) per https://reference.langchain.com/python/langchain_core/retrievers/BaseRetriever (accessed 2026-11-12). Ranking (BM25+cosine fusion) stays in `KnowledgeService` (knowledge.py:634-709); the adapter only maps results to `Document` (retriever.py:24-36). **Fact:** the sync path deliberately skips embeddings (retriever.py:63-68), pinned by `test_langchain_core.py:53`.

**Fact — LangGraph's documented strengths (durable execution, interrupts, checkpointer-backed HITL, streaming) are reimplemented in plain code.** Resume-from-SQLite (runtime.py:143-162), human wait points (`AwaitKind`, workflow.py:109-133), SSE replay from the last event id (runtime.py:313-314, server/app.py:414-420). Per the LangGraph overview, LangGraph is for "explicit control over state and control flow" and does not prescribe agent architecture: https://docs.langchain.com/oss/python/langgraph/overview (accessed 2026-11-12). **Assumption:** the v1-era decision to ban LangGraph was about avoiding a graph engine *deciding* transitions; the current engine already keeps that property. **Recommendation for v2:** the ban should be re-litigated with the decision recorded as an ADR — LangGraph would replace the hand-rolled step budget, stall detection, and resume logic (workflow.py:104-188; runtime.py:143-162) with the documented equivalents, at the cost of the guard tests' invariant. If the ban stays (e.g. because local model servers and no-external-runtime operation are requirements), write that reason down; today the *why* lives only in a docstring (workflow.py:1-16, test_architecture_rules.py:1-3).

**Fact — recursion/iteration limits exist where loops exist.** No LangGraph `recursion_limit` is used (no LangGraph); the outer step budget (:1041-1058) and chat `max_iterations` (agent_loop.py:208) are the limits. The v1 pathology the rewrite fixed (`MaxMessageTermination(100000000)`, workflow.py:7) is addressed structurally.

### 3.3 Findings

**F-12 · Major · fact + recommendation — the "no LangGraph" rule exists in code but has no recorded rationale.** `tests/test_architecture_rules.py:26` forbids `langgraph`/`deepagents` imports and `create_agent`/`StateGraph`/`interrupt`/`Command` names; :46 asserts neither `langgraph` nor umbrella `langchain` is a dependency. Both pass. The rationale is a docstring only (`workflow.py:1-16`, `test_architecture_rules.py:1-3`). This is a property of the **current** codebase, not a constraint on v2: Phase 2 item 1 evaluates LangGraph on its merits, and whatever the verdict is, it must be written down as an ADR.

**F-13 · Minor · recommendation — add `json_mode` as a ladder rung.** See §3.2; one-line change in `_ladder` (models.py:374-381) plus `structured()` dispatch (models.py:452-480). Verify on the live lane before shipping.

**F-14 · Minor · fact — callbacks are declared but never used.** The retriever accepts `run_manager` and ignores it (retriever.py:67-72); no LangChain callback handlers exist anywhere (grep for `Callback` matches only the two import lines in retriever.py). This is consistent with the custom emitter but means LangSmith-style tracing is unavailable without a rewrite. Recommendation for v2: emit through LangChain callbacks *into* the existing event fanout so both worlds share one pipeline.

**F-15 · Minor · assumption — `parallel_tool_calls: False` is trusted, not verified.** Passed as `model_kwargs` (models.py:177-180; config.py:122, 156) with the rationale that local lanes truncate batched tool payloads. Confirm against LM Studio/Strata responses (a response containing `tool_calls` length > 1 would disprove it).

**F-16 · Minor · assumption — reasoning extraction is provider-specific.** `_chunk_delta` reads `reasoning_content`/`reasoning` from `additional_kwargs` (models.py:105-112); other providers' reasoning shapes would silently yield empty reasoning. Harmless but should be documented as LM-Studio-specific.

---

## 4. RAG

### 4.1 What exists (orientation, all fact)

The knowledge base is a hand-built hybrid index over SQLite, not a vector-store library:

- Ingest: directory scan (`knowledge.py:447-478`), URL fetch (`knowledge.py:480-500`), multipart upload (`knowledge.py:502-540`), each keyed to `kb_docs` / `kb_chunks` (`store.py:154-176`).
- Chunking: heading-aware via `langchain_text_splitters.RecursiveCharacterTextSplitter` when available (`knowledge.py:51-86`), else a hand-written paragraph/sentence packer (`knowledge.py:106-165`). Defaults: `chunk_size=900`, `chunk_overlap=140`, `heading_aware=True`, `top_k=6`, `min_score=0.05`, `embed_batch_size=16` (`config.py:238-248`).
- Embeddings: HTTP `/embeddings` against the active provider (`models.py:810-838`). LM Studio declares an embedding model (`config.py:114`); the Strata profile declares none (`config.py:147`), so the shipped default configuration runs BM25-only.
- Ranking: cosine over a numpy matrix + BM25 (`rank_bm25`), fused with Reciprocal Rank Fusion, plus a token-overlap fallback (`knowledge.py:646-708`).
- Surface: `KnowledgeService` (roles, HTTP API) and `KnowledgeRetriever(BaseRetriever)` (`retriever.py:52-82`) exposed via `services.retriever` (`services.py:35-37`) and wired into the chat tools (`runtime.py:475`, `chat_tools.py:72-79`).

The ingest path is deliberately defensive: SSRF guard with redirect-by-redirect host resolution (`knowledge.py:269-370`), 25 MB upload cap and 10 MB fetch cap (`knowledge.py:37-39`), per-file failure isolation (`knowledge.py:465-467`), 200-page PDF bound (`knowledge.py:188`).

### 4.2 Findings

**F-17 · Major · The "hybrid" ranking is BM25 + cosine, but on a small corpus BM25 contributes nothing — fact.**
`rank_bm25`'s default BM25Okapi idf is `log((N-df+0.5)/(df+0.5))`. With N=2 documents and df=1 that is `log(1)=0`, so every term scores 0. Probe output (six-doc corpus vs two-doc corpus, same query):

```
BM25 scores on 2-doc corpus: [0.0, 0.0]
BM25 scores on 6-doc corpus: [0.6107, 0.0, 3.5172, 0.0, 0.0, 0.0]
```

A BA session's knowledge base is typically one to a few documents (the repo's own sample corpus is one file: `ls data` → `claims_policy.txt`, `wc -l` confirms a single entry). In that regime `knowledge.py:674-681` yields an empty `fused` dict and the token-overlap fallback at `knowledge.py:684-691` is the only ranking that runs. So the advertised hybrid retrieval is, for the default corpus size, a single-signal keyword search with an unmeasured scorer.
*Implication:* any Phase 2 "improve retrieval" work that tunes RRF weights is tuning a code path that does not fire for real sessions.

**F-18 · Minor · The fallback score and the fusion score are not comparable units — fact.**
Vector and BM25 candidates enter `fused` as RRF reciprocals `1/(60+rank)` (`knowledge.py:671`, `knowledge.py:681`), capped at 0.0167. The fallback writes the raw overlap score directly (`knowledge.py:689-691`). Probe: a fallback hit reports `score 0.8321` while a genuine hybrid hit reports `0.0167`. The citation string the model sees (`Retrieved.citation`, `knowledge.py:386-389`) prints that number as "score", so the role is shown a relevance number whose scale depends on which scorer produced the hit.
*Implication:* do not use `score` for any thresholding, logging or UI confidence display without normalising.

**F-19 · Major · Mixed embedding dimensions silently disable vector search for the whole corpus, and the status message states the wrong cause — fact.**
`_load_index` builds one matrix only if all vectors share a length (`knowledge.py:618`); otherwise `_matrix` stays `None` and `has_vectors` is False. The `dim` column exists in `kb_chunks` (`store.py:170`) but is never read or compared anywhere (`grep -n "dim" src/ba_agent/store.py` shows it only in the INSERT). Nothing detects an embedding-model swap, and nothing re-embeds existing chunks.
Probe (doc A embedded 4-d, doc B embedded 8-d, via `index_upload` twice):

```
chunks: 2  vector_search: False
reason: text-embedding-nomic-embed-text-v1.5 — only 2 of 2 chunk(s) vectorised; re-index once embeddings work
hits: [('## Claims triage\nThe adju', vector=None, bm25=0.832, score=0.832)]
```

The reason text is false: 2 of 2 chunks *are* vectorised. The actual cause (dimension mismatch between two embedding models) is never reported. `test_knowledge_vector_index.py:64-74` proves the opposite case is handled correctly (a partially embedded index still gets vector search), so this specific failure mode is untested and unreported.
*Implication:* a user who switches embedding providers gets silent BM25-only retrieval plus a status panel that tells them to re-index without saying why.

**F-20 · Major · Upload dedupe and directory-scan dedupe use different keys, so the same file can be indexed twice — fact.**
`index_directory` dedupes on `sha256` of the *extracted text* keyed by `file::<path>` (`knowledge.py:468-471`); `index_upload` dedupes on `sha256` of the *raw bytes* (`knowledge.py:513-515`) and then writes to disk with a collision-avoiding name (`knowledge.py:526-531`). For PDF/DOCX the two digests differ, so scanning then uploading the same bytes creates a second document. Probe with a PDF placed in `docs/` and then uploaded as the same bytes:

```
scan:   {'scanned': 1, 'indexed': 1, 'skipped': 0, 'failed': [], 'embedded': False}
upload: {'ok': True, 'path': '...\\docs\\spec_1.pdf', 'embedded': False}
raw-bytes sha: b37a58fb5102   extracted-text sha: e3b0c44298fc
documents: 2  titles: ['spec.pdf', 'spec.pdf']
files in docs dir: ['spec.pdf', 'spec_1.pdf']
```

Duplicate chunks crowd `top_k` with the same text, and the duplicate is re-embedded (a wasted round-trip per chunk). For plain text files the digests happen to coincide, which is why this has not surfaced in tests (`test_knowledge_url_indexing.py:65-68` only exercises the URL path).

**F-21 · Minor · The synchronous retriever path is a different, weaker retrieval — fact.**
`KnowledgeRetriever.invoke` calls `search_sync`, which passes `query_vector=None` (`retriever.py:63-68`, `knowledge.py:642-644`); `ainvoke` calls `search` and embeds the query (`retriever.py:70-73`). `test_langchain_core.py:53-56` asserts the sync path makes zero gateway calls — that is intentional, not a bug. But the two paths return different documents for the same query, and the sync-only helper `KnowledgeRetriever.context_block` (`retriever.py:75-82`) is used only by tests (`grep -rn "context_block"` → `test_retriever.py:79,90`; production roles call `KnowledgeService.context_block`, `interview.py:42,143`, `writing.py:54`).
*Assumption:* no production code path currently uses the sync retriever except `services.retriever` handed to the chat tool, which uses `ainvoke` (`chat_tools.py:76`).
*Recommendation:* either make the asymmetry explicit in the class docstring or drop the sync helper; a "retriever" whose two entry points rank differently is a trap for the next contributor.

**F-22 · Major · Every hybrid query makes a live embedding call with a 600-second read timeout — fact.**
`search` embeds the query on each call (`knowledge.py:637-639`); `ModelGateway.embed` builds a new `httpx.AsyncClient` per call with `request_timeout_s` from the active profile (`models.py:813-817`), and the LM Studio profile sets `request_timeout_s: float = 600.0` (`config.py:110`). There is no query-vector cache and no separate, shorter embedding timeout.
*Implication:* with LM Studio running but the embedding model not loaded (a common state), an interactive `search_knowledge` tool call or a role's grounding block can stall up to ten minutes before the BM25 degradation kicks in. Phase 2 should give embeddings their own timeout (seconds, not minutes) and cache the query vector.

**F-23 · Minor · The index is rebuilt in memory on every search session and invalidated on every ingest — fact.**
`_load_index` reads all chunks (`store.py:600-605`), tokenises them, constructs `BM25Okapi` and a numpy matrix (`knowledge.py:585-627`); `invalidate()` (`knowledge.py:578-581`) is called after every `index_directory`, `index_urls` and `index_upload` (`knowledge.py:477, 499, 539`). There is no SQLite FTS5 table — the BM25 inverted index lives only in Python memory (`grep -n "fts" src/ba_agent/store.py` → no match).
*Implication:* ingest is cheap, first query is O(corpus). Acceptable for tens of documents; a knowledge base of hundreds of PDFs pays a full rebuild per upload. Recommendation: FTS5 would remove both the `rank_bm25` dependency and the rebuild cost.

**F-24 · Minor · The RRF claim in the module docstring is not backed by anything in the repo — fact / assumption split.**
`knowledge.py:8` asserts hybrid RRF "measurably beats cosine alone for BA vocabulary". `grep -rn -i -E "rrf|reciprocal|benchmark|measurab" tests/ src/ba_agent/` returns that comment and nothing else: no benchmark script, no golden query set, no recall numbers anywhere. The claim is an unverified assertion inside production code.
*Recommendation:* replace with a measured number from an eval corpus, or delete the sentence.

**F-25 · Major · No retrieval quality is tested at all — fact.**
The 24 tests in the five RAG test files pass (command above), and they are good tests — but they cover the *plumbing*: degenerate chunk sizes don't hang (`test_chunking.py:16-20`), overlap cannot exceed chunk size (`test_chunking.py:23-27, 95-105`), partially embedded indices still vector-search (`test_knowledge_vector_index.py:64-74`), dedupe and failure isolation (`test_knowledge_url_indexing.py:52-82`), the embedding-model control persists (`test_embedding_selection.py:24-78`), and the langchain-core adapter returns documents (`test_langchain_core.py:31-65`). No test asserts that a relevant chunk ranks above an irrelevant one, or that a known query returns a known chunk. F-17, F-19 and F-20 above are all invisible to the suite for exactly this reason.
*Recommendation:* before touching ranking, add a fixed corpus (10-20 documents with distractors) and assert recall@6 / rank-of-gold for ~20 BA-shaped queries ("NFR", "RACI", "SLA", "escalation path"). That is what makes the fusion design defensible.

**F-26 · Minor · Context budgets are hardcoded per role and truncation cuts mid-sentence — fact.**
`interview.py:42` (2200), `interview.py:143` (1800), `writing.py:54` (1600) are literals; `KnowledgeConfig` has no context-budget field (`config.py:238-248`). `fit_blocks` cuts the last block to the remaining budget (`knowledge.py:424-426`), which `test_retriever.py:95-99` confirms (`fit_blocks(["abcdefghij"], 4) == "abcd"`).
*Assumption:* a truncated citation loses the section heading's usefulness less than it loses acceptance criteria in the tail.
*Recommendation:* make the budget config-driven and truncate at a sentence boundary rather than a character count.

**F-27 · Minor · `min_score` filters cosine only — fact.**
`knowledge.py:667` applies `cfg.min_score` (0.05, `config.py:247`) to vector candidates; `knowledge.py:678` uses `score <= 0` for BM25, and the fallback has no threshold at all (`knowledge.py:687-691`). A query with no plausible match still returns whatever BM25 scored above zero.

**F-28 · Minor · Ingest is security-conscious; parsing of untrusted files is not bounded, plus one assumption — fact.**
Facts: `check_fetch_url` rejects non-http schemes, loopback, private/link-local/multicast/reserved addresses, and requires *every* resolved address to be public (`knowledge.py:273-317`); redirects are followed one at a time with the guard re-applied and a 10 MB streamed cap (`knowledge.py:330-366`); uploads are capped at 25 MB and extension-allow-listed (`knowledge.py:34-37, 504-509`); the HTTP layer rejects oversized bodies with 413 (`app.py:490, 621, 638`).
Assumption: `pypdf` and `python-docx` parse the uploaded bytes directly (`knowledge.py:183-206`) with only a 200-page bound for PDFs; a decompression-bomb or a pathological DOCX is not bounded beyond the 25 MB upload cap, and the broad `except Exception` at `knowledge.py:191` hides parser failures as empty text rather than reporting them. Worth a Phase 2 hardening pass, not a blocker.

**F-29 · Major · Recommendation: keep RAG local, fix the three silent-failure modes first — recommendation.**
The architecture is the right shape for this product: no external vector DB, graceful degradation to BM25, provenance in metadata (`retriever.py:24-36`), a `langchain-core` adapter so the index can feed any Runnable. The defects are not design flaws but missing truth-telling: F-19 (wrong reason), F-20 (silent duplicates), F-17 (a signal that does not fire on real corpora). Fix those before adding reranking, MMR or a bigger model.

---

---

### 4.3 Independent re-check of §4 claims (same session, every claim re-run)

Every claim above that drives a design decision was re-run or re-read. Results:

| Finding | Check | Outcome |
|---|---|---|
| F-22 600 s embedding timeout | `sed -n '105,115p' config.py` → `request_timeout_s: float = 600.0` on the LM Studio profile | confirmed |
| F-22 default profile is BM25-only | `config.py:147` → Strata profile `embedding_model: str \| None = None  # no embeddings served -> BM25-only retrieval` | confirmed |
| F-19 matrix built only when all vectors share a length | `knowledge.py:618` `if len({len(vector) for vector in vectors}) == 1:` | confirmed |
| F-19 `dim` column never read | `grep -n dim src/ba_agent/store.py` → schema at :173, INSERT at :579, nothing else | confirmed |
| F-18 RRF reciprocals | `knowledge.py:671, 681` both `+ 1.0 / (60 + position/rank)` | confirmed |
| F-20 dedupe keys differ | `index_directory` uses `sha256_text(raw)` (`knowledge.py:468`), `index_upload` uses `hashlib.sha256(data)` on the bytes (`knowledge.py:513`) | confirmed |
| F-24 unverified docstring claim | `knowledge.py:8` literally says "hybrid retrieval with Reciprocal Rank Fusion, which measurably beats cosine alone for BA vocabulary" | confirmed - no benchmark exists |
| F-25 no ranking-quality test | `test_knowledge_vector_index.py:81` asserts only `assert hits, "ranking returned nothing"` plus a misalignment guard | confirmed |
| F-23 no FTS5 | `grep -n fts src/ba_agent/store.py` → no matches | confirmed |

**One correction to F-17.** The mechanism is broader than "two documents". BM25Okapi's idf is `log((N-df+0.5)/(df+0.5))`, which is exactly 0 when `df = N/2`. Probe run in this session:

```
corpus 2 docs, query term in 1 doc:  [0.0, 0.0]
corpus 6 docs, query terms in 3 docs: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
```

So BM25 contributes nothing not only for tiny corpora but whenever a query term appears in half the documents - which is the normal case for a term like "claims" across a few related policy files. The practical conclusion is unchanged and stronger: on a realistic BA corpus the "hybrid" ranking is carried by cosine plus the substring fallback, and the BM25 leg is often silent.

**One finding part B missed.** Step 2 asks how "the knowledge collection (templates and style) and the approved-session collection are organised". There is no approved-session collection. `grep -rn approved src/ba_agent/` returns only approval-state flags (`schemas.py:611`, `schemas.py:721 approved_summary`, `runtime.py:415 approve`, `spec.py:148`); no session is ever re-ingested into `kb_chunks`. The only thing that survives a run is the `lessons` table (`store.py:34-75`, written at deliver time in `workflow.py:985-1030`, ranked by recurrence then recency per `store.py:508`, injected into the next plan prompt as `prior_lessons` limited to 8 in `roles/interview.py:50`).

This is **F-30 · Critical · fact**: the memory layer the Phase 3 design must choose between (notes / vectors / ADRs) has exactly one of the three implemented, and it is a flat 8-item list, not a retrieval corpus. Any Phase 2 memory decision that assumes approved sessions are searchable is assuming something that does not exist.

---

## 5. MCP

### 5.1 What exists: nothing (all fact)

MCP is not implemented anywhere in this codebase.

- **F-31 · Major · No MCP code, dependency, config, or history, as a planning fact — fact.**
  `grep -rn -i "mcp" src/ba_agent --include="*.py" tests --include="*.py"` returns exactly two lines, both comments that describe what v1 *used to* do:
  ```
  src/ba_agent/export.py:1:    """Deliverable assembly — the deterministic replacement for v1's ``terminate_agent`` MCP pipeline.
  src/ba_agent/mermaid_utils.py:3: v1 delegated this to an MCP server plus ``xelatex`` ...
  ```
  `uv pip list | grep -i -E "mcp|modelcontext"` → empty. `pyproject.toml:15-23` lists `langchain-core`, `langchain-openai`, `langchain-text-splitters`, `numpy`, `rank-bm25` — no MCP SDK. `find . -iname "*mcp*" -not -path "./.venv/*" -not -path "./.git/*" -not -path "*/__pycache__/*"` → empty. `git log --all --diff-filter=A --name-only | grep -i mcp` → empty, i.e. no MCP server file has ever been added to this repository's history. There is no `mcp_servers/` directory.
  Any statement that "MCP integration exists" is false for this repo.

- **F-32 · Minor · The tool surface is six in-process `@tool` functions plus a sandbox — fact.**
  `chat_tools.py:36,55,72,83,99,127` define `get_session_state`, `list_requirements`, `search_knowledge`, `read_artifact`, `add_ledger_note`, `skip_subject`; `tools/sandbox.py:19-84` is a root-restricted file read/write class. There is no tool registry, no discovery mechanism, no allow-list, and nothing that could host an external tool — `bind_tools(list(tools))` (`models.py:806`) takes a plain Python list.

- **F-33 · Minor · The only external I/O is direct HTTP — fact.**
  Web fetching (`knowledge.py:330-370`) and the model/embedding gateway (`models.py`) talk to hosts over httpx. Everything else — diagram rendering, PDF assembly — is deterministic local code (`export.py`, `artifacts/`, `mermaid_utils.py`). No transport, no stdio subprocess, no session negotiation exists.

### 5.2 What MCP would have to earn

- **F-34 · Major · The only gap MCP plausibly fills is external-system adapters, and that is a Phase 3 question — recommendation.**
  Nothing in the product today needs an MCP server: retrieval, sandboxing and export are local and measurable. External integrations (GitHub for spec storage, Jira/Confluence/SharePoint for handoff) are the only candidates. Before writing one, define the adapter interface in-process first — an `Integration` protocol with read/write methods and tests. If that interface is clean, an MCP wrapper is a thin transport layer; if it is not, an MCP server just moves the mess out of the repo.
  *Assumption:* the owner's stated interest in MCP is about integrations, not about replacing the deterministic pipeline. That assumption should be confirmed before Phase 3 work is scheduled.

- **F-35 · Major · Replacing the deterministic export pipeline with MCP would break the run contract — fact + recommendation.**
  `export.py:1` states the pipeline is "the deterministic replacement for v1's `terminate_agent` MCP pipeline", and `mermaid_utils.py:3` records why v1's MCP-plus-`xelatex` route was abandoned (absolute Linux paths baked into YAML, broken on Windows). The current pipeline emits `pdf_qa.json` and `metadata.json` — machine-checkable QA that the test suite asserts (`grep -rn pdf_qa tests/` shows assertions in `test_pdf_export.py`). An MCP-rendered deliverable cannot produce that contract without an eval harness on the far side. Keep export deterministic.

- **F-36 · Minor · If MCP is adopted, the v1 failure modes are already documented and must be prevented — fact + recommendation.**
  `docs/ANALYSIS.md:77` (hard-coded Linux paths in `mcp_tools` kwargs), `docs/ANALYSIS.md:92` ("two sources of truth for tools": Python function tools, MCP servers on disk, agent-as-tool), `docs/ANALYSIS.md:108` (`mcp_debug.log` committed to the repo as the only observability). Concrete guardrails for a Phase 3 server: prefix every tool name with the service, `readOnlyHint`/`destructiveHint` annotations are hints and not authorization (server-side checks on every call), bounded responses with pagination, and one pinned SDK version in `pyproject.toml` plus a lockfile — the repo currently has neither an MCP SDK nor a protocol revision to record.

- **F-37 · Minor · Prior v2 drafts assert an integration shape the code does not have — fact.**
  `docs/redesign/v2/_out_of_order/03-diagrams.md:145-156` contains a section "Integration rollout — native core, MCP periphery" with an MCP subgraph. I did not read that file in full; the grep output shows it diagrams servers that do not exist in `src/`. Flag it so Phase 2/3 planning does not treat it as an implemented boundary.

---

## 6. UX

### 6.1 What a new user sees before the first question

**Fact — the landing state is a single three-pane shell with a prose welcome.** `index.html:14-120` is the whole app: sidebar (brand, `＋ New interview` at `index.html:26`, session list, knowledge-base form, health dot at `index.html:45`), main column (topbar with model select, `⋯`, Settings, Resume, Stop at `index.html:56-65`; a `#stepper` nav at `index.html:68`; a `#timeline` at `index.html:70-82`), and a right panel with five tabs — Spec, Diagram, Ledger, Files, Trace (`index.html:105-110`).

The welcome block names the three things that matter before the first click (`index.html:71-81`): deterministic control flow, resumability, local-first models. It ends with "Press **New interview** to start." That is the entire onboarding.

**Fact — the first-run dialog is well designed.** `index.html:123-151` asks for a brief with a concrete worked example ("We need a portal for insurance brokers to submit and track claims… around 300 brokers, peak in winter, must integrate with the existing policy system (REST) and respect GDPR"), an optional title, a model select, reference URLs, and a transcript field with a file attach button. The transcript field explains what it does before the user uses it (`index.html:136-145`), and the attach path guards the 200 KB server limit with an actionable message: `"That transcript is larger than 200 KB — paste the relevant part instead."` (`app.js:1204-1207`).

**Fact — the interview itself is the strongest part of the UX.** Each question card shows subject · purpose · question text · rationale, plus optional suggestion chips that append to the answer box (`app.js:295-317`), and the input is auto-focused (`app.js:317`). Approval is a distinct card with two buttons, "Approve & draft the FSD" and "Request changes…", the latter opening a notes dialog (`app.js:319-333`, `index.html:197-208`). A running phase gets a live elapsed-time indicator announced to assistive tech (`index.html:85`, `app.js:248-270`). Scroll history is protected: cards are appended without yanking the timeline (`timelineIsNearBottom`, `app.js:161-173`). Ledger edits are explicit and their blast radius is stated in the dialog ("Editing the ledger clears the drafted spec so it is regenerated from the corrected entries", `index.html:222`).

Findings below.

### F-38 · Major · fact (code) / assumption (rendered effect) — below 1180 px the deliverable panel is unreachable

`styles.css:257-260`:

```css
@media (max-width: 1180px) {
  #app.layout { grid-template-columns: 220px minmax(360px, 1fr); }
  .panel { position: fixed; … transform: translateX(100%); transition: .2s }
  .panel.open { transform: none }
}
```

The `.panel.open` rule has no producer. `grep -n "panel" src/ba_agent/web/app.js` returns only two prose strings (`app.js:326`, `app.js:642`); `index.html:104` is `<section class="panel">` with no toggle button, and there is no tab button outside it. So at any window width ≤ 1180 px, the Spec, Diagram, Ledger, Files and Trace panes — where the FSD and the downloads live — are translated off-screen with no way to bring them back.

*Assumption:* that the panel is actually invisible at, say, 1152 px. Confirm by opening the page in a browser at 1150 px and clicking the tabs, or with a Playwright viewport test.
*Recommendation:* add a `Panel` toggle in the topbar that flips `panel.classList.toggle('open')`, wired to a keyboard shortcut, and keep it as a third column down to ~1000 px. This is Critical for users on 1024-1180 px screens, which is a common laptop range.

### F-39 · Major · fact — there is no layout for anything narrower than a desktop

`styles.css:30-33` sets `grid-template-columns: 260px minmax(420px, 1fr) minmax(380px, 46%)` with `height: 100vh; overflow: hidden`. Minimum content width is ~1060 px. `grep -n "@media" src/ba_agent/web/styles.css` returns exactly two hits: `163` (reduced motion) and `257`. No breakpoint exists below 1180 px, so a phone or a narrow side-by-side window gets horizontal clipping of a grid whose overflow is hidden.

*Recommendation:* a second breakpoint at ~700 px that stacks sidebar/main/panel as tabs. If mobile is not a target, say so in the README ("desktop only, ≥ 1200 px") instead of shipping a broken layout.

### F-40 · Major · fact + assumption — focus is visible only as a subtle border change on text fields, and not at all on buttons

`grep -c "focus-visible" src/ba_agent/web/styles.css` → 1, at line 172 (`.chip:focus-visible`). The tab buttons (`styles.css:183-185`), `.btn`, `.icon-btn` (`styles.css:264-266`), and the shared `select, input[type=text], textarea` rule (`styles.css:94` — see §7.2 for the corrected line number) carry no focus style. `index.html:70` gives the timeline `tabindex="0"` and `aria-label`, but focusing it produces no visible change. Corrected by §7.2: `select`, `input` and `textarea` do get a focus *border* (`styles.css:94`) — buttons, tab chips and the timeline still have no indicator, so the severity stands. `test_web_ui_contract.py:7-11` asserts the chip rule exists and nothing else.

*Recommendation:* one `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }` applied to `button, select, input, textarea, a`, and add it to the UI contract test.

### F-41 · Major · fact + recommendation — 24 budget knobs, zero explanation

`SETTING_LABELS` (`app.js:1003-1027`) defines 24 entries: `max_questions_per_subject`, `min_subjects`, `max_subjects`, `max_gap_rounds`, `max_gap_questions_per_round`, `max_summary_rejections`, `max_total_questions`, `max_transcript_chunks`, `transcript_chunk_chars`, `max_review_rounds`, `min_functional_requirements`, `require_acceptance_criteria`, `max_revision_rounds`, `max_diagrams`, `local_renderer`, `docs_dir`, `chunk_size`, `chunk_overlap`, `heading_aware`, `top_k`, `min_score`, `subject_coverage_threshold`, `render_timeout_seconds`, `emit_png`.

`renderSettingsGrid` (`app.js:1071-1089`) renders each as a bare `<input type="number">` or `<input type="text">` under a section heading: no units, no valid range, no description of what changing it does, no indication of what the default is. The only prose in the dialog is one sentence (`index.html:169`). `subject_coverage_threshold` is the worst offender — it decides which subjects are skipped (`README:104-106`), and a business analyst has no way to predict the effect of moving it.

*Recommendation:* put the range and the consequence in a `title` attribute or a `<small>` under each field, add `min`/`max` on the number inputs so a bad value is caught before the PATCH, and hide advanced fields behind "Advanced". A BA should be able to answer "how long will this take and how thorough will it be?" from that screen.

### F-42 · Minor · fact + recommendation — "Skip" and "Not applicable" are different records with no definition

The two buttons (`index.html:92-93`) POST different fields (`app.js:864-869`: `skipped`, `not_applicable`), and the runtime stores both separately (`runtime.py:394-412`, `runtime.py:347-348`). Nothing in the UI says what the difference means or which one a stakeholder should press when they genuinely do not know the answer. Coverage and gap-round budgets are computed from these records, so picking the wrong one changes what the agent asks next.

*Recommendation:* one line of help text under the answer box, e.g. "Skip = you don't know yet; Not applicable = this subject doesn't apply to us."

### F-43 · Minor · fact + recommendation — the PDF engine is surfaced only after a run has finished

`GET /api/health` returns the renderer the machine will use (`app.py:225-228`: `pdf.engine`, `pdf.typst_binary`). `grep -niE "pdf|engine|typst" src/ba_agent/web/app.js` finds no use of that health field — `pdf_engine` is rendered only inside the Files-tab facts block (`app.js:419-420`), i.e. after deliverables exist. Typst needs a binary that must be fetched (`README:65-69`, `scripts/fetch_typst.py`), so a user who never runs it silently gets the ReportLab fallback and learns about it at export time.

*Recommendation:* show "PDF: Typst ✓" or "PDF: ReportLab fallback — run `python scripts/fetch_typst.py`" in the sidebar footer next to the health dot (`index.html:44-46`), where it is visible before the first interview.

### F-44 · Minor · fact + recommendation — token onboarding is a raw browser prompt

`app.js:64-80`: on a 401 the UI calls `window.prompt("API token (server.auth_token):", "")` and retries; the token is cached in `localStorage` (`app.js:56-58`). For SSE it travels as a query parameter (`app.js:492`, documented at `README:172`) because `EventSource` cannot set headers, which puts it in access logs. The middleware itself is sound and explicit (`app.py:166-192`).

*Recommendation:* replace the `prompt` with a small labelled sign-in card in the timeline that explains where the token comes from; the query-param transport is a tradeoff to note for the security pass, not something to fix in the UI.

### F-45 · Minor · fact — a working shortcut nobody can discover

`app.js:1230-1234` submits the answer on Ctrl/⌘+Enter. The textarea placeholder (`index.html:89`) says only "Answer the question above…", and plain Enter inserts a newline. Every other submit path in the app is a visible button.

*Recommendation:* append " (Ctrl+Enter to send)" to the placeholder — one character-level change, zero risk.

### F-46 · Minor · fact — 2.7 MB of Mermaid is loaded before a diagram exists

`index.html:10` loads `vendor/mermaid.min.js` with `defer` on every page open. The file is 2,748,992 bytes (`find src -type f -not -name "*.py"` listing). It is needed only on the Diagram tab, which is empty until the diagram phase runs (`app.js:453`: "No diagram yet.").

*Recommendation:* load Mermaid on first Diagram-tab open. On a machine also serving a 30B model from VRAM, a 2.7 MB parse at page load is not free.

### F-47 · Minor · fact — reduced-motion and live-region coverage is partial

`styles.css:163` handles `prefers-reduced-motion` for the activity indicator only. The panel drawer transition (`styles.css:259`) and any other animation are unaffected. The live regions present are the activity indicator (`index.html:85`, `aria-live="polite"`) and the toast (`index.html:230`, no `aria-live`).

*Recommendation:* add `aria-live="polite"` to `#toast` and wrap the drawer transition in the reduced-motion block.

---

## 7. Code quality

### 7.1 What the quality gates actually enforce

**Fact — lint is real and clean.** `uv run ruff check src tests scripts` → `All checks passed!`; `uv run ruff format --check src tests scripts` → `105 files already formatted`. `pyproject.toml:69-72` selects `E4, E7, E9, F, I, UP, B, SIM, C4, RUF, BLE` and deliberately keeps `BLE001` selected so the `# noqa: BLE001` markers stay meaningful — that is a good convention, not a loophole.

**F-48 · Major · fact + recommendation — the type-check gate does not run on the machine it is documented for.** `uv run mypy src` exits 1 with `ModuleNotFoundError: No module named '6ec57f84c680d3a3778b__mypyc'` (the compiled mypy entry point in `.venv\Scripts\mypy.exe` is broken). README:183 advertises `uv run mypy src   # 39 source files, strict`. Two problems: the command is not runnable here, and `pyproject.toml:74-78` sets no `strict` flag — it has `warn_unused_ignores`, `check_untyped_defs` and `ignore_missing_imports`. `ignore_missing_imports = true` plus no `strict` means untyped third-party calls are unchecked, which is not "strict". CI does run it (`ci.yml:42`, ubuntu), so the claim is partly honest, but a new contributor following the README on Windows gets a crash and no type checking.
*Recommendation:* reinstall mypy without the mypyc build (or run `uv run python -m mypy src`), and either set `strict = true` or change the README wording.

**F-49 · Minor · fact + recommendation — coverage is declared but never measured.** `pyproject.toml:80-83` declares `pytest-cov>=7.1.0` in the dev dependency group; `ci.yml` has no coverage step and there is no `.coveragerc`. So "590 tests" is a count, not a coverage signal, and nobody can say which lines of `workflow.py` or `models.py` the suite never touches.
*Recommendation:* add one CI step `pytest -q --cov=ba_agent --cov-report=term-missing`, no threshold, run it for a month, then set a gate. Until then the reachability table in F-56 is a proxy, not a measurement.

### F-50 · Major · fact — `ModelGateway.structured` is a 287-line method on the hottest path

`models.py:412` (`async def structured(`) runs to `models.py:699` (`async def stream_text(`), so 287 lines containing the ladder (`json_schema → function_calling → prompt + repair`), retries, transport-error triage and the fallback construction. Every structured step of every role goes through it (`README:93-95`). `_ladder` (`models.py:364`), `_is_transport_error` (`models.py:391`) and `_is_timeout_error` (`models.py:403`) are already extracted, which shows the intent; the body was not split.
*Recommendation:* extract `_attempt_rung(rung, messages, schema)` and `_repair(text, schema)` so each rung is independently testable. `test_model_gateway.py` (19 functions, 59 asserts) currently has to drive the whole method to exercise one rung.

### F-51 · Major · fact — `workflow.py` is a 1,253-line module with a 123-line entry method

`workflow.py:76` `async def advance` spans 123 lines to the next definition; `_step_clarify` 93, `_step_plan` 89, `_step_draft` 63 (awk def-gap over `workflow.py`). Module sizes in `src/ba_agent`: `workflow.py` 1253, `schemas.py` 884, `models.py` 852, `typst.py` 792, `server/app.py` 777, `runtime.py` 759, `knowledge.py` 743, `store.py` 662. `app.py` alone defines 24 routes (`grep -nE "^\s*@(app|router)\.(get|post|delete|put)" src/ba_agent/server/app.py`).
*Assumption:* that this is a redesign liability rather than merely large. Part 1a already traced the phase dict (`workflow.py:76-88`), so the fix is cheap: one handler per phase file, same signatures. `git log --name-only -40` shows `workflow.py`, `runtime.py`, `knowledge.py` and `app.py` each touched 4 times in the last 40 commits — the four most-changed files are the four largest.

### F-52 · Major · fact — the web UI has no behavioural test, and its tests cannot fail for the right reasons

The UI is 232 lines of HTML + 1,377 lines of JS + 269 lines of CSS + 2.7 MB of vendored Mermaid. The suite touches it in three files, all of which read the source as a string:

- `tests/test_web_ui_contract.py` (6 functions, 20 asserts): e.g. `assert "answerForm.hidden = !showQuestion" in app` (line 31), `assert "Approval required — review the summary below." in app` (line 32), `assert "while (true)" in restore` (line 49). These are change-detectors: rename `answerForm` and the test fails while the UI is unchanged; break the drawer and the test stays green.
- `tests/test_settings_ui_parity.py` (3 functions): parses `SETTING_LABELS` out of `app.js` with `str.index` and compares against `SessionManager.SETTABLE`. This is a genuine drift guard and it is worth keeping.
- `tests/test_stream_event_types.py` (3 functions): regex-extracts `STREAM_EVENT_TYPES` and compares with `EventType`, plus `subprocess.run(["node", "--check", …])`. Also a real guard.

Nothing boots the page. CI's only JS gate is `node --check src/ba_agent/web/app.js` (`ci.yml`, "Frontend syntax check") — syntax only. Consequence: F-38, the panel drawer that can never open, is invisible to 590 tests.
*Recommendation:* one Playwright smoke test — open `/`, click `＋ New interview`, submit the example brief against the scripted gateway, answer one question, approve, then assert the Spec pane text and the Files tab list are present at viewport 1100x800. That single test would catch F-38, the health-dot path and the SSE listener wiring.

### F-53 · Major · fact — exactly one test reaches a real model, and it is deselected by default

`grep -rn "pytest.mark.live" tests/*.py` → 1 hit, `tests/test_provider_profiles.py:146`. `pyproject.toml:59` sets `addopts = "-m 'not live'"`, so the default run excludes it and CI excludes it too. Everything else runs against `FakeGateway` (`tests/conftest.py:36-60`), which is correct for state-machine and budget testing but means the ladder's real behaviour against quantised local models — the thing `README:198` tells users to expect — has no automated net.
*Recommendation:* record real provider responses (a cassette of 5-10 recorded completions from the actual 5090 model) and add contract tests that replay them through the real `ModelGateway` parsing path with no network. That is the gap most likely to bite v2, since v2 changes model lanes.

### F-54 · Minor · fact — 46 broad `except Exception`, two with no stated reason

`grep -rn "except Exception" src/ba_agent --include="*.py" | wc -l` → 46, all `# noqa: BLE001`. Most carry a reason ("QA must not crash the deliverable", `qa.py:34,67,90`; "one unreadable PDF page must not abort the whole document", `knowledge.py:191`). Two do not: `knowledge.py:487` and `knowledge.py:536` are bare `except Exception as exc:  # noqa: BLE001`.
*Assumption:* that swallowed exceptions in `qa.py` and the renderers can produce a deliverable whose QA verdict is empty without the user being told. Confirm by checking whether the engine emits a `warning` event when `_render_spec_pdf` returns `ok: False` — `app.js:676` does render warning cards, so the plumbing exists; the question is whether every render failure emits one.
*Recommendation:* the rule should be "a broad except must emit an event or record a reason in `metadata.json`"; add the two missing reason comments now.

### F-55 · Minor · fact — two independent Markdown-to-layout dialects, and CI exercises only the fallback

`typst.py:149 inline_markdown` and `typst.py:266 markdown_to_typst` convert the FSD Markdown for Typst. `reportlab_pdf.py:142-198` re-implements the same job with its own regexes for fenced code, pipe tables, blockquotes and lists. `artifacts/__init__.py` picks one and passes identical arguments to both. `ci.yml` states Typst is absent in CI, so the end-to-end acceptance step (`python scripts/e2e_offline.py`, `ci.yml`) always exercises the ReportLab dialect, while the engine users actually get on this machine is Typst. Both dialects are unit-tested — `test_typst_markup.py` has 10 functions, `test_reportlab_fallback.py` 3 — but the acceptance gate never runs the primary engine.
*Recommendation:* vendor the typst binary in CI (it is a single static binary) so the acceptance gate tests the path shipped to users, or make the fallback share one parsed document model instead of re-parsing Markdown twice.

### F-56 · Minor · fact — nine modules are reached by a single test file

Per-module reachability (`grep -l "ba_agent.<module>" tests/*.py`):

| module | test files | reached by |
|---|---|---|
| `roles/analysis.py` | 1 | `test_phase3_persistence.py` |
| `roles/interview.py` | 1 | `test_question_dedup.py` |
| `roles/writing.py` | 1 | `test_role_recovery_paths.py` |
| `roles/review.py` | 1 | `test_role_recovery_paths.py` |
| `context.py` | 1 | `test_roles_fixes.py` |
| `sanitize.py` | 1 | `test_server_fixes.py` |
| `prompt_context.py` | 1 | `test_prompt_contracts.py` |
| `tools/chat_tools.py` | 1 | `test_chat_tools.py` |
| `config_audit.py` | 1 | `test_config_audit.py` |
| `agent_loop.py` | 2 | `test_agent_loop.py`, `test_langchain_core.py` |
| `retriever.py` | 2 | `test_retriever.py`, `test_langchain_core.py` |
| `artifacts/html.py` | 2 | via `test_artifact_rendering.py`, `test_svg_geometry.py` |
| `server/app.py` | 7 | api, auth, session parity, settings, server fixes… |

No source module is untested — the earlier "no test imports it" appearance is an artifact of package-level imports (`from ba_agent.artifacts import render_spec_pdf`). The real weakness is depth: each role module has one file's worth of tests, and `roles/interview.py` (240 lines) is exercised only through question dedup.
*Recommendation:* for v2, give each role module its own test file with the recovery path and the budget edge as named cases, rather than folding role behaviour into `test_roles_fixes.py` (489 lines, 29 functions, spans 9 modules).

### F-57 · Minor · fact — `test_units.py` is a grab-bag

496 lines, 30 functions, importing `events`, `jsonx`, `knowledge`, `mermaid_utils`, `models`, `schemas`, `services`, `spec` and `tools` in one file. The name says nothing about what it covers, which makes "is X tested?" unanswerable by filename. `test_phase3_persistence.py` and `test_server_fixes.py` carry the same naming pattern — they are named after a milestone and a bug batch, not a behaviour.
*Recommendation:* split by behaviour (`test_sse_replay.py`, `test_ledger_edit.py`), which is what the rest of the suite already does.

### F-58 · Minor · fact — assertion density is high; no test file asserts nothing

Across the 57 test files, the minimum is 3 assertions (`test_settings_ui_parity.py`, `test_stream_event_types.py`); `test_pdf_export.py` has 113, `test_server_fixes.py` 84, `test_session_parity.py` 82. There is no file that runs code and checks no outcome. The weak spots are the three UI source-grep files in F-52 and the shape-only assertions in `test_units.py` (5 `assert isinstance` / `assert len(` occurrences in a 496-line file).

### F-59 · Minor · fact — 199 gitignored scratch scripts sit in the working tree

`ls scratch_e2e | wc -l` → 199. `.gitignore` covers `scratch_e2e/`, `vendor/`, `scratch_pdf/`, so none are tracked (`git ls-files | grep -c "^scratch_e2e/"` → 0) and none are collected (`pyproject.toml:54` sets `testpaths = ["tests"]`). They are the residue of prior debugging — `dedup_calibrate2.py`, `dup_ratio_only.py`, `band_snap.py`, `workflow_fixed2.py`. They are not debt in the repository, but they are a hazard for anyone reading the project locally, and two of them (`scratch_e2e/app_sse_fixed.py`, `workflow_guard_saved.py`) look like live code that was patched and saved rather than merged.
*Recommendation:* delete them or move the ones worth keeping into `scripts/experiments/` with a one-line header each saying what they proved.

### F-60 · info · verified — the documented API surface matches the code

`app.py` defines 24 route decorators; README:156-169 lists them accurately, including `PATCH /api/settings`, which exists at `app.py:273`. `_require_same_origin` (`app.py:194-210`) is applied to every state-changing handler I traced (create, rename, delete, answer, models, settings patch, settings reset). Recorded so the "Not assessed" list is honest about what was checked rather than assumed.

---

---

### 7.2 Independent re-check of §6-7 claims (same session, every claim re-run)

| Finding | Check run | Outcome |
|---|---|---|
| F-46 2.7 MB Mermaid | `ls -l src/ba_agent/web/vendor/mermaid.min.js` → 2,748,992 bytes | confirmed |
| F-39 only two `@media` rules | `grep -n "@media" src/ba_agent/web/styles.css` → 163 (reduced motion), 257 (1180 px) | confirmed |
| F-41 24 budget knobs | `runtime.py:588-604` SETTABLE = 10 interview + 3 review + 5 diagram + 6 knowledge = 24 | confirmed exactly |
| F-54 46 broad excepts | `grep -rn "except Exception" src/ba_agent --include=*.py \| wc -l` → 46 | confirmed |
| F-50 `structured()` size | AST method-span measurement: `structured` = 284 lines (models.py:412) | confirmed within 3 lines |
| F-51 `advance()` size | AST: `advance` = 122 lines (workflow.py:76); `_step_review` = 130 lines | confirmed within 1 line |
| F-53 one live test | `grep -rn pytest.mark.live tests/` → `test_provider_profiles.py:146`; `pyproject.toml:59 addopts = "-m 'not live'"` | confirmed |
| F-59 199 scratch files | `ls scratch_e2e \| wc -l` → 199; `git ls-files \| grep -c "^scratch_e2e/"` → 0; `pyproject.toml:54 testpaths = ["tests"]` | confirmed exactly |
| F-52 CI is syntax-only | `.github/workflows/ci.yml:50 run: node --check src/ba_agent/web/app.js` | confirmed |

**One correction to F-40.** Keyboard focus is not visible on exactly one control. `styles.css:94` is `select:focus, input:focus, textarea:focus { border-color: var(--accent-dark) }` - three control types get a focus border. The accurate statement is: *text inputs, selects and textareas change border colour on focus (subtle, no outline); buttons, tab chips and the timeline (`index.html:70`, `tabindex="0"`) have no focus indicator at all.* The recommendation stands unchanged, and is still Major: a border-colour delta is not a reliable focus indicator for low-vision users, and the highest-traffic controls (the tab buttons) have none.

**Line-reference drift:** F-40 cites the shared input rule at `styles.css:90`; it is at `:94`. Cosmetic, but a reader following the citation lands two lines off. Worth fixing when the parts are merged.

---

---

## 8. Not assessed

Honest remainder — what this assessment did **not** look at, and who should:

- **Live behaviour.** Model latency, token counts, tool-call truncation on real providers, embedding quality/dimension/latency against a real LM Studio server. Every probe here ran against `FakeGateway`/toy gateways; the repo's own corpus is one file (`data/claims_policy.txt`). Owned by Phase 0b (`t_e382e90a`).
- **Corpus-scale retrieval.** Nothing above a handful of documents can be measured in this tree.
- **`store.py`** (662 lines) beyond the `kb_docs`/`kb_chunks` schema and vector pack/unpack: no migration, index or concurrency review.
- **`server/app.py`** (777 lines) beyond the knowledge endpoints and the route-surface spot-check.
- **`prompts/` Jinja content.** Only `prompts.py` (66 lines) and `prompt_context.py` (230 lines) read structurally.
- **Rendered UI.** No browser was launched, so the UX findings marked *assumption* are code-derived; the confirming check is named in each one.
- **Security beyond UI wiring.** Token middleware and CSRF guard read (`app.py:166-210`); upload limits (`app.py:43-45`), deliverable CSP (`app.py:48-52`) and the sandbox noted, not audited. Route to `awesome-security-audit`.
- **v1 MCP servers.** Referenced in `docs/ANALYSIS.md`, never present in this repository's git history, so their configuration could not be inspected.
- **Docs vs. code drift.** README claims spot-checked (mypy, test count, API surface); `docs/DESIGN.md`, `docs/ANALYSIS.md`, `docs/REDESIGN_PLAN.md` and `docs/redesign/v2/_out_of_order/` grepped, not read end-to-end, per the GATE 0 no-reuse rule.
- **Artifact internals.** `artifacts/typst.py` (792 lines), `reportlab_pdf.py`, `html.py`, `sanitize.py` read at call sites only.

## 9. Verdict

**The engine is sound; the edges are not.** Control flow is deterministic, budgeted, acyclic and regression-tested (590 passing tests), and the interview/approval/resume UX is built around how a business analyst actually works. What is missing is measurement and truth-telling.

1. **One Critical finding.** The memory layer the Phase 2/3 design is meant to choose between has exactly one of three implementations, and it is a flat 8-item lesson list: approved sessions are never re-ingested into the knowledge index (F-30). Any plan that assumes a searchable corpus of past sessions is describing something that does not exist.
2. **Three silent failures in RAG** (F-17, F-19, F-20): BM25 contributes nothing on realistic small corpora, a dimension mismatch disables vector search for the whole corpus while the status panel reports a false cause, and upload vs. directory ingest dedupe on different keys so the same PDF is indexed twice. None is visible to the suite (F-25).
3. **Two contract violations in the runtime** (F-01, F-08): `POST /chat` blocks the HTTP request on up to six model iterations while the module docstring promises it never does, and the chat agent has no conversation memory although the loop accepts a `history` argument.
4. **Size is a redesign tax, not a bug** (F-02, F-51): `workflow.py` fuses five concerns in 1253 lines; `ModelGateway.structured` is 287 lines on the hottest path (F-50). The seams already exist, so splitting them is cheap and it is the precondition for most other changes.
5. **The quality gates are partly theatre** (F-48, F-49, F-52, F-53): mypy does not run on the machine the README documents, coverage is declared but never measured, exactly one test reaches a real model and it is deselected by default, and the web UI is tested by grepping its own source text — so the most user-visible defect in this audit (F-38, a panel drawer that can never open) is invisible to all 590 tests.
6. **MCP does not exist** (F-31..F-37). Any plan that assumes an integration layer is describing an aspiration. The open question is not "which MCP server" but "which external integrations, behind what in-process interface" — an owner decision, listed under GATE 1.

Prioritised recommendations: `01-recommendations.md`. Diagrams: `01-diagrams.md`.

---

## Appendix A — dependency scan (reproducible)

```python
import ast, collections, pathlib
src = pathlib.Path("src/ba_agent")
edges = collections.defaultdict(set)
for p in src.rglob("*.py"):
    mod = p.relative_to(src).with_suffix("").as_posix()
    top = mod.split("/")[0]
    for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom) and n.level > 0:
            for a in n.names:
                dep = "/".join(mod.split("/")[:-1] + [a.name]) if mod.count("/") else a.name
                dt = dep.split("/")[0]
                if dt != top:
                    edges[top].add(dt)
# DFS cycle check over `edges` — result: no cycles (run 2026-11-12).
```

---

---

---

---

## Appendix B — ID map (part-local → consolidated)

| Old ID | New ID | Section | Source card |
|---|---|---|---|
| F-A1 | F-01 | 1 | 1a |
| F-A2 | F-02 | 1 | 1a |
| F-A3 | F-03 | 1 | 1a |
| F-A4 | F-04 | 1 | 1a |
| F-A5 | F-05 | 1 | 1a |
| F-A6 | F-06 | 1 | 1a |
| F-A7 | F-07 | 1 | 1a |
| F-B1 | F-08 | 2 | 1a |
| F-B2 | F-09 | 2 | 1a |
| F-B3 | F-10 | 2 | 1a |
| F-B4 | F-11 | 2 | 1a |
| F-C1 | F-12 | 3 | 1a |
| F-C2 | F-13 | 3 | 1a |
| F-C3 | F-14 | 3 | 1a |
| F-C4 | F-15 | 3 | 1a |
| F-C5 | F-16 | 3 | 1a |
| F-D1 | F-17 | 4 | 1b |
| F-D2 | F-18 | 4 | 1b |
| F-D3 | F-19 | 4 | 1b |
| F-D4 | F-20 | 4 | 1b |
| F-D5 | F-21 | 4 | 1b |
| F-D6 | F-22 | 4 | 1b |
| F-D7 | F-23 | 4 | 1b |
| F-D8 | F-24 | 4 | 1b |
| F-D9 | F-25 | 4 | 1b |
| F-D10 | F-26 | 4 | 1b |
| F-D11 | F-27 | 4 | 1b |
| F-D12 | F-28 | 4 | 1b |
| F-D13 | F-29 | 4 | 1b |
| F-D14 | F-30 | 4 | 1b |
| F-E1 | F-31 | 5 | 1b |
| F-E2 | F-32 | 5 | 1b |
| F-E3 | F-33 | 5 | 1b |
| F-E4 | F-34 | 5 | 1b |
| F-E5 | F-35 | 5 | 1b |
| F-E6 | F-36 | 5 | 1b |
| F-E7 | F-37 | 5 | 1b |
| F-F1 | F-38 | 6 | 1d |
| F-F2 | F-39 | 6 | 1d |
| F-F3 | F-40 | 6 | 1d |
| F-F4 | F-41 | 6 | 1d |
| F-F5 | F-42 | 6 | 1d |
| F-F6 | F-43 | 6 | 1d |
| F-F7 | F-44 | 6 | 1d |
| F-F8 | F-45 | 6 | 1d |
| F-F9 | F-46 | 6 | 1d |
| F-F10 | F-47 | 6 | 1d |
| F-Q1 | F-48 | 7 | 1d |
| F-Q2 | F-49 | 7 | 1d |
| F-G1 | F-50 | 7 | 1d |
| F-G2 | F-51 | 7 | 1d |
| F-G3 | F-52 | 7 | 1d |
| F-G4 | F-53 | 7 | 1d |
| F-G5 | F-54 | 7 | 1d |
| F-G6 | F-55 | 7 | 1d |
| F-G7 | F-56 | 7 | 1d |
| F-G8 | F-57 | 7 | 1d |
| F-G9 | F-58 | 7 | 1d |
| F-G10 | F-59 | 7 | 1d |
| F-G11 | F-60 | 7 | 1d |

