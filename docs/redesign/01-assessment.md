# Phase 1 — Architecture assessment (evidence-based)

**Summary (one page, per Step 2 rule 6; detail follows).**

1. **The architecture is sound; the documentation of it is not.** The engine runs the pipeline
   correctly and resumes after restart, but 26 phase transitions are written as bare assignments with
   no declared table, and `Phase.PLAN` exists in the enum and is never used. Nobody, including the
   tests, knows what the state machine is supposed to do.
2. **Five H-severity findings: O1, D1, D2, R1, R4.** No declared transition table (O1); diagram
   labels stripped by the sanitiser on serve (D1); a revised diagram ships the pre-revision SVG (D2);
   `kb_chunks` carries no embedding-model stamp (R1); any absolute path can be indexed into the
   knowledge base (R4). D3 (one `@` in the spec silently swaps Typst for ReportLab) is M-H.
3. **The QA gate is structural only.** A 26-page spec with 46 `TBD` placeholders passes. Gate 1
   decided QA must mean complete, so this is a gap against the contract, not a design choice.
4. **The run metrics contradict themselves.** 63 model calls happened; the dashboard reports 33. The
   session header and the artefacts tab show different numbers for the same run.
5. **Nothing needs replacing.** Every subsystem gets a Keep or Extend verdict. LangGraph is parked
   (§9) — the measured cost of a run is model calls (triage, 41%), not graph traversal, so a
   framework swap optimises the wrong thing.

Method: four read-only reviewer passes plus independent verification of every claim. Findings are
marked **verified** (ran code that proves it), **source-confirmed** (read the code, mechanism clear,
not demonstrated live), or **rejected** (claimed but false). Two reviewer claims were rejected.

Scope: extend, replace, or keep each subsystem of `ba-gpt-langchain` v1.0.0 (commit `604fbfd`).
Phase 1 changed no code.

---

# Phase 1 — Architecture assessment (evidence-based)

## 1. Measured baseline

Same WashLoop brief used by the AutoGen v1 demo (`TFM_BA_GPT/demo/goal.md`), run through the
current engine by `scripts/baseline_sample.py`.

| Metric | Offline (FakeGateway) | Live (Strata) | AutoGen v1 reference |
|---|---|---|---|
| Wall time | 5.36 s | 3061.61 s | 2696 s |
| Model calls | 34 | 63 | not recorded |
| Model failures | 0 | 4 | not recorded |
| Estimated tokens | n/a (fake gateway reports no usage) | 100,450 | not recorded |
| Questions / answers | 5 / 5 | 22 / 22 | 18 answers |
| Ledger items | 12 | 410 | — |
| Spec size | 3,619 chars | 46,302 chars | — |
| PDF pages | 5 | 26 | — |
| Diagrams | 1 | 4 | — |
| QA verdict | pass | pass | — |

Two live runs exist. `docs/redesign/live/` was cut by a 25-minute deadline mid-review (1571 s,
45 calls, 0 PDF pages, phase `review`); `docs/redesign/live2/` ran the full pipeline with a 45-minute
cap and is the valid one. These numbers are a **reference point**, not a performance target: the
comparison happens when the redesigned engine is actually delivered, measured against this record.

Where the 3031.4 s of model time actually goes (per-role call log, §8 Q1): triage 1251.9 s,
interview 329.0 s, critic 247.0 s, deliver-side work 141.3 s, mermaid review 71.7 s, diagrammer 69.6 s,
summary 43.8 s, plan 11.6 s. The phase-level breakdown in `metadata.json` (review 1206 s, interview 85 s,
clarify 84 s, deliver 144 s) is only 53% of that — see Q2.

Two conclusions that shape the redesign:
1. **The cost of a run is model calls, not orchestration.** 22 triage calls consume 1251.9 s — 41% of
   the run (Q1, §8). No framework change in Phase 2 or 3 touches that, so the assessment records it as
   the fact the future benchmark will have to beat.
2. **v2 is currently ~14% slower wall-clock than v1 on the same brief** and produces ~13× more
   spec text and 3× more ledger items. That is a context-construction question, not a speed question.

Offline runs are the regression baseline for orchestration (structure, call counts, artefact
completeness); live runs are the latency baseline. The probe run that stalled at 180 s was
contention with a concurrent live run sharing the same SQLite state file — not an engine defect.

Coverage: **94%** overall (6,058 statements, 366 missing). Weakest: `workflow.py` 90%,
`knowledge.py` 91%, `runtime.py` 92%, `__main__.py` 0%.

---

## 2. Findings and verdicts

Severity: **H** blocks correct output, **M** degrades quality or maintainability, **L** hygiene.

### Orchestration (`workflow.py` 1253 lines, `runtime.py` 759 lines)

