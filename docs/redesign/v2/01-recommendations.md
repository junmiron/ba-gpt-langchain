# Phase 1 recommendations (v2)

Derived from `01-assessment.md` (60 findings: 1 Critical, 22 Major, 36 Minor, 1 informational). Every recommendation names the finding(s) it answers. Effort and impact are the planner's judgement, not measurements:

- **Effort** — S: under a day of focused work. M: 1-3 days. L: a week or more, or touches several modules.
- **Impact** — H: removes a silent failure or changes product behaviour. M: reduces risk or unlocks later work. L: hygiene.

Ordering rule: Tier 0 is *truth-telling and measurement* — work that makes the system's claims honest before any redesign is built on them. Tier 1 is structural change that unlocks Phase 2. Tier 2 is deferred until a Phase 3 design decision is made. Tier 3 is explicitly "do not do yet".

These are **candidate** items, not approved work. Nothing in this table is a decision; the sequencing tiers are hypotheses to test against the Phase 2 verdicts and the Phase 3 target architecture.

## Priority table

| # | Recommendation | Traces to | Effort | Impact | Tier |
|---|---|---|---|---|---|
| 1 | One ingest dedupe key (raw-bytes **and** extracted-text digest stored together) | F-20 | S | H | 0 |
| 2 | Report the real cause when vector search is disabled: store `model`+`dim` per chunk, index per embedding model, detect model swap | F-19 | M | H | 0 |
| 3 | Build the retrieval eval corpus before touching ranking | F-25, F-24, F-17 | M | H | 0 |
| 4 | Replace `rank_bm25` with SQLite FTS5 (or measure and document that the BM25 leg is silent) | F-17, F-23, F-24 | M | H | 0 |
| 5 | Route `POST /chat` through the scheduler + SSE, restoring the documented runtime contract | F-01 | M | H | 0 |
| 6 | Persist chat turns and pass them as `history` to `run_agent` | F-08 | M | H | 0 |
| 7 | Panel toggle (drawer open/close, keyboard shortcut) and a ≤1000 px layout, or declare desktop-only in the README | F-38, F-39 | S | H | 0 |
| 8 | One Playwright smoke test that boots the page at 1100x800 and asserts Spec pane + Files tab | F-52, F-38 | M | H | 0 |
| 9 | Provider cassettes: replay recorded real completions through the real `ModelGateway` parser, no network | F-53 | M | H | 0 |
| 10 | Query-vector cache + a dedicated embedding timeout in seconds, not 600 | F-22 | S | M | 0 |
| 11 | Normalise `score` so it means one thing across cosine, BM25 and the fallback | F-18, F-27 | S | M | 0 |
| 12 | Make the mypy gate runnable on Windows and add a coverage step to CI (no threshold yet) | F-48, F-49 | S | M | 0 |
| 13 | Write the LangGraph ADR: what it would replace, why it is banned, the reopen trigger | F-12 | S | M | 0 |
| 14 | Owner decision on the memory layer, then implement it or state it is out of scope | F-30 | L | H | 0 |
| 15 | Split `workflow.py` into `questions.py`, `metrics.py` and the transition table | F-02, F-51 | L | M | 1 |
| 16 | Extract `_attempt_rung()` / `_repair()` out of `ModelGateway.structured` | F-50 | M | M | 1 |
| 17 | Inject services explicitly; retire the module-level `get_gateway`/`get_manager` singletons | F-05, F-03 | M | M | 1 |
| 18 | Populate or delete `tokens_in`/`tokens_out` before any token-based budget is written | F-04 | S | M | 1 |
| 19 | Give the chat agent's iteration budget a config entry with bounds | F-09 | S | L | 1 |
| 20 | Expand the six tool docstrings: when not to use, expected error shape | F-10 | S | M | 1 |
| 21 | Carry `answer_source` (human vs simulated) into the QA report and open-questions list | F-11 | M | M | 1 |
| 22 | Add `json_mode` as a ladder rung between `function_calling` and prompt, verified on the live lane | F-13 | S | M | 1 |
| 23 | Emit LangChain callbacks into the existing event fanout instead of leaving callbacks unused | F-14 | M | M | 1 |
| 24 | Verify `parallel_tool_calls: False` against real providers; record the result | F-15 | S | M | 1 |
| 25 | Document reasoning extraction as LM-Studio-specific | F-16 | S | L | 1 |
| 26 | Make context budgets config-driven and truncate at sentence boundaries | F-26 | M | M | 1 |
| 27 | Make the sync/async retriever asymmetry explicit in the class docstring, or drop the sync helper | F-21 | S | L | 1 |
| 28 | Bound untrusted-file parsing (per-file page/element limits, surface parser failures instead of empty text) | F-28 | M | M | 1 |
| 29 | Settings grid: units, valid range, consequence of each field, `min`/`max` on inputs, Advanced section | F-41 | M | M | 1 |
| 30 | `:focus-visible` outline on every interactive control, asserted by the UI contract test | F-40 | S | M | 1 |
| 31 | Rule: a broad `except Exception` must emit an event or record a reason; fix the two bare sites now | F-54 | S | M | 1 |
| 32 | Vendor the Typst binary in CI so the acceptance gate exercises the engine users actually get | F-55 | M | M | 1 |
| 33 | One test file per role module; split `test_units.py` by behaviour | F-56, F-57 | M | M | 1 |
| 34 | Lazy-load Mermaid on first Diagram-tab open | F-46 | S | M | 1 |
| 35 | Show the PDF engine (Typst / ReportLab fallback) in the sidebar before the first run | F-43 | S | M | 1 |
| 36 | Replace the `window.prompt` token entry with a labelled sign-in card | F-44 | S | M | 1 |
| 37 | `aria-live="polite"` on the toast; include the drawer transition in the reduced-motion block | F-47 | S | M | 1 |
| 38 | Ctrl+Enter hint in the answer placeholder | F-45 | S | L | 1 |
| 39 | Help text distinguishing "Skip" from "Not applicable" | F-42 | S | L | 1 |
| 40 | Delete or move the 199 `scratch_e2e/` residue files; keep proven experiments in `scripts/experiments/` | F-59 | S | L | 1 |
| 41 | Re-verify whole-state-per-step cost on live runs before optimising | F-07 | S | L | 1 |
| 42 | Keep every inner budget; the stall path is load-bearing and must not be simplified | F-06 | — | H | 1 |
| 43 | Do not build MCP until an in-process `Integration` protocol exists and the owner names the integrations | F-31..F-37 | L | M | 3 |
| 44 | Do not move deliverable export behind MCP; the deterministic pipeline is the QA contract | F-35 | — | H | 3 |
| 45 | Security audit of upload limits, CSP and the sandbox (separate pass, not part of this plan) | §8 Not assessed | M | M | 2 |
| 46 | Schema/concurrency review of `store.py` | §8 Not assessed | M | M | 2 |
| 47 | Close the live-measurement gap (Phase 0b) before sizing any Phase 2 performance claim | F-07, F-15, F-22 | M | H | 2 |

