# Design

## Context

The full approved design is `docs/designs/2026-12-05-spec-versioning-and-git.md`
(draft v5, 2026-12-09 — external design review applied, fixes F1–F8; verdict
PUBLISH-AFTER-FIXES). It is the source of record for this design; the
decisions below are kept intact and condensed. See `proposal.md` — Why — for
motivation. All code anchors were re-verified against HEAD `082c512` (2026-12-09)
and re-spot-checked against the current tree at proposal time (2026-12-10):
`SCHEMA_VERSION = 3` (`store.py:30`), the six `assemble_spec` sites
(`workflow.py:1336, 1381, 1897, 2066, 2108, 2453`), `EventType` without a
`VERSION` member (`events.py:12-30`), `WrittenArtifact.sha256`
(`export.py:41, 55`), the `reopen_deliverables` marker (`runtime.py:257`),
`STREAM_EVENT_TYPES` (`web/app.js:546`), and the handler boundaries
(`workflow.py:1804, 2104, 2446`).

## Owner decisions (recorded 2026-12-10)

The design's Open Questions section requires the owner's answers to be
recorded here before implementation starts. The owner answered on 2026-12-10:

- **Q1.1 — Who reads the history? → default taken.** The CLI `versions` verb
  and the read API endpoints; no web timeline UI. A timeline UI is a
  follow-up consuming the same endpoint.
- **Q1.4 — Date normalisation? → default taken.** Record shipped bytes
  as-is; a cross-day no-op rebuild *can* mint a new row (honest: the bytes
  differ, the cover date differs). The title-page date is NOT pinned to
  session `created_at` — that alternative would change the sealed markdown
  bytes (the title-page Date row renders via `cover_fields`,
  `spec.py:347`) and needs explicit sign-off, which was not given.
- **Q1.5 — Git export specifics? → not needed.** The git evidence tree is
  ruled out, not merely deferred: no task in this change builds it, and it
  has no standing plan. The design's *Future Improvements* entry for it is
  design-record only. The repo's `core.autocrlf=true` / no-`.gitattributes`
  constraints in the design text are retained as the reason it is expensive,
  should the owner ever revisit.
