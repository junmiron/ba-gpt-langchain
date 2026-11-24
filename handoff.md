# BA_langchain handoff

**Authoritative continuation note.** This handoff supersedes the old November 2 baseline notes. Continue in the LangChain repo; keep the sibling AutoGen app separate.

## Current status

- **Project:** `D:\Code\Ba_gpt\Ba_langchain` — the LangChain rewrite.
- **Version:** 1.0.0. See `CHANGELOG.md` for what shipped.
- **Phases 0–3 are complete.** Phase 4 (LangGraph engine) is dropped. Only the Phase 5 release pass and the optional real-model validations below remain.
- **Suite:** **590 passed in ~86 s** offline. `ruff check`, `ruff format --check`, `mypy src` (39 source files) and `node --check src/ba_agent/web/app.js` are all clean.
- **Real-model runs:** two full end-to-end runs against Strata `q2_0` completed with `E2E RESULT: PASS`, covering `--request-changes-first`, `--rag` and the post-delivery chat-tool path. Both produced a 29–30 page Typst PDF that passed the QA gate with zero warnings.
- **Dead config:** 0 dead of 57 declared fields — every config key is read.

Read `docs/RETROSPECTIVE-2026-11-10.md` for what this sprint measured, what failed, and the rules carried forward.

## v2 redesign status (Phase 1 closed at Gate 1; Phase 2 drafted, Gate 2 open)

Phase 1 deliverables are written and every finding is either reproduced in `docs/redesign/01-assessment.md` §13 or explicitly marked as a reviewer claim that failed verification:

- `docs/redesign/00-baseline.md` + `baseline_metrics.json` — offline baseline, and `docs/redesign/live2/` for the one valid full live run (3061.6 s, 63 calls, 410 ledger items, 26 pages, QA pass). `docs/redesign/live/` and `docs/redesign/probe/` are **not** baselines: the first hit the deadline with no PDF, the second was a 3-minute contention probe.
- `docs/redesign/01-assessment.md` — 451 lines, 13 sections, extend/replace/keep verdict per subsystem.
  Every finding carries the command that reproduced it. Headline corrections to the reviewer pass:
  **Q1** triage (22 calls / 1251.9 s) is 41% of model time — not the review loop; **Q2**
  `metrics.by_phase` attributes only 33 of 63 calls, and the UI shows two conflicting call counts on
  the same screen; **U3** `log` and `status` are subscribed SSE types with no handler — the latency
  telemetry the user asked for never reaches the browser; **D3** one `@` in the spec silently drops
  Typst for ReportLab.
- `docs/redesign/01-recommendations.md` — 64 lines, 20 ranked candidate changes (10 output-correctness, 10 structural), plus an explicit "not doing" list. Nothing implemented.
- `docs/redesign/01-diagrams.md` — 212 lines, seven Mermaid diagrams (layering, the 26 real phase transitions, HITL, retrieval, deliverable pipeline, the answer path, the five roles), all validated with `mmdc`; §8 records that there is no MCP flow in `src/` to draw.
- `docs/redesign/02-decision-records.md` — 96 lines. DR-001 (LangGraph), DR-002 (extension model) and DR-003 (open-spec) are OPEN; the six Gate 1 decisions are listed as settled so Phase 2 does not re-open them.

**Gate 1 is closed.** The six decisions are recorded in `docs/redesign/01-assessment.md` §11 (G1.1-G1.6):
the 46k-char spec is a symptom of an uncapped ledger, not the target; QA must eventually mean
"complete", not "well-formed"; **there is no performance work in this redesign**; there is no
benchmark until the redesigned engine exists — it will run against this Phase 0 record then; LangGraph
stays parked; the tool is localhost-only for now. Phase 2 may start.

Phase 1 changed **no code**. Every "Extend / Replace / Keep" verdict is a recommendation for Phase 3.
Open items OP-1..OP-10 are in §12; OP-6 and OP-8 are closed by the Gate 1 answers.

