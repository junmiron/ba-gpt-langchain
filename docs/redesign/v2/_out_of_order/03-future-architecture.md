# Phase 3 — Target architecture (approved items only)

**Status:** read-only design. No code, config or public asset is changed by this document.
Every element below traces to a recorded Gate 1 decision (G1.1–G1.6, `01-assessment.md` §11), a
Phase 1 finding (IDs like O1, D1, R4, Q1, `01-assessment.md` §2–§8), or the owner's scope directives
recorded in the Phase 3 card on the board.

**Gate 2 caveat.** `02-decision-records.md` still has DR-001 (LangGraph), DR-002 (extension model)
and DR-003 (open-spec relationship) **OPEN**. This design does not resolve them and nothing in it
pre-decides them: the file set, agent map and review stage work whether the orchestration stays
hand-rolled (option A) or a graph is adopted later (B/C/D). Items whose verdict the owner has
already stated (skills on demand, GitHub-first MCP, Open Specification mapping-only, fresh-context
review) are designed here; the formal verdict rows must be mirrored into `02-decision-records.md`
before Phase 4 begins.

**Not designed here (out of approved scope):** LangGraph adoption (parked, G1.5), LangChain
`create_agent`/middleware, AG-UI. The architecture is neutral toward all three.

---

## 1. Constraints the design inherits

| # | Constraint | Source |
|---|---|---|
| C1 | Behaviour must be editable by business users without coding | Step 2 objective; Phase 1 §3 (budgets are already data, prompts are 14 templated files with enforced contracts) |
| C2 | The deterministic deliverable pipeline stays deterministic — it is what makes runs measurable (`metadata.json`: pages, engine, QA verdict, rung counts) | I1 (high) |
| C3 | A run's cost is model calls, not orchestration; per-answer triage is 22 calls / 41% of model time. Design budgets; do not promise performance work | Q1, G1.3 |
| C4 | "QA passed" must mean *complete*, not *well-formed* | G1.2; today `qa.py:201` passes 46 `TBD` placeholders (Q5) |
| C5 | Localhost only; external surfaces stay opt-in and contained | G1.6; R4/I2 (any absolute path can be indexed today — contain before widening) |
| C6 | Every new file or setting registers in `config.yaml` and passes `scripts/config_audit.py` | Step 2 operating rules; C1 finding (the audit is a working CI gate) |
| C7 | Anti-hallucination is the traceability chain (`source_q` on every requirement, `spec.py:188`). Strengthen, do not replace | Phase 1 §3 |
| C8 | Reviewers must see what they saw: today the critic reads 18k of 46k spec chars with no disclosure (A3) | A3, recommendation 17 |

## 2. Agents

Nine agents. Five map to the existing role modules (`roles/`, Phase 1 §3); the drafter/reviewer pair
implements the Elephant-Goldfish pattern (Phase 2 item 10) as a **review stage inside the existing
phase machine**, not a replacement for the interview — exactly the judgement the prompt asks for,
applied to business specifications. The deliverable pipeline is deliberately *not* an agent (C2).

Each agent's behaviour is defined by its section in `AGENTS.md` (editable markdown). The current
`prompts/` Jinja templates remain as rendering scaffolding and `PROMPT_CONTRACTS` stays enforced by
its test (Phase 1 §3, "Keep"); what changes is that the *content* of behaviour — role text, budgets,
guardrails — lives in files users edit, not in Python.

