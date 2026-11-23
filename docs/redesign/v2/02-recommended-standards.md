# Phase 2 — Recommended standards

Task `t_873c91b1` · 2026-11-12 · Companion to `02-decision-records.md` (which carries the evidence
and the full verdict table). This file lists only the items the Phase 2 spikes recommend **adopting
or adapting**, and states what each one means concretely for BA-GPT v2.

Two ground rules that apply to every entry:

- **Convention over dependency.** Where an open standard is a file format plus a rule set, adopt the
  format and write the enforcement ourselves. Every recommendation here adds zero new Python
  dependencies except the one LangGraph spike, which is explicitly bounded.
- **Nothing here is implemented.** These are decisions for Gate 2; the work is Phase 3.

## Recommended (adopt or adapt)

### 1. Agent Skills — adopt the `SKILL.md` format (adapt)

**What we adopt:** the open format (name ≤64 chars matching the directory, description ≤1024,
SKILL.md <500 lines) and its three-tier progressive disclosure: metadata (~100 tokens) always,
body (<5000 tokens) when the phase needs it, linked resources on demand. Governed by the Agentic AI
Foundation under the Linux Foundation, with a public validator (`skills-ref`), so a skills folder in
this repo stays portable to Claude Code, Codex, Cursor and other harnesses.

**How it lands here:** a loader in `src/ba_agent/skills.py`, phase-bound in `config.yaml`, guard
tests. No third-party skill runtime, no vendor discovery paths (`.claude/skills` vs `.agents/skills`)
— one canonical repo path, external folders read-only. First three skills:
`interview-question-quality`, `mermaid-diagrams`, `pdf-deliverable`, chosen because those phases
already have tests and a measurable QA contract.

**Why not adopt wholesale:** a skill body is data the model reads as authority. Skill-bundled
`scripts/` must not execute without an allow-list, and the spec's own `allowed-tools` field is
experimental and not an authorization mechanism. Repo-bundled skills are trusted; user-uploaded ones
need a trust flag and a review step.

**Boundary rule to write down:** prompt templates define the contract; skills add domain procedure;
neither duplicates the other. Otherwise we recreate v1's two-sources-of-truth bug.

### 2. AGENTS.md — adopt as repo hygiene (adopt)

**What we adopt:** one root file listing the gate commands (the five CI steps in
`.github/workflows/ci.yml:42-58`: `mypy src`, `python scripts/config_audit.py`,
`node --check src/ba_agent/web/app.js`, `pytest -q`, `python scripts/e2e_offline.py`), the invariants
the tests already encode (no LangGraph without a decision record; control flow in `workflow.py`;
`WAITING_USER ⇔ awaiting ∈ {ANSWER, APPROVAL}`), the SPEC §12 rule "ask before adding a dependency
or changing the schema", and a pointer to `docs/redesign/v2/` for decisions. A "last verified" line,
updated each phase.

**Why it is not the product's prompt layer:** AGENTS.md is a developer contract for the repository,
read once by a harness; `prompts/*.md.j2` + `PROMPT_CONTRACTS` are a runtime contract for each model
call, enforced with `StrictUndefined` and typed Pydantic contexts that raise `PromptContextError`
before a model sees a bad input. Free Markdown with no schema cannot guarantee that. The file states
explicitly that it does not define role behaviour and must not duplicate `prompts/`.

### 3. AG-UI — adopt the vocabulary, not the runtime (adapt)

**What we adopt:** the AG-UI 1.0 event names where a 1:1 mapping exists (`StepStarted`,
`StepFinished`, `ToolCallStart/Args/End/Result`, `RunError`, `Raw`), the
`TextMessageStart/Content/End` triple for streamed text and reasoning, and — most usefully — the
`RunFinished{outcome: {type: "interrupt", interrupts: [...]}}` + resume contract, which is a defined
version of what the interview/approval pause already does.

**What we skip:** the `ag-ui-protocol` dependency and the run-scoped POST `/run` transport. The
current stream is already HTTP + SSE (`server/app.py:414-462`), with keyset replay from the persisted
event log, a `Last-Event-ID` cursor, and multi-subscriber fanout — none of which AG-UI's
request-scoped run model carries. Rewriting 18 listeners and the two parity tests for a partial
mapping (4 of 18 event types have no equivalent) buys naming, not functionality.

