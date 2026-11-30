# Node→Row Link for the Swimlane Actor Column

* **Author:** junmi
* **Status:** Approved (2026-11-30) — P3 point 1 locked in: granularity 1:1, model-emitted/code-validated, actor column untouched.
* **Date:** 2026-11-30
* **Scope:** P3 point 1 (node→row link) of the 2026-11-29 deliverable defect review. Not the readable matrix (point 2), not actor-source counting (point 3), not story generation (point 4).

---

## Overview

The swimlane table in a functional specification answers "who does this step, and how do you know?" Today the system can only say so in three ways: a step's node label matches a stakeholder role captured in section 6 ("role"), the step's label phrase names an actor ("label"), or neither ("unnamed"). Measured on stored legs, the third is the common case: leg D reports 26 of 28 steps unnamed, leg C reports 15 unnamed. The actor column therefore reads as a list of guesses, and nobody can tell which steps are evidenced and which are not.

This design adds one new piece of evidence: a stored, validated, per-step link from a diagram step to the ledger row that authorized or produced that step — which requirement row the step is the living proof of. The link is reported as its own evidence tier named "ledger", counted separately in the footer, the stats, and the lint, and validated at assembly time against the live ledger so that a model-invented id can never ship as a fact.

This is **step-level traceability**, not an actor-column upgrade. The actor column keeps answering "who performs this step?" from the same three honest sources. A ledger row answers a different question — "which requirement authorizes or produces this step?" — and the new tier must never be presented as a stronger performer than role/label inference: a ledger row carries no performer field.

## The Problem

The swimlane table in a delivered functional specification is an un-evidenced summary today. The row-level evidence for a step — the exact requirement, decision or constraint a step implements or derives from — lives in the ledger, but the diagram's steps are never linked back to it. Three consequences:

1. Steps with no role-named label are printed as an `Unattributed` lane, and the count of those steps (leg D: 26 of 28; leg C: 15) is the only honesty the document carries. A sponsor must read the diagram by hand to find out who does what.
2. The evidence is one hop away from the deliverable — the ledger has the rows, the diagram has the steps, and no code path joins them.
3. Whatever the design says it proves must still be proved: an invented id must not ship as a fact, a stale link must not ride as fresh, and a stored leg must not crash when re-rendered after the code upgrade.

The proposed solution is a stored, validated, per-step link to ledger rows — the "which requirement authorizes this step" question answered with the ledger's own ids, reported as a fourth evidence tier and never replacing inference.

## Goals

* Every step in the swimlane table that the diagrammer can tie to a ledger row carries that row id as a stored, validated, re-checkable claim — not as a silent structural fact.
* The link is reported as its own tier ("ledger"), counted separately and visibly — never conflated with role/label/unnamed/unlinked, never presented as a stranger than it is.
* An invented id never ships as a fact: a link whose row id does not exist in the ledger is dropped at assembly time, counted, and named (bounded) — not silently treated as good.
* A stale link never rides as fresh: validation re-runs on the final diagram code, at assembly time, against the ledger as it stands then. A stored leg re-rendered after upgrade degrades to the legacy fallback, never crashes, never invents a lane.
* The evidence is visible in the artifact the sponsor reads — footer, stats, and the manifest — not only in an internal record.
* Leg C, leg D and leg E2 (stored legs with no link) keep working, keep their current inference, and are counted as "unlinked" — distinct from "unnamed" and from "unattributed".

## Non-Goals

* Not an actor-column upgrade: the actor column stays inference-based (role / label / unnamed). The link is additive traceability, never a replacement.
* Not an independent-provenance claim: the link proves the id exists in the ledger, not that the row authorizes the step. No user-facing surface may call it stronger than "model-asserted, existence-verified".
* Not a fourth *truth* class. It buys a fourth *evidence tier*, honestly labeled.
* Not the readable permission matrix (P3 point 2), actor-source counting (P3 point 3), or story generation (P3 point 4) — those are later decisions.
* Not a silent change to stored legs' prose: footers and stats will change for all legs (legacy re-renders print the new tier); the change is deliberate, additive, and accepted, not discovered.

## Decisions recorded at design time