### The deeper second pass — `docs/redesign/v2/` (same phases, larger scope)

`docs/redesign/v2/` is a second, wider pass at the same phases, written 12 Nov 2026 and currently the
newest record of this workstream. It is also untracked and unimplemented:

- `01-assessment.md` (76 KB) plus parts B and C, findings keyed **F-01…F-60**.
- `01-recommendations.md` — 47 candidates in tiers T0-T3. **T0 is truth-telling**: four of the six
  highest-impact items exist because the code reports something it does not do (it advertises hybrid
  retrieval that a small corpus silently disables, it dedupes ingested knowledge documents on two
  different keys — a directory scan digests extracted text while an upload digests raw bytes — it says
  "re-index once embeddings work" when the real cause is a dimension mismatch, and it prints a
  relevance score whose scale depends on which scorer produced the hit).
- `02-decision-records.md` — **Phase 2**: the synthesis of spikes A/B/C over 11 external standards,
  with the full evidence tables in `02-decision-records-a/-b/-c.md`. Drafted **for Gate 2 sign-off**;
  the verdicts are LangGraph *Adapt*, MCP *Skip* (v2 core, conditional reopen), Agent Skills *Adapt*,
  AGENTS.md *Adopt*, A2A *Adapt* (build the export port, adopt the protocol when a receiver is named),
  AG-UI *Adapt* (event names and interrupt/resume contract only), OpenSpec *Adopt convention, skip the
  CLI*, open-specification.org *Skip as a standard*, EGM *Adopt pattern, skip the plugin*, memory
  *Adapt* as a split store, soul/constitution *Adapt* as one company style profile.
- Its latency figures come from a separate live baseline, `docs/redesign/v2/live/`
  (session `ba-20261112-061954-1f6124`: 77 calls, 5,149.93 s model time, 5,545.95 s wall, 18 failed
  calls); `docs/redesign/v2/00-baseline.md` is measured on commit `604fbfd`. Runs marked discarded
  (`00-baseline-live-discarded.md`, `*-discarded*.json`) are not baselines.

**Gate 2 is the open question.** Nothing in any decision record is implemented — per the Phase 1 rule,
the build work is Phase 3, and DR-001 (LangGraph), DR-002 (extension model) and DR-003 (open-spec)
stay OPEN until Gate 2 is signed. Two corrections to that record before it is signed. First, the
premise under item 7's "skip the CLI" is false on this box: `openspec --version` → 1.15.0 is on PATH
and drove the whole `align-fsd-output-with-autogen` change end to end (`new`, `validate --strict`,
`archive`), so the reason to reject the CLI has to be product-shaped (a second runtime to ship to
business users), not environment-shaped. Second, none of the 11 verdicts is implemented, as of
`c00549e`..`6b4d7b9`: no tracked `AGENTS.md`; no `SKILL.md` loader in `src/`; no webhook, A2A task or
manifest type in `src/` (the only "webhook" hits are keyword lists in `spec.py:1508,1668`); no ROADMAP
output; `tests/test_architecture_rules.py` still fails on `langgraph`, `deepagents`, `create_agent`,
`StateGraph`, `interrupt`, `Command`; and `kb_docs` is still `(id, source, uri, sha256, title, bytes,
chunks, embedded, indexed_at)` — no `kind`/`approved` columns, so Gate 2 item 7's schema bump has not
happened. Phase 3 drafts already exist out of sequence in
`docs/redesign/v2/_out_of_order/` (`03-future-architecture.md` — target architecture for the
*approved* items — and `03-diagrams.md`); they are parked there precisely because Gate 2 has not
approved the items they assume. Note that v2's item 1 (**F-20**, ingest dedupe: `knowledge.py:468`
digests extracted text while `knowledge.py:513` digests raw bytes, so the same file can index twice)
is **still open** in current code. The dedupe closed on the output-parity workstream on 2026-11-23
(`fix(ledger): a restated requirement refines its row`) is a different defect — near-duplicate
*requirement rows* in the spec ledger, not uploaded documents — and `01-assessment.md` has no finding
for it.

