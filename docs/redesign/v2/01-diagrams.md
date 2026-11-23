# Phase 1 diagrams (v2)

Companion to `01-assessment.md` (finding IDs `F-01`..`F-60`) and `01-recommendations.md`. Every diagram describes the system **as it is on commit `604fbfd`**, not as a proposal. Where a diagram shows something that does not exist (MCP), it is labelled as such.

All five blocks were validated with `mmdc` (mermaid-cli 12.2.0, node 26.8.1) on 2026-11-12: each block was extracted to a `.mmd` file and rendered to PNG with exit code 0. Reproduce with `mmdc -i diagram.mmd -o diagram.png`.

Line references are the ones cited in the assessment.

---

## 1. Current architecture

Dependency direction is one-way and acyclic (verified by the AST scan in Appendix A of the assessment). A module at a lower layer never imports a module above it.

```mermaid
flowchart TD
  subgraph foundation["Foundation — no internal deps except jsonx"]
    config["config.py"]
    schemas["schemas.py"]
    events["events.py"]
    jsonx["jsonx.py"]
    sanitize["sanitize.py"]
  end

  subgraph io["Persistence and model I/O"]
    store[("store.py — SQLite: sessions, ledger, questions, kb_docs, kb_chunks, lessons")]
    gateway["models.py — ModelGateway"]
    mermaid_utils["mermaid_utils.py"]
  end

  subgraph knowledge_layer["Knowledge"]
    kb["knowledge.py — hand-built hybrid index"]
    retriever["retriever.py — BaseRetriever adapter"]
    services["services.py — DI container"]
  end

  subgraph content["Prompts, spec, tools, artifacts"]
    prompts["prompts.py + prompt_context.py — Jinja + typed contracts"]
    spec["spec.py"]
    tools["tools/chat_tools.py + tools/sandbox.py"]
    artifacts["artifacts/ — typst.py, reportlab_pdf.py, html.py"]
  end

  subgraph roles["Roles — 12 named, 11 are single call sites"]
    role_mods["analysis, interview, review, diagram, writing"]
  end

  subgraph engine["Engine"]
    workflow["workflow.py — 1253 lines: advance(), budgets, question queue, metrics (F-02)"]
  end

  subgraph entry["Runtime and entry points"]
    runtime["runtime.py — SessionManager, schedulers, SETTABLE (F-01)"]
    agent_loop["agent_loop.py — hand-rolled Runnable chain"]
    app["server/app.py — 24 routes"]
    cli["cli.py"]
    export["export.py — deterministic deliverable assembly"]
  end

  config --> store
  config --> gateway
  schemas --> store
  schemas --> workflow
  events --> runtime
  store --> kb
  gateway --> kb
  kb --> retriever
  services --> kb
  services --> retriever
  prompts --> role_mods
  gateway --> role_mods
  kb --> role_mods
  role_mods --> workflow
  workflow --> runtime
  agent_loop --> gateway
  agent_loop --> tools
  runtime --> agent_loop
  runtime --> app
  cli --> app
  workflow --> export
  export --> artifacts
  mermaid_utils --> export
```

**What this shows for the redesign.** The engine is the owner of control flow; roles are stateless producers. The only place where a model decides what happens next is the chat channel (`agent_loop.py`), and that loop has no history (F-08).

---

## 2. Agents, roles, and the phase machine

The engine, not the model, decides who speaks next (`workflow.py:76-88`). Each phase maps to one role call site with a deterministic degradation path. `⇄` loops are budget-capped: question ceiling, gap rounds, summary rejections, review rounds, diagram revisions, and an outer step budget derived from all of them (F-06 — load-bearing, do not simplify).

```mermaid
stateDiagram-v2
  [*] --> intake
  intake --> plan: plan role (interview.py:39) → static 8-subject agenda on failure
  plan --> interview: interview role, question/probe prompts
  interview --> clarify: triage role (analysis.py:100) → answer stored verbatim as fact
  clarify --> interview: more questions within budget
  clarify --> summary: subjects closed, deterministic gaps only
  summary --> approval: human wait point (AwaitKind)
  approval --> summary: changes requested (max_summary_rejections)
  approval --> draft: writer role (writing.py:35) → empty section is a lint blocker
  draft --> review: critic role (review.py:75) → lint-only verdict on failure
  review --> fix: blockers found (max_review_rounds)
  fix --> review: next round
  review --> diagram: diagrammer + mermaid_reviewer
  diagram --> deliver: mermaid_review keep-validator-verdict
  deliver --> done: export.py writes PDF + pdf_qa.json + metadata.json
  done --> [*]
  interview --> idle: step budget exhausted → IDLE, "press Resume"
  review --> idle: step budget exhausted
```

Chat is a side channel, not a phase: `POST /api/sessions/{id}/chat` (F-01, blocking) → `runtime._chat_step` → `agent_loop.run_agent` (max 6 iterations, F-09) with six `@tool` functions (F-32). The simulated stakeholder (`human` role, `workflow.py:287-327`) substitutes for a real person only when the human lane is bound to a model, and its answers reach the ledger unlabelled (F-11).

---

## 3. Data flow: request to deliverable