**Constraint:** renaming `EventType` constants must keep `tests/test_stream_event_types.py` green;
`status`, `warning`, `diagram` and `artifact` stay documented custom types. Reconsider the SDK only if
a real third-party AG-UI client appears on the roadmap.

### 4. OpenSpec — adopt the change convention, skip the CLI (adapt)

**What we adopt:** the shape — `changes/<name>/proposal.md`, a delta spec under
`ADDED / MODIFIED / REMOVED / RENAMED`, optional `design.md`, `tasks.md`, and a dated
`archive/YYYY-MM-DD-<name>/`; plus the `### Requirement: …` / `#### Scenario: …` WHEN/THEN format for
acceptance criteria. This is exactly the proposal → delta → approval → archive with before/after
history that Phase 3 requires, and it replaces today's practice of regenerating the spec deliverable
whole with no requirement-level diff.

**What we skip:** `@fission-ai/openspec`, a Node binary. This is a `uv` Python project with no Node in
the toolchain; adding one puts a second runtime in CI and in every user's setup. The engine can write
and validate these folders with the tests it already has (`spec.py` has `SECTION_BY_ID`,
`assemble_spec`, `lint_spec`, `deterministic_gaps`), and anything new must register in `config.yaml`
and pass `scripts/config_audit.py`. Pinning a convention is safer than pinning a tool: v2.0.0 shipped
2026-11-11 and removed the `/opsx` slash commands.

**Boundary:** OpenSpec describes a system's behaviour; BA-GPT describes a business problem. The
requirement/scenario format transfers, the "capability tree" framing does not.

### 5. Elephant-Goldfish Model — adopt the review pattern, skip the plugin (adapt)

**What we adopt, as engine code:** (1) parallel fresh-context reviewers with distinct lenses
(completeness, assumption/ambiguity, traceability to FR/NFR ids, feasibility), configured as roles
under `review` in `config.yaml`, deterministic lint still first, `review.reviewers` defaulting to 2;
(2) a post-correction consistency diff that reports which requirements changed and what conflicts
remain, with owner confirmation before acceptance — pairs with item 4's delta model; (3) a drift
report later, comparing the accepted spec against implementation or a knowledge source, run on a
cadence rather than inside a session.

**Why it is cheap:** the isolation half already exists. `critic.md.j2` receives only the project name,
the lint report, section ids and `spec_markdown` — no interview transcript, no ledger. A fresh-context
reviewer is a few lines in `roles/review.py` plus a prompt template and tests. The plugin itself is
uninstallable here (it targets Antigravity/Claude Code/Codex/ChatGPT; there is nothing to `pip
install`); importing its personas would mean vendoring Apache-2.0 prompts with attribution.

**Cost, from the live baseline:** 77 calls / 5,149.93 s model time ≈ 67 s per call. Three extra
reviewers per round is ≈ 3.5 model-minutes per round, ≈ 7 minutes over the two configured review
rounds. Reviewer count must be a config knob, not a fixed swarm, and the critic's existing cap of 8
issues per verdict stays — an FSD for a business user cannot absorb unbounded findings.

**Explicitly rejected:** replacing the interview with EGM's brainstorm stage. The interview is where
stakeholder context is acquired; EGM's own loop assumes a human supplies the goals.

### 6. A2A — adopt the vocabulary for the export port, defer the protocol (adapt)

**What we adopt now:** an export shape. `build_metadata()` already produces a manifest with the QA
verdict; extend it into a stable artifact bundle — identity + task id (already `SessionState.phase`
lifecycle), deliverables as `Artifact` composed of `Part`s (text, file references, structured data) —
plus a webhook POST on `phase=done`. Designing the payload as A2A-shaped costs nothing today and means
a later protocol wrapper is a thin adapter rather than a redesign.