| Agent | Purpose | Inputs | Outputs | Tools | Skills (on demand) | Context files | Memory read / write |
|---|---|---|---|---|---|---|---|
| **Planner** | Turn project context into an interview plan and agenda | `project.md`, `company.md`, `AGENTS.md`, lessons tail | agenda, subject coverage list | none | elicitation | all core files | read lessons, decisions |
| **Interviewer** | Ask, probe, close gaps; human is the default lane, model-simulated stakeholder is labelled | agenda, `project.md`, `memory.md`, prior lessons (≤8, as today: `interview.py:50`) | questions, `qa_pairs` | none | elicitation | core + memory | write lessons (skipped subjects, recurring gaps) |
| **Triage** | Convert each answer into ledger entries (reqs, facts, risks, assumptions) with `source_q` | one answer (≤3.5k chars, `analysis.py:110-116`), last 40 requirement titles | ledger deltas | none | — | project scope header only | read ledger; write ledger |
| **Drafter** (goldfish) | Assemble the spec from the ledger, holding full session context | ledger, `project.md`, `decisions.md`, template | spec sections with requirement IDs and traceability table | none | product ownership | core + project | read decisions; no direct write |
| **Reviewer** (fresh context) | Critique spec against sources **only** — no interview history — ≤12 issues/round (`review.py:59`) | spec (section slices, slice reported per C8), sources, `project.md` acceptance criteria | issue list, severity | none | architecture review, competitive analysis, benchmarking | spec + sources only | read nothing from session history |
| **Consistency checker** | After any correction, compute which sections and requirements changed, flag conflicts (contradictions, orphaned IDs, renumbered refs) | before/after spec + delta | conflict report for owner | none | — | both spec versions | read ledger IDs |
| **Diagrammer** | Produce/revise Mermaid diagrams; validation is deterministic (`mermaid_utils`), re-render on accepted revision (fixes D2) | spec sections | validated SVG, rendered PNG | none (validator is code, not a tool) | architecture review | spec | none |
| **Assistant** (chat lane) | Human-facing Q&A over the session and knowledge base | user prompt | answers with citations | existing 6 read-mostly tools (`tools/chat_tools.py`); mutators via `ChatContext.mutate`; Phase 4 adds per-agent tool allow-lists | any, user-invoked | session summary | read knowledge index; write notes on request |
| **Assembler** (not an agent) | Typst→PDF, ReportLab fallback, HTML, QA gate, manifest | spec, diagrams | deliverables + `metadata.json` | none — deterministic code (C2) | — | — | writes artifacts table |

**Termination.** Budgets stay data: `max_total_questions=40`, `max_questions_per_subject=2`,
`gap_rounds=2`, `summary_rejections=2`, `review_rounds=2`, `min_functional_requirements=5`,
`max_revision_rounds=1`, `MAX_STEPS_PER_ADVANCE=40`, agent-loop `max_iterations=6` (Phase 1 §3,
"Keep"). In v2 they are declared per agent inside `AGENTS.md` and validated by the config audit
(C6), so a user can lower a budget but cannot remove a guardrail — the loader rejects a budget
below the system floor and reports why.

**Transition table.** Before any of this is built, O1 must close: a declared
`TRANSITIONS: dict[Phase, set[Phase]]` with a reachability test. The `Phase.PLAN` ghost entry
(`schemas.py:320`, never assigned) is the proof nobody checks. The agent map above is written to
that table's existing phases; it does not add phases.

## 3. The minimal file set

Six editable markdown files plus two conventions (skills dir, changes dir). Nothing else is needed.

| File | Contents | Loaded by | When | Token budget |
|---|---|---|---|---|
| `AGENTS.md` | Per-agent contract: purpose, budget, guardrails, tool allow-list; precedence rules | **every agent**, always | session start | ≤ 4k tok |
| `company.md` | Company profile: voice, domain vocabulary, values, compliance constraints, org facts | every agent, always | session start | ≤ 1.5k tok |
| `project.md` | Merged project context (see §4) | Planner, Interviewer, Triage (scope header only), Drafter, Reviewer | session start; re-read after change approval | ≤ 6k tok |
| `skills/<name>/SKILL.md` | One method per skill (§5) | the agent whose contract names it | on demand, when a task matches its trigger | ≤ 1.5k tok each; max 2 active |
| `decisions.md` | Append-only ADR log: decision, context, consequences, date | Planner, Drafter, Reviewer | start + after each approved change | ≤ 1k tok (latest tail) |
| `memory.md` | Human-editable notes: lessons, preferences, recurring gaps | Planner, Interviewer, Drafter | start | ≤ 2k tok |
| `changes/<slug>/` | OpenSpec-style proposal folders (§8) | consistency checker, owner | on every spec change | per proposal |

Loader rule (C8): the loader reports exactly which files and how many characters it loaded, and the
UI shows it — the same transparency fix that recommendation 17 demands for the critic slice.

**Precedence when files disagree** (higher wins; lower may add detail, never relax a guardrail):

