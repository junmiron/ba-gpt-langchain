# Design: add-re-seal-primitive

*Condensed from the shipped design record `.scratch/changes/re-seal/design_draft-v2.md` (v2 FINAL, 2026-12-11, Goldfish-reviewed — 7 lenses, all completed; implementation `8a56ccc`..`486ebf8`, live-verified by leg `ba-20261212-013656-894c11`). The full record — CUJs, alternatives in depth, the review provenance — lives in the scratch design; this file carries the decisions that pin the contract.*

## The act

One owner call → one transaction → one sealed row + one act-record. No engine step runs, no phase transition, no artifact rewrite. The rebuilt bytes are already stored, so the re-seal reads them rather than regenerating them.

```text
owner
  │  ba re-seal <session>            (CLI process)      SessionManager.re_seal(...)   (runtime, under session lock)
  │                                                      │
  ▼                                                      ▼
┌──────────────────────────── ONE store method ────────────────────────────┐
│  BEGIN IMMEDIATE  (busy_timeout = 500 ms, restored after)                │
│    1. precondition reads (matrix rows 1-6, 8 — ALL inside this tx)       │
│    2. byte provenance: latest rebuilt row's sha256 + markdown;           │
│       fail-closed on-disk sha check; refuse on mismatch                  │
│    3. build the row via VersionRecorder.record()  → seal guards run      │
│    4. INSERT the sealed deliver/shipped row (seq = max(seq)+1)           │
│    5. INSERT the act-record event (no-commit log_event helper)           │
│  COMMIT — both rows land atomically or neither                           │
└──────────────────────────────────────────────────────────────────────────┘
  │
  ▼
document_is_current() (UNTOUCHED any-row rule)
  newest sealed row = the re-seal row; no differing shipped/rebuilt row
  after it  ⇒  the document reads CURRENT. Old seal row stays true.
```

## Component decisions