* **Granularity** — 1:1 (step → at most one row id). 1:many rejected by author (see Alternatives); a step authorized by two rows is a deliberate later widening.
* **Ledger-kind rule** — pinned to "id exists in `state.ledger` at assembly time"; no per-kind or per-source restriction; existence (not authorization) is the only assertion.
* **Validation failure UX** — unknown id → dropped, counted, named (bounded), never shipped as fact; no new error class. Footer grammar is additive: "N steps carry a verified ledger link; M fall back to inference; K dropped".
* **Observable surface** — footer sentence; `spec_stats.swimlane_link_sources` (printed verbatim in `metadata.json`); `swimlane_link_coverage` warning at assembly; actor column byte-identical; state_json round-trip preserves the claim; verdicts are re-derived every render.

## Critical User Journeys (CUJs)

### CUJ 1: Audit a freshly rendered deliverable

*   **Given**: The sponsor receives a delivered functional specification (leg C/D or fresh).
*   **When**: They open the swimlane table and footer, and spot-check one verified link against the ledger.
*   **Then**: The table shows role/label/unnamed unchanged; the footer carries the new ledger-tier sentence ("N steps carry a verified ledger link; M fall back to inference; K dropped"); the spot-checked row id resolves in `state.ledger`; `metadata.json` carries `swimlane_link_sources` with the same counts.

### CUJ 2: Re-render a stored leg after the upgrade

*   **Given**: Leg C/D/E2 stored on disk with no `links` field.
*   **When**: The leg is re-rendered post-upgrade.
*   **Then**: The actor column is byte-identical; the footer reports the legacy fallback (counted as `unlinked`); nothing crashes and no lane is invented; `metadata.json` is additive.

### CUJ 3: Catch an invented id

*   **Given**: The diagrammer emits a link citing an id that is not in the ledger.
*   **When**: The deliverable renders.
*   **Then**: The claim is dropped and counted; the footer and the manifest show the drop; the lint warns; the sponsor sees the failure — never a fabricated "verified". The actor column is unaffected.

## Technical Plan

### Architecture in one paragraph

The diagrammer (model) emits one optional link per diagram step; code stores it on the diagram record as an unverified claim; assembly re-parses the shipped Mermaid code, joins each link to the derived swimlane row, validates the row id against the live ledger, and reports the result — footer, `spec_stats`, the manifest, and the lint. The actor column is untouched: it keeps answering "who performs this step?" from role / label / unnamed.

### Data flow

```text
progress loop (roles/diagram.py)
  diagrammer (model) ──emit──▶ {links: [{step_ref, row_id}]}     (1:1, ids already in context)
        │ validate Mermaid (code)
        ▼
diagram record (stored, JSON-safe, immutable across replay)
  {title, diagram_type, code, notes, valid, errors, svg, png_path, render_error, code_sha256, links}
        │
        ▼  assembly (spec.py) — every render, every replay
  re-parse shipped code → labels/edges/triggers (_mermaid_graph)
  join each link to the derived rows touching step_ref (node id)
  validate row_id ∈ state.ledger (live, not stored)
        │
        ├──▶ footer (render_swimlane_summary): ledger-tier sentence
        ├──▶ spec_stats → metadata.json: swimlane_link_sources block
        └──▶ lint (swimlane_actors / new swimlane_link_coverage): warning on low coverage
```

The stored record carries only the claim. Verdicts are re-derived on every render and on every replay — a stored verdict would ride as fresh while the ledger moved, which is the exact failure mode this design exists to prevent.

### Components and files

