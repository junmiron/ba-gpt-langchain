# Deliverable Versioning and Git Evidence

**Author:** junmi (drafted by Hermes — the agent operating this EGM cycle —
under the owner's standing 2026-12-05 request for a full EGM cycle over four
design topics)
**Status:** Draft v4 — resolve applied (2026-12-05); consolidated review
verdict PUBLISH-AFTER-FIXES, no re-audit round required.
Audited-text caveat: S5 (zoom_out, inventive_catalyst) and S6 (comprehension)
read **v1** (`design_draft.md`, frozen, 621 lines by `wc -l` — the file ends
without a trailing newline); S7 (design_critic, structural, style) read
**v2** (`design_draft-v2.md`, 737 lines); S8 (zoom_out) and S9
(implementation_readiness, codebase_details, style) read **v3**
(`design_draft-v3.md`, 843 lines). The synthesizer consolidated the ten
reports into 22 open items (1 Blocker / 5 Majors / 16 Nits; 21 PROPOSE FIX +
1 DECLINE); **v4** applies the 21 fixes (C-01…C-21 of the consolidated
report; C-22 declined on the record). The v1→v2, v2→v3, and v3→v4 divergence
tables are in `resolution_log.md`. No design-shape change: all ten lenses
confirmed the shape (store-first, git deferred, seal as a table row,
append-only rows, derived staleness) unchanged from v1 through v3.

Path convention: scratch-relative paths (e.g. `t1/review/…`) are under
`.scratch/tmp/egm-20261205/`; all other paths are repo-root-relative.
**Date:** 2026-12-05

Provenance: EGM cycle 2026-12-05. Brainstorm inputs: seven Goldfish lens
reports (`.scratch/tmp/egm-20261205/t1/brainstorm/`) and the consolidated
concepts brief (`.scratch/tmp/egm-20261205/t1/concepts_brief.md`, 3 Blockers /
10 Majors / 9 Nits after dedup). Predecessor:
`docs/designs/2026-12-02-explore-deliverable-versioning.md` (explore-only,
superseded in part by the corrections below). All code anchors re-verified
against HEAD `e830e2d` on 2026-12-05.

## Overview

The engine already produces everything a versioning feature needs —
assembled documents, a store, a migration ladder, an event log — and records
none of it in a way that survives. `SessionState.spec_markdown` is a single
slot overwritten on every assembly (`workflow.py:1336, 1897, 2066, 2108,
2453` — five sites; a sixth, **local** assembly at `:1381` feeds the critic
and never lands in state), `save_state` replaces the whole JSON blob (`store.py:337-355`),
and `add_artifact` is `INSERT OR REPLACE` keyed on `(session_id, name)`
(`store.py:151, 481`). Sign-off is an `approved: true` event carrying no
hash (`workflow.py:1924`). A stakeholder who asks "were these exact bytes
approved, by whom, and what changed since?" gets no answer today, and no
amount of git added later can manufacture the history that was never
recorded.

This design adds a `document_versions` table (migration v4) that records the
specification markdown at engine-defined boundaries, and a seal that pins the
**shipped** bytes of the approved document with provenance. It changes no
rendering, no prompt, no model call, and no existing event payload. The git
evidence tree is explicitly **not** part of this change; it is a
store-derived, owner-gated follow-up once the recorded history is worth
exporting.

## Glossary

Terms used below that a fresh reader needs (carried from the consolidated
concepts brief and added during the review cycle):

- **leg** — one end-to-end live run of the harness (`scripts/e2e_lmstudio.py`
  or a full run); the unit the E2E policy counts.
- **ledger** — the requirement register in session state (`SessionState.ledger`);
  each row is a `LedgerItem` with a requirement id (`FR-…`, `NFR-…`, …).
- **register id / mint-once id** — a requirement id allocated once from
  `id_seq` (`schemas.py:1286, 1428-1464`) and never reused, so ids are stable
  anchors for diffs.
- **saved_6bc** — the directory `scratch_e2e/arms/saved_6bc/` of snapshot
  session databases used as offline fixtures by the probe scripts.
- **slice 1** — the smallest first increment named in the predecessor explore
  doc (`2026-12-02-explore-deliverable-versioning.md:109-113`), redefined here
  as the store core only (recorder + seal + migration), with the git export
  deferred to its own owner-gated change.
- **oracle** — the simulated human persona (`prompts/personas/human_oracle.md.j2`);
  FROZEN, never modified by this design.
- **phase** — a workflow lifecycle state (`Phase`, `schemas.py:343-357`:
  INTAKE → PLAN → INTERVIEW → CLARIFY → SUMMARY → APPROVAL → DRAFT → REVIEW →
  DIAGRAM → FINAL → DELIVER → DONE). The listing is enum declaration order,
  not the transition graph itself: moves are constrained by
  `ALLOWED_TRANSITIONS` (`schemas.py:375-392`), which is not linear (PLAN is
  vestigial — no handler is registered for it, comment at
  `schemas.py:387-388`). `DONE` is terminal *in the graph*; the post-sign-off
  reopen path is the declared exception that mutates `phase` directly
  (`runtime.py:246-252`).
- **gate** — a phase where the engine parks for an approval decision: the
  SUMMARY gate (before any document exists) and the FINAL gate (the single
  post-assembly gate, `docs/designs/2026-11-30-post-leg-defect-fixes.md`).
- **lane** — the approval channel of a run: the *human* lane (a real owner
  answers and approves) or the *simulated* lane (the oracle persona answers
  and approvals auto-fire). The vocabulary is `Literal["human", "simulated"]`
  (`workflow.py:422`); simulated approvals stamp `source="simulated"`
  (`workflow.py:605, 639, 687`). The seal's `source` column records which
  lane signed.
- **owner / owner-gated** — the repo's single human maintainer; "owner-gated"
  means the change needs the owner's explicit go-ahead before implementation.
- **EGM / Goldfish lenses** — the Elephant Goldfish Model review workflow
  (brainstorm → draft → review → resolve) this design was produced under; a
  "lens" is one specialist reviewer persona in that workflow.

## The Problem

History is destroyed at four layers, each verified against HEAD `e830e2d`:

1. **`SessionState.spec_markdown` is a single slot.** Every assembly
   overwrites it (`workflow.py:1336, 1897, 2066, 2108, 2453`), and the
   review-round critic judges a **sixth**, local assembly that is never even
   stored in state (`workflow.py:1381`). (`:1336` is an intermediate
   glossary-feeder assembly inside `_step_draft` — the comment at `:1335`:
   "Assemble once so the glossary sees the whole document, then re-assemble
   with the glossary included" — superseded by the same phase before any
   gate; it is listed here as a destruction site, but the design records no
   row for it, justified under *Engine call sites* below.)
2. **`save_state` replaces the whole blob** (`store.py:337-355`). There is no
   per-field or per-version history; a mid-run crash loses the slot.
3. **`add_artifact` is `INSERT OR REPLACE`** on `(session_id, name)`
   (`store.py:151, 481`). Two writers target the same artifact name —
   `_publish_spec` writes the raw assembled bytes (`workflow.py:2433-2443,
   2453`), `write_deliverables` writes the transform-processed shipped bytes
   (`export.py:69-72`, transforms at `export.py:78, 82`) — and the last
   writer wins, silently.
