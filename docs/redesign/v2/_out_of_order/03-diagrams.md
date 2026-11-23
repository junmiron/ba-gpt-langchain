# Phase 3 — target architecture diagrams

Seven diagrams for `03-future-architecture.md`. Every block was parsed and rasterised with
`mmdc` (the same renderer the engine uses, `mermaid_utils.render_svg_local`); the validation log is
at the end. These describe the target design, not the current code — unlike `01-diagrams.md`,
which transcribed v1.0.0 as built.

## 1. Target layering — behaviour files above the engine

```mermaid
flowchart TD
  subgraph FILES["Editable behaviour files"]
    A["AGENTS.md - agent contracts, budgets, guardrails"]
    C["company.md - voice, values, constraints"]
    P["project.md - merged idea, project, PRD context"]
    S["skills name SKILL.md - loaded on demand"]
    D["decisions.md - append-only ADR log"]
    M["memory.md - human-editable notes"]
  end
  FILES --> L["Loader - precedence, token budgets, load report"]
  L --> AG["Agents - planner, interviewer, triage, drafter, reviewer, consistency, diagrammer, assistant"]
  AG --> WF["Phase machine with declared TRANSITIONS table (O1 fix)"]
  WF --> PIPE["Deterministic pipeline - spec, Typst PDF, HTML, QA-complete gate, metadata"]
  PIPE --> OUT["Deliverables and the measurable contract (I1)"]
  WF --> STORE["SQLite - ledger, lessons, qa_pairs, kb index, events"]
  WF -. change folders .-> CH["changes slug - proposal, delta, tasks, archive"]
```

The only new structural layer is the loader: it makes precedence and budgets enforceable instead
of implicit, and reports what it loaded — the transparency A3 demands.

## 2. Agent map — who reads what, who writes what

```mermaid
flowchart LR
  A["AGENTS.md"] --> PL[Planner]
  A --> IN[Interviewer]
  A --> TR[Triage]
  A --> DR[Drafter]
  A --> RV[Reviewer]
  A --> CO[Consistency checker]
  A --> DG[Diagrammer]
  A --> AS[Assistant]
  C["company.md"] --> PL
  C --> IN
  C --> DR
  P["project.md"] --> PL
  P --> IN
  P --> TR
  P --> DR
  P --> RV
  S["skills on demand"] --> IN
  S --> RV
  S --> DG
  D["decisions.md"] --> PL
  D --> DR
  D --> RV
  M["memory.md"] --> PL
  M --> IN
  M --> DR
  IN --> Q["qa_pairs table"]
  TR --> LG["ledger with source_q traceability"]
  LG --> DR
  DR --> SP["spec sections"]
  SP --> RV
  RV --> CO
  CO --> OA["owner approval - existing approval phase"]
  OA --> PIPE["deterministic deliverable pipeline (not an agent)"]
  RV -. never sees interview history .- IN
```

Dashed edge: the reviewer's defining constraint — fresh context, spec and sources only
(Elephant-Goldfish pattern, Phase 2 item 10).

## 3. Context precedence — what wins when files disagree

```mermaid
flowchart TD
  R1["1 AGENTS.md - behaviour, budgets, floors"] --> R2["2 company.md - voice and hard constraints"]
  R2 --> R3["3 project.md - scope, acceptance criteria"]
  R3 --> R4["4 active SKILL.md - method for this task"]
  R4 --> R5["5 memory.md and decisions.md - recollections inform, never override"]
  R5 --> K["Conflict detected by consistency checker"]
  K --> O["Owner rules - ruling recorded as an ADR"]
  O --> R1
```

Lower files may add detail but cannot relax a budget below the system floor; the loader rejects it
and says why.

## 4. Review stage — drafter, fresh-context reviewer, consistency check, owner

```mermaid
stateDiagram-v2
  [*] --> draft: drafter holds session context
  draft --> fresh_review: spec plus sources only
  fresh_review --> autofix: up to 12 issues, 2 rounds
  autofix --> draft
  fresh_review --> consistency_check: after every accepted correction
  consistency_check --> owner_confirm: changed sections, changed requirement IDs, conflicts
  owner_confirm --> rejected: owner declines the delta
  owner_confirm --> qa_complete: owner confirms
  qa_complete --> done: fails on unresolved TBD, missing criteria, untraceable IDs
  qa_complete --> consistency_check: completeness gate fails
  rejected --> [*]
  done --> [*]
```

The loop from `qa_complete` back to the check is the G1.2 change: the gate can now fail on content,
not only structure.

## 5. Change lifecycle — OpenSpec convention without the CLI

```mermaid
stateDiagram-v2
  [*] --> proposed: changes slug created
  proposed --> checked: consistency checker computes delta
  checked --> approved: owner confirms
  checked --> rejected
  approved --> applied: spec edited, git history holds before and after
  applied --> archived: moved to changes archive
  rejected --> [*]
  archived --> [*]
```

Affected-section tracking is keyed to requirement IDs, so every touched requirement still points
to its `source_q` (C7).

## 6. Knowledge routing — which store holds which kind of knowledge

```mermaid
flowchart TD
  K1["Org facts, voice, values"] --> F1["company.md - always loaded, capped"]
  K2["Decisions"] --> F2["decisions.md - ADR tail, human-editable"]
  K3["Lessons, recurring gaps"] --> T1["lessons table - deduped, injected max 8"]
  K4["Requirements, facts, risks, assumptions"] --> T2["ledger - source_q provenance"]
  K5["Reference docs, templates, approved sessions"] --> T3["hybrid index - embeddings plus BM25"]
  K6["Methods and procedures"] --> F3["skills files - on demand"]
  K7["Entity relationships (graph)"] --> X["not adopted - relations already relational in SQLite"]
```

Index prerequisites before any external surface widens: model stamp per chunk (R1), blended-score
threshold (R2), containment via sandbox resolve (R4).

## 7. Integration rollout — native core, MCP periphery

```mermaid
flowchart TD
  subgraph NATIVE["Native, deterministic - stays in code"]
    N1["spec assembly"]
    N2["Typst PDF with ReportLab fallback"]
    N3["HTML deliverable"]
    N4["QA gate - completeness"]
    N5["Mermaid validate and render"]
  end
  subgraph MCP["MCP adapters - external systems only"]
    G["GitHub - first: spec storage and versioning"]
    J["Jira - later"]
    CF["Confluence - later"]
    AZ["Azure DevOps - later"]
    SP["SharePoint - later"]
  end
  MCP --> WC["per-write owner confirmation gate"]
  WC --> MIR["mirrors only - repo spec is the source of truth"]
  MIR --> CON["mirror drift becomes a change proposal, never silent merge"]
```

Reads from MCP adapters are safe by default; every write passes the owner-confirmation gate.

## Validation log

Every block was extracted from this file and rasterised with `mmdc` 12.2.0 (Mermaid CLI, the same
local renderer the engine's `mermaid_utils` ladder uses) on 12 Nov 2026. All seven parse and render
with exit 0:

| Diagram | Type | SVG output | Bytes |
|---|---|---|---:|
| 1 Target layering | flowchart TD | diag1.svg | 206,528 |
| 2 Agent map | flowchart LR | diag2.svg | 234,247 |
| 3 Precedence | flowchart TD | diag3.svg | 202,248 |
| 4 Review stage | stateDiagram-v2 | diag4.svg | 217,724 |
| 5 Change lifecycle | stateDiagram-v2 | diag5.svg | 209,879 |
| 6 Knowledge routing | flowchart TD | diag6.svg | 205,273 |
| 7 Integration rollout | flowchart TD | diag7.svg | 204,096 |
