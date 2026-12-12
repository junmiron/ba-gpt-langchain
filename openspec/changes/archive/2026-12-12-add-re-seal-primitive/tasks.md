# Tasks: add-re-seal-primitive

*Retroactive record: the primitive shipped on branch `add-document-versioning` in commits `8a56ccc`..`486ebf8` (+ e2e row `cff2bc5`); the spec delta + this change record were authored 2026-12-12 to formalize the shipped work and archive it. Every implementation task below was completed with the code; the formalization tasks were completed 2026-12-12.*

## 1. Store primitive (MEDIUM — state-handling action)

- [x] 1.1 NEW row-only append method `Store.re_seal` — explicit `BEGIN IMMEDIATE` (new machinery; the repo had no explicit `BEGIN`), pinned `busy_timeout` = 500 ms set for the transaction's duration and restored after; `SessionState` resolved before the transaction opens; performs ALL precondition reads (matrix rows 1-6, 8) inside it; reads the latest `rebuilt` row's `sha256` + `markdown`; inserts the sealed `deliver`/`shipped` row (`seq = max(seq)+1`); inserts the act-record event via the no-commit `log_event` helper. (`8a56ccc`)
- [x] 1.2 Row built through `VersionRecorder.record()` so the seal guards run (boundary/kind 1:1, sealed ⇒ source+approved_at, version_label); no hand-rolled INSERT. (`8a56ccc`)
- [x] 1.3 `log_event` no-commit refactor: extract the insert into a helper that does NOT commit; `log_event` keeps its signature and wraps the helper at `commit=True` default — all current callers unchanged. (`8a56ccc`)
- [x] 1.4 `ReSealRefused(ValueError)` + closed eight-code enum (`no_such_session`, `not_done`, `never_sealed`, `no_drift`, `not_rebuilt`, `reopen_pending`, `busy`, `byte_mismatch`) with a `detail` field, defined in `store.py` (raise-site convention). (`8a56ccc`)
- [x] 1.5 Read helper parsing the structured `notes` payload into the seal act type — tolerant of a missing/malformed payload as `(unknown)`, never guesses. (`8a56ccc`)
- [x] 1.6 Post-commit `version` event for the new row (same payload shape as the automatic event); its failure CAUGHT and warned, never fatal. (`8a56ccc`)

## 2. Runtime entry (MEDIUM)

- [x] 2.1 NEW async `SessionManager.re_seal` (sibling to `edit_ledger`, same lock shape): pre-lock session-existence check (`get_state` → `None` → `ReSealRefused(no_such_session)` BEFORE the lock), acquire the session runtime lock, enforce matrix row 7 (`runtime.busy`), then call the ONE store primitive; every other decision read happens inside the primitive's transaction. Returns immediate confirmation (sealed row seq/sha + act-record id). No phase transition, no `_step_deliver` re-entry, no `SealIntent` use. (`87c02e9`)

## 3. CLI verb + versions discriminator (MEDIUM verb / LOW surfacing)

- [x] 3.1 NEW `re-seal` verb (session id argument; follows the `versions` verb's structure). Calls the ONE store primitive directly (own-process discipline: row-append-only, single transaction, no state_json write). Catches `ReSealRefused`, prints `re-seal refused (code=<code>): <detail>` to stderr, exits 3 (distinct from usage errors' exit 2). Prints the result (new seal seq/sha, act-record id, staleness flip). (`abc4cfc`)
- [x] 3.2 EXTEND `versions` output to surface the seal act type (gate / re-seal) per sealed row — the discriminator's operator surface. (`abc4cfc`)

## 4. Server surfacing (LOW)

- [x] 4.1 EXTEND the versions endpoint to surface the seal act type per sealed row (same discriminator payload as the CLI). NO re-seal endpoint in this change. (`5a5d9f1`)

## 5. Tests (travel with their group; all offline)

- [x] 5.1 (a)-(c), (e)-(g), (i), (k) + no-laundering PLUS scenario — NEW `tests/test_re_seal.py`: append carries the rebuilt row's sha/bytes/markdown, old seal byte-identical; staleness flips stale→current (any-row + revert-is-still-drift unchanged); `current_seal` returns the re-seal row; each precondition refusal asserts on its `code` (one case per enum member, all eight) + double-invocation `no_drift`; identical-bytes/revert per the drift-gated resolution; concurrency (pre-lock check + lock shape, single-transaction semantics, busy-ordering); act-record present-on-success / absent-on-failure; enum-honesty (members == the precondition rows' codes). (`8a56ccc`..`abc4cfc`)
- [x] 5.2 (d) — EXTEND `tests/test_consistency_mode3_engine.py`: next `post_edit` report's `seal_ref` points at the re-seal row (Mode 3 auto-follow). (`486ebf8`)
- [x] 5.3 (j) + discriminator PLUS — EXTEND `tests/test_cli_commands.py` (exit 3, stderr token, `ba versions` discriminator); EXTEND `tests/test_document_versions_api.py` (versions-endpoint discriminator). (`abc4cfc`, `5a5d9f1`)
- [x] 5.4 (h) — pinned contracts untouched: `BOUNDARY_KIND` exact-equality test + existing document_versions tests pass unchanged; architecture guard passes (no `assemble_spec` call). (verified, no file added)

## 6. Ledger + gates (LOW)

- [x] 6.1 Append the per-change `docs/e2e_pending.md` entry (class MEDIUM, offline coverage); the pending ledger never triggers a leg. (`cff2bc5`)
- [x] 6.2 Statics green: `ruff check`, `ruff format --check`, `mypy src`; offline suite green; `scripts/doc_link_check.py` 0 broken. (verified with the implementation)

## 7. Formalization (2026-12-12 — retroactive record)

- [x] 7.1 Spec delta — `specs/document-versioning/spec.md`: MODIFY the seal-provenance requirement's placement clause to admit the owner-initiated re-seal seal; ADD the re-seal act, the fail-closed precondition matrix, the typed-refusal code enum, and the seal-act-type requirements. (this change)
- [x] 7.2 `openspec validate --strict` green for the change. (this change)
- [x] 7.3 Archive the change — promote the delta into `openspec/specs/document-versioning/spec.md`, move the change tree into `openspec/changes/archive/`. (this change)
