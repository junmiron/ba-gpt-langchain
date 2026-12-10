# document-versioning Specification

## Purpose
This capability is the durable record of the specification document's bytes:
what the engine held at each defined boundary, which bytes the approval
sealed, and whether anything different shipped after sign-off. It exists
because history is destroyed today at four layers — a single overwritten
`spec_markdown` slot, whole-blob state saves, `INSERT OR REPLACE` artifacts,
and an approval event that carries no bytes — so "were these exact bytes
approved, by whom, and what changed since?" has no answer. The capability
owns the version rows, the seal and its provenance, the derived staleness,
and the metadata-first read surfaces; it does not own rendering (the bytes it
records are produced by `deliverable-rendering` / `functional-specification-document`
unchanged), the diff contract (sibling T2 topic), or git export (ruled not
needed, owner 2026-12-10).

## Requirements

### Requirement: Every engine boundary records the document bytes

The engine SHALL record the specification markdown at six boundaries —
`review_round`, `final_gate`, `remediation`, `publish`, `deliver`,
`post_edit` — as `document_versions` rows carrying a per-session monotonic
`seq`, the boundary tag, the byte-lineage `kind`, sha256, byte count, and the
markdown itself. Each recorded row SHALL emit an additive `version` event.

#### Scenario: A review round records the critic-judged text

- **WHEN** a review round closes and the critic-judged local assembly is
  produced
- **THEN** a row is appended with `boundary=review_round`,
  `kind=critic_seen`, and the full markdown the critic judged

#### Scenario: Kind is fixed per boundary

- **WHEN** any of the six boundaries records
- **THEN** it produces exactly one kind — `review_round`→`critic_seen`,
  `final_gate`/`remediation`/`publish`→`stored`, `deliver`→`shipped`,
  `post_edit`→`rebuilt` — and the 1:1 mapping is pinned by a test

#### Scenario: The glossary-feeder assembly records nothing

- **WHEN** `_step_draft` performs its intermediate assembly that feeds the
  glossary
- **THEN** no row is recorded, because the same phase replaces it before any
  gate

#### Scenario: Identity survives non-monotonic labels

- **WHEN** `review_rounds` decrements across re-assemblies
- **THEN** per-session `seq` stays monotonic, because identity is `seq` and
  the `1.N` label is a cosmetic display column only

#### Scenario: Every row is self-verifiable

- **WHEN** any recorded row is read back
- **THEN** `sha256(row.markdown.encode("utf-8"))` equals `row.sha256`, across
  both hash provenances (the recorder's hash for the four pre-deliver
  boundaries; `WrittenArtifact.sha256` for `deliver`/`post_edit`)

#### Scenario: Recording is observable

- **WHEN** a row is recorded
- **THEN** an additive `version` event fires (the SSE relay is a generic
  passthrough; the web client registers the type and renders nothing)

### Requirement: Dedup is lineage-scoped and never swallows the seal

A recorded boundary SHALL NOT write a row when its bytes are sha-identical to
the latest recorded row of the same lineage (dedup compares `critic_seen`
against `critic_seen` and `stored` against `stored`; `shipped` against
`shipped` and `rebuilt` against `rebuilt`); in that case neither a row nor a
`version` event is written. An insert carrying a seal intent SHALL NOT be
deduped whatever its bytes.

#### Scenario: An identical round stays quiet

- **WHEN** a later round's assembly is byte-identical to the previous row of
  the same lineage
- **THEN** no row is written and no `version` event fires

#### Scenario: The seal always lands

- **WHEN** a deliver pass follows a FINAL-gate accept and the export
  transforms are no-ops, so the shipped sha equals the latest stored row's
  sha
- **THEN** the row is still recorded and sealed, because a deduped seal
  insert would strand the session `unsealed`

### Requirement: The seal pins the shipped bytes with honest provenance

The FINAL-gate approval SHALL seal the deterministically derived **shipped**
bytes (post-transform, `WrittenArtifact.sha256`) — never the stored
representation, never a re-assembly — as `sealed=1` on the `kind=shipped`
row, stamped at the `deliver` boundary only when the pass follows a
FINAL-gate accept, carrying `source` (`human` | `simulated`), `approved_at`,
and `notes`.

#### Scenario: A human sign-off reads as human

- **WHEN** a session reaches FINAL on the human lane and is accepted and
  delivered
- **THEN** the sealed row shows `source=human`, `approved_at`, the approval
  notes, and the shipped sha, and the sealed sha equals the sha of the
  downloaded `functional_specification.md`

#### Scenario: A machine sign-off never launders as human

- **WHEN** the simulated lane auto-approves and delivers
- **THEN** the seal carries `source="simulated"`

#### Scenario: A reject stamps nothing

- **WHEN** the FINAL gate is rejected
- **THEN** no row is sealed and no seal intent is set

#### Scenario: Two sessions cannot swap intents

- **WHEN** two sessions interleave FINAL-accept and deliver passes
- **THEN** each deliver pass consumes only its own session's seal intent, and
  no `source` is stamped onto the wrong session's seal

#### Scenario: A crash between gate and deliver loses the intent, loudly

- **WHEN** the process dies after the FINAL gate persisted but before the
  deliver pass runs
- **THEN** the deliver pass records an unsealed `shipped` row, and the
  APPROVAL accept event remains in the event log as the documented recovery
  source (notes are not recoverable — the accept event does not carry them)

### Requirement: Staleness is derived from the record and never mutated

The current/seal state SHALL be derived from the rows: the document is
current iff no `kind IN ('shipped', 'rebuilt')` row with a sha different from
the sealed row's exists after the sealed row's `seq` (any-row rule); with no
sealed row at all the predicate answers `unsealed` — neither current nor
stale. Seals are never edited, superseded, or erased in place.