- **Q1.7 — Re-seal after post-delivery edits? → decided now (owner
  delegated the decision: "decide it now, since your research agent's
  acceptance depends on it"). Decision: NOT in this change.** The design's
  default stands: the reopen path goes straight to DELIVER with no FINAL
  gate, an edited document ships unapproved, and the any-row staleness rule
  keeps it `stale` — the honest answer, and CUJ 3 states it. Rationale:
  (a) it keeps slice 1 reviewable, the principle behind the design's
  rejected Alternative H (no bundling); (b) the append-only model already
  supports a later owner-initiated re-seal with no schema change — a new
  sealed row appended over the latest `rebuilt` row, superseding the old
  seal, which stays historically true; (c) Q1.3's rejection covers
  *automatic* re-seal-on-rebuild only, so nothing in this decision closes
  the door. An explicit re-seal remains a documented future action.
  *Decided by the agent under delegation; owner accepted 2026-12-10 with one
  note to record:* the deferral is not entirely free — a follow-up re-seal
  change would need to relax this spec's "seal only on `shipped` rows after
  FINAL accept" scenarios for a seal on a rebuilt row. Accordingly: a
  post-delivery edit stays `stale` until that follow-up change lands, and the
  follow-up is a dependency of the roadmap's planned post-spec review phase
  (the autonomous post-spec review agent — CUJ 2 and *Roadmap considerations*
  of the 2026-12-09 LangGraph-adoption draft).
- **Q1.2 / Q1.3 — seal lifecycle and seal bytes.** The design's stated
  defaults were already chosen in the design itself and stand:
  append-only rows, seal never mutated, staleness derived (Q1.2); the seal
  pins shipped bytes as delivered, later edits produce new unsealed versions
  and the staleness flag (Q1.3).
- **Q1.6 — Event retention.** Settled out of scope by measurement (the
  5,000-row trim has never fired); nothing to decide.

No open questions remain for this change.

## Decision record

- **2026-12-10 — LangGraph/LangChain checkpoints evaluated and rejected as
  the versioning substrate.** Checkpointers version *engine state* —
  thread-scoped graph-state snapshots at superstep granularity — not the
  document bytes this capability records; their history is subject to
  *pruning* (no built-in retention: unbounded growth forces a retention
  policy nobody has designed, and pruned history is no longer a record); and
  opaque msgpack blobs *cannot carry the seal or the shipped bytes* — no
  `sealed`/`source`/`approved_at`/`notes` columns, no boundary/kind lineage,
  no sha dedup against recorded bytes — nor land the version row in the same
  transaction as the state write. Adopting one would also split-brain session
  state against `sessions.state_json`. Consistent with the design's rejected
  Alternatives E (version the state blob) and F (framework store as record).
  Source: the 2026-12-09 LangGraph-adoption EGM brainstorm (local working
  artifacts, gitignored — `design_critic`, `zoom_out` F2/F4,
  `codebase_details`) and the published 2026-11-28 evaluation
  (`docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md`).

## Goals / Non-Goals

Goals G1–G6 and the Non-Goals list are the design's, unchanged: Record (G1),
Seal (G2), Distinguish (G3), Enable diffs offline (G4 — substrate only, no
diff API here), Stay offline-verifiable (G5), Keep provenance honest (G6).
Non-Goals: event-retention changes; the git evidence tree (now also ruled
not needed, Q1.5); a diff API / consistency review (sibling T2); backfill;
rendering/prompt/persona changes (`prompts/personas/` FROZEN); multi-writer
merge; slimming `SPEC` event payloads.

## Key decisions (condensed from the design's Technical Plan)

- **Store-first, passive-observer recorder.** `VersionRecorder.record(state,
  boundary, kind, markdown, ...)` snapshots the bytes the engine already has
  at each boundary; it never calls `assemble_spec` (the predecessor's
  "assemble twice, byte-compare" spike is blind — story-id minting makes a
  second assembly pass trivially from cache). The meaningful determinism
  claim is assemble → save → reload → assemble → byte-compare, asserting
  `id_seq` and `generated_stories` persist — an offline test.
- **Seal as columns on the version row**, not a separate table: a sealed
  version *is* the seal; one identity, one cascade path. A `SessionState`
  field seal is rejected (Alternative J, probe-verified): pydantic v2 drops
  unknown attrs on load, so an older build would erase it quietly; the table
  makes old builds refuse loudly (the ratchet).
- **Seal-intent carrier is a per-session in-process dict** on the engine
  (`dict[str, SealIntent]`, keyed by `session_id`), set at `_apply_final_approval`
  accept and popped by `_step_deliver` under that session's key — NOT a bare
  engine attribute (one engine instance is shared by every session; two
  sessions' accepts could interleave and cross-stamp `source`, exactly the
  laundering G6 prevents) and NOT a `SessionState` field (durability: a
  crashed run must lose the intent rather than re-stamp a seal the gate
  never completed). Orphaned entries are in-memory only and bounded.
- **The trigger is the code path, not an event listener** (four APPROVAL
  event shapes exist; one lacks `approved`, one is a reject). The documented
  crash window (gate persisted, deliver not run → unsealed `shipped` row;
  `:1924` APPROVAL event is the recovery source; `notes` not recoverable)
  is narrower than the status quo and asserted by an offline test.
- **`shipped`/`rebuilt` tagging (F5)** is a durable, window-scoped scan of
  the session's `LEDGER` log for `reopen_deliverables: true` newer than the
  latest recorded deliver/post_edit row's `created_at` — not "the most
  recent LEDGER event" (a second edit inside the window logs
  `reopen_deliverables: false` and would mis-tag positionally) and not an
  in-process flag.
- **One transaction at each recording site**: new
  `save_state_and_version(state, version_row)` inserts the state blob and the
  version row together under the store's existing `_lock`, allocating the
  per-session `seq` (`max(seq)+1`) inside the transaction. The advance
  loop's unconditional `save_state` (`workflow.py:342`) stays as-is and
  writes no version rows. Mid-handler saves are safe: resume re-enters at
  phase granularity and sha dedup makes re-runs idempotent (F2).
- **Export-time ledger mutation is accepted and stated**: `write_deliverables`
  appends `LedgerItem`s after the gate, so the recorder runs after it inside
  `_step_deliver` and the recorded row is the authoritative pair (bytes +
  the state snapshot saved with it); re-assembly from pre-export state will
  not reproduce shipped bytes.