**What we do not adopt yet:** an A2A server. That means an Agent Card, a task state machine,
JSON-RPC bindings, auth and SSE streaming — the task lifecycle would duplicate the phase machine in
`workflow.py:15`, and a new dependency (`a2a-python`) needs owner sign-off under SPEC §12. A2A 1.0.0
is mature (LF-hosted, 150+ organisations, five SDK languages), but there is no consolidated registry
of counterpart agents to point at, and no receiving system in the user's environment. **Gate 2 must
name the first receiver** (Jira? Confluence? a partner agent?). If nobody can, the export port is the
deliverable and A2A stays out of the architecture until a partner exists.

### 7. Memory — adopt a split store, skip the single-store fashions (adapt)

**What we adopt:** git ADRs (`docs/adr/NNNN-title.md`, status lifecycle, never deleted) for
decisions; the existing `lessons` table (relational rows ranked by `seen_count`, top-N injected) for
lessons and assumptions; the existing hybrid KB for approved sessions and organisational documents;
one human-owned Markdown file for preferences and style. Approved sessions go into the KB as
`kb_docs` with `source = "session:<id>"` and an approval filter — the approval flag already exists
(`schemas.py:721`, `runtime.py:415`); the retrieval layer just has to read it.

**Why split rather than one store:** the three-test rule (homogeneous knowledge, gated write path,
bounded context cost) is satisfied per kind, not per system. Measured: 24 sessions with 0 completed in
the app DB, 0 embeddings across 244,678 chunks, and the lessons loop does fire (1–2 rows per
completed baseline run) but the corpus is a handful of rows — similarity search over eight strings is
noise. A `memory.md` the agent reads and writes fails all three tests: heterogeneous content, an
ungated self-modification path, and real context cost (the 46k-character spec from G1.1 is the same
failure mode at a different scale).

**Ordering is part of the decision:** fix retrieval truthfulness first (Tier-0 items 1, 2, 4, 11 — the
code currently reports a hybrid ranking it does not perform), then build the recall eval corpus
(recommendation 3), only then add embeddings or new stores. Any new memory layer inherits the existing
retrieval bugs if built first.

**Parked with a numeric trigger:** graph memory reopens when the eval corpus contains ≥5 recorded
multi-hop questions the hybrid retriever answers wrongly. Vector memory beyond the KB reopens when
`lessons` exceeds a few hundred rows and top-8 injection demonstrably misses relevant entries.

### 8. Soul / constitution — one company profile, not a separate file (adapt)

**What we adopt:** `docs/constitution.md` — human-owned, read-only to the agent, injected once into
every role prompt (central prepend in `render()` rather than 14 template edits and 14 contract
changes). Sections: values (no invented facts, TBD over guessing, stakeholder approval gates), voice
and format, boundaries (always / ask first / never), deliverable conventions. 150–250 lines fixed, in
the spirit of the AGENTS.md convention (60–300 lines). Any rule stated twice is deleted from the role
template; the constitution states the value, the template keeps the number.

**Why not a second file:** identity is already written 14 times and drifting ("senior", "demanding",
"experienced" Business Analyst openings), while the actual values are already in the templates as
mechanics (`critic.md.j2:17`, `section.md.j2:8`, `summary.md.j2:5`). A soul file plus a style profile
would be a second source for the same facts — `handoff.md` already shows what that produces: it
claims "590 passed in ~86 s" where Phase 1 measured 590 passed in 175.83 s. Scope is company/product
level: a global tier governs nothing here, and per-project variation is only vocabulary and output
format, which already live in session state and the KB.

**Reopen trigger:** a second product, a second company, or multi-tenant hosting; or the profile
exceeding ~250 lines, at which point it stops being a profile and becomes organisational knowledge
that belongs in the KB with chunking and provenance.

## Not recommended

Kept out of v2 core, with the reasoning in the decision records: **MCP** (item 2 — no integration
demand, real trust boundary, and the deterministic export pipeline is the asset v1's MCP route broke)
and **Open Specification** (item 8 — draft standard whose runtime assumes GitHub Issues + CI; we
borrow its ROADMAP deliverable and two lint rules only). **LangGraph the runtime** (item 1) is not
recommended as a wholesale adoption; only the bounded HITL subgraph spike is, subject to its three
pass conditions.
