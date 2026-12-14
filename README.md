# BA Agent — Business Analyst interview agent (LangChain + a local model server)

A local-first requirements elicitation agent. You describe a project; it interviews you subject by subject,
builds a traceable requirements ledger, gets your approval on a summary, then writes a **Functional
Specification Document**, use cases, a glossary and Mermaid process diagrams — with a web UI you can close and
reopen at any point.

This is the LangChain rewrite of a year-old AutoGen system (`Ba_gpt`). The review of that codebase is in
[docs/ANALYSIS.md](docs/ANALYSIS.md) and the reasoning behind this design is in [docs/DESIGN.md](docs/DESIGN.md).

**LangChain only — no LangGraph.** `langgraph` is not a dependency; orchestration is a plain async state
machine, and the interactive chat channel is a hand-written `bind_tools` loop.

---

## Quick start

Requirements: Python 3.11+, and a local OpenAI-compatible model server — **Strata** (`:47831`, the default,
the lane the AutoGen version runs on) or [LM Studio](https://lmstudio.ai) (`:1234`)
(Settings → Developer → *Serve REST API*, default port `1234`). At least one chat model downloaded.

```bash
cd D:\Code\Ba_gpt\Ba_langchain

# 1. create the environment from the lock — the same install CI uses
uv sync --extra dev               # creates .venv from uv.lock

# 2. check that the configured provider is reachable and see which models the UI will offer
uv run python -m ba_agent doctor

# 3. start the app
uv run python -m ba_agent serve   # → http://127.0.0.1:8765
```

Then press **New interview**, paste a project brief, and answer the questions. Pick a model any time from the
top-right dropdown; **⋯** opens per-role overrides (e.g. a fast model for the interview, a bigger one for
drafting).

Optional: drop reference documents (PDF/DOCX/MD/TXT) into `data/` and press **Index data/** in the sidebar, or
upload them — retrieval is hybrid (vector + BM25) when an embedding model is available in LM Studio.

The interview additionally gates on the **pinned corpus** (`corpus/`): every source's content hash is pinned in
`corpus/manifest.json`, and by default (`knowledge.require_corpus: true`) intake halts rather than plan against
nothing when the pinned corpus is not installed under the configured root. Rebuild or verify the pins with
`uv run python scripts/corpus_manifest.py build` / `check`. Retrieval degrades honestly: with no served or
local embedding model the index stays BM25-only, and every deliverable lane works through that.

---

## What it produces

Everything lands in `outputs/<session-id>/`:

| File | What it is |
|---|---|
| `functional_specification.md` | The FSD: 10 sections, assembled deterministically from the ledger |
| `functional_specification.pdf` | Typeset PDF — Typst if a `typst` binary is found, otherwise ReportLab |
| `functional_specification.typ` | The Typst source the PDF was built from (only when Typst is available) |
| `process_diagram_1.mmd` / `.svg` | Mermaid or Graphviz BPMN-style process flow(s) and C4 architecture diagrams; SVGs rendered by local `neato`/`mmdc` if installed |
| `process_diagram.json` / `c4_diagram.json` | Canonical IR JSON for process / C4 diagrams when `diagram.authoring: ir` is enabled |
| `interview.jsonl` | Every question/answer pair — the audit trail |
| `requirements_summary.md` | The approved requirements summary |
| `deliverable.html` | Self-contained, styled, printable bundle with a linked Contents block |
| `transcript.txt` | The elicitation transcript the run was seeded from (transcript mode only) |
| `pdf_qa.json` | What the QA gate actually verified: pages, outline entries, clickable Contents links, missing requirement IDs, Markdown leakage, diagram band cuts |
| `metadata.json` | Run stats: model calls, wall/model seconds, budgets consumed, open issues, and which PDF engine produced the file |
| `prototype.html` | *(On-demand)* Single self-contained offline interactive prototype (vendored `daisyui@5.8.3` MIT + inline flow SVG + stakeholder comment mode; zero network requests) |
| `prototype_ir.json` | *(On-demand)* Validated canonical Prototype IR JSON (`FR-`/`US-`/`KPI-` refs and deterministic hashes) |
| `prototype_coverage.json` | *(On-demand)* Set-membership coverage breakdown (`shown` / `noted` / `non-ui` audit list / `gap`) |
| `prototype_metadata.json` | *(On-demand)* Renderer/daisyUI versions, IR/HTML SHA-256 hashes, QA gates, Chrome version, unverified browser list, and T4 status |
| `prototype_feedback_report.{json,md}` · `prototype_open_questions.md` | *(After `ingest-feedback`)* Stakeholder comments mapped by IR screen, element (`el-{screen}--{el}`), and spec requirement without mutating `SessionState` |

Press **Download all (.zip)** in the **Files** tab to hand the whole bundle to a stakeholder.

To get a real PDF, install Typst (or put `typst.exe` anywhere and set `BA_TYPST_BIN`):

```bash
python scripts/fetch_typst.py     # downloads typst.exe into vendor/typst/ (gitignored)
```

Without Typst the fallback is pure-Python ReportLab + svglib — same deliverable, with diagram bands embedded
as vector paths (no rasterising, so no extra rendering backend is required).

---

## How it works

```
Browser SPA ──REST──▶ FastAPI ──▶ WorkflowEngine (deterministic phase machine)
    ▲                    │              │
    └────SSE (replayable)┘        roles: plan · interview · triage · summary
                                  writer · use_cases · glossary · critic
                                  diagrammer · mermaid_reviewer
                                       │
                                  ModelGateway ──▶ LM Studio (:1234/v1)
```

The five ideas worth knowing, inherited from what went wrong in v1:

1. **Control flow lives in code.** Phases (`intake → interview ⇄ clarify → summary → approval → draft → review
   ⇄ fix → diagram → deliver`) are transitions in `workflow.py`. The model is never asked "who speaks next", and
   there are no magic tokens (`READY`, `QUESTION:`, `NEEDS_INFO`) to regex-match.
2. **Structured output everywhere.** Each step declares a Pydantic schema; the gateway walks a ladder —
   `json_schema` → `function_calling` → prompt + repair — so the same code runs on a 30B and on a 4B that only
   produces prose.
3. **Durable state.** Phase, coverage, ledger, artefacts and the event log are in SQLite (`state/ba_agent.db`).
   Restart the server or close the tab mid-interview: press **Resume** and continue exactly where you stopped.
4. **The transcript is not the memory.** Each step gets a small purpose-built context (ledger digest + only the
   knowledge it retrieved), not the whole conversation — cheap enough for 8k-context local models.
5. **Bounded everything.** Questions per subject, gap rounds, review rounds, approval rejections, total
   questions, model timeouts, and one global concurrency slot so two requests never fight for VRAM. A stuck run
   terminates with a reason instead of running forever.

A transcript changes *where the questions go*, not *whether there are questions*: `subject_coverage_threshold`
counts evidence units (excerpt x distinct subject term) per agenda subject, and only subjects that clear it are
closed. A transcript that only talked about volumes still gets asked about scope.

Deterministic checks also *precede* the LLM: spec completeness is linted in code (sections present, requirement
counts, acceptance criteria, traceability), Mermaid syntax is validated by a Python parser before any reviewer
sees it, and the title page / open questions / traceability appendix are rendered from the ledger rather than
generated.

---

## Configuration

`config.yaml` holds everything; `.env` (see [.env.example](.env.example)) or real environment variables override
it. Model choice can also be changed at runtime in the UI and is persisted.

| Setting | Default | Notes |
|---|---|---|
| `provider` | `strata` | `strata` (q2_0 on the 5090) or `lmstudio`; also `BA_PROVIDER`, `--provider`, or Settings |
| `strata.base_url` | `http://127.0.0.1:47831/v1` | OpenAI-compatible endpoint, no key required |
| `strata.default_model` | `null` → auto-resolved | Picked from the served models; on the 5090 strata that is `q2_0` (Qwen3.8-Flash-Next NVFP4) |
| `strata.embedding_model` | `null` | Strata serves no embeddings → retrieval is BM25 only |
| `lmstudio.base_url` | `http://127.0.0.1:1234/v1` | OpenAI-compatible endpoint (`LMSTUDIO_BASE_URL`) |
| `lmstudio.admin_url` | `…/api/v0` | Powers the dropdown: load state, tool support, context length |
| `lmstudio.default_model` | `null` → first **loaded** chat model | Set in the UI dropdown instead (`BA_MODEL`) |
| `lmstudio.embedding_model` | `text-embedding-nomic-embed-text-v1.5` | Empty ⇒ retrieval falls back to BM25 only |
| `lmstudio.max_concurrency` | `1` | Raise only if you have VRAM to spare |
| `lmstudio.structured_output_method` | `auto` | Force `json_schema` / `function_calling` / `prompt` for a stubborn model |
| `interview.max_questions_per_subject` | `3` | Questions per subject before the agenda moves on (`BA_MAX_QUESTIONS_PER_SUBJECT`) |
| `interview.max_gap_rounds` | `2` | Clarification rounds after the agenda (`BA_MAX_GAP_ROUNDS`) |
| `interview.max_summary_rejections` | `2` | "Request changes" at the approval gate, then notes go to drafting |
| `interview.max_total_questions` | `40` | Absolute ceiling so a run cannot stall |
| `review.min_functional_requirements` | `5` | Linter gate; below it the agent asks for more capabilities |
| `diagram.authoring` | `mermaid` | `mermaid` (default) or `ir` (JSON `ProcessDiagram` / `C4Diagram` with Graphviz `16.1.0`/`16.1.3` + `mmdc`) |
| `diagram.semantic_review` | `false` | Opt-in semantic reviewer loop (known limitation: shares author model `Qwen4-35B-A3B`) |
| `diagram.validator_url` | `null` | Optional kroki renderer. **Off by default** — it would send your spec to a third party |
| `prototype.skin` | `wireframe` | `wireframe` \| `plain` (vendored `daisyui@5.8.3` MIT theme) |
| `prototype.max_screens` | `12` | Cap on Stage 1 planned screens (`<= 20`; never raised implicitly) |
| `prototype.max_fix_rounds` | `2` | Bounded deterministic IR lint repair rounds (`0..2`) |
| `prototype.review` | `false` | Opt-in grounded self-review (caveat: shares author model `Qwen4-35B-A3B`) |

## Interactive Prototypes (on-demand)

Prototypes are generated **only on demand** after deliverables finish (never automatically during the elicitation pipeline; default behavior and existing deliverables remain unchanged, and customer enablement stays gated on the T4 human rubric). See [docs/features/prototype-guide.md](docs/features/prototype-guide.md) for the full stakeholder workflow.

- **Generate**: `python -m ba_agent prototype generate <session-id>` or `POST /api/sessions/{id}/prototype` (reads persisted `Phase.DONE` state; never mutates SQLite `SessionState`).
- **Ingest feedback**: `python -m ba_agent prototype ingest-feedback <session-id> <feedback.json>` (joins stakeholder comments to IR screens/elements and spec rows, warns on `ir_sha256` mismatch, writes flat `prototype_feedback_report.*` & `prototype_open_questions.md`).
- **Offline safety & coverage**: The model emits schema-validated Prototype IR JSON only (never raw HTML/CSS/JS). `prototype.html` inlines vendored `daisyui@5.8.3` CSS (MIT), inline Graphviz flow SVG (collapsing over-budget diagrams into `"+N more screens"` + an on-page clickable list), closed-vocabulary runtime JS, CSP (`default-src 'none'`), and an always-visible coverage banner (`#proto-coverage-note`: *"Shows X of Y requirements; Z are not shown because they are not interface behaviour"*, listing `non-ui` rows inside `#proto-req-box` and appending the partial-coverage warning if `gap_count > 0`). In `prototype_coverage.json`, `"shown"` means referenced by at least one non-note element's `req_refs` (set membership), **not** that the behaviour is interactively demonstrated or simulated; `US-` rows can never remain `non-ui` (`forced_noted`).
- **Scale & caveats**:
  - Large ledgers (`> 60` coverage rows) automatically batch Stage 1 classification in slices of `<= 60` rows before planning `<= 12` screens (`<= 3` swimlanes). PS2 quality benchmarks (`T1` `11/12`, `T2` `100%`) cover **small synthetic specs only**; large-ledger behaviour (`186`–`273` coverage rows) was verified only on archived real sessions (see [docs/DESIGN.md](docs/DESIGN.md) and [docs/prototype_generator_report.md](docs/prototype_generator_report.md)).
  - **Minimum browsers**: Chromium/Edge **tested** (`HeadlessChrome/156.0.8078.47`); Firefox layout was checked in spike PS1 only with interactive comment/`localStorage`/export **unverified**; Safari is **unverified**. Keep the built-in **"Copy feedback"** textarea fallback for strict `file://` origins.
  - **Spanish UI strings**: `UI_STRINGS["es"]` in `prototype_renderer.py` contains draft translations requiring native review and reconciliation with `add-spanish-support` (`i18n.py`) before merging localization.
  - **Review model**: Optional `prototype.review: true` shares the author's local model (`Qwen4-35B-A3B`), so review findings must be treated as advisory.

Prompts are plain Jinja2 files in [`prompts/`](prompts) (`system` and `user` halves separated by a literal
`---USER---` line). Edit them and the next step picks the change up — no restart.

---

## CLI

```bash
python -m ba_agent serve    [--host 127.0.0.1] [--port 8765]   # web UI + API
python -m ba_agent doctor   [--json]                           # connectivity, models, embeddings, KB
python -m ba_agent index    [--dir data] [--url https://…]     # build the knowledge base
python -m ba_agent sessions [--limit 20]                       # stored sessions and their phase
python -m ba_agent export   <session-id>                       # re-assemble deliverables (no model calls)
python -m ba_agent prototype generate <session-id>               # on-demand offline prototype from Phase.DONE state
python -m ba_agent prototype ingest-feedback <session-id> <file> # join exported stakeholder comments (read-only)
```

## HTTP API

| | |
|---|---|
| `GET /api/health` · `GET/POST /api/models` | status, catalog, default + per-role models |
| `GET/POST /api/sessions` · `GET/PATCH/DELETE /api/sessions/{id}` | session lifecycle (`PATCH` renames; `DELETE` also removes the artefact folder) |
| `POST /api/sessions/{id}/answer` · `/approve` · `/resume` · `/cancel` · `/chat` | commands (return immediately; progress arrives over SSE) |
| `GET /api/sessions/{id}/stream` | SSE, honours `Last-Event-ID` for lossless reconnects |
| `GET /api/sessions/{id}/events?after=N` | persisted event replay (the UI rebuilds the timeline from this) |
| `POST /api/knowledge/upload` · `/index` · `/search` · `GET /api/knowledge/status` | knowledge base |
| `GET /api/artifacts/{session_id}/{name}` | download one deliverable |
| `GET /api/sessions/{id}/export` | the whole bundle as a zip |
| `POST /api/sessions/{id}/prototype` | on-demand prototype generation (reads finished session; 409 while busy or double-started) |
| `PATCH /api/sessions/{id}/ledger/{item_id}` | edit a ledger row; on a finished run this rebuilds the deliverables |
| `GET/PATCH /api/settings` | budgets, retrieval, diagram and model-lane settings |
| `POST /api/settings/reset` | discard every override and return to the values the server started with |
| `GET /api/lessons` | the feedback store, ranked by how often it has recurred |

Every `/api/*` route is open by default. Set `server.auth_token` (or `BA_AGENT_TOKEN`, minimum 16 characters) and
the API requires `Authorization: Bearer ***` — `x-api-key` and, for SSE only, `?token=*** are also accepted,
because `EventSource` cannot send headers. The static UI stays reachable so it can prompt for the token.
Hardening is scoped to **localhost**; exposing the app on a LAN beyond this token gate needs an explicit
deployment decision first.

---

## Tests

```bash
uv run pytest -q             # 972 passed, 1 deselected, ~4 min — no model, no VRAM, no network
uv run pytest -m live        # the one smoke test that talks to a real provider, only when one is up
uv run ruff check src tests scripts && uv run ruff format --check src tests scripts
uv run mypy src              # 41 source files, strict
node --check src/ba_agent/web/app.js
uv run python scripts/e2e_offline.py   # offline acceptance: a full interview→deliverable drive, no model
```

The suite drives the real state machine and the real HTTP/SSE surface against a scripted gateway
(`tests/conftest.py`), so budgets, escalation paths, resumability and artefact writing are all covered without
loading anything. `docs/DESIGN.md` explains what each layer guarantees.

CI (GitHub Actions) runs the same gates on every push and pull request — lock-based install
(`uv sync --frozen --extra dev`), the full suite on Python 3.11 and 3.13, ruff, mypy, the config audit and the
offline acceptance script — on `ubuntu-latest`. The acceptance script runs on any host and asserts the
product's honest degradations (BM25-only retrieval, the ReportLab fallback lane) instead of host-specific
capabilities.

---

## Troubleshooting

**"No chat model available."** — The configured provider has nothing loaded. For LM Studio, load a model (or pick one in the
dropdown) and press **Resume**; the run continues from the phase it stopped in, nothing is lost.

**The server ignores the provider in `config.yaml`.** — Provider, base URL and model lanes are pinned in the
`settings` table of the state database (`state/ba_agent.db`) once the UI or an API call has written them, and those
rows win over `config.yaml`. Use `POST /api/settings/reset` to discard them, or point `BA_CONFIG` at a scratch config
whose `state_dir` is scratch when a scripted run must use a specific backend.

**Repeated "structured output failed … retrying"** — normal for small quantised models: the gateway is walking
down its ladder. If every rung fails the step degrades visibly (a warning card) and the run continues with a
placeholder or the deterministic fallback instead of dying. Pinning `structured_output_method: prompt` often
helps models that mangle tool-call schemas.

**Vector search off / "BM25 only"** — the provider has no embedding model (Strata serves none) or `/v1/embeddings` is unsupported. Keyword
retrieval still works; download an embedding model and re-index to enable vectors.

**A step seems slow** — switching models unloads/reloads weights, which can take minutes on a big GGUF. The UI
stays responsive (commands return immediately); `request_timeout_s` is deliberately 600 s. Only one request runs
at a time by design.

**Sections come back empty / "no visible output … retrying without a token cap"** — you are using a *thinking*
model (Qwen3 and similar): it spends thousands of tokens on internal reasoning before any visible text, which can
exhaust the role's `max_output_tokens` budget. The gateway retries once without a cap, so sections do get written —
but expect ~5 min per section. For faster runs, assign a non-thinking model to the writer/use_cases roles via ⋯ →
per-role overrides.

**Diagrams don't render as SVG files** — server-side SVG needs `mermaid-cli` (`npm i -g mermaid-cli`) for Mermaid/C4, or local Graphviz (`neato` — baseline pin `16.1.0`, validated byte-identical allowlist `16.1.0`/`16.1.3`) when `diagram.authoring: ir` is enabled (falling back to `mmdc` if `neato` is missing), or a `diagram.validator_url`. Without a renderer, the `.mmd` source still ships in the bundle and the browser renders it locally from the vendored JS; the PDF simply omits that figure and the QA report says so.

**Evaluation logging (dev/test-only)** — set `BA_EVAL_ENABLED=1` to write per-run JSONL telemetry under `.scratch/eval/` (or `BA_EVAL_DIR`). Optional localhost Langfuse forwarding via `scripts/eval/docker-compose.yml` requires the `[eval]` extra (`uv sync --extra dev --extra eval`) and stays completely off unless configured.

---

## Subdirectories & System Boundaries (EGM)

Each code directory carries two documents: `README.md` — the human-facing overview — and
`EGM.md` — the grounded contract (interface, invariants, side effects, verification).
Links below give the README first, the contract second.

- `src/` ([src/README.md](src/README.md), [src/EGM.md](src/EGM.md)) — source root; contains the `ba_agent` package
- `src/ba_agent/` ([src/ba_agent/README.md](src/ba_agent/README.md), [src/ba_agent/EGM.md](src/ba_agent/EGM.md)) — core package: config, workflow, roles, knowledge, persistence, models, server, artifacts, tools, web
  - `artifacts/` ([src/ba_agent/artifacts/README.md](src/ba_agent/artifacts/README.md), [src/ba_agent/artifacts/EGM.md](src/ba_agent/artifacts/EGM.md)) — deterministic deliverable rendering (HTML, PDF, QA)
  - `roles/` ([src/ba_agent/roles/README.md](src/ba_agent/roles/README.md), [src/ba_agent/roles/EGM.md](src/ba_agent/roles/EGM.md)) — role implementations
  - `server/` ([src/ba_agent/server/README.md](src/ba_agent/server/README.md), [src/ba_agent/server/EGM.md](src/ba_agent/server/EGM.md)) — FastAPI app + REST/SSE API
  - `tools/` ([src/ba_agent/tools/README.md](src/ba_agent/tools/README.md), [src/ba_agent/tools/EGM.md](src/ba_agent/tools/EGM.md)) — chat tools + sandbox
  - `web/` ([src/ba_agent/web/README.md](src/ba_agent/web/README.md), [src/ba_agent/web/EGM.md](src/ba_agent/web/EGM.md)) — frontend assets
- `scripts/` ([scripts/README.md](scripts/README.md), [scripts/EGM.md](scripts/EGM.md)) — operational/demo/e2e scripts
- `prompts/` ([prompts/README.md](prompts/README.md)) — Jinja2 prompt templates; frozen surface, no EGM contract (templates are not code under the bootstrap's rules)

### Repository boundary

- This repo is `Ba_langchain`, at `D:\Code\Ba_gpt\Ba_langchain`. The sibling `D:\Code\Ba_gpt\TFM_BA_GPT` is
  the **AutoGen project** and stays exclusively AutoGen: no LangChain work, handoff material or
  cross-project cleanups go there.
- `Ba_langchain` may read the sibling's implementation as a reference when a port is explicitly planned
  (e.g. Typst PDF rendering). Every implementation change lands here.
- Make small, reviewable diffs. Do not commit unless asked.

### Credentials

Keep credentials out of YAML, source, docs and commits. Provider, model and limit settings belong in
`config.yaml`; keys and tokens stay in environment variables or an untracked `.env`. `data/.gitkeep` is
the only tracked file under `data/`; `state/`, `outputs/`, `logs/` and `uploads/` are gitignored run
by-products; E2E leg outputs live under `.scratch/reports/e2e/` (gitignored via `.scratch/`).

## Global Invariants

- No LangGraph; control flow deterministic in `WorkflowEngine`.
- No MCP dependency and no LangGraph-based tooling; the tool loop is hand-rolled on `langchain-core`
  runnables. Adding either needs separate approval.
- Config validated with Pydantic; provider `lmstudio` or `strata`.
- The `settings` table wins over `config.yaml`: `apply_stored_model_choices()` (`src/ba_agent/runtime.py`)
  restores the saved provider and model lanes for the server, the CLI and the scripts alike.
- Structured output ladder: json_schema → function_calling → prompt+repair.
- Events persisted (except token/reasoning) and replayed on reconnect.
- Model calls serialized by global semaphore; bounded timeouts/retries.
- SVG sanitized before embedding.

## Global Side Effects

- SQLite DB read/write (`state/ba_agent.db`).
- Model calls to configured backend.
- Filesystem writes under `outputs/<session_id>/` and logs.
- Network fetches for knowledge ingestion and optional validators.
- Background asyncio workflow tasks.

## System Verification

- Run: `uv run pytest -q`
- Measured shape and cost of the current engine live in `docs/baseline/`: `00-baseline.md` +
  `baseline_metrics.json` (offline `FakeGateway`, regenerated with `uv run python scripts/baseline_sample.py --transcript`)
  and `01-live-baseline.md` (a real local-model end-to-end run). Any claim that something got better or
  worse is measured against those two, not against an earlier prose note.

---

## Privacy

Every model call goes to your local model server (Strata or LM Studio). Nothing is sent anywhere else unless you explicitly set
`BA_KROKI_URL`, or add external URLs to the knowledge base (which fetches those pages).