1. `AGENTS.md` (behaviour, budgets, floors)
2. `company.md` (voice and hard constraints)
3. `project.md` (scope, acceptance criteria)
4. active `SKILL.md` (method for the current task)
5. `memory.md` / `decisions.md` (recollections inform, never override)

A detected conflict is not silently resolved: the consistency checker flags it, the owner rules,
and the ruling is recorded as an ADR in `decisions.md`.

**Why each contested file does or does not exist**

- **`AGENTS.md` — yes.** It replaces the "edit a Python prompt template" path with one editable
  contract per agent, keeping the `PROMPT_CONTRACTS` enforcement model that already works
  (Phase 1 §3). One file, not per-agent prompt files, keeps the always-loaded set small (C3).
- **`idea.md` / `project.md` / `prd.md` — merge into `project.md`.** They are three snapshots of one
  document at maturity stages, not three knowledge types. Separate files multiply always-loaded
  context — precisely the uncapped-context symptom G1.1 identifies — and split acceptance criteria
  across files the reviewer must reconcile. The repo's existing `IDEA.md` becomes the wizard seed.
  Stages are *sections* with a completion status, not files.
- **Skills — yes, as `skills/<name>/SKILL.md`.** Agent Skills give portable, discoverable,
  on-demand loading (Phase 2 item 4); the engine needs a loader that loads *selected* skills, not
  all of them into every prompt. Behaviour that is a method (how to elicit, how to benchmark) does
  not belong in `AGENTS.md`, which every agent pays for on every run.
- **Soul — no separate file.** Phase 2 item 12 asks whether a constitution is its own file; the
  design folds it into `company.md`. A "Soul" whose content is style, values and constraints is a
  company profile by another name. Scope: global defaults in `company.md`, project-level
  exceptions in `project.md` under `## Company constraints`.
- **`memory.md` — yes, but only as the human-editable notes layer.** The vector index, ADRs and
  ledger are machine stores; a business user cannot audit them at a glance. Memory must be
  readable, diffable and editable (Phase 2 item 11). It is not a retrieval source — see §6.

## 4. Project context: content and guided creation

`project.md` sections (single template, completion states):

1. **Problem & vision** — problem, vision, goals, stakeholders, outcomes and metrics.
2. **Scope & method** — scope in/out, constraints, assumptions, methodology.
3. **Requirements & acceptance criteria** — seeded empty; filled by the ledger as the run proceeds.
4. **Company constraints** — project-level overrides of `company.md`.

Guided creation flow (Phase 4 wizard, this doc defines the data):
`IDEA.md` seed → 6-question intake → draft sections with a per-section token cap → user edits →
schema validation (required sections present, budgets within floors) → registered in
`config.yaml`/session state → the spec's acceptance-criteria section is seeded from section 3, so
the QA completeness gate (C4) has something to check against.

Token policy: `project.md` capped at 6k tokens; over-budget sections fail validation with the
overage reported, instead of silently truncating (the 46k-char live-baseline spec, 13× the v1
output, is the warning this rule is built on — G1.1).

## 5. Skills

`skills/<name>/SKILL.md`: YAML frontmatter (`name`, `trigger`, `applies_to_agents`, `budget`) +
body. The loader matches a task to triggers, loads at most two skill files, and reports loaded
characters (C8). Every skill is plain markdown; Phase 4's safe-edit controls (schema validation of
required sections, per-agent tool allow-lists) apply before a business user's edit is accepted.

| Skill | What it gives the agent | Editable by business users |
|---|---|---|
| `elicitation` | question ladders, subject coverage rules, gap-round style | yes |
| `process-improvement` | how to model as-is/to-be from interview facts | yes |
| `benchmarking` | how to compare against the Phase 0 baseline record (G1.4: harness exists only once the redesigned engine does) | yes |
| `architecture-review` | fresh-context review checklist for the reviewer agent | yes |
| `competitive-analysis` | source list, comparison axes | yes |
| `product-ownership` | scope/scope-creep rules, priority framing | yes |
| `scrum-support` | backlog-ready requirement phrasing, acceptance-criteria shapes | yes |

## 6. Memory and RAG: hybrid, per knowledge type

No single store; the existing hybrid index is extended, not replaced (Phase 1 §10, "Extend";
ChromaDB skipped — it adds a dependency without fixing R1/R2).