| # | Finding | Evidence | Severity | Verdict |
|---|---|---|---|---|
| O1 | No declared transition table. **26** bare `state.phase = Phase.X` writes — 25 in `workflow.py`, one in `runtime.py:237` (a ledger edit after `done` re-enters `deliver`). Dispatch is a dict of step functions (`workflow.py:78-88`), and `_step_approval_wait` (`workflow.py:377`) sets only `awaiting`: the approval phase's exit edge lives in `set_approval`, a different method on the REST path. Concrete proof nobody checks reachability: **`Phase.PLAN` is in the enum (`schemas.py:320`) but is never assigned anywhere in `src/`** — `grep -rn 'Phase.PLAN' src/ba_agent` returns only the definition | grep + enum read | H | **Extend**: add an explicit `TRANSITIONS: dict[Phase, set[Phase]]` validated by a test, before any framework change |
| O2 | `WorkflowEngine` is a god class: intake→done in one file | line count above | M | **Extend**: split by phase into modules; keep the engine as a thin dispatcher |
| O3 | Human-in-the-loop is flag-based, not checkpointed (`awaiting` flag checked at `workflow.py:109-133`, resume in `runtime.py:418-431`) | read | M | **Keep mechanism, formalise it** — it works; the risk is implicit, not broken |
| O4 | Whole-state JSON checkpoint after every step (`store.py:308` (`save_state`), `model_dump_json`) | read | M | **Extend**: delta write per phase. Unmeasured — benchmark before changing |

### Deliverables (`artifacts/typst.py` 792 lines, `html.py` 175, `sanitize.py` 124)

| # | Finding | Evidence | Severity | Verdict |
|---|---|---|---|---|
| D1 | **Mermaid labels are destroyed on serve.** `_sanitize_inline_svg` (`app.py:648`, applied at `app.py:583`) → `sanitize_svg` drops `foreignobject` from `_DROP_ELEMENTS` (`sanitize.py:20`); Mermaid v10 puts every node label inside a `<foreignObject>`. Live request to `/api/artifacts/<sid>/deliverable.html`: 12 foreignObject on disk → **0 served**; the labels `Valid?` and `Broker submits claim` are present on disk and absent in the served body. Second session: 50 → 0 | ran against the real endpoint | H | **Replace** the drop-list approach with label-preserving sanitisation (convert `foreignObject` text to `<text>` elements) |
| D2 | **A revised diagram ships the pre-revision SVG.** `_step_diagram` updates `item["code"]`/`valid`/`errors` (`workflow.py:901-907`) but never re-renders; the only `render_svg` calls live in `roles/diagram.py:93,97` | grep: zero `render_svg` in `workflow.py` | H | **Extend**: re-render after each accepted revision |
| D3 | Typst escaping misses `@`. `_escape` handles `\ # $ _` only. Ran `markdown_to_typst` + the vendored binary: `ops@example.com` → exit 1, `label <example.com>` does not exist. End-to-end `render_spec_pdf` with that one line returns `ok=True, engine=reportlab`; without it, `ok=True, engine=typst`. A single email silently downgrades the typesetting engine | ran | M-H | **Extend**: escape `@`; add a test asserting a spec with an email still typesets in Typst |
| D4 | `html.py:65` turns `[text](url)` into an anchor with no scheme check. Ran it: `[click here](javascript:alert(1))` → `<a href="javascript:alert(1">click here</a>)` in the deliverable | ran | M | **Extend**: scheme allowlist (`http`, `https`, `mailto`, `#anchor`) |
| D5 | Typst-native pipeline works end-to-end: vendored binary present (`vendor/typst/`), SVG embedding compiles (exit 0), ReportLab fallback exists | ran | — | **Keep** |

### Retrieval (`knowledge.py` 743 lines)

| # | Finding | Evidence | Severity | Verdict |
|---|---|---|---|---|
| R1 | `kb_chunks` has no embedding-model column (`store.py:166-174`) — embeddings from different models mix silently | schema read | H | **Extend**: add `embedding_model` + `embedding_dim`, migrate on version bump |
| R2 | BM25 keeps any positive score; `min_score` filters cosine only (`knowledge.py:667` vs `675`) | read | M | **Extend**: apply the threshold to the blended score |
| R3 | Chunking is already heading-aware with configurable size/overlap (`knowledge.py:51-88`, defaults 900/140 at `config.py:241-242`) | read — **reviewer claim corrected** | L | **Keep**; tune against the 410-ledger-item baseline rather than restructure |
| R4 | `index_directory` accepts any absolute path (`knowledge.py:447-451`) with no containment check, and the API route passes it straight through (`app.py:476`). Ran it: indexing a directory outside the project root returned `scanned: 2, indexed: 2`. The file sandbox has a `resolve()` guard, but the knowledge service does not use it | ran | H | **Extend**: route indexing through `sandbox.resolve` and reject paths outside configured roots |