4. **Approval carries no bytes.** The FINAL-gate accept event is
   `{approved: true, source, phase: "final", stories, applied_fixes,
   acknowledged}` (`workflow.py:1920-1933`) — no hash, no byte count, no
   statement of *which* document was approved, and no `notes` (the reject
   shape at `:1869` carries notes; the accept does not).

Measured on live-leg session `ba-20261204-060703-4bb476` (session store
`state/ba_agent.db`; shipped bundle under `outputs/` — note the `saved_6bc/`
snapshot dir holds only `ba-20261125-*` fixtures and does **not** contain this
session), one session produced **three distinct byte
representations** of the same deliverable: assembled 290,863 B ≠ stored
272,230 B ≠ shipped 272,218 B, three different sha256s. The terms,
operationally: *assembled* = a fresh in-memory re-assembly of the final state
(lens probe; stored/shipped were re-derived exactly by the S5 reviewers,
`t1/review/s5_zoom_out.md`, but the assembled figure was not independently
re-derived — it would require running `assemble_spec`); *stored* = the bytes
persisted in the session store (S5 re-derived: 272,230 B, sha `803dc7ac…`);
*shipped* = the post-transform `functional_specification.md` under `outputs/`
(S5 re-derived: 272,218 B, sha `683ad3de…`). The `export.py`
transforms (`own_table_ids` at `:78`, which re-mints register ids — measured
per leg: leg A held 15 dash-ID rows, leg B held 28, per the docstring at
`spec.py:2787-2791`; `unwrap_markup_in_prose` at `:82`) run
*after* the FINAL gate, so the bytes a stakeholder downloads are not the
bytes the gate approved, and nothing records the difference.

The event log does retain 52 `SPEC` events — 12 of them full-document
(1,830,028 chars); spec-type payloads sum to 2,016,265 chars (~2.02 MB) and
the whole log to 3,374,306 chars (max payload 273,912 chars) — but events
carry only a global `AUTOINCREMENT` id (`store.py:122-131`), no per-session
version `seq`, no seal, no boundary tag,
and the log is not queryable as a version history. Event retention is **not**
the loss vector: the 5,000-row trim (`store.py:93, 460`) has never fired
(1,956 events / 117 sessions / max 376 per session; probe commands recorded in
`t1/brainstorm/`, store anchors in `grounding/shared-facts.md`). The loss is structural: nothing ever wrote the bytes down
as versions.

## Goals

- **G1 — Record.** Every engine-defined document boundary produces a
  `document_versions` row — unless its bytes are sha-identical to the latest
  recorded row, in which case dedup writes neither row nor event (CUJ 2) —
  carrying monotonic per-session `seq`, boundary tag, byte lineage kind,
  sha256, byte count, and the markdown itself.
- **G2 — Seal.** The FINAL-gate approval is of the gate-time document
  (`state.spec_markdown` at the gate — the shipped bytes do not exist yet:
  the accept event `:1924` fires before `write_deliverables` `:2113`, and the
  export transforms at `export.py:78, 82` run after the gate). The seal pins
  the deterministically derived **shipped** bytes (`WrittenArtifact.sha256`,
  `export.py:41, 55`) as the authoritative deliverable, with the stored bytes
  and the export transforms recorded so the derivation is auditable;
  provenance: `source` (`human` | `simulated`), `approved_at`, `notes`. A
  seal verifies against the recorded **shipped** bytes — never the *stored*
  representation, never a re-assembly.
- **G3 — Distinguish.** Every recorded row carries its boundary and `kind`
  (`critic_seen` | `stored` | `shipped` | `rebuilt`), so no two byte
  representations are ever conflated. The mapping, stated because the Problem
  section's three representations are vantage points, not kinds:
  `critic_seen` = the local assembly the critic judges (`workflow.py:1381`);
  `stored` = `state.spec_markdown` at the final_gate/remediation/publish
  boundaries — the text the engine persisted (the *stored* vantage point;
  kind and vantage point deliberately share the name — same referent);
  `shipped` = the post-transform export bytes at the deliver boundary;
  `rebuilt` = the post-edit rebuild. The *assembled* vantage point (a fresh
  in-memory re-assembly; 290,863 B probe figure) is never a recorded row,
  deliberately has no `kind`, and must not be confused with the kind
  `stored` — the word "assembled" in the Problem section denotes the vantage
  point; the `kind` column never contains it. The `1.{review_rounds}` label
  (`spec.py:290-293`) is kept as a cosmetic display column only; identity is
  the per-session `seq`.
- **G4 — Enable diffs.** Section-level diffs between any two recorded
  versions become possible offline (the substrate the sibling
  consistency-review design — topic T2 of the 2026-12-05 EGM batch, planned
  at `docs/designs/2026-12-05-consistency-review-after-update.md`; a planned
  path — the docs gate `scripts/doc_link_check.py` checks every `docs/`
  citation in a published document, so this citation resolves only once the
  T2 design lands alongside this one, or `docs/.link-check-allow` carries it
  with a comment, per the gate's planned-path mechanism
  (`scripts/doc_link_check.py:83-88`) — consumes; this change defines no
  diff API).
- **G5 — Stay offline-verifiable.** Every behaviour is testable without a
  model server, a network, or a live leg. No live E2E leg is needed or
  permitted by this design.
- **G6 — Keep provenance honest.** The simulated lane auto-approves with
  `source="simulated"` (`workflow.py:605, 639, 687`; lane vocabulary typed at
  `:422`); the seal must carry it
  so a machine sign-off can never read as a human one.

## Non-Goals

- **Event retention changes.** Out of scope; the trim has never fired
  (measured). Revisit only with new evidence.
- **The git evidence tree.** Deferred to a separate, owner-gated change
  (Q1.5). This design's rows are its substrate, not its substitute.
- **A diff API / consistency review.** That is the sibling consistency-review
  topic (T2); this change provides recorded bytes and stable ids, nothing more.
- **Backfill of existing sessions.** No authoritative backfill is possible
  (the bytes were never recorded). A best-effort, clearly-labelled
  reconstruction from `SPEC` events is a possible later tool, explicitly not
  authoritative, and not in this change.
- **Changing rendering, prompts, or personas.** `prompts/personas/` is FROZEN
  (owner ruling E5, 2026-12-02: the oracle persona is the measurement
  instrument; it is never modified without explicit owner approval); `spec.py`
  rendering is not frozen but this design does not touch it.
