# Tasks

Derived from the design's *Detailed Implementation Plan* (four phases, each
ending with the targeted tests green). Evidence per task: the exact command,
exit code, pass/fail counts (AGENTS.md §8). Environment discipline for every
pytest run: `unset BA_CONFIG && unset PYTHONPATH` first. Never run two pytest
suites concurrently.

## 1. Phase 1 — schema + recorder (design items 1, 3, 9)

- [x] 1.1 `src/ba_agent/store.py` schema + migration: `SCHEMA_VERSION = 4`;
  `_migrate_v4` with the `document_versions` DDL (FK `ON DELETE CASCADE`,
  `PRIMARY KEY (session_id, seq)`, seal columns) + `idx_document_versions_session`,
  `CREATE TABLE IF NOT EXISTS` (idempotent); table + index added to the
  `SCHEMA` string (fresh path, `executescript`) and `MIGRATIONS[4]` (upgrade
  path). Mandatory pre-upgrade backup: `state/ba_agent.db.pre-v4.bak` via the
  sqlite3 online-backup API (`Connection.backup` / `VACUUM INTO`) before the
  first DDL against a `schema_version < 4` store — a failed backup aborts the
  migration; no backup on a fresh DB. Verify: task 1.4 migration tests green.
- [x] 1.2 `src/ba_agent/store.py` write path + read methods:
  `save_state_and_version(state, version_row)` — state blob and version row in
  one transaction under the existing `_lock`, allocating the per-session
  `seq` (`max(seq)+1`) inside it; `list_versions` (metadata rows only, no
  `markdown`), `get_version(session_id, seq)` (full row), `current_seal`
  (latest `sealed=1` row), `document_is_current` (any-row, kind-restricted
  predicate over `shipped`/`rebuilt`; answers `unsealed` with no sealed row).
  The existing `save_state` is unchanged for all other callers. Verify: task
  1.4 predicate + cascade tests green.
- [x] 1.3 Create `src/ba_agent/versioning.py`: `VersionRow` dataclass,
  `SealIntent`, `VersionRecorder(store)` with
  `record(state, boundary, kind, markdown, sha256=None, sealed=False,
  source=None, approved_at=None, notes=None)` → row or `None`. Lineage-scoped
  sha dedup (equal sha vs the latest row of the same lineage → no row, no
  event); a seal-bearing insert is never deduped. Sha provenance: the four
  pre-deliver boundaries hash the recorded markdown
  (`hashlib.sha256(markdown.encode("utf-8"))`); `deliver`/`post_edit` take
  `WrittenArtifact.sha256`. `seq` is NOT allocated here (the store allocates
  it under its lock); staleness derivation is a thin wrapper over
  `Store.document_is_current`. Verify: mypy clean; task 1.4 recorder tests.
- [x] 1.4 Create `tests/test_document_versions.py` — core suite (extending
  the migration/ratchet patterns of `tests/test_phase3_persistence.py:248-298`
  and `tests/test_server_fixes.py:629-659`):
  v3→v4 upgrade preserves all sessions and state; fresh DB has the table
  (both creation paths); idempotent re-migration (open twice); failed backup
  aborts the migration; `delete_session` cascade; sha dedup is lineage-scoped
  (equal sha → no row, no event); a seal-bearing insert is never deduped
  (no-op transforms still record and seal); boundary→kind 1:1 mapping pinned;
  `seq` monotonic under `review_rounds` decrements; sha invariant
  `sha256(row.markdown.encode("utf-8")) == row.sha256` across both hash
  provenances; staleness predicate — post-edit rebuild with a different sha
  flips to not-current, a deduped no-op rebuild leaves current, a revert to
  the sealed sha still reports drift (any-row), `critic_seen`/`stored` rows
  after the seal never flip it, no sealed row answers `unsealed`;
  determinism claim — assemble → save → reload → assemble → byte-compare
  asserting `id_seq` and `generated_stories` persist. Note: the v1-fixture
  drift in `test_phase3_persistence.py` is accepted on the record (design).
  Verify: `.venv/Scripts/python -m pytest tests/test_document_versions.py -v`.
- [x] 1.5 Migration rehearsal against a copy of the production store
  (procedural, once): copy `state/ba_agent.db` into `.scratch/tmp/` — the
  branch does NOT protect the real gitignored store, so the rehearsal never
  touches the real file — run migration v3→v4 against the copy, and verify:
  `pre-v4.bak` is produced, every session and its state survive, row counts
  match the pre-migration copy, `schema_version=4`.
