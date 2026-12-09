# EGM Redesign Proposal: Restoring Reference Quality & Speed in `Ba_langchain`

**Author:** EGM Architecture Review  
**Date:** 2026-11-28  
**Status:** Approved (2026-11-28) — all 6 architectural decisions locked in (`D1A`, `D2A`, `D3A`, `D4B`, `D5A`, `D6A` + trigger-gated Phase 5 LangGraph option). Phases 1-4 are delivered **except Phase 2's two concurrency items**; Phase 5 is not due. Section 7 is the ground truth for what is in the tree.  
**Evidence:** [`docs/baseline/12-egm-code-review-report.md`](../baseline/12-egm-code-review-report.md), [`docs/baseline/11-confirmation-loop-benchmark.md`](../baseline/11-confirmation-loop-benchmark.md)  
**Scope:** `Ba_langchain` (informed by `TFM_BA_GPT` and `TFM_BA_GPT/examples/sample_session`)

---

## 1. Overview & Target Outcomes

The migration from AutoGen (`TFM_BA_GPT`) to LangChain (`Ba_langchain`) replaced brittle LLM routing with a deterministic SQLite-backed phase machine, structured ledger IDs, better governance tables, and hybrid RAG. However, rendering bugs, contradictory prompt rules, broken critic-to-writer plumbing, and call-count inflation degraded the HTML/PDF deliverables and more than doubled live simulated session times.

### Measurable Targets

| Dimension | Current `Ba_langchain` | Target Design Goal |
| :--- | :--- | :--- |
| **Live Simulated Session Time & Calls** | ~98–140 calls / **48m–3h 09m** | **~30–42 calls / ~12–20 min** (>2.5× faster on local lane) |
| **Specification Depth & Body TBDs** | 3–16 FRs, **134–199 body TBDs** | **35–60+ FRs, 12+ NFRs, ~0 body TBDs** (open items isolated in §14) |
| **HTML Diagrams** | Shared `id="my-svg"` collisions, squished `70vh`, no iframe | **Isolated diagram viewport per diagram**, zoom/pan/scroll, crisp print fallback |
| **PDF Diagrams & Layout** | Blank `<foreignObject>` boxes, sliced diamonds, broken zebra fill, serif fallback, leaked `_..._` | **Native `<text>` vector SVGs**, semantic multi-page split (`Ref A` connectors), Inter 4.1 font, clean non-hyphenated tables |
| **QA Gate Reliability** | Reports `ok: true` with blank labels & stale SVGs | **Strict fail-fast QA** verifying `<text>` vector labels, SVG hash freshness, fonts, and zero leaked syntax |

---

## 2. Proposed End-to-End Pipeline Architecture

```mermaid
flowchart TD
    Intake["Intake & Plan (1 call)"] --> Interview["Agenda Interview (1..N subjects, propose-and-confirm defaults)"]
    Interview --> TurnLLM["Coalesced TurnAnalysis: Triage + Coverage Probe (1 call/answer)"]
    TurnLLM -->|"Follow-up needed"| Interview
    TurnLLM -->|"All subjects covered"| Clarify["Focused Gap Check (1 bounded round)"]
    Clarify --> Summary["Summary & Sponsor Approval Gate"]
    Summary -->|"Request changes"| Clarify
    Summary -->|"Approved"| Draft["Batched Coherent Drafting (4-5 prose calls + ledger tables)"]
    Draft --> Review["Unified Review: Linter + Full-Spec Critic (canonical section_id)"]
    Review -->|"Needs user input"| DrainQ["Batch-Drain Review Questions -> Track dirty_sections"]
    DrainQ --> Draft
    Review -->|"Internal fixable"| Draft
    Review -->|"Complete or budget cap"| DiagramGen["Generate & Validate Mermaid (.mmd) -> Optional Review"]
    DiagramGen --> DiagramRender["Render Final Native-Text SVG (htmlLabels: false)"]
    DiagramRender --> Export["Deterministic Export: MD + Isolated HTML + Typst Vector PDF + Strict QA"]
```

---

## 3. Detailed Design Across All Four Pillars

### Pillar 1 — Diagram Pipeline (HTML, PDF & Generation/Review)

1. **Native Vector SVG at Render Time (`mermaid_utils.py`):**
   * Pass `-c <config>` to `mmdc` with `{"htmlLabels": false, "flowchart": {"htmlLabels": false, "rankSpacing": 20, "nodeSpacing": 12}}` and unique `--svgId` per diagram.
   * Add deterministic line-wrapping (~28–32 chars using `<br/>` or `\n` depending on diagram type) in `clean_mermaid` so disabling HTML CSS word-wrap does not widen boxes excessively.
   * Preserve `%%{init:...}%%` directives and port `TFM_BA_GPT/mcp_servers/Mermaid-MCP/Mermaid-MCP.py` (`268-283`)'s `;` escaping inside `sequenceDiagram` messages.
