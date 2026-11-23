# Phase 1 — Current-state diagrams

All five blocks render: each was parsed by `validate_mermaid` and rasterised with `mmdc`, the same
renderer the engine uses (`mermaid_utils.render_svg_local`). They describe v1.0.0 as built, not as
designed.

## 1. Layering

```mermaid
flowchart TD
  UI["web/app.js (1377)"] -->|SSE + REST| API["server/app.py (777)"]
  CLI["cli.py (215)"] --> RUN
  API --> RUN["runtime.SessionManager (759)"]
  RUN --> WF["workflow.WorkflowEngine (1253)"]
  WF --> ROLES["roles/ analysis, interview, diagram, writing, review"]
  WF --> ART["artifacts/ typst, reportlab, html, qa"]
  WF --> MER["mermaid_utils (300)"]
  ROLES --> LOOP["agent_loop.py (max_iterations = 6)"]
  LOOP --> GW["models.ModelGateway (852)"]
  ROLES --> GW
  WF --> SPEC["spec (447)"]
  WF --> STORE["store (662)"]
  GW --> KB["knowledge (743)"]
  KB --> STORE
  ART --> STORE
  GW --> CFG["config.py (422 lines)"]
```

The engine is the hub: `workflow.py:25-33` imports `context`, `events`, `export`, `mermaid_utils`,
`models`, `prompts`, the five role modules and `schemas` directly. Nothing sits above it. That is the
O2 god-class finding in picture form — every phase change touches this one file.

## 2. Phase flow — the 26 transitions that are actually in the code

Every `state.phase = Phase.X` assignment with its line and owning method: `grep -n 'state\.phase =
Phase\.' src/ba_agent/workflow.py` returns 25, `runtime.py:237` adds the 26th. The graph is transcribed
from that list, not from intent. Nothing in the repo declares it.

```mermaid
stateDiagram-v2
  [*] --> intake
  intake --> interview: _step_plan 445, 468
  intake --> clarify: _step_plan 447
  intake --> summary: _step_plan 449
  interview --> interview: _after_agenda_answer 537, 565
  interview --> clarify: _step_interview 485, 490, 527
  clarify --> summary: _step_clarify 626, 634, 681
  summary --> approval: _step_summary 691
  approval --> draft: set_approval 343, 368
  approval --> clarify: set_approval 371
  draft --> review: _step_draft 754
  review --> draft: _step_review 872 auto-fix
  review --> diagram: _step_review 778, 885
  diagram --> deliver: _step_diagram 895, 935
  deliver --> done: _step_deliver 959
  done --> deliver: ledger edit reopens, runtime.py 237
  done --> [*]
  intake --> draft: _record_answer 279
  intake --> clarify: _record_answer 273
```

Three things the real graph has that a designed one would not:

- **`Phase.PLAN` is in the enum (`schemas.py:320`) with no edge in or out.** `grep -rn 'Phase.PLAN'
  src/ba_agent` returns only the definition. Nobody assigns it, nobody reads it.
- **`_step_approval_wait` never transitions.** The handler sets `awaiting`; the phase change happens in
  `set_approval`, a different method on a different code path. A transition table that covers only
  handlers is wrong at the first human answer.
- **Phase is rewritten outside every handler.** `_record_answer` (`workflow.py:273`, `279`) and
  `set_approval` (`343`, `368`, `371`) move the state machine from the REST path, and editing a ledger
  item after the run is finished (`runtime.py:237`) sends `done` back to `deliver` — the only edge that
  leaves a terminal state.

The proposed table (O1 fix) has to cover all 26 edges, including the ones that come from the API
rather than the step loop. That is the real cost of the change, and it is measurable today.

## 3. Human-in-the-loop

```mermaid
sequenceDiagram
  participant E as WorkflowEngine
  participant S as SessionState
  participant DB as SQLite
  participant H as Human (or labelled simulator)
  E->>S: awaiting = ANSWER | APPROVAL
  E->>DB: save_state (whole state, model_dump_json)
  E-->>E: break out of advance() loop
  H->>DB: answer/approve via REST
  DB->>E: resume from stored state
  E->>S: status = RUNNING, continue loop
```

Resume-after-restart works — hand-built durability, and it is the main thing LangGraph would give for
free. What is absent is a checkpoint chain: one snapshot per step, no graph checkpoint to rewind to
(O4).

## 4. Retrieval (RAG) flow

```mermaid
flowchart LR
  IN["files, URLs, uploads, transcripts"] --> LOAD["load_file"]
  LOAD --> CHUNK["_heading_chunks (900/140, heading-aware)"]
  CHUNK --> EMB["gateway.embed(model)"]
  EMB -->|success| MAT["_matrix (numpy, normalised)"]
  EMB -->|failure| FB["BM25 only + _embed_failure reason"]
  CHUNK --> BM["_bm25 (rank_bm25)"]
  Q["query"] --> COS["cosine, filtered by min_score"]
  Q --> BM25S["BM25 scores, no threshold"]
  COS --> FUSE["Reciprocal rank fusion 1/(60+rank)"]
  BM25S --> FUSE
  FUSE --> OUT["top_k = 6"]
  MAT --> COS
```