#### Scenario: A post-delivery edit is stale

- **WHEN** a DONE session with an active seal is edited through the ledger
  and the rebuild ships different bytes
- **THEN** a `post_edit`/`rebuilt` row is appended, the old seal row is
  untouched, and the document reports changed-after-sign-off

#### Scenario: A no-op rebuild stays current

- **WHEN** a rebuild produces bytes sha-identical to the sealed row's
- **THEN** dedup writes no row and the document stays current

#### Scenario: A revert is still drift

- **WHEN** a later rebuild reverts to the sealed sha (S1→S2→S1)
- **THEN** the document still reports changed-after-sign-off, because the
  any-row rule answers the audit question "was anything different shipped
  after the seal?"

#### Scenario: Engine-held text never flips the predicate

- **WHEN** `critic_seen` or `stored` rows are recorded after the seal
- **THEN** the predicate is unaffected, because those kinds record
  engine-held text, not shipped bytes

#### Scenario: An unsealed session answers unsealed

- **WHEN** a session never reached FINAL, or the crash window left an
  unsealed shipped row
- **THEN** the predicate answers `unsealed`, not current

### Requirement: Delivered and rebuilt are tagged by a durable marker

The `deliver` and `post_edit` boundaries share one code path; the
`shipped`/`rebuilt` discriminator SHALL be a durable, window-scoped scan of
the session's `LEDGER` log — a `reopen_deliverables: true` marker whose
timestamp is newer than the session's most recent recorded `deliver`/
`post_edit` row's `created_at` (the whole `LEDGER` log when no deliver row
exists yet) — not an in-process flag and not the positionally newest event.

#### Scenario: An accepted delivery is shipped

- **WHEN** a deliver pass follows a FINAL-gate accept with no reopen marker
  in its window
- **THEN** the row is tagged `shipped`

#### Scenario: A reopen delivery is rebuilt

- **WHEN** a deliver pass runs after a ledger edit reopened the session
- **THEN** the row is tagged `rebuilt`

#### Scenario: A second edit does not shadow the marker

- **WHEN** a second ledger edit between the reopen marker and the deliver
  task logs `reopen_deliverables: false` (the session is already at DELIVER)
- **THEN** the rebuild is still tagged `rebuilt`, because the scan is
  window-scoped, not positional

#### Scenario: Sessions never bleed kinds

- **WHEN** two sessions interleave reopen→deliver and accept→deliver
- **THEN** each records its own kind, because the derivation is per-session
  by construction

### Requirement: The migration is safe, backed up, and loud on downgrade

The store SHALL migrate v3→v4 automatically on open, with the table created
by both paths (fresh-DB schema string and the migration ladder),
idempotently. Before the first DDL against a `schema_version < 4` store, the
store SHALL write `state/ba_agent.db.pre-v4.bak` through the sqlite
online-backup API; a failed backup SHALL abort the migration. A pre-v4 build
SHALL refuse to open a v4 store (the existing one-way ratchet).

#### Scenario: An old database upgrades intact

- **WHEN** a v3 store with sessions is opened by the new build
- **THEN** all sessions and their state survive, the backup file exists, and
  `document_versions` is present

#### Scenario: Re-migration is idempotent

- **WHEN** the store is opened twice
- **THEN** no error and no duplicate DDL occur (`CREATE TABLE IF NOT EXISTS`)

#### Scenario: No DDL touches an un-backed-up database

- **WHEN** the online backup fails
- **THEN** the migration aborts before any DDL runs

#### Scenario: Deleting a session removes its versions

- **WHEN** `delete_session` runs for a session with version rows
- **THEN** the rows are removed by the FK `ON DELETE CASCADE`, and the delete
  does not fail at runtime

#### Scenario: An old build refuses loudly

- **WHEN** a pre-v4 build opens a v4 store
- **THEN** it refuses with a `RuntimeError` (the desired failure mode for a
  seal: a state-field seal would be silently erased instead)

### Requirement: Read surfaces are metadata-first

Version lists SHALL carry metadata only — no `markdown` column; document
bytes SHALL be fetched per `seq` on explicit request. The CLI `versions`
verb and the read-only server endpoints SHALL expose the timeline, the seal,
and the staleness state. The existing `export` verb semantics SHALL NOT
change.

#### Scenario: A 20-version list stays small

- **WHEN** `GET /api/sessions/{session_id}/versions` (or the `versions`
  verb) is called for a 20-version session
- **THEN** the response carries metadata rows only (≈5.8 MB of markdown is
  not returned), and `GET /api/sessions/{session_id}/versions/{seq}` returns
  the full row including the markdown

#### Scenario: The audit journey is one command

- **WHEN** the owner runs `ba-agent versions <session_id>` for a delivered
  session
- **THEN** they see one row per boundary with `seq`, boundary, kind, sha256,
  byte count, and the seal row showing `source`, `approved_at`, and the
  shipped sha — plus the staleness state

### Requirement: Architecture guards pin the recording coverage

The repository SHALL guard the invariant this feature exists to protect: no
module under `src/ba_agent/` SHALL invoke `git` via subprocess (general
subprocess use stays allowed), and a recorder-coverage guard SHALL assert
that `workflow.py` contains exactly six `assemble_spec` call sites, that each
recording site is paired with a `VersionRecorder.record()` call, and that the
exempted `_step_draft` site remains unpaired.

#### Scenario: A seventh site cannot hide

- **WHEN** a future change adds an `assemble_spec` call site to `workflow.py`
  without a paired recorder call
- **THEN** the guard fails

#### Scenario: The engine never shells out to git

- **WHEN** a module under `src/ba_agent/` invokes `git` via subprocess
- **THEN** the guard fails (the existing legitimate subprocess users —
  typst, mermaid helpers — are unaffected)