- **Multi-writer merge semantics.** Single-user, single-machine app; no
  concurrent-edit merging (rejected in the predecessor explore doc's
  mechanism table: "the only column where git wins, and this is a single-user
  LAN app" — `docs/designs/2026-12-02-explore-deliverable-versioning.md:96`;
  the explore doc's table uses columns A–D, no lettered options).
- **Slimming existing `SPEC` event payloads.** Kept as-is for SSE/UI
  compatibility; see Future Improvements.

## Open Questions

These are owner decisions, deferred to the 2026-12-05 morning question list
(`.scratch/tmp/egm-20261205/QUESTIONS.md`). The design states its default and what
changes if the owner decides otherwise.

- **Q1.1 — Who reads the history?** Default: the CLI `versions` verb and the
  read API endpoint; no UI. If the owner wants a web timeline, that is a
  follow-up consuming the same endpoint.
- **Q1.2 — Seal lifecycle on the post-delivery edit path.** Default chosen
  here: append-only rows, seal never mutated, staleness **derived** (see
  Technical Plan). Alternative: a mutable seal with explicit
  invalidated/superseded transitions. Failure mode of the default: an
  auditor must run the staleness derivation to see that the document changed
  after sign-off; the old seal remains historically true but is not current.
- **Q1.3 — Seal bytes vs living document.** Default: the seal pins shipped
  bytes as delivered; later edits produce new unsealed versions and the
  staleness flag. Alternative: re-seal on every accepted rebuild (would make
  "what did the owner actually sign" ambiguous — rejected).
- **Q1.4 — Date normalisation.** Default: record shipped bytes as-is; a
  cross-day no-op rebuild *can* mint a new row (honest: the bytes differ, the
  cover date differs). Alternative: pin the title-page date to session
  `created_at` — this changes the **sealed markdown bytes**, not just side
  artifacts: the title page's Date row is rendered by `cover_fields`
  (`spec.py:347` — the markdown title-page site a seal pins), while
  `export.py:100, 246, 278` stamp `date.today()` into the .mmd header, HTML
  meta and PDF date respectively. It therefore needs explicit owner
  sign-off; `spec.py` rendering is not FROZEN, only prompts/personas are.
- **Q1.5 — Git export specifics.** Deferred entirely; the export must get its
  own distinct verb (not `ba-agent export`, which already means local
  re-assembly, `cli.py:68-70, 114-127`), its own committed `.gitattributes`
  (`* text=auto eol=lf` plus binary rules for PDF/SVG — a forced constraint:
  the repo has `core.autocrlf=true` and **no** `.gitattributes`), and must be
  re-runnable, idempotent, and store-derived.
- **Q1.6 — Event retention.** Settled out of scope by measurement; listed
  here only so the owner is not asked to decide what is already decided.

## Critical User Journeys

### CUJ 1 — The post-sign-off audit

**Given** a session that reached FINAL, was accepted, and delivered
**When** the owner runs `ba-agent versions <session_id>`
**Then** they see one row per boundary with `seq`, boundary tag, kind,
sha256, byte count, and the seal row showing `source=human`,
`approved_at`, and the shipped sha — and they can verify that the sealed
sha equals the sha of the downloaded `functional_specification.md` by
hashing the downloaded (shipped) bytes — never the *stored* representation,
never a re-assembly.

### CUJ 2 — A review cycle is recorded, quietly

**Given** a session in REVIEW entering round 3
**When** the round closes and the critic-judged local assembly
(`workflow.py:1381`) differs from the last recorded row's sha
**Then** a `document_versions` row is appended with `boundary=review_round`,
`kind=critic_seen`, and the full markdown; **when** a later round's assembly
is byte-identical to the previous row, **no** row is written (sha dedup) and
no `VERSION` event fires — the history stays quiet.

### CUJ 3 — The post-delivery ledger edit

**Given** a DONE session with an active seal
**When** the owner edits a ledger row through the server
(`POST /api/sessions/{id}/ledger/{item_id}`, `server/app.py:545-562`), which
reopens the session, clears `spec_markdown`, and re-enters DELIVER
(`runtime.py:246-252` → `_step_deliver`, `workflow.py:2104-2150`)
**Then** the rebuild records a new row (`boundary=post_edit`,
`kind=rebuilt`) with its own sha; the old seal row is untouched (historically
true); and the staleness derivation now reports the document changed after
sign-off, because a version row with a different sha exists after the sealed
row's `seq`.

## Technical Plan

### Architecture

```
            engine boundaries (passive observer — never re-assembles)
            ┌──────────────┬──────────────┬─────────────┬─────────────┐
            │ review_round │  final_gate  │ remediation │   publish   │
            │  (:1381)     │   (:1897)    │   (:2066)   │   (:2453)   │
            └──────┬───────┴──────┬───────┴──────┬──────┴──────┬──────┘
                   │              │              │             │
            ┌──────┴───────┬──────┴───────┬──────┴──────┬──────┴──────┐
            │   deliver (:2108 + export)  │  post_edit (reopen path)  │
            └──────┬───────┴──────┬───────┴──────┬──────┴──────┬──────┘
                   ▼              ▼              ▼             ▼
            ┌─────────────────────────────────────────────────────────┐
            │ VersionRecorder.record(state, boundary, kind, markdown) │
            │  · sha dedup vs latest row (equal sha → no row, no event)│
            │  · builds row; caller saves it in the state transaction │
            └───────────────────────────┬─────────────────────────────┘
                                        ▼
            ┌─────────────────────────────────────────────────────────┐
            │ store.save_state_and_version(state, version_row)        │
            │  · one sqlite transaction (closes the crash window)     │
            │  · FK ON DELETE CASCADE; PK (session_id, seq)           │
            └───────────────────────────┬─────────────────────────────┘
                                        ▼
                          document_versions (v4 table)
                                        │
                    FINAL accept → seal stamped on the
                    shipped row (source/approved_at/notes)
```

All six boundaries are **peers** feeding the recorder; the diagram's two-row
layout is for width only and implies no hierarchy — every boundary records at
the same granularity.

The recorder is a **passive observer**: it snapshots the bytes the engine
already has in hand at each boundary. It never calls `assemble_spec` (the
predecessor's "assemble twice, byte-compare" spike is blind — `assemble_spec`
mints story ids via `generate_missing_stories`, `spec.py:2058-2090`, so a
second assembly passes trivially from cache; the determinism check that *is*
meaningful is assemble → save → reload → assemble → byte-compare, asserting
`id_seq` and `generated_stories` persist — an offline test, not a manual
probe).

### The v4 schema

One reconciled schema (the concepts brief's reconciled decision — the
predecessor's option-A sketch `document_versions(session_id, version,
review_rounds, sha256, markdown, created_at)` is **superseded**: it cannot
hold `seq`, `source`, `approved_at`, or the seal lifecycle):

```sql
CREATE TABLE IF NOT EXISTS document_versions (
    session_id     TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq            INTEGER NOT NULL,          -- per-session monotonic identity
    boundary       TEXT NOT NULL,             -- review_round|final_gate|remediation|publish|deliver|post_edit
    kind           TEXT NOT NULL,             -- critic_seen|stored|shipped|rebuilt
    version_label  TEXT NOT NULL,             -- cosmetic '1.N' display stamp (spec.py:290-293)
    sha256         TEXT NOT NULL,             -- hash of recorded bytes
    bytes          INTEGER NOT NULL,
    markdown       TEXT NOT NULL,             -- authoritative bytes (hash-only rows rejected — Alternative D)
    sealed         INTEGER NOT NULL DEFAULT 0,
    source         TEXT,                      -- human|simulated (seal rows only)
    approved_at    TEXT,                      -- ISO timestamp (seal rows only)
    notes          TEXT,                      -- (seal rows only)
    created_at     TEXT NOT NULL,
    PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_document_versions_session
    ON document_versions (session_id, seq);
```

Contract elements, each answering a verified defect:

- **FK + `ON DELETE CASCADE`** like every session-scoped sibling table
  (the four sessions-FK tables: `qa_pairs` `store.py:109`, `events` `:124`,
  `lessons` `:135`, `artifacts` `:145`; `:39` is the `_migrate_v2` duplicate
  and `:168` is the `kb_chunks`→`kb_docs` FK, not a sessions reference;
  `PRAGMA foreign_keys=ON` at `store.py:213`; `delete_session` relies on
  cascade, `store.py:380-384`).
  Without it, `delete_session` fails at runtime for any session with version
  rows.
- **`PRIMARY KEY (session_id, seq)`** with `seq` as the monotonic identity —
  `review_rounds` **decrements** (`workflow.py:1455`), so the `1.N` label is
  non-monotonic and collides across content-distinct re-assemblies; it is
  demoted to a display column.
- **Seal as columns on the version row** (not a separate table): a sealed
  version *is* the seal; one identity, one cascade path, no second table to
  migrate. Considered and rejected: a separate `document_seals` table (a
  join for no gain — a session has at most a handful of seals, each attached
  to exactly one version row).
- **`markdown` stored, not hashed-only**: the critic-judged bytes at
  `:1381` are not recoverable later, and keeping the bytes in the table
  makes every version self-verifiable and diff-able. Measured cost is noise
  (see NFRs).
- **Both creation paths**: the table is added to the `SCHEMA` string (fresh
  DBs, `executescript(SCHEMA)` at `store.py:214`) **and** to
  `MIGRATIONS[4]` (old DBs, `store.py:87-90`), with `CREATE TABLE IF NOT
  EXISTS` so re-migration is idempotent (the `_has_column` discipline,
  `store.py:49-56`).

### Recorder and transaction boundary

`VersionRecorder.record(...)` returns a row or `None` (dedup). The row is
written by a new store method `save_state_and_version(state, version_row)`
that inserts the state blob **and** the version row in **one transaction**
under the existing `self._lock`. This closes the crash window the reviewers
identified between three separate commits (`save_state` at `store.py:355`,
`add_artifact` at `:493`, and a would-be third insert). The existing
`save_state` is unchanged for all other callers.

### Engine call sites (six boundaries, one seal)

| Boundary | Site | What is recorded | Kind |
|---|---|---|---|
| `review_round` | `workflow.py:1381` (the code variable there is named `assembled` — a local, not a kind; the critic-judged document) | that exact text | `critic_seen` |
| `final_gate` | `workflow.py:1897` (re-assembly before the gate) | `state.spec_markdown` | `stored` |
| `remediation` | `workflow.py:2066` (remediation loop stop) | `state.spec_markdown` | `stored` |
| `publish` | `workflow.py:2453` (`_publish_spec`, raw assembled bytes) | the raw bytes | `stored` |
| `deliver` | after `write_deliverables` in `_step_deliver` (`workflow.py:2113`) — markdown source: the final_gate/remediation assembly (FINAL-accept path) or the `:2108` re-assembly (reopen path) | the **shipped** bytes (post-transform), sha from `WrittenArtifact.sha256` (`export.py:41, 55`) | `shipped` |
| `post_edit` | reopen path: `server/app.py:545-562` → `runtime.py:246-252` → `_step_deliver` | the rebuilt shipped bytes | `rebuilt` |

**Exempted site.** `workflow.py:1336` also overwrites `spec_markdown`, but it
is an intermediate glossary-feeder assembly inside `_step_draft` (the comment
at `:1335`: assembled once so the glossary sees the whole document, then
re-assembled with the glossary included) — the same phase replaces it before
any gate, so it records no row. The three remaining `assemble_spec` callers
(`export.py:73`, `src/ba_agent/spec.py:4981`, `src/ba_agent/spec.py:5798`) are
read fallbacks on the export, lint, and stats paths (`src/ba_agent/spec.py:4981`
sits inside `lint_spec`, `:5798` inside `spec_stats`), not engine boundaries,
and record no rows either.

**Tagging `shipped` vs `rebuilt`.** Both the deliver and post_edit boundaries
run through `_step_deliver`, which re-builds unconditionally. The
discriminator is **durable, not in-process**: `_step_deliver` reads the
session's most recent `LEDGER` event and records `rebuilt` when its payload
carries `reopen_deliverables` (the edit path computes
`was_finished = state.phase is Phase.DONE`, `runtime.py:246`, and logs the
marker, `runtime.py:254-258`), `shipped` otherwise. The marker is not
threaded through memory: an in-process flag would inherit the seal intent's
cross-session exposure (one shared `WorkflowEngine`, `runtime.py:136`) and
would mis-tag a crash-window deliver (the flag dies with the process; the
LEDGER event does not — M14's durability lesson applied to the kind marker).
The query is per-session by construction, so no cross-session hazard exists;
it is one indexed event read per deliver pass. Trimming (the 5,000-event cap)
cannot reach the marker in practice — the reopen→deliver gap is immediate.
A deliver pass following a FINAL-gate accept — including the crash-window
deliver, which has no seal intent — records `shipped`. Mis-tagging does not
break the staleness predicate (it filters `kind IN ('shipped', 'rebuilt')`
either way) but it conflates the two representations, violating G3; one test
pins each path's kind, and the interleave test pins per-session derivation.

**The seal.** Stamped at the `deliver` boundary **only** when the pass
follows a FINAL-gate accept: `_apply_final_approval(approved=True)`
(`workflow.py:1804, 1924`) sets an in-process seal intent (`source`, `notes`,
`approved_at`) that `_step_deliver` consumes after `write_deliverables`
returns the shipped sha. The carrier is **per-session**: a non-persistent
`dict[str, SealIntent]` on the engine keyed by `session_id`, set at accept
and popped by `_step_deliver` under that session's key. A bare engine
attribute would not do: one `WorkflowEngine` instance is shared by every
session (`SessionManager`, `runtime.py:136`) and every session's runs are
independent tasks on it (`runtime.py:333-372`), with per-session isolation
only in `SessionRuntime.lock` (`runtime.py:109`), which serializes *within*
a session — so two sessions' FINAL accepts could interleave, and one
session's deliver pass could consume the other's intent and stamp the wrong
`source` onto a seal, exactly the laundering G6 exists to prevent. (The
rejected `SessionState` field — Alternative J — would have been
per-session-safe by construction; it is rejected for durability reasons, and
the fix for the carrier is per-session scoping, not the field.) Orphaned
entries (a crash between set and pop) are in-memory only, bounded by the
concurrent session count, and vanish with the process. Deliberately **not**
a `SessionState` field, so a crashed run loses the intent (the window
documented below) rather than re-stamping a seal the gate never completed.
The recorder stamps `sealed=1` on the shipped row in the same insert. The
simulated lane's intent carries `source="simulated"` (`workflow.py:639`). The trigger is the **code path**,
not an event listener: there are four `APPROVAL` event shapes
(`workflow.py:727, 1281, 1869, 1924`), one of which (`:1281`) has no
`approved` key and one (`:1869`) is a reject — a generic listener would stamp
rejects or crash. A new additive `EventType.VERSION = "version"`
(`events.py:12-30`) is emitted per recorded row for observability; the SSE
relay is a generic passthrough (`server/app.py:685`), so additive event types
are safe.

**Crash window (documented, accepted).** If the process dies after the FINAL
gate persisted but before `_step_deliver` runs, the seal intent is lost and
the deliver pass records an unsealed `shipped` version. Recovery source: the
`:1924` APPROVAL accept event remains in the event log; a future `doctor`
check could re-stamp from it — recovering `source`, `approved_at` (the
event's timestamp) and `acknowledged`, plus the shipped sha from the
`artifacts` row if `write_deliverables` had completed. `notes` are **not**
recoverable: the accept event does not carry them (the reject shape at
`:1869` does). This window is narrower than the status quo (no seal at
all) and is asserted by an offline test. In-process threading was chosen over
an event-carried seal intent because the event log stays disposable (slimming
`SPEC` events is a Future Improvement that assumes events are not
load-bearing), the window is narrow and recoverable from the `:1924` event,
and an event-carried intent would make the disposable log carry seal
semantics.

**Two writers, reconciled by tagging — not removal.** `_publish_spec`
(gate-time UI preview, raw bytes) and `write_deliverables` (final bundle,
shipped bytes) both target `functional_specification.md`; `INSERT OR REPLACE`
means the deliver-time write wins on disk and in `artifacts`. Removing the
publish-time writer is **not** in this change (the gate-time preview may be
load-bearing for the UI — verify at implementation time before touching
it). The ambiguity is resolved by metadata: rows are tagged `kind`, and the
seal pins only `kind=shipped`.

**Export-time ledger mutation.** `write_deliverables` mutates state *after*
the gate: `own_table_ids` (`export.py:78` → `spec.py:2784` →
`_attribute_nfr_rows`, `spec.py:2607`) appends `LedgerItem`s
(`spec.py:2744`) minted via `new_requirement_id` (`schemas.py:1454`), bumping
`id_seq`. The recorder therefore runs **after** `write_deliverables` inside
`_step_deliver`, so the state saved alongside the shipped row includes the
export-time mutation. Consequence, stated plainly: re-assembly from
pre-export state will **not** reproduce shipped bytes; the recorded row is
the authoritative pair (bytes + the state snapshot saved with it).

### Determinism: what is and is not claimed

`assemble_spec` is **convergent, not pure** (it mints story ids,
`spec.py:2058-2090`, early-returning when ids already exist at `:2065-2066`).
This design therefore makes **no** determinism claim about re-assembly. It
claims: (a) recorded bytes are exactly what the engine held at the boundary;
(b) the seal verifies against the recorded shipped bytes; (c) a save/reload
cycle preserves `id_seq` and `generated_stories` — asserted by an offline
test (assemble → save → reload → assemble → byte-compare).

### Migration, rollout, rollback

- `SCHEMA_VERSION` 3 → 4 (`store.py:30`); `MIGRATIONS[4] = _migrate_v4`
  (`store.py:87-90`).
- **Rollout is automatic; rollback is a hard refusal.** The ratchet
  (`store.py:260-265`) makes any build older than the v4 stamp refuse to open
  the store (`RuntimeError … refusing to open it`), locked by
  `test_s8_database_from_a_newer_build_is_refused`
  (`tests/test_server_fixes.py:652`). This is the **desired** failure mode
  for a seal: a state-field seal would instead be *silently erased* by an
  older build (probe-verified in brainstorm —
  `t1/brainstorm/implementation_readiness.md`; re-confirmed by S5 —
  (`SessionState` (`schemas.py:1261`) has no field for the seal, and
  pydantic v2 drops unknown attrs on load — `extra='ignore'` is the
  `BaseModel` default; `_Strict` (`schemas.py:334-338`) sets it explicitly
  for this repo's models — so `model_dump_json()` omits it on the next save
  and the seal is erased quietly; probe-verified in pydantic 2.14.3). A table
  seal fails loudly; a state-field seal loses data quietly. This is why the seal
  lives in the table.
- **Mandatory pre-upgrade backup**: `state/ba_agent.db` is copied before the
  first v4 open (the store is the only system of record; `outputs/` is
  gitignored and re-derivable). Rollback = restore the backup. Documented in
  the runbook section of the implementation plan.

### Read path

- `Store.list_versions(session_id)`, `Store.get_version(session_id, seq)`,
  `Store.current_seal(session_id)` (latest `sealed=1` row), and
  `Store.document_is_current(session_id)`. The staleness predicate is pinned
  as **any-row, shipped-lineage**: current iff no `kind IN ('shipped',
  'rebuilt')` version row with a sha different from the sealed row's exists
  after the sealed row's `seq`. With no sealed row at all (session never
  reached FINAL, or the crash window left an unsealed shipped row), the
  predicate answers **`unsealed`** — neither current nor stale — pinned by a
  test. Kind-restricted because `critic_seen` and `stored` rows record
  engine-held text, not shipped bytes, and must not flip the predicate. The
  any-row vs latest-row readings diverge on a revert (S1→S2→S1, bytes back
  to the sealed sha): any-row still reports **stale** — the document changed
  after sign-off even though it matches again. That is the audit question
  this feature exists for ("was anything different shipped after the seal?");
  the latest-row reading ("do the current bytes match the seal?") is a
  one-line variant, deliberately not chosen. The divergence cases are tested
  (revert + kind-mix, verification plan), pinning the any-row behaviour
  wherever the two readings disagree.
- CLI verb **`ba-agent versions <session_id>`** — read-only timeline with
  the seal and staleness. New verb; does not touch `serve/doctor/index/
  sessions/export` (`cli.py:54-70`).
- Read-only endpoint `GET /api/sessions/{session_id}/versions` on the server
  (house convention — every parameterised session route uses `{session_id}`;
  enables a future UI without committing to one — Q1.1).

### What the seal detects (threat model)

The record detects **honest drift** — a later `shipped`/`rebuilt` row whose
sha differs from the sealed row's (the predicate's any-row rule): the later
version row is the evidence of drift, and the seal pins the approved byte
string, so a divergent later sha is visible against the signature — and
**provenance laundering**, because the `source` column separates human from
simulated sign-off. It does **not** detect
deliberate database edits: anyone with write access to `state/ba_agent.db`
can rewrite `markdown`, `sha256`, `sealed`, or `source` in place, and no
trigger, hash chain, or external anchor notices. Nor does it detect
out-of-band edits to files under `outputs/`: the seal verifies against
recorded bytes and never re-hashes files on disk (G2), so a mutated
`functional_specification.md` with no new version row is invisible to the
record. The earlier phrase "tamper-evident record" (concepts brief) therefore
over-promises and is corrected here: this is an append-only **convention**
plus sha pinning, not a tamper-evident log. If literal tamper-evidence is ever required, the
cheapest backing is a `prev_sha` hash chain over version rows — recorded as a
future option, not in slice 1, because a chain turns any legitimate rewrite
(a corrected row, a restored backup) into a chain-repair procedure.

### Storage reality check (measured)

The store is 374 MB and ~99% knowledge base (`kb_chunks` 245,272 rows); all
`state_json` totals 3.63 MB (max 1.27 MB) — figures re-derived read-only by
the S5 reviewers (`t1/review/s5_zoom_out.md`). A version row holds at most one
document. Shipped rows are bounded by the measured file range
(`functional_specification.md` 27,635–272,218 B, present in 29 of the 33
session dirs under `outputs/`, apparent total 53,009,865 B ≈ 53.0 MB — `du`
reports 52 MiB allocated); assembled-family rows (`critic_seen`/`stored`)
hold full engine documents and are larger — the one measured example, leg
`ba-20261204-060703-4bb476`, has stored = 272,230 B and assembled vantage =
290,863 B (lens probe), and the true maximum assembled size is unmeasured.
Conservatively ~291 KB per row → a 20-version session ≈ 5.8 MB (≈ 5.4 MB at
the shipped bound) — noise against the existing store.
The 12 existing full-document `SPEC` events (~1.83 MB of the 52 spec events;
the whole event log sums to 3.37 MB) are **not** deduplicated
against version rows in this change: changing existing event payloads risks
SSE/UI consumers, and the duplication is measured-trivial. Slimming events to
reference version rows is a Future Improvement.

## Alternatives Considered

(Letters are **local to this document** and do *not* match the concepts
brief's option table A–I, which uses a different lettering — brief: A
store-only adopted, B git per session, C commit bundles, D hash-chain
manifests, E store+export split, F state snapshots, G state-field seal, H
five assign-sites, I hash-only deferred. The correspondence between the two
letterings is partial: some options here restate brief options under
different letters (this document's J, the state-field seal, is brief G; D ≈
brief I; A ≈ brief B; H ≈ brief E), and others (B, C, E, G, I here) are
additions from the drafting/review cycle with no brief counterpart.
"Rejected in brainstorm" means the seven-lens convergence recorded in
`.scratch/tmp/egm-20261205/t1/concepts_brief.md` and the brainstorm reports in
`.scratch/tmp/egm-20261205/t1/brainstorm/`.)

- **A — Git-only history (commit every assembly).** Rejected in brainstorm:
  history would live outside the store, crash-unsafe, and the engine must not
  shell out to git (the repo has `core.autocrlf=true`, no `.gitattributes`,
  and `outputs/` untracked — `git log -- outputs/` is empty). Failure mode:
  half-written commits on crash; no seal semantics.
- **B — Event-sourcing the document (query `SPEC` events as versions).**
  Rejected in brainstorm: events carry no per-session version `seq` (only a
  global `AUTOINCREMENT` id, `store.py:122-131`), no seal, no boundary tag,
  and the log is not a queryable history. Retention itself is measured (the
  trim has never fired) — that does not make the log a history. The events
  stay as they are; they are an observability log, not a record.
- **C — Content-addressed store (CAS, dedup by content).** Rejected in
  brainstorm: adds a content store and GC for a single-user app whose whole
  corpus is ~53 MB apparent (52 MiB allocated); the sha column already gives content identity.
- **D — Hash-only rows (store sha, not bytes).** Rejected in brainstorm: the
  critic-judged bytes at `:1381` are unrecoverable later, and hash-only rows
  cannot be diffed or re-verified offline. Measured cost of storing bytes is
  noise (NFRs).
- **E — Version the state blob instead of the document.** Rejected in
  brainstorm: state JSON contains interview transcripts and engine noise;
  the deliverable is the document, and stakeholders ask about the document.
- **F — Git as the system of record (store in a repo, not the db).**
  Rejected in brainstorm: the store is already the system of record with a
  twice-exercised migration pattern; git adds merge semantics a single-user
  app does not need and makes the seal unverifiable offline.
- **G — Stamp the seal at the SUMMARY gate (pre-assembly).** Rejected —
  this was the predecessor's anchor and it is **wrong**: `_apply_approval`
  (`workflow.py:708-733`) is the summary gate, guarded to APPROVAL/SUMMARY,
  and runs before any document exists (first assembly `:1336`). The seal
  must pin bytes that exist.
- **H — One change: store core + git export together.** Rejected in
  brainstorm: the export is owner-gated (Q1.5), needs its own verb and
  `.gitattributes`, and bundling it makes the first slice unreviewable. Slice
  1 = store core only.
- **I — Multi-writer merge / branching.** Rejected in brainstorm: single-user,
  single-machine; no concurrent-edit requirement exists.
- **J — Seal as a `SessionState` field.** Rejected (probe-verified in
  brainstorm — `t1/brainstorm/implementation_readiness.md`; re-confirmed by
  S5 — `t1/review/s5_inventive_catalyst.md`): an older build silently erases
  it on next save; the table makes old builds refuse loudly.

## Non-Functional Requirements

- **Storage**: ≤ ~291 KB per version row (conservative bound: assembled-family
  rows measured to 290,863 B in one leg; shipped rows to 272,218 B; the true
  assembled maximum is unmeasured); ≤ ~5.8 MB per 20-version session
  (conservative; ≈ 5.4 MB at the shipped bound); sha dedup prevents no-op
  rows. Against a 374 MB store that is ~99% knowledge base, this is noise.
- **Performance**: the recorder runs at six boundaries per session
  lifecycle; each is one sqlite insert inside the existing state-save
  transaction (sub-millisecond). No model calls, no rendering changes, no
  new async work. Determinism of the engine is unchanged (the recorder is a
  passive observer).
- **Rollout / rollback**: automatic v3→v4 upgrade; one-way ratchet makes
  pre-v4 builds refuse a v4 store (loud, tested); mandatory pre-upgrade
  backup of `state/ba_agent.db`; rollback = restore backup.
- **Security / privacy**: recorded bytes contain interview content — the same
  sensitivity class as `state_json` and `outputs/` (local-only db, no new
  external surface). The `source` column prevents laundering a simulated
  sign-off as human. No secrets are written by the recorder (it records
  document bytes the engine already persists).
- **Testability**: stated once, as G5 — every behaviour below is
  offline-testable; no live leg, no model server, no network; the E2E
  named-question gate is not engaged.

## Additional Resources

- `docs/designs/2026-12-02-explore-deliverable-versioning.md` — predecessor
  explore doc (its slice-1 schema is superseded by this design).
- `.scratch/tmp/egm-20261205/t1/concepts_brief.md` — consolidated brainstorm
  brief (3 Blockers / 10 Majors / 9 Nits).
- `.scratch/tmp/egm-20261205/t1/brainstorm/` — the seven raw lens reports.
- `.scratch/tmp/egm-20261205/grounding/shared-facts.md` — anchors re-derived at
  HEAD `e830e2d`.
- Probe commands for every measured figure: `.scratch/tmp/egm-20261205/t1/brainstorm/`
  (lens probes) and the S5 verification notes in
  `.scratch/tmp/egm-20261205/t1/review/s5_zoom_out.md` / `s5_inventive_catalyst.md`.
- `docs/e2e_policy_20261205.md` — why no live leg is proposed.

## Future Improvements

- **Git evidence export** (owner-gated, Q1.5): a distinct verb or `scripts/`
  tool, committed `.gitattributes`, re-runnable/idempotent/store-derived,
  with its own staleness gate (`docs/baseline/` documents are hand-maintained;
  the only automated gate is `scripts/doc_link_check.py`, which checks that
  cited paths exist — `test_evidence_documents_cite_paths_that_exist`).
- **Slim `SPEC` events** to reference version rows instead of re-holding
  markdown (after verifying SSE/UI consumers tolerate the payload change).
- **Web timeline UI** consuming `GET /api/sessions/{session_id}/versions` (Q1.1).
- **Doctor re-stamp** from the `:1924` APPROVAL event for the documented
  crash window.
- **Best-effort labelled backfill** from `SPEC` events for pre-v4 sessions
  (explicitly non-authoritative; reconstruction can only come from the 12
  full-document `SPEC` events — the other 40 carry section/summary payloads).
- **Consistency-review consumption (topic T2)**: the consistency-review design defines the section-diff
  contract over these rows (`resolved_section_body`, `spec.py:3129`, and
  stable mint-once ids make the diff quiet).

## Detailed Implementation Plan

### Target files

1. **`src/ba_agent/store.py`** (modify) — `SCHEMA_VERSION = 4`;
   `_migrate_v4` (the DDL above, `CREATE TABLE IF NOT EXISTS`); add the table
   + index to `SCHEMA` (fresh path) and `MIGRATIONS` (upgrade path);
   `save_state_and_version(state, version_row)` (one transaction; allocates
   the row's per-session `seq` inside it — `max(seq)+1`, under the store's
   own lock, `store.py:207` — so row, state write, and seq bump commit
   atomically); `list_versions`, `get_version`, `current_seal`,
   `document_is_current`.
2. **`src/ba_agent/events.py`** (modify) — additive
   `EventType.VERSION = "version"` (`events.py:12-30`). No other event
   changes; `SPEC` payloads untouched.
3. **`src/ba_agent/versioning.py`** (create) — `VersionRecorder`,
   `SealIntent` (defined here; the seal carrier of the seal paragraph is
   keyed by this type), `VersionRow` (a small dataclass — the row type
   passed to `save_state_and_version`):
   `record(state, boundary, kind, markdown, sha256=None, sealed=False,
   source=None, approved_at=None, notes=None)` → row or `None` (sha dedup
   against the latest row). Per-boundary sha provenance: the `deliver` and
   `post_edit` boundaries pass `WrittenArtifact.sha256` (`export.py:41, 55`);
   the four pre-deliver boundaries (`review_round`, `final_gate`,
   `remediation`, `publish`) have no `WrittenArtifact` — the recorder hashes
   the recorded markdown itself (`hashlib.sha256(markdown.encode("utf-8"))`,
   the same basis `roles/diagram.py:77` uses). The `sealed` parameter is
   passed `True` only by the seal-stamp helper (called from `_step_deliver`
   on the FINAL-accept path); no boundary call passes it directly.
   Constructor: `VersionRecorder(store)` — the store handle is the only
   dependency. **`seq` is not allocated here**: `save_state_and_version`
   (item 1) allocates it inside the transaction, under the store's lock
   (`Store._lock`, `store.py:207` — reachable because the allocator is a
   Store method; `versioning.py` never touches the private lock). Staleness
   derivation is a thin wrapper over `Store.document_is_current` (item 1) —
   the predicate itself lives in `store.py`.
4. **`src/ba_agent/workflow.py`** (modify) — recorder calls at the six
   boundaries (table above); seal-intent threading from
   `_apply_final_approval` (`:1804`) through the DELIVER transition into
   `_step_deliver` (`:2104-2150`), consumed after `write_deliverables`
   returns; kind derived at deliver time from the session's most recent
   `LEDGER` event (tagging paragraph — not an in-process flag);
   `save_state_and_version` used at recorded boundaries. The loop's
   unconditional `save_state` after every handler (`workflow.py:342`) stays
   as-is: it re-persists identical state and writes no version row — version
   rows come only from `save_state_and_version`.
5. **`src/ba_agent/server/app.py`** (modify) — read-only
   `GET /api/sessions/{session_id}/versions` (house convention — every
   parameterised session route uses `{session_id}`, `server/app.py:351-545`).
   The `edit_ledger` route (`:545-562`) needs no change beyond the
   workflow-side recorder (the reopen path already re-enters `_step_deliver`).
6. **`src/ba_agent/web/app.js`** (modify) — one line: register `"version"`
   in `STREAM_EVENT_TYPES` (`:546-549`, 18 types today). The reflection
   contract (`tests/test_stream_event_types.py`) requires registration only;
   the client no-op-listens — it renders nothing for a version event in this
   change (the versions surface is the CLI verb + the read endpoint; a
   timeline UI is deferred by Q1.1). Without this line the new
   `EventType.VERSION` fails the reflection test (`missing = publishable -
   declared`) and the plan's own full-suite step fails.
7. **`src/ba_agent/cli.py`** (modify) — new `versions` verb (read-only
   timeline + seal + staleness). `export` semantics unchanged.
8. **`src/ba_agent/export.py`** (no change expected) — the recorder consumes
   `WrittenArtifact.sha256` (`export.py:41`) from the `list[WrittenArtifact]`
   that `write_deliverables` returns (`:69, :166`); `_step_deliver` already
   binds it (`workflow.py:2113`). No transform changes.
9. **`tests/test_document_versions.py`** (create) — see verification plan.
10. **`tests/test_architecture_rules.py`** (modify) — add two guards.
   (a) A **git-specific** guard: no module under `src/ba_agent/` invokes `git`
   via subprocess (AST scan for subprocess calls whose first argument contains
   `git`). General subprocess use stays allowed —
   `src/ba_agent/artifacts/typst.py` and `src/ba_agent/mermaid_utils.py`
   legitimately use it today, so a blanket subprocess ban would fail on the
   current tree. (b) A **recorder-coverage** guard — three assertions in one
   test, no disjunction: (i) the `workflow.py` `assemble_spec` site count is
   six (`:1336, 1381, 1897, 2066, 2108, 2453`); (ii) each of the five
   recording sites (`:1381, 1897, 2066, 2108, 2453` — five sites cover the
   six recorded boundaries because `:2108` serves both `deliver` and
   `post_edit`) is paired with a `VersionRecorder.record()` call; (iii) the
   exempted site `:1336` remains unpaired. A future seventh workflow site
   must not be silently unrecorded (the same failure class this design exists
   to fix). The three non-engine fallback callers (`export.py:73`,
   `src/ba_agent/spec.py:4981`, `src/ba_agent/spec.py:5798`) are read fallbacks
   on the export, lint, and stats paths, not boundaries, and are outside the guard.
11. **`docs/designs/SITEMAP.md`** (modify, at publication) — register the
    design per the `YYYY-MM-DD-<slug>.md` convention (`docs/designs/SITEMAP.md`
    is the index of published designs; each gets one row). Exact row: Design
    cell links `2026-12-05-spec-versioning-and-git.md`; Status cell reads
    **design v4, 2026-12-05 — Goldfish Stages 5-9 done; consolidated (22
    items) and resolved (21 fixed, 1 declined); pending implementation**;
    Evidence cell reads "no `docs/baseline/` evidence — design-only; review
    record under `.scratch/tmp/egm-20261205/t1/review/` (local working artifacts)"
    (prior art: the 2026-11-30 story-generation row). Publication also adds
    one line to `docs/.link-check-allow`:
    `docs/designs/2026-12-05-consistency-review-after-update.md   # T2, sibling
    design of the 2026-12-05 EGM batch — planned path, published after this
    design` — this design cites that path, and without the line the docs gate
    is red until T2 lands.

### Verification plan

All offline. No live E2E leg (the named-question gate is not engaged — every
behaviour below is answerable by offline tests).

```bash
# environment discipline (recorded in docs/e2e_runbook.md and
# docs/e2e_policy_20261205.md):
unset BA_CONFIG          # a set BA_CONFIG replaces config.yaml or hard-fails on
                         # an unresolvable path (config.py:472-491, LEG-F1);
                         # git-bash exports it
unset PYTHONPATH         # a polluted PYTHONPATH shadows the venv's
                         # pydantic_core and kills collection

# targeted:
.venv/Scripts/python -m pytest tests/test_document_versions.py -v

# regression on the touched surfaces:
.venv/Scripts/python -m pytest tests/test_phase3_persistence.py \
    tests/test_server_fixes.py tests/test_architecture_rules.py \
    tests/test_stream_event_types.py

# full offline suite (addopts already carry -m 'not live'):
.venv/Scripts/python -m pytest

# statics:
.venv/Scripts/ruff check src tests scripts
.venv/Scripts/ruff format --check src tests
.venv/Scripts/python -m mypy src

# docs gate (at publication):
.venv/Scripts/python scripts/doc_link_check.py
# baseline note: at review time (HEAD e830e2d) the gate was red on four
# scripts/e2e_preflight.py citations (pre-existing consolidation debt, not
# this design's); the script now exists (untracked — commit decision is
# QUESTIONS.md Q5.3), so the working tree is green. Pass criterion: green,
# or red only on that known uncommitted-script set.
# the docs-gate selector — matches exactly one test today:
# tests/test_units.py::test_evidence_documents_cite_paths_that_exist
.venv/Scripts/python -m pytest tests -k evidence_documents
```

Required new tests (`tests/test_document_versions.py`), extending the
existing migration/ratchet pattern (`tests/test_phase3_persistence.py:248-298`
`test_v1_database_migrates_through_to_the_current_schema`;
`tests/test_server_fixes.py:629-659`, ratchet test
`test_s8_database_from_a_newer_build_is_refused` `:652-659`):

- v3→v4 upgrade preserves all sessions and their state.
- Fresh DB has `document_versions` (both creation paths).
- Idempotent re-migration (open the store twice; no error, no duplicate DDL).
- Delete-cascade: `delete_session` removes version rows.
- Recorder: sha dedup (equal sha → no row, no event); boundary/kind tagging;
  `seq` monotonic per session and independent of `review_rounds`
  decrements (`workflow.py:1455`).
- Seal: stamped only on `kind=shipped` rows after a FINAL accept; carries
  `source` (`human` and `simulated` lanes); reject path (`:1869`) stamps
  nothing.
- Staleness derivation: post-edit rebuild with a different sha flips
  `document_is_current` to False; a deduped no-op rebuild leaves it True;
  a revert to the sealed sha still reports False (any-row semantics);
  kind-mix — `critic_seen`/`stored` rows after the seal never flip it;
  no sealed row → the predicate answers `unsealed`, not True.
- Crash-window test: gate persisted, deliver not run → unsealed `shipped`
  version row; the `:1924` APPROVAL event remains as recovery source.
- Carrier scoping: two sessions interleave FINAL-accept → deliver; each
  deliver consumes only its own seal intent (no cross-session `source`
  stamping).
- Kind tagging: the FINAL-accept deliver path records `shipped`; the reopen
  deliver path records `rebuilt` (derived from the session's most recent
  `LEDGER` event — `reopen_deliverables` in its payload — not an in-process
  flag).
- Kind-tagging interleave: two sessions interleave reopen→deliver and
  accept→deliver; each records its own kind (the derivation is per-session
  by construction; no cross-session bleed).
- Determinism test: assemble → save → reload → assemble → byte-compare,
  asserting `id_seq` and `generated_stories` persist (the meaningful
  determinism claim; the blind assemble-twice spike is not used).
- Architecture guards: no `git` subprocess under `src/ba_agent/`; the
  recorder-coverage guard asserts the six-site count, the five-site pairing,
  and the `:1336` exemption (three assertions, one test).
- CLI: `versions` verb renders the timeline; `export` unchanged.
- Server: `GET /api/sessions/{session_id}/versions` read-only.

Fixture-drift note (existing tests): the v1 migration fixture
(`tests/test_phase3_persistence.py:257-271`) builds its "v1" DB via
`SCHEMA.replace(<current lessons DDL>, <v1 lessons DDL>)` — once
`document_versions` joins `SCHEMA`, the fixture contains the v4 table too.
The test stays green (the DDL is idempotent) but no longer represents an
older-build DB. Decision: accept the drift — the fixture's purpose (migration
through to current) is unaffected; if a future test needs a true older-build
DB, update the fixture to strip the `document_versions` block as well and add
the file to the target list.

### Phasing

Four phases, each ending with the full offline suite green — the tree is
stable at every checkpoint:

1. **Phase 1 — schema + recorder** (items 1, 3, 9): `document_versions`
   DDL + migration, `versioning.py` (`VersionRecorder`, `SealIntent`,
   `VersionRow`), the core `tests/test_document_versions.py` tests.
2. **Phase 2 — engine wiring** (items 2, 4, 6, 10): `EventType.VERSION`,
   recorder calls at the six boundaries, seal-intent threading + durable
   kind derivation, `app.js` registration, architecture guards.
3. **Phase 3 — read surfaces** (items 5, 7, 8): CLI `versions` verb,
   `GET /api/sessions/{session_id}/versions`; `export.py` confirmed
   unchanged (item 8).
4. **Phase 4 — publication** (item 11): SITEMAP row, allow-list line, docs
   gate.

### Runbook

- **Backup (automated in the migration path).** `_migrate_v4` copies
  `state/ba_agent.db` to `state/ba_agent.db.pre-v4.bak` before the first DDL
  against a `schema_version < 4` store (the migration runs at `Store.__init__`,
  before any other connection is open; the sqlite3 online-backup API is the
  safer instrument if the store can be live). No backup on a fresh DB —
  nothing to lose. The body's "mandatory pre-upgrade backup" promise
  (`:536-539`) is discharged here.
- **Rollback (manual).** An old build refuses a v4 store (the one-way
  ratchet, `tests/test_server_fixes.py::test_s8_database_from_a_newer_build_is_refused`,
  `:652-659`), so rollback is a restore, not a downgrade: stop `serve`,
  `cp state/ba_agent.db.pre-v4.bak state/ba_agent.db`, restart. The v4 DDL
  is additive (`CREATE TABLE IF NOT EXISTS`), so the restored pre-v4 DB
  opens cleanly on the old build; the new build re-migrates on next open.
- **No git.** The design defers git (Q1.5); nothing in the runbook touches
  a repository.

### Risk classification (AGENTS.md)

The implementation is **MEDIUM** per the AGENTS.md risk table: store/schema
work where offline mocks cover behaviour but a live LLM run may not match
exactly (the same class as front-matter fills). Per policy, a MEDIUM change
does not by itself justify a leg; this design proposes none.

*Drafted with EGM*