1. **`src/ba_agent/schemas.py` — new nested `StepLink` model.** `step_ref: str` (the Mermaid node id the model cited), `row_id: str` (a `state.ledger` id). `DiagramDraft` gains `links: list[StepLink] = []`; `DiagramSet` is unchanged in shape except for the field it inherits. The nested type is mandatory: a raw dict would silently defeat the schema (`_Strict` is `extra="ignore"` — an undeclared field is dropped with no warning).
2. **`prompts/diagram.md.j2` — one emission contract.** Tell the model: "For every diagram step that corresponds to one requirement row in the requirements list, cite it — emit `links: [{step_ref: <this step's node id>, row_id: <row id>}]` — one link per step, at most one row per step, ids only from the list you are given. Never invent an id. Never emit a row id that is not in the list." The ids are already in the prompt (`requirements_rendered`); the new sentence is the only prompt change.
3. **`src/ba_agent/roles/diagram.py` — carry the claim into the record.** `generate_diagrams` reads `links` from the parsed result and stores it on the stored item (explicit keys — the stored item is currently built from explicit keys and would silently drop an unknown one). `render_diagram` does not trust or validate; validation happens at assembly.
4. **`src/ba_agent/spec.py` — the join and the tally.**
   * `_step_link_verdicts(code, links, state)` — re-parses the shipped Mermaid code (`_mermaid_graph`), resolves each link's `step_ref` to the derived rows touching that node, and verifies `row_id ∈ state.ledger`. Returns per-link verdicts: `verified` (row exists) or `unverified` (row missing, node unresolvable, or duplicate dedup-dropped), plus a bounded list of dropped ids.
   * `_swimlane_rows` composes the derived rows (stage/actor/action/status) and passes the verdicts through; the join is on the `(stage, action)` row identity so it survives the dedupe — a link covering a dedup-dropped row is dropped and counted, never mapped to a different row.
   * `render_swimlane_summary` prints a ledger-tier footer: "N steps carry a verified ledger link; M fall back to inference; K dropped" (bound on dropped-id names, consistent with existing footer grammar). The actor column is unchanged.
   * `spec_stats` gains `swimlane_link_sources` — e.g. `{"verified": n, "unlinked": n, "unverified": n, "rows_cited": [ids]}` — additive to the existing dict, printed into `metadata.json` verbatim as today.
   * Lint: `swimlane_actors` is unchanged (unattributed rows); a new `swimlane_link_coverage` warning is added when `verified` falls below a configurable threshold — never a blocker, always a warning.
5. **`tests/test_units.py` + neighbors.** Schema silent-drop (an undeclared `links` key is never silently dropped); join/dedupe (a link on a dedup-dropped row is dropped and counted); legacy fallback (no links → counted as `unlinked`, distinct from `unnamed`); state_json round-trip (links survive); replay (stored leg re-rendered post-upgrade does not crash and never invents a lane); footer/metadata/lint views; figured on stored leg C and D (measured: 15 unnamed C, 26 of 28 D).

### Failure modes and decisions

* **Model invents an id** → dropped at assembly time, counted, named (bounded), never shipped as fact. The `verified` verdict is only for ids that exist in the ledger at assembly time.
* **Model omits the link** → `unlinked`; the actor column keeps role/label/unnamed inference. Distinct from `unnamed`, distinct from `unattributed`.
* **Legacy legs (C, D, E2)** — no link, no schema, no migration, no inference change, counted as `unlinked`. Re-rendered post-upgrade they print the new footer grammar; a deliberate, additive change.
* **Stale link after ledger edits** → re-validated every render; a stored link is a claim, not a fact.
* **Duplicate (stage, action) dedupe** → a link covering a surviving row is kept with that row; a link covering only a dropped row is dropped and counted.
* **JSON safety** → the record's links are JSON-serializable by construction (strings + lists); the existing bytes-rejector is tightened to reject non-JSON-safe values in `links`.

### What the design does not do

* The link is never presented as a stronger performer than inference — never as an actor.
* The link proves id existence, not authorization — no user-facing surface claims otherwise.
* No re-rendering of diagrams, no QA gate change, no change to the actor column.

## Alternatives Considered

### Alternative A: Model-emitted link, code-validated (chosen)

The model emits one link per step — `{step_ref, row_id}` — stored as a claim on the diagram record, re-validated at assembly time against the live ledger, reported as the "ledger" tier. Accepted by author: the only path that carries intent — it records which requirement each step *claims* to implement — and the diagrammer prompt already carries the requirement ids, so the marginal cost is one field, one prompt sentence and a handful of code paths. Survives review only with the "model-asserted, existence-verified" qualifier: the link proves the id exists in the ledger, not that the row authorizes the step.

* **Pros**: records intent, not just a link; ids already in the prompt; validation is O(rows) set membership; failures are loud and counted.
* **Cons**: self-asserted claims — circular evidence bounded by single-source assertion; a stale-stored link can only be caught by re-validation at every render; stamped verdicts must never be trusted.

### Alternative B: Code-derived join alone

Derive the link at assembly time by matching diagram steps (node labels, stage text) against ledger rows — no model field, no new schema, no stored claim.

* **Pros**: zero-token, zero-invention, deterministic; nothing to round-trip; no silent-drop surface.
* **Cons**: inherits exactly the ungrounded-label inference the actor column already has — measured evidence (26 of 28 unnamed in leg D) shows label matching is weak; records *a link*, not *intent*.
* **Reason for Rejection**: Rejected by author: it fails the one thing the design exists to add — the step's link to the row that authorized it is not recorded anywhere but inference; it is kept only as the legacy fallback.