1. **NEW row-only append store method** (`Store.re_seal`) — NOT `save_state_and_version` (that method calls `state.touch()`, writes the caller's `state_json`, and is the only production `INSERT INTO document_versions`). The new method reuses its `seq` allocation (`max(seq)+1` inside the transaction) and store-lock discipline but not its transaction shape: it introduces an explicit `BEGIN IMMEDIATE` as NEW, load-bearing machinery — closing the check-then-act window requires the write lock at transaction START, and under default isolation an implicit `BEGIN` starts at the first WRITE, after the precondition reads. Pinned `busy_timeout` = 500 ms (a 10x shortening of the sqlite3 driver's 5-second default — store transactions are milliseconds-scale), set for the transaction's duration and restored after (the connection is shared with the engine's saves). No state write, no `state.touch()`.
2. **Row built through `VersionRecorder.record()`** — every seal invariant lives inside it (boundary/kind 1:1 enforcement, sealed-requires-`source`+`approved_at`, the dedup skip, `version_label`); the DDL enforces nothing. A hand-rolled INSERT would silently drop all of them. `record()` does not check preconditions (it is a builder) — the new method enforces the matrix itself.
3. **REQUIRED act-record, in-transaction** — `log_event` performs its own insert plus a connection-wide `commit()`, so calling it as-is inside the appending transaction would commit early and break atomicity. Pinned mechanism: a no-commit refactor of `log_event` (helper inserts; existing `log_event` wraps at `commit=True` default — all current callers unchanged); the re-seal transaction calls the helper inside its `BEGIN IMMEDIATE`. The act-record's `EventType` is the EXISTING `LOG` member (**owner ruling 2026-12-11**: "no new `EventType`" is binding; LOG + payload discriminator is the repo's established signal pattern). The append-only ROW is the never-trimmed durable record; the act-record is a required in-transaction notification (events are retention-trimmed per session).
4. **Byte sourcing** — the sealed row carries the latest `rebuilt` row's recorded `sha256` + `markdown` (the bytes actually written), never re-assembled, never re-rendered, never the old seal's sha (the derivation compares the seal's sha; stamping the old sha would make staleness lie). Fail-closed on-disk sha check against the rebuilt row — refuse on mismatch, because `ba export` can rewrite the bundle without recording a version row.
5. **Boundary taxonomy: REUSE `deliver`/`shipped`** — the pinned `BOUNDARY_KIND` map, its exact-equality test, the DDL, the derivations, and the architecture guard all stay unchanged; a new boundary would be invisible to `deliver_boundary`'s reopen-marker scan. The row records the rebuilt bytes but is tagged `deliver`/`shipped` (the approval act is a ship event). **The spec delta relaxes the gate-specific seal-placement clause** to admit the re-seal seal (the archived decision record anticipated this follow-up needing to relax the gate-specific seal scenarios).
6. **Seal act type discriminator** — a general spec-defined "seal act type" dimension (values gate / re-seal, room reserved for model-b-accept), delivered via a structured `notes` payload (no migration; `notes` is free text). Surfaced in `ba versions` AND the versions endpoint. Residual risk: `notes` is free text — the structured payload is convention-enforced, not constraint-enforced; a missing or malformed payload reads as act type "(unknown)" (tolerant read), never a guess and never an error.
7. **Scope: OWNER-INITIATED ONLY** — `source` stays `human | simulated` with the laundering guard (a machine sign-off must never read as a human attestation). The enum extension rides with Model B's change (zero research-agent code exists in the repo).
8. **Identical bytes: append is the machinery default, GATED BY DRIFT** — sealed inserts are never deduped, so a byte-identical re-seal appends with zero new code. A no-op signal is rejected (a new silently-droppable outcome — the forbidden class). The drift precondition refuses a second re-seal with no intervening rebuild — the gate doubles as an idempotency/retry guard. The revert case (S1→S2→S1) is a legitimate re-seal and is NOT refused — the gate checks drift, not sha equality.
9. **CLI cross-process discipline** — the CLI runs in its own process with its own `Services`/`Store`; the runtime lock cannot serialize a CLI write against the server engine. ONE shared store primitive both entry points call; a single `BEGIN IMMEDIATE` wraps ALL precondition reads plus the inserts. The worst honest outcome — a rebuild landing after the re-seal — leaves the document stale, which is correct. Row-append-only (no `state_json` clobber — the CR-38 class); the change explicitly does NOT reopen the `was_finished` race class.
10. **Entry points** — one in-process runtime method on `SessionManager` (async, under the session lock — the `edit_ledger` shape; no LLM call, deterministic) and one CLI verb. The method's return contract is immediate confirmation once the act has landed (wait-for-seal — not schedule-and-return like `approve()`).
11. **Mode 3 interaction** — no report on the re-seal act itself (reports are built only for `post_edit` deliver passes); later reports pick up the new seal automatically because `current_seal` is read at report-build time. The re-seal primitive emits a `version` event for the new row POST-COMMIT — same payload shape as the automatic event; the event is post-commit telemetry whose failure is CAUGHT and warned, never fatal (a deliberate deviation from the automatic event's PROPAGATE shape: the CLI catches only `ReSealRefused`, so a propagated telemetry failure would report a landed act as failed).
12. **Refusal error shape (author-pinned): `ReSealRefused(ValueError)`** — a typed subclass defined in `store.py`, the raising module. It carries `code` — a closed enum — and `detail`. Callers branch on `code` and never parse `detail`; tests assert on `code`, never on message strings. The enum (closed): `busy`, `never_sealed`, `no_drift`, `byte_mismatch` (the author's four) plus `no_such_session`, `not_done`, `not_rebuilt`, `reopen_pending` — one per matrix row. Being a `ValueError` subclass, every existing `except ValueError` caller keeps catching re-seal refusals.

## Precondition matrix (one merged, fail-closed)

| # | Precondition | Refusal code |
|---|---|---|
| 1 | Session exists | `no_such_session` |
| 2 | Phase is DONE | `not_done` |
| 3 | A current seal exists | `never_sealed` |
| 4 | Drift exists (`document_is_current()` is False) | `no_drift` |
| 5 | Max-seq row is a `rebuilt` row | `not_rebuilt` |
| 6 | No reopen marker pending beyond the latest rebuilt row | `reopen_pending` |
| 7 | Session not busy | `busy` |
| 8 | Byte provenance: on-disk sha == rebuilt row sha | `byte_mismatch` |

All reads for rows 1-6 and 8 occur INSIDE the appending `BEGIN IMMEDIATE` transaction; the runtime entry delegates every decision read to the primitive and adds only two entry-level checks: the pre-lock row-1 existence check and row 7 under the lock. Rows are evaluated in numbered order and the FIRST failure wins — a refusal carries exactly one code. Row 7 is the only per-entry-point asymmetry: enforceable under the in-process runtime lock, best-effort from the CLI as an in-process fact — the cross-process signal is the database-level `SQLITE_BUSY` ordered above; the residual race is documented to the worst honest outcome, not eliminated.

## Staleness (untouched — verified, not redesigned)

`current_seal` takes the newest sealed row; `document_is_current` compares only rows with `seq > seal.seq` and `kind IN ('shipped','rebuilt')` against the seal's sha. A re-seal row is the newest row, so no differing `shipped`/`rebuilt` row follows it and the predicate flips to `current` under the reused taxonomy. The old seal row stays queryable. Revert-still-drift semantics survive. All seven review lenses confirmed this derivation needs zero changes.

## Key alternatives (rejected)

- **A — FINAL-gate carrier reuse (`SealIntent` through `_step_deliver`)**: DONE is terminal in the phase graph; the carrier is in-memory and lost on crash (wrong failure model for a deliberate owner act); `_step_deliver` re-runs side-effects the act does not need. Rejected by author + five of seven lenses.
- **B — Automatic re-seal-on-rebuild**: makes "what did the owner actually sign" ambiguous; rejected by the versioning design record (Q1.3) before this change. Model B's staged proposal keeps the owner in the loop and is deferred to its own change.
- **C — New boundary taxonomy (e.g. a `re_seal` boundary)**: touches the pinned `BOUNDARY_KIND` map + its test + the reopen-marker scan. Rejected: reuse keeps every pinned contract unchanged; the act distinction is carried by the seal act type discriminator instead.
- **D — No-op signal for identical bytes**: a new silently-droppable outcome (forbidden class); the real no-op case is already refused by the drift gate.
- **F — New audit table**: a schema ratchet + migration ladder for one write path; the append-only row + in-transaction act-record already record the act.
- **G — Hand-rolled INSERT bypassing `record()`**: would silently drop every seal invariant.
- **I/J — heterogeneous or typed refusal result**: superseded by `ReSealRefused(ValueError)` + a code enum — one exception shape, programmatic codes, no new public result vocabulary.

## Non-Functional Requirements

- **Performance**: one SQLite transaction — no model calls, no PDF re-typesetting; milliseconds. Each row stores a full markdown copy (~272 KB at the measured shipped size), bounded by act frequency.
- **Rollout & rollback**: no schema migration, no `SessionState` field, no new `EventType`; rollback-safe by construction. Re-seal is a new opt-in action that changes no existing path, so flag-off trivially equals current behavior.
- **Security**: the laundering guard is preserved — `source` stays `human | simulated`; a machine sign-off never reads as human. "Owner" is a topology fact in this localhost app, not an authenticated identity.
- **Observability**: the act-record (initiator identity, pre/post seal seq+sha) + the post-commit `version` event give the audit trail; the seal act type discriminator makes the sealed rows distinguishable. Events are retention-trimmed; the row is the never-trimmed durable record.
- **State-machine coherence**: the row-only append bypasses the state machine — a re-sealed DONE session must stay DONE with staleness flipped; this coherence is test-asserted, not engine-maintained.