### Output parity with the AutoGen reference — closed and archived (2026-11-23)

Separate workstream, now finished: the OpenSpec change `align-fsd-output-with-autogen` is applied,
verified and archived as `openspec/changes/archive/2026-11-23-align-fsd-output-with-autogen`. 44/44
tasks; its 15 requirements were merged into `openspec/specs/deliverable-rendering/spec.md` (4) and
`openspec/specs/functional-specification-document/spec.md` (11), and both pass
`openspec validate --specs --all --strict`. Ten live-gate findings (14.1-14.10) were fixed at their
source rather than in a renderer: code-owned section spines and ledger registers in `spec.py`, a
near-duplicate guard that consults titles within one category (`roles/analysis.py`, `schemas.py`
`LedgerItem.absorb`), `lint_spec(..., document=assemble_spec(state))` so a review round is measured
against its own assembly, and a Strata profile that names no model so the backend's loaded id wins.
Suite: 648 passed, 1 deselected. Still open on that axis, and unchanged by the fixes: content depth
(the live gate's FSD is 10,711 words against the reference's 13,861 — 77%; 21 functional requirements
against 66) and the reference's sections 15-24, parked by the owner.

**Post-archive live re-run (2026-11-24, session `ba-20261124-000624-b79116`)** — same driver and lane
(`scripts/e2e_lmstudio.py --provider strata --model iq3_s --rag --deadline-minutes 45`), fresh scratch
store (`live_state2`), 21 question/answer pairs, 799 s wall / 791 s model time. It lands 16 h2 / 59 h3,
32 tables / 249 table rows, 10,767 words, 32 register rows (18 FR / 7 NFR / 4 INT / 3 REP), QA
`ok: true`, 35 pages, 76 outline entries with 76 Contents links, 5 diagram bands.

Confirmed live by that run: `metadata.json` now stamps `default_model: "iq3_s"` — the id the server
serves, not a config pin — and the Markdown deliverable carries the Mermaid fence under `7.2`
(the 2026-11-23 run wrote "No process diagram was produced for this run" there). The restatement twins
that reached the 2026-11-23 document (`INT-014`/`INT-021` and `INT-015`/`INT-022` at 0.87-0.89 title
similarity, `FR-004`/`FR-011` at 0.73) do not appear, while the pairs still scoring above 0.72 inside a
category are genuinely different requirements (attachment *size* limit vs *count* limit; monthly volume
vs winter volume vs winter concurrent users) — the guard folds restatements without collapsing distinct
rows.

What did not move, and now has a measured cause: volume. 10,713 → 10,767 words, FR ids 21 → 18, and
`TBD` placeholders went **up**, 61 → 110, with QA still reporting `ok: true` — which is the concrete
case for the Gate 1 ruling that QA must eventually mean *complete*, not well-formed. The scripted
driver is part of the reason: over those 21 pairs, question-keyword uptake in the answer averages
**0.20** (median 0.17), and four different questions were given the identical answer twice over
("Roughly 400 claims per month…" and "The portal must call the existing policy system over REST…" each
answered four questions). Next experiment before blaming model terseness: match fixture answers to the
subject of the question actually asked, then re-measure words / FR ids / `TBD`.

## Repository boundary — important

- This repo is `Ba_langchain`, at `D:\Code\Ba_gpt\Ba_langchain`.
- The sibling `D:\Code\Ba_gpt\TFM_BA_GPT` is the **AutoGen project**. The user wants it to remain exclusively AutoGen. Do not implement LangChain work, handoff material, or cross-project cleanups there.
- The LangChain repo may consult the sibling's implementation as a read-only reference when a port is explicitly planned (e.g. Typst PDF rendering); make all new implementation changes in `Ba_langchain` only.
- Keep credentials out of YAML, source, docs, and commits. Provider/model/limit settings are fine; credentials stay in environment variables or an untracked `.env`.