Two gaps visible here: the `min_score` gate applies only to the cosine branch (R2), and no node
records which model produced the vectors stored in SQLite (R1).

## 5. Deliverable pipeline

```mermaid
flowchart TD
  SPEC["spec.assemble_spec"] --> MD["functional_specification.md"]
  MD --> TY["typst.markdown_to_typst"]
  TY -->|compile ok| PDF1["Typst PDF"]
  TY -->|compile fails, e.g. unescaped @| RL["reportlab fallback"]
  RL --> PDF2["ReportLab PDF"]
  MD --> HTML["html.build_html"]
  HTML --> SERVE["app._sanitize_inline_svg (serve path only)"]
  SERVE --> BROWSER["served HTML — 50 foreignObject become 0 (D1)"]
  HTML --> ZIP["zip export — unsanitised, labels intact"]
  MER["mermaid code"] --> VAL["validate_mermaid"]
  VAL --> REV["review_diagram revises code"]
  REV -->|code updated, SVG NOT re-rendered| STALE["stale svg (D2)"]
  STALE --> PDF1
  STALE --> BROWSER
  PDF1 --> QA["artifacts/qa.py"]
  PDF2 --> QA
  QA --> META["metadata.json verdict"]
```

Numbers from the baseline session
(`e2e_outputs/baseline/outputs/ba-20261111-221203-9d2910/`): the on-disk `deliverable.html` carries 50
`<foreignObject>` label blocks and 36 `<text>` elements; the served copy has 0 of each. The zip export
(`app.py:545-562`) streams the raw file and skips the sanitiser, so the defect shows up only in the
browser view — the view a stakeholder actually reads. Each defect node has a reproduction in §13 of
`01-assessment.md`.

## 6. The answer path — where 41% of the model time goes

```mermaid
flowchart TD
  A["stakeholder answers via POST /api/sessions/{sid}/answer"] --> B["_record_answer (workflow.py 265)"]
  B --> C["analysis.triage (roles/analysis.py 108)"]
  C --> D["1 gateway call per answer"]
  B --> E{"question.purpose"}
  E -->|agenda| F["_after_agenda_answer 537, 565"]
  E -->|gap| G["state.phase = CLARIFY 273"]
  E -->|review follow-up| H["append FACT, state.phase = DRAFT 279"]
  D --> I["usage recorded in gateway.usage"]
  I --> J["_record_metrics (workflow.py 1236) never sees it: triage runs outside the step loop"]
  J --> K["metrics.by_phase = 33 of 63 calls (Q2)"]
```

Measured on the baseline run: 22 answers, 22 triage calls, 1251.9 model seconds of a 3031.4 s run.
The routing after triage is pure Python and costs nothing; the triage call is the whole cost of an
answer, and it is invisible to the dashboard because attribution happens at step boundaries.

## 7. Agents — five roles, what each actually receives and returns

Step 2 asks for an agents diagram. The honest version: these are not agents that talk to each other.
They are five prompt templates plus a structured-output call, invoked by the engine in a fixed order.
No role sees another role's reasoning; the engine passes state.

```mermaid
flowchart LR
  IN["brief + transcript + knowledge chunks"] --> ANAL["analysis.py (439)"]
  ANAL --> T["triage: is this answer new, on-topic, a gap?"]
  ANAL --> G["gap_analysis: what is missing"]
  ANAL --> S["deterministic_summary: no model call"]
  IN --> INT["interview.py (240)"]
  INT --> P["make_plan + next_question + probe_coverage"]
  IN --> DIA["diagram.py (225)"]
  DIA --> DG["generate_diagrams + review_diagram"]
  IN --> WRI["writing.py (187)"]
  WRI --> WS["write_section + use_cases + glossary"]
  IN --> REV["review.py (124)"]
  REV --> C["critique on a 18,000-char slice of a 46,302-char spec"]
  T --> LEDGER[("ledger items in SQLite")]
  P --> Q[("questions + answers")]
  DG --> SVG[("svg + png on disk")]
  WS --> SPEC["spec sections"]
  C --> FIX["issues -> auto-fix loop"]
  LEDGER --> SPEC
  Q --> SPEC
  SPEC --> PDF["typst / reportlab"]
  SPEC --> HTML["html deliverable"]
  PDF --> QA[("qa.json verdict")]
```

No role calls a tool. The only tools in the system are the six in `tools/chat_tools.py`, bound to the
free-chat lane (`runtime.py:479`), and the chat lane is not part of the spec pipeline. Termination is
by budget, not by the model deciding to stop: `max_total_questions = 40` and `agent_loop.py`
`max_iterations = 6`.

## 8. MCP flow — there is none

Step 2 asks for an MCP diagram. v1.0.0 has no MCP server, no tool registration or discovery, and no
allow-list for MCP tools: `grep -rn 'mcp' src/ba_agent` returns only two comments in `export.py` and
`mermaid_utils.py` explaining that v1's MCP servers were replaced by deterministic modules. The
closest thing to a tool surface is the sandbox (`tools/sandbox.py`, 89 lines, a `resolve()` guard)
plus the six chat tools. That is the honest Phase 1 answer, and it is why Phase 2 item 2 (MCP
adoption) starts from zero rather than from an existing integration to evaluate.