| Knowledge type | Home | Why not the vector index |
|---|---|---|
| Organisational facts, voice, values | `company.md` | must be *always present*, not retrieved — retrieval can miss |
| Decisions (ADRs) | `decisions.md` (append-only, human-editable) | decisions are short and chronological; tail-load beats search |
| Lessons (recurring gaps, skipped subjects) | `lessons` table, deduped by `seen_count`, injected ≤8 (already built, `interview.py:50`) | structured, counted, bounded; v1's 10 reference PDFs corpus is the model for the seed corpus |
| Requirements, facts, risks, assumptions | ledger in `store.py`, with `source_q` traceability (C7) | retrieval would break provenance; the ledger *is* the provenance |
| Reference docs, templates, approved sessions | `knowledge.py` hybrid index (embeddings + BM25 + reciprocal fusion) | these are large and heterogeneous; retrieval is the right tool |
| Methods / procedures | `skills/` files | on-demand loading beats always-on context (C3) |
| Relationships between entities (graph) | **not adopted** | the only relations that matter (requirement → question → spec section) are already relational rows in SQLite; a graph adds a dependency with no Phase 1 evidence of benefit |

Required index fixes before any new integration surface (I2 order): embedding-model stamp per
chunk (R1), threshold applied to the blended score (R2), indexing confined to configured roots
through `sandbox.resolve` (R4). Graph memory is re-evaluated only if a real multi-hop query is
demonstrated in Phase 5 benchmarks.

## 7. Review stage

Sequence, inside the existing phase machine:

1. **Draft** (drafter holds session context — the "elephant").
2. **Fresh-context review** (reviewer gets spec + source documents only; never the interview
   transcript; section slices reviewed are reported per C8; ≤12 issues/round, `review_rounds=2`
   budget). Auto-fixes apply within the existing review loop (`workflow.py:872`).
3. **Consistency check after every correction**: diff before/after → changed sections, changed
   requirement IDs, conflicts (contradiction, orphaned ID, renumbered reference, `TBD` reintroduced)
   → flagged list.
4. **Owner confirmation** — the existing approval phase is the acceptance point; a correction is
   not accepted until the owner confirms the flagged delta.
5. **QA completeness gate** (C4): fail on unresolved `TBD`, missing acceptance criteria,
   requirement IDs without traceability — not just pages/bookmarks/leaks.

This judges the Elephant-Goldfish pattern for business specifications, not only software specs: the
fresh-context pass applies to requirement completeness and conflicts, which is exactly what the
current structural QA cannot see (Q5).

## 8. Change management (OpenSpec convention, no CLI — Phase 2 item 8)

Every spec change is a change folder:

```
changes/<slug>/
  proposal.md     # what and why, affected sections list
  delta.md        # section-by-section before/after, requirement IDs touched
  design.md       # optional, only for structural changes
  tasks.md        # acceptance checklist
changes/archive/<slug>/   # after owner approval
```

Lifecycle: **proposed → consistency-checked → owner-approved → applied → archived**. Before/after
history is git (the GitHub integration, §9, is versioning, not a second source of truth). Affected
section tracking is keyed to requirement IDs, so a change propagates to traceability: every touched
ID still points to its `source_q` (C7). The consistency checker (§7 step 3) consumes `delta.md`.

What OpenSpec replaces: today's silent in-place spec edits. What it complements: nothing in the
deliverable pipeline changes; the spec file itself remains the generated artifact (DR-003 stays
open — this design works whether the spec drives the pipeline or documents it).

## 9. MCP evolution

Rule: **deterministic stays native; external access goes through MCP.** The artifact pipeline
(spec assembly, Typst/ReportLab, HTML, QA, Mermaid validation) is never moved to MCP — it is the
source of the measurable contract (I1). MCP servers are only for talking to systems outside the
repo.

| Order | Integration | Mode | Read | Write |
|---|---|---|---|---|
| now | none new | native deterministic pipeline | — | — |
| first | **GitHub** | MCP | spec fetch | spec/change push |
| later | Jira, Confluence, Azure DevOps, SharePoint | MCP adapters, one per verdict | backlog/doc reads | ticket/page writes |