## Approved architecture and product decisions

1. **No LangGraph imports or runtime.** The user's decision is strict: pure `langchain-core` runnables; no `StateGraph`, checkpointers, LangGraph middleware/runtime, or `create_agent` (LangChain's `create_agent` compiles to LangGraph).
2. **The deterministic Python state machine owns control flow.** Models produce content only. Preserve typed Pydantic contracts, visible/bounded budgets, and resumability.
3. **Keep the hand-rolled LangChain-core tool loop.** Refactor toward reusable core `Runnable` composition only where it clarifies the code; do not hand orchestration to an agent factory that introduces LangGraph.
4. **PDF direction is decided:** Typst-native, hand-generated `.typ` (no pandoc in the new PDF path); ReportLab + svglib is the pure-Python fallback. Bake-off evidence is in `docs/REDESIGN_PLAN.md` §3.3.
5. **Transcript ingestion is approved for Phase 3.** Deliverables (Phase 2) precede feature parity work.
6. **Security scope:** localhost hardening shipped in Phase 0; optional bearer-token auth shipped in Phase 5, off by default. LAN exposure beyond the token gate still needs approval.
7. **Optional MCP integration is not Phase 1 scope.** Do not add beta MCP dependencies or LangGraph-based tooling without separate approval.
8. **Preserve provider abstraction.** LM Studio remains supported; Strata was added as a first-class profile and UI labels now follow the active provider.

## Completed work

### Phase 0 — Stabilize (complete, 2026-11-07)

- Fixed 12 analyzed roles-layer defects with regression tests (`9ad35e9`); details/rationale are in `docs/REDESIGN_PLAN.md` §1.2.
- Added Strata as a first-class provider profile (`c71db05`) and fixed UI labels to reflect the active provider (`35ff4ef`).
- Hardened server, persistence, and security: SSE replay/cursor behavior, CSRF/CORS/SSRF protections, upload guards, schema versioning, event retention and related tests (`b55afa8`).
- Added GitHub Actions CI: offline pytest on Python 3.11 and 3.13; no model, LM Studio, or external URLs are needed. See `.github/workflows/ci.yml`.
- Marked Phase 0 done and corrected the architectural decision in `docs/REDESIGN_PLAN.md` (`387da7f`).
- Suite grew from 58 to 167 tests.

### Phase 1 — LangChain-core idioms (complete, 2026-11-09)

- `agent_loop.py` is a `RunnableSequence`: context policy → model step → tool executor.
- Structured output walks a per-profile rung ladder: `json_schema` → `function_calling` → prompt + repair. LM Studio and Strata declare their own rung order.
- `retriever.py` exposes the SQLite knowledge base as a `langchain-core` `BaseRetriever`; the synchronous path is keyword-only so it never blocks on an embedding call.
- Heading-aware chunking via `langchain-text-splitters` when installed, with a pure-Python fallback that needs no extra package.
- `prompt_context.py` declares a typed context contract per template, and a test calls Jinja's `undeclared_variables()` on every template.

### Phase 2 — Deliverables (complete, 2026-11-09)

- Typst-native PDF from hand-generated `.typ` (no pandoc): `#outline()` TOC, native tables, banded figures. `scripts/fetch_typst.py` downloads the binary into gitignored `vendor/`; discovery order is `BA_TYPST_BIN` → PATH → `vendor/typst/**/typst(.exe)`.
- ReportLab fallback with bookmarks and a TOC, embedding diagrams as **vector paths** — `rlPyCairo` is absent in this environment, so nothing is rasterised.
- Self-contained HTML deliverable with a Contents block whose anchors are verified to resolve.
- `pdf_qa.json` records what the gate checked: pages, outline entries, clickable Contents links, missing requirement ids, Markdown leakage, band-cut weight.
- Band-cut safety is a geometry ink weight (1 per connector stroke, 3 per node box or label), not a dark-pixel count; warning threshold is weight > 6. Cuts snap to the quietest row in a half-band window.

