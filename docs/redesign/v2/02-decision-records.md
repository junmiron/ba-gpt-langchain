# Phase 2 — Decision records (synthesis of spikes A, B, C)

Task `t_873c91b1` · 2026-11-12 · **Draft for Gate 2 sign-off.** Merges `02-decision-records-a.md`
(items 1–4), `-b.md` (5–9) and `-c.md` (10–11); the spikes keep the full evidence tables and source
URLs. **Nothing in any record is implemented** — every item is a decision about what *would* be built,
and the build work is Phase 3.

Method: external claims fetched from primary sources on 2026-11-12, unverifiable ones labelled
**unverified** in the spikes; internal claims are line references in this repo. Latency figures come
from the Phase 0b live baseline (`ba-20261112-061954-1f6124`: 77 calls, 5,149.93 s model time ≈ 67
s/call, 5,545.95 s wall, 18 failed calls) — no suite or sample session was re-run for this synthesis.

## Verdict table (all 11 items)

| # | Item | Verdict | Reason (one line) |
|---|------|---------|-------------------|
| 1 | LangGraph / LangChain `create_agent` | **Adapt** | Its HITL + checkpoint semantics are real, but adopting the runtime wholesale rewrites the run contract, the SQLite event stream and the architecture guard test for a durability gain a single-user local app does not need. |
| 2 | MCP | **Skip** (v2 core; conditional reopen) | No external integration exists or is demanded; the deterministic export pipeline is the product's strongest asset, and v1's failure mode was *caused* by an MCP pipeline. |
| 3 | Agent Skills (`SKILL.md`) | **Adapt** | Open, validator-backed format with a three-tier progressive-disclosure loader — adopt the format and write our own loader; import no runtime, no vendor discovery paths. |
| 4 | AGENTS.md | **Adopt** | Repo hygiene for whoever works on the codebase (gate commands, invariants, where decisions live) — explicitly not a replacement for the typed per-role prompt contracts. |
| 5 | A2A (agent-to-agent) | **Adapt** | Mature standard, good vocabulary, but there is no receiving agent today: build the export port (manifest + webhook on `phase=done`) shaped like an A2A Task/Artifact now, adopt the protocol only when a receiver is named. |
| 6 | AG-UI | **Adapt** | The transport is already SSE; the win is the event names and the `interrupt`/`resume` contract. Skip the SDK and the run-scoped POST transport — the session replay + fanout design is load-bearing. |
| 7 | OpenSpec | **Adopt convention, skip CLI** | The change-folder + delta model is exactly the change-management shape Phase 3 needs, and it can be implemented inside `spec.py`; the Node CLI adds a second runtime the user's environment cannot install. |
| 8 | Open Specification (open-specification.org, draft 0.1.0) | **Skip as a standard** | Its runtime assumes GitHub Issues + CI, not a BA interview; no implementation path exists. Borrow two ideas only: the ROADMAP deliverable and two lint rules. |
| 9 | Elephant-Goldfish Model | **Adopt pattern, skip plugin** | The critic is already a single-shot fresh-context reviewer; adding parallel fresh-context lenses + a post-correction diff is a few lines. The plugin is a harness plugin with nothing to `pip install`. |
| 10 | Memory layer (`memory.md` / vector / graph / ADRs) | **Adapt** (split store) | Different kinds of knowledge need different stores: decisions → git ADRs, lessons/assumptions → existing SQLite rows, approved sessions + org docs → KB retrieval layer, preferences/style → one human-owned Markdown file. No `memory.md`, no general-purpose vector memory; graph memory **parked** with a numeric reopen trigger. |
| 11 | Soul / constitution | **Adapt** | No separate soul file: one company-level style-and-values profile injected once into every role prompt; per-project variation is limited to vocabulary and deliverable format. |

Counts: 1 adopt outright (item 4), 2 adopt-with-a-skip (items 7 and 9 — convention/pattern in, tool/plugin
out), 6 adapt (1, 3, 5, 6, 10, 11), 2 skip (2, 8). Every item has a verdict; nothing is left open. Two
sub-decisions are **parked with triggers** rather than open: LangGraph full adoption (item 1) and graph
memory (item 10).

## Notes per item

**1 — LangGraph: adopt the semantics, not the runtime.** Keep the deterministic phase loop
(`workflow.py:59, 104-160`, `MAX_STEPS_PER_ADVANCE = 40`) and the `AwaitKind` pause contract
(`schemas.py:335-343`). Spike A's replace/add/cost analysis: adopting the runtime would replace
~300–400 lines of control flow plus `tests/test_architecture_rules.py` as written, and would cost
(a) node re-execution on `interrupt()` resume — LangGraph's own docs require side effects to be
idempotent, and BA-GPT writers of events/artifacts/ledger entries are not; (b) a second persistence
authority alongside `sessions`/`events`, which SSE replay and `pdf_qa.json` depend on; (c) six
transitive deps (langgraph 1.2.20 → langchain-core, checkpoint, prebuilt, sdk, pydantic, xxhash).
**Pass conditions for the Spike A1 subgraph** (interview/approval HITL only, `AsyncSqliteSaver`, one
session, no test-suite rewrite): resume-after-restart without duplicating events/artifacts; the
existing SSE envelope carries graph stream events without changing the UI contract; checkpoint state
and `SessionState` reconcile to one authority. Flip to adopt if v2 needs multi-session durability,
cross-thread memory or server deployment; flip to skip if BA-GPT stays a single-user local tool.