### UI, config, security (`server/app.py` 777 lines, `config.py` 422, `web/app.js` 1377)

| # | Finding | Evidence | Severity | Verdict |
|---|---|---|---|---|
| S1 | CSRF defence derives allowed origins from the **client-supplied `Host` header** (`app.py:206-209`). Ran it: `Origin: http://evil.example` → 403; `Host: 127.0.0.1:9999` + `Origin: http://127.0.0.1:9999` → **200**. A DNS-rebind (evil.com resolving to 127.0.0.1) therefore passes the check | ran | M | **Extend**: allow only origins matching the configured bind address/port, ignore `Host` |
| S2 | Env overrides are applied by `setattr` **after** `model_validate` (`config.py:391-406`), and `ServerConfig` has no `validate_assignment`. Proof: `ServerConfig(auth_token="abc")` → rejected by `_reject_weak_token`; `s = ServerConfig(); s.auth_token = "abc"` → accepted; `BA_AGENT_TOKEN=abc` → `len(c.server.auth_token) == 3` | ran | M | **Extend**: `validate_assignment=True` on every section, or re-validate after the env pass |
| S3 | Token gate is correct where present: `/api/health` and `/api/sessions/{sid}/events` → 401 without token, 200 with; artifact traversal → 404 | ran | — | **Keep** |
| S4 | SSE replay token in a query string (`app.py:170-180`) — `EventSource` cannot send headers; logged as a limitation in `docs/REDESIGN_PLAN.md:145` | read | L | **Keep**, short-lived tokens if anything |
| U1 | `test_web_ui_contract.py` greps strings rather than executing handlers; `test_stream_event_types.py` does real server↔client parity | read | M | **Extend**: run `app.js` through node with a stubbed EventSource |
| C1 | `config_audit.py` reports 0 dead fields, 0 drift, 57 fields | ran | — | **Keep** |

Rejected reviewer claims:
- "SSE replay token can be bypassed" — false. All four unauthenticated stream requests returned 401.
- "UI listener tests only check syntax" — false for the SSE parity gate; the weak one is the
  string-grep contract test (U1).

---

## 3. Agents and roles — five roles, no tool use, budgets do the terminating

`roles/` is 1,215 lines across `analysis.py` (439), `interview.py` (240), `diagram.py` (225),
`writing.py` (187), `review.py` (124). Every role is a plain async function that builds a prompt
from a Jinja template and calls `gateway.structured(...)` — **no role uses a tool**, and no role has
an allow-list. The only tool surface in the whole system is `tools/chat_tools.py`, six read-mostly
tools exposed to the free-chat lane (`runtime.py:479`); mutators go through `ChatContext.mutate`,
which is a deliberate containment choice.

Verdict per requirement in the Phase 1 brief:

| Phase 1 asks | Answer in the current code |
|---|---|
| role definitions | 14 templates in `prompts/`, 14 entries in `PROMPT_CONTRACTS` (`prompt_context.py:181-226`) — every shipped template has a required-keys contract. A test asserts this. **Keep.** |
| termination and budgets | Budgets are data, not code: `max_total_questions=40`, `max_questions_per_subject=2`, `gap_rounds=2`, `summary_rejections=2`, `review_rounds=2`, `min_functional_requirements=5`, `max_revision_rounds=1`. `MAX_STEPS_PER_ADVANCE = 40` with a dynamic `_step_budget`. Loop cap in `agent_loop.py` is `max_iterations=6`. **Keep.** |
| guardrails against hallucination | Requirement IDs carry `source_q` (which interview question produced them) and the spec renders a traceability table from it (`spec.py:188`). Gaps are cross-checked against `unanswered_requirements`. The critic is capped at 12 issues per round (`review.py:59`). **Keep — but the traceability chain is the anti-hallucination mechanism, and it is worth strengthening rather than replacing.** |
| per-role tool allow-lists (Phase 4 requirement) | Does not exist, because roles have no tools. Phase 4's "safe tool use" assumes a surface that isn't there. Flag for Phase 3 design. |

**A2 (medium).** `config_audit.py` (129 lines) is a real gate — it runs in CI via
`scripts/config_audit.py` and caught `subject_coverage_threshold` shipping as a dead knob. It is
referenced by no production code, only by the script and its tests. **Keep as a gate.**