### Phase 3 — Feature parity (complete, 2026-11-09)

- Transcript ingestion → triage → ledger → gap-only interview. Only subjects with enough transcript evidence (`interview.subject_coverage_threshold`, default 2) are skipped.
- Lessons store: frequency-ranked `(kind, text)` rows with `seen_count`, injected as pinned context into the next plan prompt. Only generalisable signals are recorded — never project-specific ids or section names.
- UI: rename, delete (removes the artefact folder), pagination, live refresh, busy indicator, export zip, ledger editing (a finished session reopens at DELIVER and rebuilds), settings page with model lanes, transcript attach.
- Schema version 3 with conditional `ALTER TABLE` migrations.
- Invariant: `status == WAITING_USER` iff `awaiting` is ANSWER/APPROVAL, enforced and tested (`tests/test_status_invariant.py` inspects every persisted snapshot).
- Diagram PNGs are written to disk and referenced by `png_path`; the schema rejects raw image bytes in state.

### Phase 5 — Release pass (in progress)

- Version bumped to 1.0.0; `CHANGELOG.md` written.
- Optional bearer-token auth shipped (`server.auth_token` / `BA_AGENT_TOKEN`), off by default. The static UI stays reachable so it can prompt for the token; SSE takes the token as a query parameter because `EventSource` cannot set headers.
- Raw artefact hashes are computed on bytes, not decoded text — a PNG hashed through a lossy decode is not a dedup key.
- Config synchronised with `config.yaml`; dead-config sweep reports 0 dead of 57.

### Follow-up usability pass (2026-11-10)

- Fixed suggestion-chip contrast, timeline card shrinking/scroll hijacking, and approval-vs-answer confusion; history restore now pages beyond 1,500 events.
- Added accessible phase/elapsed “Thinking” status and a Human lane that defaults to real input; model-backed stakeholder replies are labeled and marked in the generated FSD, while approval remains human.
- Structured-call trace records role, step, model, output method, elapsed time, attempts, and character counts without prompt contents. A covered-answer probe can now include the next subject question, skipping a separate model round trip with the existing question/budget guards and generator fallback.
- One live Strata covered-answer probe emitted two successful calls (triage + coverage/next question); local model variance is high, so do not treat a single turn as a controlled latency benchmark.

## Remaining work

- **v2 redesign — Phase 1 closed at Gate 1; Phase 2 drafted, Gate 2 open.** Deliverables:
  `docs/redesign/01-assessment.md`
  (measured baseline + verified findings with extend/replace/keep verdicts per subsystem),
  `docs/redesign/01-recommendations.md` (effort/impact ranked), `docs/redesign/01-diagrams.md`
  (seven Mermaid diagrams, all validated with `mmdc`), and the wider second pass in
  `docs/redesign/v2/` described above. Phase 0 baseline: offline
  `docs/redesign/00-baseline.md` + `baseline_metrics.json`; the valid live latency baseline is
  `docs/redesign/live2/` (3061.61 s, 63 calls, 26 pages, QA pass) — `docs/redesign/live/` was cut by
  a 25-minute deadline and is not a baseline. Run with
  `uv run python scripts/baseline_sample.py --mode live --keep --root <dir> --out <dir>`. The corrected step-2 prompt is `docs/redesign/STEP_2_REDESIGN_PROMPT.md`. The remote now exists: `https://github.com/junmiron/ba-gpt-langchain` (`main` pushed 2026-11-10, CI green on Python 3.11 and 3.13). `v1.0.0` is still untagged.