**2 — MCP: skip, three preconditions for reopening.** Repo state is verified: no MCP code,
dependency, config or git history (`01-assessment.md` F-31, re-checked in spike A). Only external I/O
is httpx to the model gateway and research fetch. Spec revision 2026-07-28, SDK `mcp` 2.3.0,
governed by the Agentic AI Foundation (Linux Foundation). Reopen only if Phase 3 approves a concrete
external integration, and then only with: (1) an in-process `Integration` protocol with tests first;
(2) a pinned SDK + revision recorded; (3) every tool call server-side authorized — MCP's own
security guidance says annotation hints are not authorization, and the confused-deputy class applies
to any proxy we write.

**3 — Agent Skills: format yes, runtime no.** Spec limits verified (name ≤64 chars matching the
directory, description ≤1024, SKILL.md <500 lines, three disclosure tiers ~100 tokens metadata /
<5000 tokens body / resources on demand; `skills-ref` validator exists). Design rule from spike A:
*prompt templates define the contract, skills add domain procedure, neither duplicates the other.*
Loader in `src/ba_agent/skills.py`, phase-bound in `config.yaml`, guard tests. Start with three
skills (`interview-question-quality`, `mermaid-diagrams`, `pdf-deliverable`) because those phases
already have tests and a QA contract. Risk: skill bodies are untrusted instructions — bundled
`scripts/` need an allow-list; user-uploaded skills need a trust flag and a review step.

**4 — AGENTS.md: one file at the root.** Content: the five CI gate commands
(`.github/workflows/ci.yml:42-58`: `mypy src`, `scripts/config_audit.py`, `node --check
src/ba_agent/web/app.js`, `pytest -q`, `scripts/e2e_offline.py`), the invariants the tests already
encode, "ask before adding a dependency or changing the schema" (SPEC §12), and pointers to
`docs/redesign/v2/`. Anti-scope stated in the file itself: it does not define role behaviour and
must not duplicate `prompts/`. Drift control: a "last verified" line updated each phase — `handoff.md`
is the cautionary example (it claims "590 passed in ~86 s"; Phase 1 measured 590 passed in 175.83 s).

**5 — A2A: export port now, protocol later.** A2A 1.0.0 (2026-03-12), LF-hosted, 150+ organisations,
JSON-RPC/gRPC/HTTP bindings, Agent Card at `/.well-known/agent-card.json`, Task/Message/Part/Artifact,
SSE streaming, webhook push notifications. No registry of counterpart agents exists yet; discovery is
direct configuration. Nothing in `src/` sends a webhook today. Design the export payload as
AgentCard-adjacent identity + task id + `Artifact` of `Part`s, so a later A2A wrapper needs no
re-design. **Gate 2 decision needed: name the first receiving system.** If none can be named, the
export port is the deliverable and A2A stays out of the architecture.

**6 — AG-UI: rename, do not replace.** Spike B's mapping table covers all 18 existing
`EventType`s (`events.py:12-30`, mirrored in `web/app.js:483-486`, parity enforced by
`tests/test_stream_event_types.py`): 7 map 1:1, 3 map to the interrupt contract
(`question`/`approval`/`answer`), 4 have no equivalent and stay custom (`status`, `warning`,
`diagram`, `artifact`), 4 need the start/content/end triple the stream does not emit today
(`token`, `reasoning`, `spec`, lifecycle boundaries). Adopt the names and the
`RunFinished{outcome: interrupt}` + resume semantics; do not add `ag-ui-protocol` or the run-scoped
POST transport, because replay-from-log and multi-subscriber fanout are not part of AG-UI's
request-scoped run model. Rename must keep the parity tests green.

**7 — OpenSpec: the convention, implemented by the engine.** Adopt `changes/<name>/proposal.md`,
delta spec under `ADDED/MODIFIED/REMOVED/RENAMED`, `design.md`, `tasks.md`, dated `archive/`, plus the
`### Requirement: …` / `#### Scenario: …` writing format. Implement in `spec.py` (`SECTION_BY_ID` at `:116`, `assemble_spec` at `:224`, `lint_spec` at `:305`; `deterministic_gaps` is a `prompt_context.py:104` contract field consumed by `roles/analysis.py:320`) — 3–4 files, no dependency. Skip
the CLI: v2.0.0 shipped 2026-11-11 and removed the `/opsx` slash commands, so the tool surface is
moving; a convention the engine enforces is safer than an external tool that writes files the engine
does not know about. Vendor adoption figures on openspec.dev are self-reported and unverified.

