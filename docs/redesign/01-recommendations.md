# Phase 1 — Recommendations (effort × impact)

Phase 1 is read-only (Step 2, operating rule 2). **Nothing below has been implemented.** Each row is a
candidate change for the redesign, ranked by what it would buy, with the evidence from
`01-assessment.md` attached. Phase 2 researches; Phase 3 designs; implementation comes after Gate 3.

**One-line verdict:** the engine works and is measurable. The problems are missing contracts — an
undeclared transition table, a sanitiser that drops diagram labels, a QA gate that means "well-formed"
rather than "complete" — not a broken architecture. No subsystem needs replacing.

Effort: **S** ≤ 1 day, **M** 1–3 days, **L** > 3 days. Impact: **L/M/H**.

## A. Output correctness (no framework decision required)

These change what the stakeholder receives. None depends on Phase 2.

| # | Recommendation | Finding | Effort | Impact | Evidence |
|---|---|---|---|---|---|
| 1 | Preserve Mermaid labels in the delivered diagram | D1 | S | H | 50 `<foreignObject>` labels on disk → 0 served; `sanitize.py:20` drops the element Mermaid v10 puts every label in |
| 2 | Re-render the SVG when a diagram is revised | D2 | S | H | `_step_diagram` updates `code` (`workflow.py:901-907`), never calls `render_svg`; the PDF ships the pre-revision figure |
| 3 | Escape `@` in Typst output | D3 | S | M-H | `ops@example.com` → Typst exit 1 → silent switch to ReportLab |
| 4 | Allowlist anchor schemes in the HTML deliverable | D4 | S | M | `html.py:65` emits `href="javascript:alert(1"` from `[x](javascript:alert(1))` |
| 5 | Stamp which embedding model produced each chunk | R1 | M | H | `kb_chunks` (`store.py:166-174`) has no model column; mixed-model embeddings compare silently |
| 6 | Apply `min_score` to the blended score, not cosine only | R2 | S | M | BM25 keeps any positive score (`knowledge.py:667` vs `675`) |
| 7 | Contain knowledge indexing to configured roots | R4 | M | H | `index_directory` takes any absolute path; indexed a directory outside the project: `scanned: 2, indexed: 2` |
| 8 | Make the QA gate mean "complete", not "well-formed" | G1.2 | M | H | `qa.py:201` passes a spec with 46 `TBD` placeholders; `lint_spec` warns at >8 and never fails |
| 9 | Derive allowed origins from the bind address, not `Host` | S1 | S | M | `Origin: http://evil.example` → 403; `Host: 127.0.0.1:9999` + matching Origin → 200 |
| 10 | Re-validate config after env overrides | S2 | S | M | `ServerConfig(auth_token="abc")` rejected; `BA_AGENT_TOKEN=abc` accepted, length 3 |

## B. Structure, before any new capability

| # | Recommendation | Finding | Effort | Impact | Note |
|---|---|---|---|---|---|
| 11 | Declare the phase transition table and test reachability | O1 | S | H | `Phase.PLAN` is in the enum (`schemas.py:320`) and never assigned — proof nobody checks |
| 12 | Split `WorkflowEngine` (1253 lines) into per-phase modules, thin dispatcher | O2 | M | M | After 11: a transition table makes the split mechanical |
| 13 | Make `awaiting` an explicit state machine, one test per pause reason | O3 | M | M | Works today; the risk is that it is implicit |
| 14 | Measure whole-state checkpoint cost before changing it | O4 | S | M | `store.py:308` (`save_state`) writes the full state every step. Unmeasured, so it stays |
| 15 | Run `app.js` in node with a stubbed `EventSource` instead of grepping strings | U1 | M | M | The only real UI test gap; SSE parity is already enforced |
| 16 | Cover `__main__.py` (0% coverage) | C1 | S | L | CLI entry point has no tests |
| 17 | Surface the critic's spec slice in the UI | A3 | S | M | `_spec_for_critic` (`review.py:43-54`) caps at 12k head + 6k tail; 28,302 of 46,302 characters are never reviewed and nothing says so |
| 18 | Sanitise the deliverable HTML at write time, not serve time | U2 | S | M | Served copy is sanitised + CSP; the `.zip` a stakeholder downloads is the raw file |
| 19 | Handle the two subscribed-but-unhandled SSE types | U3 | S | M | `handleEvent` covers 16 of 18 types; `log` is emitted and dropped, `status` is registered and never emitted |
| 20 | Record model usage at the call site rather than diffing a counter at step boundaries | Q2 | M | M | The run summary reports 33 of 63 calls. Matters only because the future benchmark must compare like with like |

## C. Explicitly not doing

- **Performance work.** Not in scope (Gate 1, G1.3). The 22 triage calls that consume 41% of a run are
  recorded as a fact the future benchmark has to beat, not a bug to fix now.
- **A benchmark harness now.** There is no redesigned code to measure (Gate 1, G1.4). The harness is
  built when the new design is delivered and run against `docs/redesign/00-baseline.md` and
  `docs/redesign/live2/baseline_metrics.json`.
- **LangGraph adoption or rejection.** Parked (Gate 1, G1.5). See §9 of the assessment and DR-001.
- **Retrieval restructuring.** Chunking is already heading-aware and configurable
  (`knowledge.py:51-88`, defaults 900/140). Tune, don't rebuild.
- **UI rewrite.** 1,377 lines of working vanilla JS with enforced SSE parity. Extend, don't replace.
- **Exposure beyond localhost.** Localhost only for now (Gate 1, G1.6), so S1 stays severity M.

## Gate 1 status

Answered by the owner on 12 Nov 2026 — the six decisions are recorded in §11 of `01-assessment.md`
(G1.1 the 46k-char spec is a symptom, not the goal; G1.2 QA must mean complete; G1.3 no performance
work; G1.4 no benchmark until the redesign exists; G1.5 LangGraph parked; G1.6 localhost only).

Phase 2 can start: it reads the assessment and researches the Step 2 items without touching code.
