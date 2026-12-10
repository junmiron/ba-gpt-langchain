# Proposal

## Why

The engine produces the specification document but records none of its
history in a way that survives. `SessionState.spec_markdown` is a single slot
overwritten on every assembly (six `assemble_spec` sites in `workflow.py`),
`save_state` replaces the whole JSON blob, `add_artifact` is `INSERT OR
REPLACE` keyed on `(session_id, name)`, and the FINAL-gate accept event carries
no hash — no bytes, no byte count, no statement of which document was
approved. Measured on one live-leg session, the same deliverable existed as
three distinct byte representations (assembled ≠ stored ≠ shipped, three
different sha256s) and nothing recorded the difference. A stakeholder asking
"were these exact bytes approved, by whom, and what changed since?" gets no
answer today, and no git added later can manufacture the history that was
never recorded. The approved design (`docs/designs/2026-12-05-spec-versioning-and-git.md`,
v5, 2026-12-09 external review applied — fixes F1–F8) fixes this
store-first: record the bytes at engine boundaries, seal the shipped bytes of
the approved document, derive staleness from the record.

## What Changes

- New `document_versions` table (store migration v3→v4): per-session
  monotonic `seq`, boundary tag, byte-lineage `kind`
  (`critic_seen`/`stored`/`shipped`/`rebuilt`), sha256, byte count, the
  markdown itself, and seal columns (`sealed`, `source`, `approved_at`,
  `notes`). FK `ON DELETE CASCADE`; `PRIMARY KEY (session_id, seq)`.
- New `src/ba_agent/versioning.py`: `VersionRecorder` — a passive observer at
  six engine boundaries (`review_round`, `final_gate`, `remediation`,
  `publish`, `deliver`, `post_edit`). Lineage-scoped sha dedup: bytes equal
  to the latest row of the same lineage write neither row nor event; a
  seal-bearing insert is never deduped (F1).
- New `save_state_and_version(state, version_row)` on the store: state blob
  and version row in one transaction under the existing lock (closes the
  crash window); `seq` allocated inside it.
- Seal: the FINAL-gate accept sets a per-session `SealIntent` (in-process,
  keyed by `session_id`) that `_step_deliver` consumes after
  `write_deliverables`; the recorder stamps `sealed=1` on the `kind=shipped`
  row in the same insert, carrying `source` (`human` | `simulated`),
  `approved_at`, `notes`. The seal is never mutated; staleness is derived
  (any-row rule over shipped-lineage kinds; `unsealed` when no seal exists).
- Read surfaces: CLI `ba-agent versions <session_id>` (metadata-only
  timeline + seal + staleness) and read-only
  `GET /api/sessions/{session_id}/versions` / `GET /api/sessions/{session_id}/versions/{seq}`
  endpoints (metadata rows; bytes per `seq`, F7).
- Additive `EventType.VERSION` event per recorded row, registered in the web
  client's `STREAM_EVENT_TYPES` (the client no-op-listens; renders nothing).
- Migration safety: mandatory pre-upgrade backup of `state/ba_agent.db` via
  the sqlite online-backup API (a plain file copy can miss un-checkpointed
  WAL frames, F3); a failed backup aborts the migration. Old builds refuse a
  v4 store via the existing ratchet — rollback is restoring the backup.
- Architecture guards: no `git` subprocess under `src/ba_agent/`; a
  recorder-coverage guard (six `assemble_spec` sites, five recording sites
  paired by enclosing function, the `_step_draft` glossary-feeder exemption).

Not in this change (owner decisions recorded in `design.md`, 2026-12-10):
git evidence export (Q1.5 — ruled not needed), owner-initiated re-seal (Q1.7 —
not in this change; a post-delivery edit stays `stale` until one exists),
web timeline UI (Q1.1 default), title-page date pinning (Q1.4 default),
diff API / consistency review (sibling T2 topic), backfill of existing
sessions, rendering/prompt/persona changes (`prompts/personas/` is FROZEN).

## Capabilities

### New Capabilities

- `document-versioning`: the record of specification document bytes at
  engine boundaries, the approval seal and its provenance, derived
  staleness, and the metadata-first read surfaces (store, CLI, API).

### Modified Capabilities

<!-- None: no existing capability's requirements change. Rendering, prompts,
     event payloads and SSE behaviour are untouched; the new event type is
     additive and relayed by the generic passthrough. -->

## Impact

- Code: `src/ba_agent/store.py` (schema + migration + new read methods +
  `save_state_and_version`), `src/ba_agent/versioning.py` (new),
  `src/ba_agent/events.py` (one additive event type),
  `src/ba_agent/workflow.py` (recorder calls at six boundaries, seal-intent
  threading, durable kind derivation), `src/ba_agent/server/app.py` (two
  read-only endpoints), `src/ba_agent/web/app.js` (one registration line),
  `src/ba_agent/cli.py` (one new verb). `src/ba_agent/export.py` expected
  unchanged (the recorder consumes `WrittenArtifact.sha256` from the list
  `write_deliverables` already returns).
- Data: `state/ba_agent.db` migrates v3→v4 automatically on next open;
  `state/ba_agent.db.pre-v4.bak` written before the first DDL. The store is
  the only system of record; `outputs/` is gitignored and re-derivable.
- Tests: new `tests/test_document_versions.py`; `tests/test_architecture_rules.py`
  gains two guards; the v1-migration fixture drift in
  `tests/test_phase3_persistence.py` is accepted on the record (design,
  Fixture-drift note).
- Docs: `docs/designs/SITEMAP.md` status-cell refresh; `docs/.link-check-allow`
  already carries the two planned paths (`src/ba_agent/versioning.py`,
  `tests/test_document_versions.py`).
- Risk class (AGENTS.md §13): MEDIUM — store/schema work where offline mocks
  cover behaviour but a live LLM run may not match exactly. No live E2E leg
  is proposed (the design's named-question gate is not engaged).