```mermaid
flowchart TD
  user["Browser — index.html + app.js"]
  auth["app.py: token middleware + same-origin guard"]
  routes["app.py: 24 routes (create, answer, approve, chat, settings, SSE)"]
  manager["runtime.py: SessionManager — schedule(session_id, step)"]
  engine["workflow.py: advance() — bounded for loop over phase handlers"]
  role["roles/*.py — one structured call each"]
  gw["models.py: ModelGateway — json_schema → function_calling → prompt + repair (F-50)"]
  provider["LM Studio / Strata / any OpenAI-compatible endpoint"]
  db[("SQLite via store.py — whole SessionState written every step (F-07)")]
  emit["events.py: event fanout"]
  sse["SSE stream: replay from last event id"]
  qa["export.py → typst.py or reportlab_pdf.py → FSD.pdf + pdf_qa.json + metadata.json"]
  lessons[("lessons table — written at deliver time, read as prior_lessons, max 8 (F-30)")]

  user --> auth --> routes --> manager --> engine
  engine --> role --> gw --> provider
  gw --> provider
  engine <--> db
  role --> db
  engine --> emit --> sse --> user
  engine --> qa
  qa --> db
  qa --> lessons
  lessons --> engine
```

Two facts this makes visible: the chat request path (`routes → manager → engine`) is synchronous on the model for `/chat` (F-01), and the only thing that survives a finished run is a flat 8-item lesson list — no approved session is ever re-ingested into `kb_chunks` (F-30, Critical).

---

## 4. RAG flow

Ingest, index, query, and the three places where the pipeline degrades silently (F-17, F-19, F-20). Dashed edges are paths that exist in code but contribute nothing on a realistic corpus.

```mermaid
flowchart TD
  dir_scan["index_directory — dedupe key: sha256 of extracted text (knowledge.py:468)"]
  upload["index_upload — dedupe key: sha256 of raw bytes (knowledge.py:513)"]
  url_fetch["index_urls — SSRF guard, redirect-by-redirect, 10 MB cap"]
  parse["pypdf / python-docx / plain text — 200-page PDF bound, broad except (F-28)"]
  chunk["Chunking: RecursiveCharacterTextSplitter if available, else paragraph packer (chunk_size 900, overlap 140)"]
  db[("kb_docs + kb_chunks in SQLite")]
  embed["ModelGateway.embed — new httpx client per call, request_timeout_s 600.0 on LM Studio (F-22)"]
  matrix["_load_index: numpy matrix built only if every vector shares one length (knowledge.py:618)"]
  bm25["_load_index: BM25Okapi built in Python memory, no FTS5 (F-23)"]
  qvec["query embedded live, no cache (F-22)"]
  cosine["cosine similarity, min_score 0.05 applied to vectors only (F-27)"]
  fusion["Reciprocal Rank Fusion: 1/(60+rank), capped 0.0167 (F-18)"]
  fallback["token-overlap fallback — runs when fused is empty"]
  result["Retrieved.citation — score printed to the role, scale depends on the scorer (F-18)"]
  silent1["SILENT FAILURE: same file indexed twice — scan key != upload key (F-20)"]
  silent2["SILENT FAILURE: dimension mismatch → has_vectors False, status says 're-index once embeddings work' (F-19)"]
  silent3["SILENT FAILURE: BM25 idf = 0 when df = N/2 → BM25 leg contributes nothing (F-17)"]

  dir_scan --> parse
  upload --> parse
  url_fetch --> parse
  parse --> chunk --> db
  db --> embed --> matrix
  db --> bm25
  dir_scan -.-> silent1
  upload -.-> silent1
  embed -.-> silent2
  silent2 --> matrix
  bm25 -.-> silent3
  silent3 --> fallback
  query["search(query) — KnowledgeService or KnowledgeRetriever.ainvoke"] --> qvec --> cosine
  cosine --> fusion
  bm25 --> fusion
  fusion --> result
  fallback --> result
  result --> context["fit_blocks truncates the last block mid-sentence (F-26)"]
  context --> roles["interview.py:42 (2200), interview.py:143 (1800), writing.py:54 (1600)"]
```

Side path worth noting: `KnowledgeRetriever.invoke` (sync) passes `query_vector=None` and never embeds, while `ainvoke` does — the two entry points rank differently (F-21).

---

## 5. MCP flow

There is no MCP in this repository: no code, no dependency, no config, no file, and no MCP file ever added in git history (F-31). The solid edges are what runs today; dashed edges are what a Phase 3 integration layer would have to earn.

```mermaid
flowchart TD
  chat["Chat agent — agent_loop.py, six in-process @tool functions"]
  bind["models.py:806 bind_tools(list(tools)) — plain Python list, no registry, no discovery"]
  kbtool["search_knowledge → KnowledgeService (local SQLite index)"]
  sandbox["tools/sandbox.py — root-restricted read/write"]
  http["httpx direct calls — LM Studio / Strata / URL fetch"]
  artifacts["Deterministic export: typst or reportlab, pdf_qa.json contract (F-35)"]
  absent["MCP server — does not exist here (F-31); v1 used one and it was removed (export.py:1, mermaid_utils.py:3)"]
  protocol["Proposed: in-process Integration protocol with read/write methods + tests (F-34)"]
  external["Candidate external systems: GitHub, Jira, Confluence, SharePoint"]

  chat --> bind --> kbtool
  bind --> sandbox
  bind --> http
  chat --> artifacts
  external -.-> protocol
  protocol -.-> absent
  absent -.->|thin transport layer only if protocol is clean| bind
```

Guardrails the v1 failure modes demand if MCP is ever adopted (F-36): service-prefixed tool names, `readOnlyHint`/`destructiveHint` treated as hints not authorization, bounded/paginated responses, one pinned SDK version plus a lockfile. The prior v2 draft that diagrams MCP subgraphs (`docs/redesign/v2/_out_of_order/03-diagrams.md:145-156`) describes a boundary that does not exist in `src/` (F-37).