**A3 (medium).** The critic reviews a head+tail slice of the spec (`CRITIC_SPEC_HEAD_CHARS = 12_000`,
`CRITIC_SPEC_TAIL_CHARS = 6_000`, `review.py:43-46`). Our baseline spec is 46,302 characters, so the
critic sees 18,000 of 46,302 — **61% of the document is never reviewed**. This is the clearest
quality/cost trade-off in the pipeline and it is invisible in the UI.

## 4. LangChain usage and provider degradation

LangChain is used as a **client and Runnable plumbing layer**, not as an agent framework:
`ChatOpenAI` for chat, `RunnableLambda`/`RunnableParallel` for the one-iteration chat chain
(`agent_loop.py:186-196`), `langchain_community` loaders for PDF/DOCX/text. There is no
`create_agent`, no graph, no middleware. That is the whole of it.

Degradation is the strongest part of this subsystem. Three independent ladders exist, each with
measurement:

1. **Structured-output ladder**: `json_schema` → `function_calling` → `prompt` JSON. The rung that
   worked is remembered per model (`_learned_rung`) so a quantised local model does not burn a full
   timeout on every step of a run. Transport failures short-circuit the ladder; timed-out rungs get one
   attempt. `rung_counts` is written to `metadata.json` and shown in the UI (`app.js:415-424`).
2. **Embedding ladder**: embeddings → BM25-only, with `_embed_failure` surfaced in `/api/knowledge/status`.
3. **Mermaid ladder**: local `mmdc` → validator URL (off by default).

**L1 (medium, worth changing).** Provider routing is per-role (`config.role(name).model`,
`models.py:304`) with a single fallback chain `explicit → config default → first loaded → first chat`
(`resolve_model`, `models.py:279`). There is no cross-provider fallback: if LM Studio is down, the
run stops rather than trying Strata. The profile switch works live (`rebind()` clears the client
cache), which is good. **Extend**: a provider list per profile with a documented "try next" rule.

**L2 (medium).** `max_retries: 0` is set on the HTTP client and retry is hand-rolled in the ladder.
That is deliberate (a retry inside the client would mask a rung that genuinely fails), but it means
one dropped socket = one failed step. In the live baseline, 4 of 63 calls failed; each failure
currently surfaces as a `model_error` event and the phase continues with whatever partial data exists.

## 5. Integrations and deliverable pipeline

**Integrations are absent, and that is a design decision worth keeping.** The v1 AutoGen build ran
requirements, diagrams and exports through MCP servers; v2 replaced that with deterministic code:
`spec.py` (447) assembles, `typst.py` (792) typesets, `reportlab_pdf.py` (261) catches failure,
`html.py` (175) renders, `qa.py` (202) inspects the PDF, `mermaid_utils.py` (300) validates.
No MCP anywhere in `src/`.

**I1 (high).** The deterministic pipeline is the reason v2 is measurable at all: `metadata.json`
records PDF pages, engine, word counts, QA verdict, and rung counts. An MCP-based export cannot
produce that contract. **Keep the pipeline; treat MCP as a Phase 3 integration question (what would
an MCP server add that the sandbox tools do not already provide?), not a Phase 1 fix.**

**I2 (high).** `knowledge.py:447` indexes any path, which is the integration seam most likely to be
misused when external sources are added later. Contain it before widening the surface.

## 6. UX

The UI is 1,377 lines of vanilla JS: one `EventSource` (`app.js:493`) and 35 `addEventListener`
calls — 18 of them the stream types, registered in a loop (`app.js:495-498`), 17 DOM handlers.
`tests/test_stream_event_types.py` reads `const STREAM_EVENT_TYPES = [...]` out of `app.js` and
asserts two-way parity against `EventType` (18 members, `events.py:12-30`): no missing type, no
invented type. That is real enforcement, not decoration — the reviewer's "syntax only" claim is wrong
for this test. `test_web_ui_contract.py` is the weak one: it greps strings for CSS rules and function
names.

What the UI does well: resume is visible (the welcome block states it), the activity indicator
distinguishes "writing" from "waiting for you", run facts (model, wall time, model time, tokens,
questions, answers, QA verdict, PDF engine, rung counts) appear in the artefacts tab, and the
BM25-only fallback is surfaced via `/api/knowledge/status`.

Gaps, verified:

| Finding | Evidence | Verdict |
|---|---|---|
| No first-run onboarding beyond the welcome block; the model dropdown and provider switch are in Settings only | `index.html:71-83` is the entire welcome content | Extend — add a "no model loaded" state with the actual command to run |
| Deliverable discoverability is file-list based | `renderArtifacts` (`app.js:400-411`) lists names and byte sizes; the PDF is not previewed | Extend — show the QA verdict and page count next to the PDF |
| Spec length is not surfaced during the run | `_spec_for_critic` (`review.py:43-54`) caps the critic at 12,000 head + 6,000 tail chars; the baseline spec is 46,302 chars, so **28,302 characters (61%) are omitted from every critic call** and nothing tells the user (A3) | Extend — show "critic reviewed 18,000 of 46,302 characters" in the review card |
| Settings are per-run only; `update_run_settings` persists for the next restart | `runtime.py:660` | Keep |
| **U3 — two subscribed event types are dead ends.** `handleEvent` has `case` branches for 16 of the 18 types; `log` and `status` fall through `default: break`. `log` is emitted (`models.py:494`, `models.py:659`) and carries the per-call telemetry — role, model, rung, attempts, latency. `status` is declared and registered but never emitted anywhere in `src/`. The latency data the user asked for is in the DB and in `metadata.json`; it never reaches the browser | parity probe: declared = enum, `case` count = 16 | Extend — add `case "log"`; delete or actually emit `status` |
| **U2 — two different deliverables.** The served copy of `deliverable.html` is sanitised and gets a CSP; the `Download all (.zip)` bundle (`app.py:542-562`) zips the raw file on disk with neither. Same document, two different security postures, and the stakeholder-facing one is the unsanitised one | read `export_bundle` | Extend — sanitise and add the CSP in `html.py` at write time, not at serve time |

## 7. What the port from AutoGen kept and lost

| v1 (AutoGen) | v2 (LangChain core) | Verdict |
|---|---|---|
| Agent conversation decides the next step | `workflow.py` decides; model only writes content | **Keep.** This is what makes the run testable |
| MCP servers for requirements/diagram/export | deterministic modules | **Keep** (see I1) |
| ChromaDB vector store | hand-built numpy + rank_bm25 + reciprocal fusion | **Extend**, do not replace. ChromaDB would add a dependency without fixing R1/R2 |
| 2,696 s run, 115 events, 93 messages, 18 answers | 3,062 s, 63 calls, 22 questions, 410 ledger items, 26 pages | Comparable end-to-end. v1 `meta.json` has 12 keys; v2 `metadata.json` has 27 — the extra 15 are the calls, tokens, rungs and QA fields v1 never recorded |
| 10 BA reference PDFs indexed into ChromaDB by `lib/experience_indexer.py` (276 lines) and retrieved as prior experience | `lessons` table in SQLite: generalisable signals (skipped subjects, recurring gap categories), deduped with `seen_count`, injected as `prior_lessons` (limit 8) into the interview plan (`interview.py:50`, `workflow.py:985`) | **Extend.** v2 records lessons but has no corpus of reference practice behind them; the schema already has the right shape, the corpus is missing |
| No per-step latency, no token estimate | `metrics.by_phase`, `llm_usage`, `structured_output.rung_counts` | **Keep** — this is the Phase 0 baseline |
| No architecture test | `tests/test_architecture_rules.py` bans LangGraph names | **Keep as a gate**, but it is a *decision lock*, not a law (see §9) |

## 8. Code quality and hot paths

**Q1 (high as a fact, not as a task).** The cost of a run is not orchestration — it is
**per-answer triage**. The gateway made 63 calls: 45 structured (rung counts 29 json_schema + 16
function_calling = 45, each emitted as a `model_call` log event with its role) and 18 unstructured
(streaming/embedding). The structured 45 break down as:

| Role / step | Calls | Model seconds |
|---|---:|---:|
| triage (one call per human answer, `workflow.py:265`) | 22 | 1251.9 |
| critic | 3 | 247.0 |
| interview probe | 8 | 174.6 |
| interview question | 5 | 71.2 |
| gap analysis | 2 | 83.2 |
| mermaid review | 2 | 71.7 |
| diagrammer | 1 | 69.6 |
| summary | 1 | 43.8 |
| plan | 1 | 11.6 |

41.3% of all model time is spent turning each answer into ledger entries. Every answer costs one LLM
call with a `json_schema` rung; three of them exceeded 100 s (174.5, 160.3, 111.8); median 44.0 s, mean 56.9 s, range 13.9-174.5 s. There is
no performance work in this redesign (Gate 1, G1.3), so this number is recorded as the reference the
future benchmark has to beat, not as a defect to fix now.

Triage context is bounded (`answer[:3500]`, last 40 requirement titles, `analysis.py:110-116`) — that is
good practice, and it is why triage is not a context blow-up problem; it is a call-count problem.

**Q2 (medium — the run metrics are inconsistent).** Phase attribution is computed only inside
phase handlers (`_record_metrics`, `workflow.py:1236-1252`), so anything called from the
answer-recording path is never attributed. In the baseline run:

| Source | Calls | Model seconds |
|---|---:|---:|
| gateway usage (`metadata.llm_usage`) | 63 | 3031.4 |
| `model_call` log events (structured, role-tagged) | 45 | 2024.6 |
| sum of `metrics.by_phase` | 33 | 1604.9 |
| unattributed | **30** | **1426.5 (47%)** |

The UI shows the same run three different ways:

| Where | Source | Says |
|---|---|---|
| session header (`app.js:281`) | `state.metrics` | 33 calls, 1605 s |
| artefacts tab (`app.js:420`) | `run_facts.llm_usage` | 63 calls |
| `metadata.json → run_summary.text` (`export.py:255-272`) | `state.metrics` | "Model calls: 33 · Model time: 26m 44s" |

The real run was 63 calls and 50m 31s of model time. The header and the summary understate it by
47%, and the two numbers contradict each other on the same screen. The 30 unattributed calls are the
ones made outside the step loop: the 22 per-answer triage calls, plus streaming and retry calls that
never cross a step boundary. It is not a bug to fix in Phase 1 — it is a caveat that any benchmark
built later must attribute at the call site or it will compare half a run.

Fix shape: attribute usage at the *call* site (`models.py` already logs `role` and `step` on every
call) rather than diffing a global counter at step boundaries.

**Q3 (medium).** Coverage is 94% overall but the three riskiest files are the least covered:
`workflow.py` 90% (56 statements missing), `knowledge.py` 91% (43), `runtime.py` 92% (32),
`__main__.py` 0%. The untested statements are exactly the error and budget-exhaustion branches.

**Q4 (low).** 12,042 lines of Python in 39 modules, plus 1,878 lines of hand-written web
(`app.js` 1377, `index.html` 232, `styles.css` 269) and 2,880 lines of vendored
`mermaid.min.js`/`marked.min.js`. Seven files carry 6,060 lines — 50% of the Python in 18% of the
files: `workflow.py` 1253, `schemas.py` 884, `models.py` 852, `typst.py` 792, `server/app.py` 777,
`runtime.py` 759, `knowledge.py` 743.

**Q5 (medium).** `spec.py` reports 46 `TBD` placeholders in the delivered baseline spec, and the lint
turns it into a warning only (`spec.py:396-399`, `lint_spec` at `spec.py:305`). A document with 46 unresolved
placeholders passes the QA gate (`qa.py:201`: `ok = pages > 0 and not leaks and not missing_ids`).
The gate checks structure — pages, bookmarks, anchors, markdown leakage — never content
completeness. Gate 1 (G1.2) decided QA must mean complete, so this is a gap against the intended
contract, not a matter of taste.

## 9. LangGraph — parked, no verdict (this is a Phase 2 decision)

Phase 1's job is to say *extend / replace / keep* for each subsystem. The orchestration subsystem's
verdict is: **keep the hand-rolled phase machine, fix its transition table, and defer the framework
question.** The full option analysis lives in `docs/redesign/02-decision-records.md` (DR-001), which
is deliberately unfilled.

Three facts from this assessment constrain whatever Phase 2 decides:

1. `Phase` is a closed `StrEnum` (`schemas.py:318-329`) and dispatch is a literal dict
   (`workflow.py:78-88`). `Phase.PLAN` exists in the enum and is never assigned — the enum already
   fails to describe the real pipeline.
2. `StateGraph` nodes are declared in Python at compile time. Loading capabilities from
   `skills.md` at runtime is no easier on LangGraph than on a hand-rolled registry. Framework
   choice and extensibility are orthogonal.
3. The measured bottleneck is not graph traversal at all. It is per-answer triage: 22 model calls,
   1251.9 s of model time out of 3031.3 s total (41%). A framework swap does not touch it.

Reopen trigger: decide only after the extension contract (OP-1) is written. If it is data-driven,
option A suffices. If it requires interrupt-resume across process restarts, option B becomes the
only viable route. The architecture gate is amended with that record, not silently overridden.

## 10. Extend / replace / keep — one line per subsystem