- [x] 1.6 Restore test from the pre-v4 backup: restore `pre-v4.bak` over the
  migrated rehearsal copy and verify the restored store is complete and
  opens cleanly (v3 semantics), and that the new build re-migrates it back to
  v4 with state intact; encode the backup-validity + restore round-trip as an
  automated test in `tests/test_document_versions.py`.

## 2. Phase 2 — engine wiring (design items 2, 4, 6, 10)

- [x] 2.1 Additive `EventType.VERSION = "version"` in `src/ba_agent/events.py`;
  register `"version"` in `STREAM_EVENT_TYPES` (`src/ba_agent/web/app.js:546`)
  — without the line the reflection test fails. The client no-op-listens and
  renders nothing. Verify: `tests/test_stream_event_types.py` green; a recorded row emits one `version` event, a deduped insert emits none. (Code landed with phase 1: the 1.4 suite's emission assertions need `EventType.VERSION` + the app.js registration; re-verified in phase 2.)
- [x] 2.2 `src/ba_agent/workflow.py` recorder calls at the five recording
  sites, identified by enclosing function (not line number): `_step_review`
  (the critic-judged local assembly — `boundary=review_round`,
  `kind=critic_seen`), `_apply_final_approval` (`state.spec_markdown` →
  `stored`), `_remediate` (→ `stored`), `_publish_spec` (raw assembled bytes →
  `stored`), `_step_deliver` (after `write_deliverables` returns —
  `shipped`/`rebuilt`, task 2.4). The exempted glossary-feeder site in
  `_step_draft` stays unpaired; the three read-fallback `assemble_spec`
  callers (`export.py`, `spec.py` lint/stats) are outside the guard. Recorded
  boundaries use `save_state_and_version`; the advance loop's unconditional
  `save_state` (`workflow.py:342`) stays as-is and writes no rows. Verify:
  targeted workflow tests + task 1.4 suite still green.
- [x] 2.3 Seal-intent threading: per-session `dict[str, SealIntent]` on the
  engine keyed by `session_id` (NOT a bare attribute, NOT a `SessionState`
  field); set at `_apply_final_approval(approved=True)` accept (the `:1804`
  path; `source`, `notes`, `approved_at`; the simulated lane carries
  `source="simulated"`); popped by `_step_deliver` under that session's key
  after `write_deliverables` returns the shipped sha; the recorder stamps
  `sealed=1` on the shipped row in the same insert (dedup-exempt). The reject
  path stamps nothing. Verify (tests in `tests/test_document_versions.py`):
  human lane seal carries `source=human`/`approved_at`/notes and the shipped
  sha; simulated lane carries `source=simulated`; reject stamps nothing; two
  sessions interleaving accept→deliver each consume only their own intent;
  crash window — gate persisted, deliver not run → unsealed `shipped` row
  with the APPROVAL accept event remaining as recovery source.
- [x] 2.4 Durable kind derivation at deliver time: window-scoped scan of the
  session's `LEDGER` log for `reopen_deliverables: true` whose `ts` is newer
  than the most recent recorded `deliver`/`post_edit` row's `created_at` (the
  whole `LEDGER` log when no deliver row exists yet) → `rebuilt`; otherwise
  `shipped`. One indexed read per deliver pass (`idx_events_session`),
  per-session by construction. Verify: accepted deliver records `shipped`;
  reopen deliver records `rebuilt`; a second ledger edit between the reopen
  marker and the deliver task (logging `reopen_deliverables: false`) still
  records `rebuilt`; two sessions interleaving reopen→deliver and
  accept→deliver each record their own kind.
- [x] 2.5 `tests/test_architecture_rules.py` guards: (a) no module under
  `src/ba_agent/` invokes `git` via subprocess (AST scan for subprocess calls
  whose first argument contains `git`; general subprocess use stays allowed —
  `artifacts/typst.py`, `mermaid_utils.py` are legitimate); (b)
  recorder-coverage guard, three assertions in one test: exactly six
  `assemble_spec` call sites in `workflow.py` (AST count), each of the five
  recording sites paired with a `VersionRecorder.record()` call by enclosing
  function, the `_step_draft` site remains unpaired. Verify: guards pass on
  the current tree; a synthetic seventh unpaired site fails the guard.

## 3. Phase 3 — read surfaces (design items 5, 7, 8)

- [x] 3.1 `src/ba_agent/cli.py`: new `versions` verb — read-only
  metadata-only timeline (`seq`, boundary, kind, sha256, bytes) with the seal
  row and staleness state; document bytes only on an explicit per-`seq`
  request. `export` semantics unchanged (local re-assembly). Verify: verb
  renders the timeline for a fixture session; `export` unaffected.
  (Evidence: 5 CLI tests green in `tests/test_cli_commands.py -k versions`;
  the export suite is untouched and green.)