2. **Post-Revision Rendering & Smarter Review Trigger (`workflow.py`, `roles/diagram.py`):**
   * Move `render_svg` / `render_svg_local` *after* the revision loop in `_step_diagram()` so HTML and PDF never receive stale pre-revision SVGs.
   * Store `code_sha256` alongside `svg` so QA proves SVG matches `.mmd`.
   * Skip LLM `review_diagram` calls when `validate_mermaid` passes cleanly (unless explicit semantic review is requested), and include Sections 5 (`roles_personas`), 8 (`use_cases`), and 11 (`integrations`) in `spec_excerpt` so the diagrammer knows all actors and external systems.
3. **Graph-Aware PDF Splitting & Fixed Banding (`artifacts/typst.py`):**
   * Port `TFM_BA_GPT/mcp_servers/Final_deliverable_MCP_server/diagram_split.py` + SHA-1 fragment caching from `TFM_BA_GPT` so tall flowcharts split along `subgraph` stages / topological rank bands with paired `Ref A` off-page connector flags and a cross-part connector table.
   * Fix `svg_native_size()`, `_crop_svg()`, and `cut_ink()` to handle negative `viewBox` origins (`[-\d.]+`), carry `origin_y`, always emit explicit `height` on root `<svg>`, and strip `max-width` styles so fallback banding for `sequenceDiagram`/`stateDiagram-v2` works cleanly at uniform scale.
4. **Isolated Interactive HTML Diagrams (`artifacts/html.py`):**
   * Pair each diagram frame directly with its title and collapsible `<details class="mermaid-src">` block.
   * Namespace `my-svg` per diagram (`diagram-N`), remove `max-height: 70vh` from `<svg>` (putting `overflow: auto` on the viewport instead), and isolate rendering in per-diagram frames (Decision 2).

### Pillar 2 — PDF Rendering & QA Gate