| Subsystem | Lines | Verdict | Reason (evidence above) |
|---|---:|---|---|
| Phase machine (`workflow.py`) | 1253 | **Extend** | Correct behaviour, undocumented transitions. Add a transition table, then split by phase (O1, O2) |
| Session runtime / busy guard (`runtime.py`) | 759 | **Keep** | Resume-after-restart works; SSE auth and replay verified live |
| Persistence (`store.py`) | 662 | **Extend** | Sound schema + versioning; checkpointing is whole-state per step (O4) — measure before changing |
| Retrieval (`knowledge.py`) | 743 | **Extend** | Heading-aware chunking and hybrid fusion are good; missing model stamp (R1), threshold applied to cosine only (R2), unconfined indexing (R4) |
| Model gateway (`models.py`) | 852 | **Extend** | Three working degradation ladders with counters; add cross-provider fallback (L1) |
| Roles (`roles/`) | 1215 | **Keep** | Prompt contracts cover all 14 templates; budgets are data. Fix the critic slice (A3) |
| Agent loop (`agent_loop.py`) | 278 | **Keep** | Bounded at 6 iterations, tool failures surfaced to the model |
| `config_audit.py` | 129 | **Keep** | CI gate that catches dead config fields and config drift (A2) |
| Spec assembly (`spec.py`) | 447 | **Keep** | Template is the single source of truth for assembler and linter |
| Typst/ReportLab pipeline | 1053 | **Extend** | Escape `@` (D3); keep the fallback, log when it fires |
| HTML deliverable + sanitiser | 299 | **Extend** | Label-preserving SVG sanitisation (D1); anchor scheme allowlist (D4) |
| Mermaid validation | 300 | **Extend** | Re-render after revision (D2) |
| QA gate (`qa.py`) | 202 | **Extend** | Structure is checked; completeness is not. G1.2 requires the gate to mean complete |
| Server (`server/app.py`) | 777 | **Extend** | Origin check trusts `Host` (S1); config env override bypasses validators (S2) |
| Web UI (`web/`) | 1878 | **Extend** | SSE parity is enforced; UI runtime behaviour is not tested (U1) |
| Config (`config.py`) | 422 | **Extend** | Role params + env loading work; add `validate_assignment` (S2) |
| Baseline harness (`scripts/baseline_sample.py`) | 381 | **Keep** | Phase 0 tool, not part of the engine. `--root` isolation per run is how it was run |
| MCP integrations | 0 | **Not adopted** | Deterministic pipeline is what makes runs measurable (I1). Revisit in Phase 3 |
| LangGraph | 0 | **Parked** | Orthogonal to extensibility; see §9 and DR-001 |

Explicitly **not** changing (no evidence for change):

- FastAPI + SSE transport (auth and replay verified working)
- Typst-native PDF pipeline with ReportLab fallback
- SQLite persistence layer
- Vanilla JS UI (1377 lines, no React dependency)

---

## 11. Gate 1 — decisions recorded (owner, 12 Nov 2026)

Step 2 defines Gate 1 as "owner reviews the assessment before research starts". Phase 1 raised
questions the code cannot answer. They are answered here, and Phase 2 is written against these answers.

| # | Question | Decision | Consequence for Phase 2 |
|---|---|---|---|
| **G1.1** | Is the 410-ledger / 46,302-char spec the intended product, or over-collection? | **Not the goal.** It is a symptom of an uncapped ledger feeding the spec | Context construction is in scope for the redesign. Phase 2 researches how a spec budget would work; nothing is capped today |
| **G1.2** | Does "QA passed" mean structurally sound or complete? | **Complete** | The QA gate must fail on unresolved content. Today it cannot (`qa.py` checks pages/leaks/bookmarks only, `spec.py` warns at >8 `TBD`). Recorded as a design requirement, not a code change |
| **G1.3** | Is the dashboard's model-call attribution trustworthy? | **There is no performance work in this redesign** | The finding stays as a documentation defect: the run summary reports 33 of 63 calls. It matters only because the future benchmark must compare like with like |
| **G1.4** | Is benchmarking a pipeline phase or a separate runner? | **Neither, right now** — there is no redesigned code to benchmark yet | The benchmark harness is built when the new design is delivered, run against this Phase 0 record. Phase 2 does not design a runner; Phase 5 schedules one |
| **G1.5** | LangGraph? | **Parked** | DR-001 stays OPEN. Phase 2 researches it; Phase 3 decides after the extension contract (OP-1) |
| **G1.6** | Is the tool exposed beyond localhost? | **Localhost only, at the moment** | S1 (Host-header origin check) stays severity M. It becomes H the day the tool is exposed, and that is the trigger to revisit it |

**Nothing in Phase 1 changed code.** Phase 1 is read-only by rule (Step 2, operating rule 2). Every
"Extend / Replace / Keep" verdict in §2 and §10 is a recommendation for Phase 3, not a patch applied.

### Premise corrections the review should accept

Step 2 describes the AutoGen build, not this repo. Four assumptions are wrong for v1.0.0:
- the regression baseline is the WashLoop brief (`docs/redesign/00-baseline.md`); no laundry-shop
  session exists in either repo;
- the UI is vanilla JS over SSE, not React over WebSocket;
- retrieval is a hand-built hybrid index, not ChromaDB;
- there is no MCP layer in `src/`, so `01-diagrams.md` has no MCP flow to draw.

## 12. Open items register (second pass)