**8 — Open Specification: skip, borrow two things.** Draft 0.1.0, CC BY 4.0, four documents
(PRODUCT/ARCHITECTURE/SPECIFICATION/ROADMAP) plus an OPENSPEC.md GitOps runtime whose audience is
software builders. Mapping shows PRODUCT/ARCHITECTURE/SPECIFICATION are already covered by existing
deliverables; **ROADMAP.md is the only genuinely missing output**. Borrow: the four-document naming
split for the bundle, and the "Multiple Paths Test" + "Decision Clarity Test" as `lint_spec` rules
alongside `min_functional_requirements`. Do not create an `OPENSPEC.md` — the name collides with
item 7's convention and confuses business users.

**9 — EGM: pattern in, plugin out.** The isolation half already exists: `critic.md.j2` receives only
`project_name`, the lint report, section ids and `spec_markdown` — no interview history, no ledger.
Adopt three pieces: (1) parallel fresh-context reviewers with distinct lenses (completeness,
assumption/ambiguity, traceability to FR/NFR ids, feasibility) as configured roles under `review`,
lint still first, cap `review.reviewers` at 2 by default (`max_review_rounds = 2`, `config.py:216`;
`mermaid_reviewer` already shows a specialist role has a home in config); (2) a post-correction
consistency diff reporting changed requirements plus conflicts, with owner confirmation — pairs with
item 7's delta model; (3) a drift report later, on a cadence, outside the session. Cost of (1): 3
extra reviewers per round ≈ 3.5 model-minutes per round, ≈ 7 min over the two configured rounds on a
run whose model time is already 5,149.93 s. Keep the 8-issue cap in the critic verdict. Do not touch
the interview stage: it is where the context is acquired.

**10 — Memory: split by knowledge kind.** Spike C's verdict rule (a store is justified only when the
knowledge is homogeneous, the write path is gated, and the context cost is bounded) rejects options
A–D individually: `memory.md` fails all three (heterogeneous content, agent writing its own prompt is
an ungated self-modification path, context cost is real — the 49,435-character spec produced by one live Phase 0b session is that failure
mode at a different scale). Measured evidence: 24 sessions, 0 with `phase=done` in the app DB, 0
embeddings over 244,678 KB chunks, the lessons loop does fire (1–2 rows per completed baseline run,
0 rows in the app DB) — a corpus that thin cannot support ranking or semantic search. Decision: git
ADRs for decisions; SQLite relational rows for lessons and assumptions; the existing hybrid KB for
approved sessions (`source = "session:<id>"`, gated on `approved_summary`) and organisational
documents; one human-owned Markdown file for preferences and style. Ordering constraint: fix
retrieval truthfulness first (Tier-0 items 1, 2, 4, 11), then build the eval corpus (recommendation 3),
then add layers. Graph memory parked, reopen at ≥5 recorded multi-hop questions the hybrid retriever
answers wrongly; vector memory beyond the KB reopens when `lessons` exceeds a few hundred rows and
top-8 injection demonstrably misses.

**11 — Soul: one profile, not a constitution file.** Identity is written 14 separate times in role
templates and already drifts ("senior", "demanding", "experienced" Business Analyst); the values
themselves are already in there as mechanics (`critic.md.j2:17` "At most 8 issues, blockers first.
Never invent missing information yourself"; `section.md.j2:8` "write `TBD — <what is missing>` rather
than guessing"; `summary.md.j2:5` "Use ONLY information from the ledger … Add nothing"). Scope test:
global tier is not justified (one product, one owner, one repo); company/product level is; project
level changes only vocabulary and deliverable format, which already live in session state and the KB.
Decision: `docs/constitution.md`, human-owned, read-only to the agent, injected once (central
prepend in `render()` beats touching 14 templates and 14 `extra="forbid"` contracts), 150–250 lines
fixed, and any rule stated twice is deleted from the role template.

## What Gate 2 must decide

1. **A2A:** name the first receiving system — else approve the export port and leave A2A out.
2. **AG-UI:** approve the rename + interrupt/resume semantics; reject the SDK and transport swap.
3. **OpenSpec:** approve the engine-implemented convention; reject the Node CLI.
4. **Open Specification:** approve ROADMAP output + two lint rules; reject the standard and its naming.
5. **EGM:** approve multi-lens fresh-context reviewers (config default 2), the post-correction diff,
   a later drift report; reject the plugin and any change to the interview.
6. **LangGraph:** approve the bounded Spike A1 HITL subgraph spike (or explicitly decline it).
7. **Memory:** approve the split store and the ordering (retrieval fixes before new layers); confirm
   the `kb_docs` `kind`/`approved` columns as a `SCHEMA_VERSION` bump, which SPEC §12 requires the
   owner to sign before implementation.

None of this is implemented. Phase 3 inherits the work list above as its scope.