- **Two writers reconciled by tagging, not removal**: `_publish_spec` (gate-time
  preview, raw bytes) and `write_deliverables` (shipped bytes) both target
  `functional_specification.md`; the publish-time writer is not removed
  (the gate-time preview may be load-bearing for the UI — verify before
  touching). Rows are tagged `kind`; the seal pins only `kind=shipped`.
- **Threat model is honest**: the record detects honest drift (any-row rule)
  and provenance laundering (`source` column); it does not detect deliberate
  database edits or out-of-band `outputs/` edits (the seal verifies against
  recorded bytes, never re-hashes files on disk). "Tamper-evident" is
  corrected to append-only convention + sha pinning; a `prev_sha` hash chain
  is a recorded future option, not slice 1.
- **Metadata-first reads (F7)**: `list_versions` returns metadata rows only;
  bytes per `seq` via `get_version`. Staleness predicate is any-row,
  kind-restricted (`shipped`/`rebuilt`), answering `unsealed` with no sealed
  row; the latest-row variant is deliberately not chosen (a revert must
  still report drift).
- **Storage cost is measured noise**: ≤ ~291 KB/row conservative bound,
  ~5.8 MB per 20-version session, against a 374 MB store (~99% knowledge
  base); sha dedup prevents no-op rows.

## Risks / Trade-offs

- **Risk class MEDIUM** (AGENTS.md §13): store/schema work where offline
  mocks cover behaviour but a live LLM run may not match exactly. A MEDIUM
  change does not by itself justify a live leg; the design proposes none —
  every behaviour is offline-testable (G5), and the optional simulated-lane
  question is foldable into a future batch-confirmation leg at the owner's
  call.
- **Documented crash window** (seal intent lost between gate and deliver):
  accepted, narrower than the status quo, recovery source documented,
  asserted by test. A `doctor` re-stamp is a future improvement.
- **Fixture drift** (`tests/test_phase3_persistence.py` v1 fixture builds via
  `SCHEMA.replace(...)`, so it will contain the v4 table too): accepted on
  the record — the fixture's purpose (migration through to current) is
  unaffected; a future test needing a true older-build DB strips the
  `document_versions` block and adds the file to the target list.
- **One-way ratchet**: rollout is automatic, rollback is a manual restore of
  `state/ba_agent.db.pre-v4.bak` (an old build refuses a v4 store by design).

## Migration, rollout, rollback

- `SCHEMA_VERSION` 3 → 4; `MIGRATIONS[4] = _migrate_v4` (DDL with
  `CREATE TABLE IF NOT EXISTS`, idempotent); table + index added to the
  `SCHEMA` string (fresh path) and `MIGRATIONS` (upgrade path).
- `_migrate_v4` writes `state/ba_agent.db.pre-v4.bak` through the sqlite3
  online-backup API (`Connection.backup` or `VACUUM INTO`) before the first
  DDL against a `schema_version < 4` store — not a file copy (the store's own
  WAL connection is open during migration; a plain copy can miss
  un-checkpointed frames, F3). A failed backup aborts the migration. No
  backup on a fresh DB. `state/` is gitignored wholesale.
- Rollback: stop `serve`, restore the `.bak`, restart. The v4 DDL is
  additive, so the restored pre-v4 DB opens cleanly on the old build; the
  new build re-migrates on next open. No git anywhere in the runbook (Q1.5).

## Verification approach

All offline; no live leg, no model server, no network. Environment
discipline per the runbook: `unset BA_CONFIG` (a set value replaces config or
hard-fails; git-bash exports it) and `unset PYTHONPATH` (pollution shadows
the venv's `pydantic_core` and kills collection) before pytest runs.

- Targeted: `.venv/Scripts/python -m pytest tests/test_document_versions.py -v`
- Regression on touched surfaces: `tests/test_phase3_persistence.py`,
  `tests/test_server_fixes.py`, `tests/test_architecture_rules.py`,
  `tests/test_stream_event_types.py`
- Full offline suite (addopts carry `-m 'not live'`): `.venv/Scripts/python -m pytest`
- Statics: `ruff check src tests scripts`, `ruff format --check src tests`,
  `mypy src`
- Docs gate at publication: `scripts/doc_link_check.py` (must be green; the
  two planned paths for this change are already carried by
  `docs/.link-check-allow`, and the T2 sibling line stays until T2 lands) +
  `.venv/Scripts/python -m pytest tests -k evidence_documents`

Never run two pytest suites concurrently (Windows crash). See `tasks.md` for
the phased task list derived from the design's Detailed Implementation Plan.