- [x] 3.2 `src/ba_agent/server/app.py`: read-only
  `GET /api/sessions/{session_id}/versions` (metadata rows) and
  `GET /api/sessions/{session_id}/versions/{seq}` (full row, markdown
  included) — house `{session_id}` convention. The `edit_ledger` route needs
  no change (the reopen path already re-enters `_step_deliver`). Verify: list
  response carries no `markdown`; per-`seq` returns the full row; both
  read-only. (Evidence: 5 endpoint tests green in
  `tests/test_document_versions_api.py`; full offline suite 1014 passed.)
- [x] 3.3 Confirm `src/ba_agent/export.py` is unchanged: the recorder
  consumes `WrittenArtifact.sha256` from the `list[WrittenArtifact]` that
  `write_deliverables` returns; `_step_deliver` already binds it. No
  transform changes. Verify: `git diff` empty for `export.py`.
  (Evidence: `git diff --stat -- src/ba_agent/export.py` is empty.)

## 4. Phase 4 — publication + sign-off (design item 11; AGENTS.md §8)

- [x] 4.1 `docs/designs/SITEMAP.md`: refresh the spec-versioning row's status
  cell (design v5 pending implementation → implementation in progress under
  OpenSpec change `add-document-versioning`). `docs/.link-check-allow`
  already carries both planned paths for this change — keep until the files
  exist; the T2 sibling line stays until T2 publishes.
  (Evidence: status cell refreshed; the two planned-path allowlist lines
  removed now that `versioning.py` / `test_document_versions.py` exist; the
  T2 sibling line kept.)
- [x] 4.2 Docs gate green: `.venv/Scripts/python scripts/doc_link_check.py`
  and `.venv/Scripts/python -m pytest tests -k evidence_documents`.
  (Evidence: doc_link_check 50 docs / 16 patterns / 0 broken, exit 0;
  evidence_documents 1 passed.)
- [x] 4.3 Tier 2 after the last edit (AGENTS.md §8): full offline suite
  (`.venv/Scripts/python -m pytest`, addopts carry `-m 'not live'`),
  `ruff check src tests scripts`, `ruff format --check src tests`,
  `mypy src`, `openspec validate add-document-versioning`,
  `python scripts/check_workspace.py`; audit `git status`/`git diff` for
  debug logs and temp files; report per command (command, exit code, pass
  and fail counts).
  (Evidence: full suite 1014 passed / 1 deselected / 0 failed, exit 0; ruff
  check + format clean, exit 0; mypy 42 files clean, exit 0; openspec
  validate + check_workspace exit 0; git audit = 3 docs files, no temp.
  Per-command report in the sign-off reply.)
- [x] 4.4 E2E ledger (AGENTS.md §13, after the implementation commit):
  append the entry to `docs/e2e_pending.md` — date, commit SHA, one-line
  description, class **MEDIUM**, offline coverage. No leg is proposed: a
  MEDIUM change does not by itself justify one, and the design's
  named-question gate is not engaged.
  (Evidence: ledger row for `f3ab6e4` appended, class MEDIUM; pending tally
  15→16; no leg proposed.)

## Scenario → test mapping

Every delta-spec scenario maps to a test task above (config rule: tasks):

| Spec requirement | Scenarios | Test task |
|---|---|---|
| Every engine boundary records the document bytes | review round records; kind fixed per boundary; glossary-feeder exempt; identity survives; self-verifiable; observable | 1.3, 1.4, 2.1, 2.5 |
| Dedup is lineage-scoped and never swallows the seal | identical round quiet; seal always lands | 1.3, 1.4 |
| The seal pins the shipped bytes with honest provenance | human; simulated; reject; carrier scoping; crash window | 2.3 |
| Staleness is derived and never mutated | post-edit stale; no-op current; revert drift; kind-mix; unsealed | 1.2, 1.4 |
| Delivered and rebuilt are tagged by a durable marker | shipped; rebuilt; second-edit shadow; no bleed | 2.4 |
| The migration is safe, backed up, and loud on downgrade | upgrade intact; idempotent; backup abort; cascade; old build refuses | 1.1, 1.4, 1.5, 1.6 (ratchet test pre-exists: `test_s8_database_from_a_newer_build_is_refused`) |
| Read surfaces are metadata-first | small list; per-seq bytes; audit journey | 3.1, 3.2 |
| Architecture guards pin the recording coverage | seventh site; no git subprocess | 2.5 |