Deferred deliberately. Each item has a question and the evidence needed to close it. Items closed by
the Gate 1 answers are marked **closed** with the decision recorded, so Phase 2 does not re-open them.

| # | Open item | Question to answer | Evidence needed | Blocks |
|---|---|---|---|---|
| OP-1 | Extension model | Is a capability added as a role module or as a `skills.md` entry? | Write the contract; prototype adding one capability both ways | LangGraph choice, O1/O2 fix shape |
| OP-2 | Phase source of truth | Closed `Phase` enum or registry loaded from spec files? | Count of real extension attempts that required touching `schemas.py` + `workflow.py` | OP-1 |
| OP-3 | Benchmark harness | Is benchmarking a pipeline phase or a separate runner? | Deferred: there is no redesigned code to benchmark yet. Harness built in Phase 5, run against the Phase 0 record | Phase 5 only |
| OP-4 | Open-spec architecture (`agent.md` + `skills.md`) | Does the spec drive the pipeline, or document it? | A validator that asserts implementation matches spec; today none exists | OP-1, OP-2 |
| OP-5 | Migration cost of B/D | How much of `runtime.py` (759 lines) and `store.py` (662 lines) survives a graph/checkpointer? | Line-level mapping of busy-guard and checkpoint code to graph equivalents | Revisiting LangGraph |
| OP-6 | Live baseline reliability | One run is not a baseline. Provider variance? | **Closed by G1.3**: no performance work is in scope, so one reference run is enough for the later comparison | — |
| OP-7 | `ConnectionResetError` on shutdown | Does provider client teardown need an explicit close, or is it harmless asyncio noise on Windows? | Instrument the gateway close path; confirm no dropped writes | Release gate |
| OP-8 | Auth default | Is the tool ever exposed beyond localhost? | **Closed by G1.6**: localhost only at the moment. Re-open the day it is exposed | — |
| OP-9 | Triage call cost | Can per-answer triage be batched or run on a smaller model without losing ledger quality? | **Held** — a design option for Phase 3, not a defect to fix. The 41% figure is the number the future benchmark has to beat | Phase 3 design |
| OP-10 | Metric attribution | Should usage be recorded at the call site instead of diffed at step boundaries? | Held until the benchmark is built; the gateway already logs role, step, model, rung and latency | Phase 5 benchmark |

Closing order is deliberate: **OP-1 → OP-2 → OP-4 → OP-5**, then the framework question answers
itself. D1/D2/D3/R1/R4 are listed as recommendations (§A of `01-recommendations.md`), not as Phase-1
fixes — Phase 1 changed no code.

---

## 13. Reproducing the H-severity findings

```bash
# D1 — Mermaid labels lost on serve
mmdc -i probe.mmd -o probe.svg              # 6 <foreignObject> labels
uv run python -c "from ba_agent.sanitize import sanitize_svg; import pathlib
s=pathlib.Path('probe.svg').read_text(); t=sanitize_svg(s)
print(len(s), len(t), s.count('foreignObject'), t.count('foreignObject'))"   # 197087 6061 6 0

# D2 — revision never re-renders
grep -n 'render_svg' src/ba_agent/workflow.py    # no matches; only roles/diagram.py:93,97

# D3 — Typst escaping
vendor/typst/typst-x86_64-pc-windows-msvc/typst.exe compile probe.typ probe.pdf
# probe.typ containing  ops@example.com  ->  error: label <example.com> does not exist

# D4 — anchor scheme
uv run python -c "from ba_agent.artifacts.html import build_html
print('javascript:' in build_html('t','[x](javascript:alert(1))',[]))"       # True

# R1 — no model stamp
sqlite3 e2e_outputs/baseline/state/ba_agent.db '.schema kb_chunks'          # no model column

# Q1/Q2 — where the model time actually went, and what the dashboard reports
uv run python -c "import sqlite3,json
from collections import defaultdict
c=sqlite3.connect('e2e_outputs/baseline/state/ba_agent.db')
lat=defaultdict(float); n=defaultdict(int)
for role,payload in c.execute(\"SELECT role,payload FROM events WHERE session_id=? AND type='log'\",
    ('ba-20261111-221203-9d2910',)):
    p=json.loads(payload)
    if p.get('category')=='model_call':
        lat[role]+=p['latency_ms']/1000; n[role]+=1
print(sorted(lat.items(), key=lambda kv: -kv[1]))"
# triage 22 calls / 1251.9 s; metadata.json metrics.calls = 33, llm_usage.calls = 63

# R4 — unconfined indexing
curl -X POST -H "Authorization: Bearer $TOK" -H 'Content-Type: application/json' \
     -d '{"directory":"C:/Windows/system32"}' http://127.0.0.1:8899/api/knowledge/index   # 200
```