- **Real LM Studio run.** Not yet done: `curl http://127.0.0.1:1234/v1/models` → exit 7 (LM Studio not running). Run `scripts/e2e_lmstudio.py --provider lmstudio` when a chat model is loaded, to confirm the provider-specific rung ladder on a second backend.
- **Vector retrieval is BM25-only under Strata** (no embedding endpoint). It works, but the UI should say so per provider rather than implying semantic search.
- **Real-model runs are slow** (~25–35 min for a full interview on a local quantised model). Budget `--deadline-minutes` accordingly; the driver now nudges stalled sessions via `/api/sessions/{id}/resume`.
- `docs/REDESIGN_PLAN.md` Part 2 still has proposal-era prose (rows describing `create_agent` and LangGraph as open decision points). Part 6 closes those decisions; the prose is historical and safe to trim, and nothing in it is implemented.

## Explicitly dropped / deferred

- **Phase 4 LangGraph engine was dropped for v1.0.** It is **reopened for the v2 redesign but PARKED**: the exclusion is a decision under review, not a law, and `tests/test_architecture_rules.py` currently fails if `langgraph`, `deepagents`, `create_agent`, `StateGraph`, `interrupt` or `Command` appear in `src/`. Do not pick a framework before the extension contract is written — see `docs/redesign/01-assessment.md` §9 and the open-items register in §12; the decision record stub is `docs/redesign/02-decision-records.md` (DR-001).
- MCP adapter/beta integration is deferred; it is not required.
- LAN exposure beyond the token gate is deferred until a deployment scope is approved.

## Verification snapshot (2026-11-10)

Run each gate separately and read the output — passing pytest does not imply the lint, format or type gates pass.

| Gate | Command | Result |
|---|---|---|
| Tests (local) | `uv run pytest -q` | 590 passed, 1 deselected |
| Tests (CI) | `pytest -q` | 582 passed, 8 skipped — 4 skip on a missing `typst` binary, 4 on a missing `mermaid-cli` |
| Lint | `uv run ruff check src tests scripts` | All checks passed |
| Format | `uv run ruff format --check src tests scripts` | clean |
| Types | `uv run mypy src` | no issues in 39 source files |
| UI syntax | `node --check src/ba_agent/web/app.js` | OK |
| Offline acceptance | `uv run python scripts/e2e_offline.py` | exit 0 |
| Live acceptance | `uv run python scripts/e2e_live.py --base http://127.0.0.1:8769` | all checks passed, 0 failed |
| Real model | `uv run python scripts/e2e_lmstudio.py --provider strata --request-changes-first --rag` | PASS |

`uv.lock` is committed so CI and local runs resolve the same dependency set; `uv sync --extra dev` regenerates it.

## Commands and conventions

- From `D:\Code\Ba_gpt\Ba_langchain`, use `uv sync --extra dev` to create/update the environment, then `uv run pytest -q`.
- `pyproject.toml` sets `addopts = "-m 'not live'"`, so the default run never touches a model server. Run the live smoke test explicitly with `uv run pytest -m live` when a provider is up.
- CI installs `pip install -e ".[dev]"` and runs `pytest -q` on Python 3.11 and 3.13.
- Run `uv run ruff format --check src tests`, `uv run ruff check src tests`, and `uv run mypy src` separately; baseline results are above.
- Read `docs/REDESIGN_PLAN.md` and `docs/DESIGN.md` before architectural edits. Inspect relevant code/tests first.
- Prompt/gateway/output-contract changes require real local-model verification in addition to offline tests. Tell the user the ETA before starting; real-model runs may take hours and share the local model backend/VRAM.
- Keep duplicated config defaults synchronized between `config.yaml` and `src/ba_agent/config.py`. Keep credentials out of tracked files.
- Make small, reviewable diffs; do not commit unless asked. Never touch `D:\Code\Ba_gpt\TFM_BA_GPT` for LangChain work.

## First next step

1. Tag `v1.0.0` on the pushed `main` and cut the release.
2. Run one real LM Studio pass when a chat model is loaded, to confirm the rung ladder on a second backend.
3. Everything else is polish, not pending work.