1. **Fix All Typst Compilation & Layout Defects (`artifacts/typst.py`):**
   * Fix zebra striping: `calc.even(y)` instead of `y / 2 * 2 == y`.
   * Fix `_italic_` parsing in both `typst.py` and `html.py` (`(?<!\w)_([^_\s][^_]*?)_(?!\w)`), plus `(?<!\\)\|` escaped-pipe table cell splitting.
   * Fix `_typst_string()` to escape only `\\`, `"`, `\n`, `\r`, `\t` (never `\#`, `\$`, `\_`).
   * Prefix markup-mode calls (`#raw(...)`, `#link("...")[...]`) and escape all Typst markup metacharacters (`\`, `#`, `$`, `_`, `*`, `@`, `<`, `>`, `[`, `]`, `~`, `` ` ``, `//`, `/*`) in plain text after inline Markdown tokenization.
   * Bundle SIL-OFL **Inter 4.1** fonts under `vendor/fonts/` and configure `#set text(font: ("Inter", ...))`.
   * Disable justification and hyphenation inside tables (`#show table: set text(size: 8.5pt, hyphenate: false)` and `set par(justify: false)`), add `indent: 0.6em` to `#outline`, style level-4 headings, and pad ragged table rows to `len(header)`.
   * Strip the leading `render_title()` H1/H2/table block from HTML and Typst body inputs so the cover page is never duplicated with an empty black header bar.
2. **Accurate Delivery Status (`workflow.py`, `export.py`):**
   * Set completed delivery status (`Approved draft` or `Draft — approval limit reached` / `Draft for review`) and record final step metrics *before* writing `metadata.json` and rendering deliverables.
3. **Strict QA Gate (`artifacts/qa.py`):**
   * Fail `ok` when: `<foreignObject>` appears in any PDF-bound SVG, `code_sha256` does not match `.mmd`, `diagram_render_failures` is non-empty, PDF fails to render, `_..._` / `raw(` / `link(` / raw Mermaid keywords leak into PDF or HTML text, or HTML contains duplicate `id="my-svg"` / unrendered diagrams. Verify embedded fonts and rendered image/vector elements via `pymupdf`.

### Pillar 3 — Workflow Engine & Live-Session Performance

1. **Immediate Correctness & Thrashing Fixes (`workflow.py`, `schemas.py`, `models.py`, `runtime.py`):**
   * **Batch-drain review questions:** Keep `state.phase = Phase.REVIEW` until all queued `purpose="review"` questions are answered, collecting affected sections in `dirty_sections`, then run `Phase.DRAFT` **once**.
   * **Decouple regeneration trigger from prompt hints:** `_step_draft` regenerates a section *only* when missing or in `dirty_sections` — never solely because `_coverage_hint_for` or old `open_issues` are non-empty. Clear consumed `open_issues` after drafting, and call `save_state(state)` after *each* section lands so mid-draft cancels/restarts never lose 30+ minutes of work.
   * **Normalize critic `section_id`:** Add `@field_validator("section_id", mode="before")` on `Issue` using `section_id_for_title()`, and populate `section_id` on all `LintFinding`s.
   * **Fix `QuestionState.resolved` & queue/lock isolation:** Include `or self.not_applicable` in `resolved`, filter `_drain_queue` by `budget_class`, transition skipped/N/A confirmation rows cleanly, and serialize `edit_ledger`/`rename_session`/`resume` under `runtime.lock` (or reject with HTTP 409 while busy).
   * **Fix phase metric attribution:** Snapshot `step_phase = state.phase.value` *before* calling step handlers, meter `submit_answer` through the same helper, track per-session token/char deltas + reasoning tokens in `SessionState.metrics` instead of global `gateway.usage`, and fix `_step_budget()` to count simulated double-iterations and review/confirmation rounds.
   * **Fix `critic_covered_mask` & `assemble_spec` parity:** Clear mask bits on `dirty_sections`, scale critic budget to model context length, and pass `assemble_spec(state)` to both `lint_spec` and `critic`.
2. **Latency Transforms (>2× Speedup):**
   * **Coalesce `triage + probe_coverage` into 1 `TurnAnalysis` call** per stakeholder reply (reads identical `(subject, question, answer, ledger)` payload, saving 10–30 calls/run).
   * **Decouple simulator concurrency & schema:** Scope `ModelGateway` semaphore per `(base_url, model)`, drop JSON-schema wrapper (`StakeholderAnswer`) for `human` in favor of plain text, and allow routing lightweight roles (`human`, `triage+probe`, `mermaid_reviewer`) to a non-thinking / low-reasoning-effort model profile.
   * **Section-sliced prompt context & batched drafting:** Feed each writer call only the ledger slices relevant to its sections (dropping the 6.6:1 prompt bloat and enabling prefix-cache reuse), and batch compatible narrative sections into 4–5 cohesive calls.

### Pillar 4 — Agents, Prompts & Spec Assembly (Keeping Improvements)

1. **Propose-and-Confirm Elicitation (`prompts/question.md.j2`, `prompts/probe.md.j2` [removed in `9b6615b`, 2026-11-28; `prompts/turn.md.j2` replaced the probe+triage ladder], `roles/interview.py`):**
   * When a stakeholder says "not decided", propose concrete industry-standard defaults as a `kind="confirm"` follow-up (recording accepted defaults as `provenance="confirmed"`, deferred conventions as `standard`) rather than closing all subjects empty at `asked=1`.
   * Define `landed` strictly on substantive entries (`requirement`, `decision`, concrete `fact`), not `"X is undecided"` noise, and stop dumping every `coverage_note` into `OPEN-###` mid-interview.
   * Keep `next_question()` on one RAG-backed path (`answer_context`) instead of bypassing RAG and `options` through `probe_coverage`.
2. **Unified Zero-Body-TBD Policy (`prompts/section.md.j2`, `spec.py`, `prompts/diagram.md.j2`):**
   * Align `SPEC_TEMPLATE.guidance` with `section.md.j2:8` — forbid inline `TBD` placeholders and forbid fake `TBD — NFR ID not assigned` rows. Missing values belong exclusively in Section 14 (`OPEN-###`).
3. **Fix Ledger Traceability, Section 5, Section 7, Section 8, Section 13 & Provenance:**
   * Stamp `source_q = question.id` (not `len(state.questions)`).
   * Remove `limit=60` blind tail slicing in `requirements_rendered()` and `[:4000]` slicing in `glossary_corpus()`.
   * Fix Section 5 persona 40-char truncation, `300 brokers` number stripping, greedy 1-word body swapping, and 22-bullet permission dumping; adopt `TFM_BA_GPT`'s **Action × Role RBAC Matrix**.
   * Fix Section 7 `spec_excerpt` (include §§5, 8, 11), repair swimlane actor/status extraction, and adopt `TFM_BA_GPT`'s **Canonical Status Model** and **Process Flow Narrative**.
   * Fix Section 8 orphaned `Acceptance:` lines; allow `DAT-` in Section 4 lint; adopt `TFM_BA_GPT`'s **Won't Have MoSCoW scope table** in §2.2; add `origin` to assumptions/decisions and exempt `"summary review"` in `lint_spec`.
   * Preserve all superior `Ba_langchain` tables (§1.3, §2.1, §2.3, §6.2, §6.4, 8-col §10.1 KPIs, §11.5–11.6, and **Appendix A Requirements Traceability**).
4. **Simulated Human Calibration (`prompts/human.md.j2`, `roles/human.py`, `schemas.py`):**
   * Replace the refusal-biased `human.md.j2` with `TFM_BA_GPT`'s pragmatic product-owner persona (3–6 concrete sentences, realistic figures, consistent with prior answers), pass the last 8 Q&A pairs, remove BA `witness_block` corpus injection, and stamp `LedgerItem.source_channel` (`human | simulated | transcript | brief`) deterministically from `question.answer_source`.

---

## 4. LangGraph Architectural Evaluation

Two EGM Goldfish reviewers (`egm-design` and `egm-zoom-out`) evaluated migrating `WorkflowEngine` to **LangGraph** (`langgraph` + `langgraph-checkpoint-sqlite`) versus simplifying the existing plain Python engine.

### Root-Problem Alignment

| User Pain Point | Actual Root Cause | Solved by LangGraph? |
| :--- | :--- | :--- |
| **1. Broken HTML/PDF diagrams** | `mermaid_utils.py` (`htmlLabels: true`), `typst.py` SVG slicing, `html.py` ID collisions, stale post-revision SVGs | **No (0%)** |
| **2. Degraded PDF quality** | `typst.py` zebra formula, escaping, missing Inter font, duplicated `render_title()`, blind `qa.py` | **No (0%)** |
| **3. >2× slower runs & 134+ TBDs** | Thinking-model serialization (`max_concurrency=1`), 3–4 calls/Q, `_step_draft` thrashing, refusal-biased `human.md.j2`, contradictory `TBD` guidance | **No (0%)** |
| **Durable HITL pause/resume & SSE** | Already handled by SQLite `state_json` + `awaiting` ([`store.py`](../../src/ba_agent/store.py#L320-L356)), `mark_interrupted` ([`runtime.py`](../../src/ba_agent/runtime.py#L143-L162)), and `events.id` SSE replay | **Redundant** |

### Steel-Man FOR LangGraph vs. Concrete Friction AGAINST LangGraph

* **What LangGraph enforces well:** (1) Separating node execution from edge routing (prevents post-mutation phase-metric drift), (2) automatic per-node superstep checkpointing (prevents losing 30+ minutes on a mid-draft crash), (3) explicit conditional edges (makes `confirmation_session` sub-mode smuggling harder), and (4) built-in checkpoint history ("time travel").
* **Five friction points against LangGraph in `Ba_langchain`:**
  1. **Dual-SQLite split-brain:** `AsyncSqliteSaver` writes opaque `aiosqlite` msgpack blobs while `store.py` relies on synchronous `sqlite3` relational tables (`sessions`, `qa_pairs`, `events`, `artifacts`, `lessons`, `kb_docs`, `kb_chunks`) for pagination, cascade deletes, and `Last-Event-ID` SSE replay.
  2. **Mid-node `interrupt()` re-execution hazard:** Resuming with `Command(resume=...)` re-runs the interrupted node from line 1. Expensive ask-sites (`next_question`, `gap_analysis`, `critique` — 1–5 min each) must be split into separate generate + await nodes to prevent duplicate LLM calls and duplicate `qa_pairs`, recreating `AwaitKind` boundaries with extra ceremony.
  3. **Out-of-band mutations & schema fragility:** Synchronous HTTP 409 answer validation (`runtime.py:397-408`), post-delivery `edit_ledger` reopening `DONE -> DELIVER` (`runtime.py:210-246`), and concurrent `/chat` tool mutations require manual `aupdate_state(..., as_node=...)` coordination under `runtime.lock`, while `JsonPlusSerializer` couples persisted sessions to Python class/node names across upgrades.
  4. **`Send()` parallelism yields 0% speedup locally:** Under `max_concurrency=1` on Strata/LM Studio, fanned-out nodes serialize behind `ModelGateway._semaphore` while paying extra state-cloning and checkpoint overhead (and parallel section drafting trades off sequential coherence). When `max_concurrency > 1`, stdlib `asyncio.gather()` gives the same speedup in ~10 lines.
  5. **Dependency & test blast radius:** Adding `langgraph`, `langgraph-checkpoint-sqlite`, `aiosqlite`, and `ormsgpack` carries API churn risk and requires rewriting [`tests/test_architecture_rules.py`](../../tests/test_architecture_rules.py) plus large parts of the 800+ offline test suite. Selective hybrids (e.g., `create_react_agent` only for the 278-line `/chat` loop in [`agent_loop.py`](../../src/ba_agent/agent_loop.py), or `StateGraph` wired to `store.py`) add the full dependency tree for minimal gain.

### Weighted Decision Matrix

| Criterion (Weight) | Keep As-Is | Full LangGraph | Selective Hybrid | Fix/Simplify `WorkflowEngine` |
| :--- | :---: | :---: | :---: | :---: |
| Eliminates real `Ba_langchain` bugs (25%) | 1/5 | 2/5 | 1.5/5 | **5/5** |
| HITL + FastAPI REST + SSE `Last-Event-ID` fit (25%) | 4/5 | 1.5/5 | 2/5 | **5/5** |
| Local VRAM (`max_concurrency=1`) & future cloud perf (15%) | 3/5 | 3/5 | 3/5 | **4.5/5** |
| Schema evolution & session recoverability (15%) | 4/5 | 1.5/5 | 2/5 | **5/5** |
| Maintenance, dependency weight & 800+ test ROI (20%) | 4/5 | 1/5 | 1.5/5 | **5/5** |
| **Weighted Score** | **3.15 / 5** | **1.73 / 5** | **1.93 / 5** | **4.93 / 5** |

### Retiring Ideological Dogma & Borrowing LangGraph's 4 Best Patterns

Both Goldfish reviewers recommend retiring the ideological "never LangGraph" framing in [`DESIGN.md`](../DESIGN.md#L3-L4) and [`test_architecture_rules.py`](../../tests/test_architecture_rules.py#L13-L60) (which falsely equates deterministic `StateGraph` routing with AutoGen's LLM routing and forced LCEL `Runnable` wrapping in `agent_loop.py`). Replace that dogma with explicit re-evaluation triggers: adopt LangGraph in a future **Phase 5** only if the project later requires (i) cloud parallel fan-out/fan-in (`Send()`) with `max_concurrency > 1`, (ii) user-facing time-travel checkpoint branching/forking, or (iii) autonomous multi-agent tool workflows with per-tool HITL interrupts.

Meanwhile, borrow LangGraph's four structural strengths directly into plain Python (~150 LOC across `workflow.py` and `store.py`):
1. **Centralized Transition Table & Typed Step Patches:** Replace scattered `state.phase = ...` mutations with an explicit `ALLOWED_TRANSITIONS` map and typed step-output patches, capturing `executed_phase` *before* transitioning so metrics and `STEP_START`/`STEP_END` events are attributed to the phase that actually ran.
2. **Explicit Per-Step Checkpoints (with Optional `session_snapshots`):** Call `save_state(state)` after *each* section inside `_step_draft` (eliminating mid-draft crash loss), with an optional append-only `session_snapshots(id, session_id, step, phase, created_at, state_json)` SQLite table if rollback/history is later desired.
3. **Concurrency-Gated Batch Fan-Out:** Execute independent section/batch LLM calls via `asyncio.gather` bounded by `ModelGateway`'s semaphore — serial with zero overhead when `max_concurrency == 1` (local VRAM), and automatic parallel fan-out when `max_concurrency > 1`.
4. **Resumable `AskUser` Pause Boundary:** Persist generated questions/batches and advance cursors *before* yielding to REST/SSE so resuming never re-executes the generating LLM call (avoiding `interrupt()` replay hazards).

---

## 5. Architectural Decisions (Locked In 2026-11-28)

All six architectural decisions below were reviewed and locked in on **2026-11-28** (selecting **Option A** for Decisions 1, 2, 3, 5, and 6; **Option B** for Decision 4; and deferring **Decision 6 Option B** to a trigger-gated future **Phase 5**).

| # | Decision | Selected Choice | Deferred / Rejected Alternative(s) |
| :-: | :--- | :--- | :--- |
| **1** | PDF Rendering Engine | **Option A:** Fix Pandoc-free `typst.py` + port `diagram_split.py` | Option B (`pandoc + typst_render.py`) |
| **2** | HTML Diagram Viewport | **Option A:** Sandboxed `<iframe sandbox="allow-scripts" srcdoc="...">` per diagram + `@media print` swap | Option B (Inline `<figure>` with namespaced SVG IDs) |
| **3** | Post-Draft Review & Confirmation Loop | **Option A:** Unify into one bounded `REVIEW` loop (delete `confirmation_session`) | Option B (Keep/repair `confirmation_session`) |
| **4** | Simulated Human Architecture | **Option B:** Pragmatic persona (`human.md.j2`) + last-8 Q&A history + `source_channel` tag | Option A (`ScenarioDossier` at intake) |
| **5** | Spec Assembly & Writer Granularity | **Option A:** Typed ledger ownership (code renders 100% of register tables) + 4–5 batched prose-only calls | Option B (Incremental fixes on current 10-section `spec.py`) |
| **6** | Workflow Orchestration Runtime | **Option A now:** Harden `WorkflowEngine` + retire ideological ban + 4 plain-Python patterns; **Option B deferred to trigger-gated Phase 5** | Option C (Selective hybrid) |

### Decision 1 — PDF Rendering Engine
* **Selected — Option A: Fix `Ba_langchain`'s Direct Pandoc-Free `typst.py` + Port `diagram_split.py`**
  * *Mechanism:* Keep zero external Pandoc dependency; replace `typst.py`'s Markdown/table/escaping gaps with a clean inline tokenizer, bundle Inter 4.1 fonts, and port `TFM_BA_GPT/mcp_servers/Final_deliverable_MCP_server/diagram_split.py` for vector multi-page flowcharts.
  * *Trade-offs:* Keeps single-binary portability (only `typst.exe`), preserves native Typst repeating `table.header()` without Pandoc's atomic `#figure(table)` workaround, and keeps custom proportional column widths; requires maintaining the Python Markdown→Typst translator and escaping rules.
  * *Failure Conditions:* Fails if future specs rely on complex nested Markdown constructs (nested blockquotes, multi-paragraph list items, definition lists) outside the custom translator's supported subset.
* *Alternative Not Selected — Option B: Port `TFM_BA_GPT`'s `pandoc + typst_render.py` Pipeline*
  * *Mechanism:* Convert assembled Markdown to Typst via auto-fetched portable `pandoc`, then apply `_style_table_block`, `_split_markdown_tables`, and `diagram_split.py` exactly as in `TFM_BA_GPT`.
  * *Trade-offs:* Tested Markdown escaping and full CommonMark fidelity matching `examples/sample_session` 1:1; reintroduces a second external binary (`pandoc.exe`), Pandoc's `#figure(table)` chunking heuristics, and regex post-processing of Pandoc's Typst output.

### Decision 2 — HTML Diagram Viewport
* **Selected — Option A: Sandboxed `<iframe sandbox="allow-scripts" srcdoc="...">` per Diagram + `@media print` SVG Swap**
  * *Mechanism:* Render each diagram's SVG (`htmlLabels: false`) inside an isolated `<iframe>` with opaque origin (`srcdoc`), built-in pan/zoom/fit/reset controls, and a `@media print` CSS rule swapping to an inline `<img>` for printing.
  * *Trade-offs:* Guarantees zero parent DOM/CSS/ID collisions and full XSS isolation even without aggressive SVG tag stripping, and makes wide/tall diagrams comfortable to inspect; adds slight HTML boilerplate per diagram and excludes diagram text from browser `Ctrl+F` in the parent page (mitigated by keeping the searchable Swimlane table and `<details>` source in the parent document).
  * *Failure Conditions:* Fails in environments or PDF-from-HTML printers that block `iframe[srcdoc]` or `allow-scripts`, or if browser print preview ignores the print swap rule.
* *Alternative Not Selected — Option B: Inline `<figure class="diagram">` Scrollable Container with Namespaced SVG IDs*
  * *Mechanism:* Mirror `TFM_BA_GPT` (`_svg_sibling`): sanitize SVG, rewrite `#my-svg` to `#diagram-N`, place inside a full-width `max-height: 760px; overflow: auto` `<figure>` container paired with optional lightweight zoom buttons.
  * *Trade-offs:* Simpler DOM, works with `Ctrl+F` and direct printing with zero script requirement, and smaller file size; shares parent DOM/CSS scope (requiring strict ID/class namespacing and font-face deduplication) and lacks true browser-frame isolation.

### Decision 3 — Post-Draft Review & Confirmation Loop
* **Selected — Option A: Unify into One Bounded Satisfaction-Gated Review Loop (Delete `confirmation_session`)**
  * *Mechanism:* Remove `ConfirmationState`, `_enter_confirmation`, `_step_confirmation`, `_close_confirmation`, and `target` regex routing. Run one `DRAFT -> REVIEW <-> [Batch-Ask User Blocker Qs + Triage -> Targeted Re-Draft]` loop capped at `max_review_rounds: 3`, leaving remaining unresolved items in Section 14.
  * *Trade-offs:* Eliminates ~250 lines of duplicate state-machine code, removes two overlapping post-draft question queues, and ensures answers flow through one canonical review pass; loses the explicit `confirmation_close` telemetry structure and post-review confirmation deadline budget.
  * *Failure Conditions:* Fails if stakeholders require a separate final sign-off pass specifically over Section 14 open questions after structural critic rounds conclude.
* *Alternative Not Selected — Option B: Keep and Repair `confirmation_session` as a Dedicated Final Pass*
  * *Mechanism:* Keep `confirmation_session`, fix `Issue.section_id` normalization, sort targeted rows first, gate only *new asks* (not remediation) on `confirmation_deadline_minutes`, group asks by `target` section, and fix the `unexplained_tbd_removals` sign inversion.
  * *Trade-offs:* Preserves explicit confirmation telemetry and `tbd_delta` auditing already benchmarked in `docs/baseline/11-confirmation-loop-benchmark.md`; retains a two-stage post-draft state machine (`REVIEW` + nested `confirmation_session`) that adds ~10–15 minutes to simulated runs.

### Decision 4 — Simulated Human Architecture (Live LLM Stakeholder)
* **Selected — Option B: Reference-Parity Persona Prompt (`human.md.j2`) + Last-8 Q&A History + `source_channel`**
  * *Mechanism:* Replace the refusal-biased `human.md.j2` with `TFM_BA_GPT`'s pragmatic product-owner persona (*"answer concretely in 3–6 sentences, give realistic numbers/examples, stay consistent with prior answers"*), pass the last 8 Q&A pairs, remove `witness_block` corpus injection, and stamp `source_channel` (`human | simulated | transcript | brief`) in code.
  * *Trade-offs:* Zero extra upfront calls, matches `TFM_BA_GPT` simulator behavior directly, and removes corpus/stakeholder confusion; may still drift across 25+ questions on small local models without a pre-anchored dossier, and can over-volunteer specifics when testing edge-case uncertainty.
  * *Failure Conditions:* Fails if a small local model contradicts earlier numeric answers across long interviews or refuses to leave any items undecided for Section 14 testing.
* *Alternative Not Selected — Option A: Externalized `ScenarioDossier` + Deterministic `source_channel` Tagging*
  * *Mechanism:* Generate once at intake (or load from benchmark YAML/JSON) a hidden `ScenarioDossier` holding concrete roles, volumes, SLAs, external system contracts, KPI targets, and 2–3 explicit `undecided_items`, answering strictly from `(brief, dossier, last_8_QAs)`.
  * *Trade-offs:* Prevents numeric drift on small local models and gives deterministic control over `undecided_items`, at the cost of 1 upfront LLM call (or fixture maintenance) and prompt-leak guards.

### Decision 5 — Spec Assembly & Writer Granularity
* **Selected — Option A: Typed Ledger Ownership + 4–5 Batched Prose-Only Writer Calls**
  * *Mechanism:* Extend `LedgerItem`/sub-schemas upstream in `triage` (`capability_group`, `quality_attribute`, `IntegrationSpec`, `MetricSpec`, `RoleSpec`). Code renders 100% of register tables and IDs; the writer fills only 4–5 batched narrative prose slots (plus Use Cases & Glossary), deleting ~2,000+ lines of post-hoc NLP/table-scraping regex from `spec.py`.
  * *Trade-offs:* Eliminates dual-ownership collisions (`align_register_rows` hacks, lost framing prose, §11 system-name NLP, §5 persona swapping), cuts writer LLM calls and prompt tokens by >2×, and reduces `spec.py` by >50%; requires schema extensions with SQLite backward-compatibility defaults and careful flat-schema design for smaller models.
  * *Failure Conditions:* Fails if weak quantized models struggle to populate typed sub-objects during `triage` without falling back to flat `LedgerItem` rows.
* *Alternative Not Selected — Option B: Incremental Bug-Fix Pass on Current 10-Section `spec.py` Architecture*
  * *Mechanism:* Keep existing `SPEC_TEMPLATE` (10 `LLM_SECTIONS` + `use_cases` + `glossary`) and fix the specific bugs in `spec.py` (Section 5 truncation/swapping, Section 7 swimlane, Section 8 orphaned `Acceptance:`, `DAT-` lint whitelist, contradictory `guidance` strings, `source_q`, `requirements_rendered` limit).
  * *Trade-offs:* Minimal structural churn and lowest regression risk to the 800+ existing unit tests; preserves 10+ sequential writer calls per draft cycle and leaves the 3,685-line regex patching architecture in place.

### Decision 6 — Workflow Orchestration Runtime
* **Selected — Option A Now + Option B Deferred to Trigger-Gated Phase 5**
  * *Phase 2 Mechanism (Option A):* Keep `WorkflowEngine` + single SQLite `store.py` + `Last-Event-ID` SSE replay; remove `confirmation_session` bloat and extract eval simulators out of `advance()`; implement the 4 plain-Python patterns (`ALLOWED_TRANSITIONS` + pre-handler phase capture, per-section `save_state()`, concurrency-gated batch fan-out, resumable `AskUser` pause boundary) and serialize mutations under `runtime.lock`.
  * *Trade-offs:* Zero new dependencies, preserves single-DB atomicity and all 800+ offline unit tests, and puts engineering time directly into the diagram, PDF, latency, and prompt defects.
  * *Deferred Trigger-Gated Phase 5 (Option B — Full LangGraph Migration: `StateGraph` + `AsyncSqliteSaver` + `interrupt()`):* Re-evaluate and execute only if future requirements demand (i) cloud-scale parallel subgraph fan-out/fan-in (`Send()`) with `max_concurrency > 1`, (ii) user-facing time-travel checkpoint branching/forking, or (iii) autonomous multi-agent tool workflows with per-tool HITL interrupts.
* *Alternative Not Selected — Option C: Selective Hybrid (`StateGraph` wired to `store.py` OR `create_react_agent` for `/chat` `agent_loop.py`)*
  * *Mechanism:* Keep `store.py` + `FastAPI` SSE as truth while wrapping either the outer workflow in `StateGraph` (with custom checkpointer) or replacing only the 278-line `/chat` loop in `agent_loop.py` with LangGraph prebuilt tools.
  * *Trade-offs:* Imports the full `langgraph` dependency stack while delivering either high custom-checkpointer ceremony or minimal gain on a side-channel feature.

---

## 6. Approved Phased Delivery Sequence

1. **Phase 1 — Artifact, Diagram & PDF Restoration (D1 Option A + D2 Option A):** Fix `htmlLabels: false`, post-revision SVG re-rendering, `diagram_split.py` + negative `viewBox` handling, Pandoc-free `typst.py` table/escaping/font/cover fixes, sandboxed `<iframe srcdoc>` HTML diagram viewports with `@media print` fallback, accurate delivery status timing, and strict `qa.py` gates.
2. **Phase 2 — Workflow Correctness & Latency Cut (D3 Option A + D6 Option A):** Harden `WorkflowEngine` with the 4 plain-Python patterns (~150 LOC: centralized `ALLOWED_TRANSITIONS` + pre-handler phase capture, per-section `save_state()`, concurrency-gated fan-out, resumable `AskUser` pause boundary), unify into one `REVIEW` loop (delete `confirmation_session`), fix `runtime.lock` serialization, `Issue.section_id` normalization, `QuestionState.resolved` N/A deadlock, `source_q`, `triage + probe` coalescing, and per-lane simulator concurrency.
3. **Phase 3 — Agent, Prompt & Spec Redesign (D4 Option B + D5 Option A):** Apply pragmatic `human.md.j2` persona + last-8 Q&A history + deterministic `source_channel`, unified zero-body-TBD policy, propose-and-confirm elicitation, typed ledger ownership (code-rendered register tables + 4–5 batched prose-only writer calls), RBAC Matrix, Canonical Status Model, and Won't-Have scope table.
4. **Phase 4 — End-to-End Verification:** Run live simulated benchmark and compare against `TFM_BA_GPT/examples/sample_session` on wall time, FR/NFR/KPI counts, zero body TBDs, HTML iframe visual inspection, and PDF rendering QA.
5. **Phase 5 (Future / Trigger-Gated) — Full LangGraph Migration (`StateGraph` + `AsyncSqliteSaver` + `interrupt()`):** Execute Decision 6 Option B only if one or more re-evaluation triggers fire: (i) cloud-scale parallel fan-out/fan-in (`Send()`) with `max_concurrency > 1`, (ii) user-facing time-travel checkpoint branching/forking, or (iii) autonomous multi-agent tool workflows with per-tool HITL interrupts.


---

## 7. Implementation status as delivered

Recorded so the brief matches the tree instead of aspirating it. The table is refreshed as of the id-ownership work (suite: see the note under section 7); an item stays listed as open until its producer, not only its consumer, exists in `src/`.

| Item | Status | Where |
|---|---|---|
| Phase 1 diagram/PDF/HTML restoration | done, **except the named module** | `artifacts/{typst,html,qa}.py`, `mermaid_utils.py`, `export.py` |
| `diagram_split.py` + negative `viewBox` handling | covered **inside** `mermaid_utils.py` (band-cut weights, `normalize_svg_root`) and `artifacts/{html,qa,typst}.py`; no separate module was created | — |
| Phase 2 workflow correctness | done: one `REVIEW` loop, `ALLOWED_TRANSITIONS`/`assert_transition` at every phase write (`workflow._goto`), `runtime.lock` on `edit_ledger`/`rename_session`, `Issue.section_id` + `_WRITABLE_SECTIONS`, `resolved` queue selection, `source_q`, probe+triage coalesced into `turn` | `workflow.py`, `schemas.py`, `runtime.py`, `roles/analysis.py` |
| Phase 2 concurrency-gated fan-out and per-lane simulator concurrency | **open** | `config.yaml:26 max_concurrency: 1` |
| Phase 3 persona, last-8 history, `source_channel`, zero-body-TBD, RBAC matrix, §7.4 canonical status model + swimlane status repair, `spec_excerpt` §§5/8/11, `DAT-` in §4, `origin` on five drafts, Won't-Have table | done | `spec.py`, `schemas.py`, `prompts/*` |
| Register id ownership (`| — |` rows in section 4 and in a stray table under 10.3; measured 15 and 28 rows across the two legs) | done — `spec.own_table_ids` re-owns the stored writer snapshot inside `export.write_deliverables`, and the `unowned_table_rows` blocker fails a document that still ships one | `spec.py`, `export.py` |
| Phase 3 propose-and-confirm elicitation | **done** — `workflow._propose_confirm` puts the turn's own `provenance="standard"` rows to the stakeholder on both the agenda and the gap path at no model cost; the delivered live leg censused `confirmed: 1` where the earlier legs censused 0 | `workflow.py`, `schemas.QuestionState.confirm_ids` |
| Phase 4 end-to-end benchmark | **spent** — two legs delivered with the current code (`ba-20261129-011059-79e3ea`, 96 pages; `ba-20261129-020543-e3169f`, 63 pages): `pdf_qa.ok=true`, zero markdown leaks, zero diagram render failures, zero label-free SVGs, Inter embedded, 0 rows with a placeholder ID. The 45-minute deadline was the limiter on the first two legs, not the model: `draft` alone needs ~8 minutes and the review loop cycles draft↔review up to `max_review_rounds` | `scripts/e2e_lmstudio.py --deadline-minutes 90` |
| Phase 5 LangGraph migration | **not due** — none of the three triggers has fired | decision 6, option B |

### Why the two Phase-2 concurrency items are still open

`max_concurrency: 1` is deliberate on this box ("never let two sessions fight for VRAM"): one local server, so parallel
calls contend for the same model instance. The measured latency problem was calls *per answer*, which the merged `turn`
call halved (2 → 1, pinned in `tests/test_interview_latency.py`), so the cheap win is already spent and the remaining
win has never been measured. The second cost is determinism: `scripts/e2e_offline.py`'s spine gate compares each run's recorded
call and phase sequence (`interview.jsonl`, `metadata.json`) and register ids ride a shared `requirement_seq`, so concurrent lanes need a collect-then-merge-in-fixed-order barrier before that gate keeps its teeth. The plain-Python form (~150 LOC:
`asyncio.TaskGroup` + semaphore on `max_concurrency`) is independent of Phase 5 and would ship with that barrier; the
measurement that would justify it is the same run as Phase 4.

### How propose-and-confirm elicitation works now

The brief asks for four things; three are in and one is not.

* **In:** `landed` is defined on substance, not noise (`workflow._landed`: `SUBSTANTIVE_KINDS`, or a fact of 40+
  characters that does not match `_UNDECIDED_RE`), so "X is undecided" no longer spends a subject's budget.
  `coverage_note` writes no register row at all (design Pillar 4: §14 lists what the *checkers* could not close).
  `probe_coverage` is gone, so a question is generated on one path rather than a RAG-bypassing second one.
* **Now in:** `workflow._propose_confirm` reads the proposals off the rows the turn already wrote
  (`provenance="standard"`, stamped by `merge_triage` from the draft's `origin`) and asks one
  `kind="confirm"` question per run listing up to three of them; `QuestionState.confirm_ids` carries the row ids
  into the answer, which is treated as a judgement rather than new material - no model call. Accepting restamps
  `provenance="confirmed"`, deferring leaves it `standard` so section 14 can still list it. The producer had to
  sit on the **gap** path as well as the agenda path: measured on the delivered leg, all three `standard` rows
  came from one gap question, and an agenda-only producer censused 0 `confirmed` rows forever.