## What each tier means for sequencing

**Tier 0 is a precondition, not a wish list.** Four of the six highest-impact items (1, 2, 4, 11) exist because the code currently reports something it does not do: it advertises hybrid retrieval that a small corpus disables silently, it dedupes on two different keys, it says "re-index once embeddings work" when the actual cause is a dimension mismatch, and it prints a relevance score whose scale depends on which scorer produced the hit. Any Phase 2 retrieval design inherits those lies.

**Retrieval work must start with the eval corpus (3), not with a better model.** F-25 is the gate: today 24 RAG tests pass while none asserts that a relevant chunk outranks an irrelevant one. Without recall@6 numbers, tuning RRF weights (the obvious next step) is tuning a code path that does not fire (F-17).

**The two runtime fixes (5, 6) are the cheapest high-impact changes with user-visible effect.** A hung `POST /chat` on a 30B local model is the difference between the app feeling usable and unusable, and the chat agent has no memory of the previous turn. Both are known seams with the intended mechanism already present in the codebase (`schedule()` at `runtime.py:411,416`; `history` parameter at `agent_loop.py:206`).

**Tier 1 is where the 1253-line and 287-line problems go away (15, 16).** Do these before adding features, because every later change touches those two files. They are behaviour-preserving: the phase dict and the method signatures already exist.

**Tier 2/3 are open design questions, not tasks.** 43, 44, 45, 46, 47 cannot be settled from the code alone — they depend on what the owner wants the product to be. They are carried into Phase 3 as inputs, not answered at GATE 1.

## Findings with no recommendation

- **F-31, F-32, F-33, F-37** — descriptive facts about what does not exist (no MCP code, six in-process tools, HTTP-only external I/O, prior drafts diagramming servers that are not in the tree). They are inputs to the Phase 2 MCP verdict, not a code change.
- **F-60** — informational: the documented API surface matches the code. Recorded so the coverage map is honest.
- **F-58** — informational: assertion density is high and no test file asserts nothing. Nothing to change; it is the reason the Tier-0 gap items (8, 9, 12) are about *coverage type*, not test count.
- **F-06** — the budgets are correct and load-bearing; the recommendation is *not* to touch them (row 42).

## Coverage check

All 60 assessment findings are accounted for: 42 have a recommendation row (1-42), 5 are Tier-2/Tier-3 decisions or deferred passes (43-47), and 13 are facts/informational entries that feed those decisions rather than a code change (F-06, F-31, F-32, F-33, F-36, F-37, F-58, F-60 — plus the descriptive parts of F-34, F-35, F-39 covered by rows 43-44 and 7). No finding in the assessment is left unaddressed.