Write rule: **no MCP adapter may write to an external system without owner confirmation per
write**, surfaced in the approval UI. Reads are safe by default.

Sync and conflict handling: the repo spec is the single source of truth; external systems are
mirrors. A mirror change detected on fetch is never merged silently — it becomes a `changes/`
proposal (§8) with the delta computed, flagged by the consistency checker, and the owner decides.
If a mirror is unreachable, the run continues against the local spec and the gap is recorded in
`metadata.json`. Precondition: R4 containment lands first (C5) — widening the surface without the
sandbox guard is how `index_directory` already indexes `C:/Windows/system32`.

## 10. Interoperability

Gate 2 direction recorded on the board: **export port first, A2A deferred.** There is no receiving
agent today (Phase 1 §5: integrations are absent, and that is a keep-able decision), so a
point-to-point A2A handoff has no counterparty. The export port is the artifact bundle plus a
machine-readable contract:

- `spec.md`, `deliverable.html`, PDF, diagram SVGs, `metadata.json` (already produced — I1),
- plus a stable export envelope: manifest with session id, requirement IDs with traceability, QA
  verdict, and schema version.
- optional webhook POST of that envelope to a configured endpoint (off by default, localhost rule
  C5 applies).

An A2A adapter is added only when Gate 2 records a real counterpart agent; the envelope is shaped
so an A2A mapping would be a wrapper, not a rewrite.

## 11. Open Specification mapping (map only, do not build)

Phase 2 item 9 (`open-specification.org`, draft v0.1.0) is evaluated as a vocabulary mapping for
existing outputs:

| Open Specification artifact | Maps to today's v2 output |
|---|---|
| PRODUCT | `project.md` (problem, vision, goals, outcomes) |
| ARCHITECTURE | `changes/<slug>/design.md` + `decisions.md` ADRs |
| SPECIFICATION | `spec.md` sections with requirement IDs and the traceability table |
| ROADMAP | archived `changes/` backlog + exported `tasks.md` |

No new file is created to satisfy the mapping; a future exporter would derive these views from
what already exists. Nothing is claimed as implemented.

## 12. Traceability matrix

| Design element | Traces to |
|---|---|
| Nine agents, behaviour in `AGENTS.md`, budgets as data | Phase 1 §3 (Keep roles, budgets are data), C1 |
| Transition table before anything else | O1 (H), recommendation 11 |
| Drafter/reviewer split (goldfish/fresh context) | Phase 2 item 10; Q5 (structural QA blind to content); A3 (slice disclosure) |
| Consistency check + owner confirmation | G1.2 (QA means complete); existing approval phase (O3 "Keep mechanism, formalise") |
| Six-file set, budgets, precedence | G1.1 (uncapped context is the symptom), C3, Phase 2 items 5, 11, 12 |
| Merge idea/project/PRD | G1.1; repo already has `IDEA.md` (task body note) |
| Skills on demand, seven named skills | Phase 2 item 4; Phase 4 safe-edit requirement (Step 2 constraints) |
| Hybrid memory per knowledge type | Phase 2 item 11; Phase 1 §7 (lessons kept, corpus missing); R1/R2/R4 fixes |
| Graph skipped | no Phase 1 evidence; C7 traceability already relational |
| Change folders | Phase 2 item 8 (adopt convention, skip CLI); DR-003 stays open, design neutral |
| GitHub-first MCP, writes confirmed | Phase 2 item 3; I1 (deterministic stays native); I2 (containment before widening) |
| Export port, A2A deferred | Phase 2 item 6 ("If not, recommend an export port first"); board directive |
| Open Specification mapping only | Phase 2 item 9; board directive |

## 13. Open items carried forward

1. Mirror the stated verdicts (skills, MCP order, export port, Open Specification mapping) into
   `02-decision-records.md` so Gate 2 has a formal record before Phase 4.
2. DR-001 (LangGraph), DR-002 (extension model: role module vs `skills.md` entry), DR-003 (spec
   drives vs documents) remain OPEN; this architecture is written so either DR-002 outcome fits —
   skills are data files, agents are registry entries.
3. OP-9 (triage batching/smaller model) stays a Phase 3 design *option*, not a promise: G1.3 puts
   no performance work in scope; the 41% triage figure is the number the Phase 5 benchmark must
   beat.