### Alternative C: Hybrid — model-emitted where present, code-derived otherwise

Model-emitted link where the model emits one; inference (role/label/unnamed) otherwise, counted as "unlinked" in a fourth bucket.

* **Pros**: the model's intent where it exists; honest fallback everywhere else; legacy legs degrade visibly, never silently.
* **Cons**: two semantics over one table (linked vs unlinked) — tests double; the footer must carry a 4-way tally.
* **Reason for Acceptance**: Accepted by author: this is the chosen design — with the caveat that the code-derived path must never be silently dropped when the model omits a link.

### Alternative D: Prompt-level fix only (YAGNI)

No link field, no schema change, no validation — change the diagrammer prompt to require role-named lanes and requirement-tagged steps; see if the 26/28-unnamed problem moves.

* **Pros**: near-zero cost, the smallest change that might carry most of the fix; the prompt already carries the ids.
* **Cons**: not a stored, validated, reportable artifact — the link would live only in prompt instructions and diagram code; nothing is persisted, nothing is counted, no deliverable evidence.
* **Reason for Rejection**: Rejected by author: kept as the first cheap experiment — if the prompt-level fix moves the needle, the stored link may be smaller than the brief assumes; but it is not the design, because it cannot answer "which requirement row authorizes this step" in a way a sponsor can verify.

### Alternative E: Static graph / no link

AutoGen GraphFlow-style: the diagram is a static code-built artifact with no step-to-row mapping.

* **Pros**: lowest complexity; no new schema, no validation, no round-trip.
* **Cons**: zero traceability for every row; makes the project no better than AutoGen on this axis.
* **Reason for Rejection**: Rejected by author: the whole defect review exists because the deliverable needs evidenced steps.

### Alternative F: Nothing — no fourth tier

Keep role/label/unnamed inference as the honest ceiling.

* **Pros**: no change, no risk, no new surface.
* **Cons**: 26 of 28 unnamed steps shipped, silently; the sponsor signs a deliverable whose actor column is a guess.
* **Reason for Rejection**: Rejected by author: the measured pain (leg D 26 of 28, leg C 15) is exactly the problem this design answers.

### Alternative G: 1:many granularity

`links: [{step_ref, row_ids: [...]}]` — one step may cite several rows.

* **Pros**: honest about steps authorized by more than one row.
* **Cons**: multi-dimension tally, footer complexity, dedupe-dropped-row behavior, and a blanket-attach risk the model can produce — validation proves existence, not authorization.
* **Reason for Rejection**: Rejected by author: 1:1 chosen — one step cites one row; a step authorized by two rows is a deliberate, later widening of this design, not a 1:many default.

## Non-Functional Requirements (NFRs)

* **Performance** — zero new LLM calls, zero extra parse passes. The link runs at assembly time: one `_mermaid_graph` re-parse (already done for the swimlane) and one dict-membership check per link. No change in pipelined latency for the diagrammer turn. Expected cost: no-op class (<1ms per leg).
* **Backward compatibility** — stored legs (C, D, E2) carry no `links` field. Render post-upgrade must not crash, must not assign a lane, and must keep the actor column byte-identical. Legs without links are counted as `unlinked`, distinct from `unnamed` — additive footer grammar.
* **Security / trust boundary** — the model stays a self-asserted source; the only new trust is the claim-on-record, re-validated against the live ledger every render. No credentials, no new endpoints, no new HTTP/TLS surface. The stored record is JSON-safe by construction; the existing bytes-rejector is tightened to reject non-JSON-safe `links` values.
* **Determinism / replay** — `state_json` round-trip must preserve `links` exactly; replay and re-render must never invent or rewrite a lane. Two stored legs reloaded + re-rendered produce byte-identical actor columns, with the new footer/stats additive.
* **Test coverage** — unit tests for every behavior that can regress (schema silent-drop is the highest-risk: a raw dict in `DiagramDraft` would silently drop the field).

## Detailed Implementation

### Target Files to Create/Modify

#### 1. `src/ba_agent/schemas.py` (Modify)

*   **Type / Scope**: Python package — schemas
*   **Proposed Changes**: new `StepLink` nested model (`step_ref: str`, `row_id: str`, extra forbidden); `DiagramDraft` gains `links: list[StepLink] = []`; `DiagramSet` unchanged apart from the inherited field. A raw dict must not be accepted — `_Strict` drops undeclared fields silently.

#### 2. `prompts/diagram.md.j2` (Modify)

*   **Type / Scope**: LLM prompt template
*   **Proposed Changes**: one emission-contract sentence appended to the diagrammer instructions (see Technical Plan) — nothing else changes.

#### 3. `src/ba_agent/roles/diagram.py` (Modify)

*   **Type / Scope**: Python package — diagram generation
*   **Proposed Changes**: `generate_diagrams` reads `links` from the parsed result and stores it on the stored item via explicit keys; `render_diagram` unchanged.

#### 4. `src/ba_agent/spec.py` (Modify)

*   **Type / Scope**: Python package — assembly / deliverable render
*   **Proposed Changes**: `_step_link_verdicts(code, links, state)` (join + validate); `_swimlane_rows` passes verdicts through; `render_swimlane_summary` prints the footer sentence; `spec_stats` gains `swimlane_link_sources`; `metadata.json` prints it verbatim; new lint `swimlane_link_coverage` (warning, never blocker).

#### 5. `tests/test_units.py` (Modify)

*   **Type / Scope**: Unit tests
*   **Proposed Changes**: silent-drop regression test; join/dedupe; legacy fallback; state_json round-trip; replay (stored leg, post-upgrade render); footer/metadata/lint anchors; leg C/D render-shape unchanged.

### Step-by-step execution plan

1. **Schema** — add `StepLink`; widen `DiagramDraft` and the stored-item keys.
2. **Prompt** — append the emission contract.
3. **Generation** — carry `links` into the record.
4. **Assembly** — join, validate, count, print, lint.
5. **Tests** — the five new behaviors, plus the silent-drop regression test.

### Verification Plan

*   **Unit Tests**: `pytest` (repo addopts: `-m 'not live'`; offline)
*   **Static Analysis & Linting**: `ruff check`, `ruff format --check`, `mypy src`, `node --check app.js`
*   **Build**: not applicable — Python package, no build step
*   **Test Coverage**: not enforced by the repo today; the new behaviors above are the acceptance coverage
*   **Unit alignment** — `_Strict` schema silent-drop is the highest-risk regression (an undeclared `links` key would silently vanish); the silent-drop regression test guards it
*   **E2E/Integration** — stored-leg render (leg C/D, post-upgrade): actor column byte-identical; footer sentence; `swimlane_link_sources` in `metadata.json`; lint warning on a coverage-failure fixture; replay/round-trip: `links` survives byte-for-byte
*   **Acceptance criteria** — all of the above pass; no stored verdict is trusted anywhere; the guarantee "no link is presented as stronger than inference" holds in every code path that renders the tier

### Implementation edge cases

*   **Model emits an unknown id** — dropped at assembly, counted, named (bounded). Never stored as fact.
*   **Model emits a link for a step that does not exist in the shipped code** — counted as unverified; not mapped to a different row.
*   **Duplicate (stage, action) dedupe** — a link covering the dedup-dropped row is dropped and counted.
*   **Two steps map to the same row** — both link to the same row; the tally counts rows cited, not steps.
*   **Legacy leg re-render** — no `links`; verdicts are all `unlinked`; the new footer sentence reports it honestly; nothing crashes.
*   **Ledger edits after diagram generation** — links are re-validated every render against the live ledger; a link pointing at a now-deleted row becomes unverified.
*   **JSON safety** — non-string `step_ref`/`row_id` is rejected by the schema; `links` with a non-string value fails in the existing bytes-rejector.

---

## Additional Resources

*   `docs/designs/2026-11-29-deliverable-defect-review.md` — the defect review whose P3 point 1 this design answers
*   `concepts_brief.md` (scratch) — the seven-lens brainstorm synthesis this draft builds on
*   `tests/test_units.py:2229-2232` — the existing source-count anchors this design extends

### Future Improvements

*   **1:many granularity** — a step authorized by more than one row is a deliberate later widening (see Alternative G).
*   **Row-level attribution across diagrams** — one link per diagram step today; widening to row-level attribution is a future design, not this one.
*   **Stronger validation** — a model is a self-asserted source; independent provenance (a second verifier) is out of scope here.

---

*Drafted with EGM*
