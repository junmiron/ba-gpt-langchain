# Proposal: add-re-seal-primitive

## Why

After a post-delivery ledger edit, the document is **stale** and the owner has no way to re-approve it. The versioning slice deliberately left this gap: design question Q1.3 rejected *automatic* re-seal-on-rebuild (it would make "what did the owner actually sign" ambiguous), and Q1.7 explicitly left owner-initiated re-seal "not decided here" (`docs/designs/2026-12-05-spec-versioning-and-git.md`). Critical user journey 3 of that design doc states the consequence verbatim: the document "stays stale until an owner-initiated re-seal exists." The consistency slice's design record names this change as Model B's precondition: "Model B — staged proposal with confirm+re-seal: deferred, needs an explicit re-seal change first."

The gap is structural, not cosmetic:

- No existing re-approval path touches a DONE session. `approve()` only schedules the approve command; the seal intent is set by the engine step under the runtime lock. DONE is terminal in the pinned phase graph, and `resume` refuses DONE sessions.
- The edit path reopens the session into a rebuild flow — the wrong tool for re-approval: it re-runs deliver side-effects (artifact rewrite, PDF re-typesetting, event noise) for an act that changes one row.
- The staleness derivation is seal-scoped and already supports multiple sealed rows: once a new sealed row is the newest row with no differing `shipped`/`rebuilt` row after it, the document reads `current`. The machinery for supersession-by-append exists; what is missing is the *act* — a sanctioned, durable, owner-initiated way to append that row.

## What Changes

- Ship the **re-seal primitive**: one owner call → one transaction → one sealed `deliver`/`shipped` row over the latest `rebuilt` row (carrying that row's recorded `sha256` + `markdown` — the bytes actually written) + a durable act-record, all in one transaction. Nothing else about the session changes: no state rewrite, no schema migration, no new state field, no re-rendering. The old seal row stays historically true; supersession happens through the staleness derivation, not erasure.
- **One new row-only append store method** (`Store.re_seal`), shared by both entry points, inside an explicit `BEGIN IMMEDIATE` transaction (new machinery — the repo has no explicit `BEGIN` today) with a pinned 500 ms `busy_timeout`. The row is built through `VersionRecorder.record()` so the seal guards run.
- **A typed refusal** — `ReSealRefused(ValueError)` carrying a closed eight-code enum (`no_such_session`, `not_done`, `never_sealed`, `no_drift`, `not_rebuilt`, `reopen_pending`, `busy`, `byte_mismatch`) and a human-readable `detail`; a merged fail-closed precondition matrix (with a byte-provenance check); the CLI prints a stable `re-seal refused (code=<code>): <detail>` token and exits 3.
- **Two entry points** sharing the one method: an in-process `SessionManager.re_seal` runtime method (under the session lock) and a `ba re-seal` CLI verb.
- **A seal act type discriminator** (gate / re-seal, room reserved for a future model-b-accept) delivered as a structured `notes` payload — no migration — surfaced in `ba versions` and the versions endpoint, with a tolerant read (`(unknown)` on missing/malformed).
- **A spec delta** (the named deliverable): relax the gate-specific seal-placement clause to admit the owner-initiated re-seal seal, add the re-seal + seal-act-type requirements, and pin the `ReSealRefused` code enum as stable refusal contract.

## Impact

- Affected spec: `document-versioning` (the delta modifies the seal-provenance requirement and adds four re-seal requirements).
- No schema migration, no new `EventType`, no `SessionState` field — rollback-safe by construction (the row reuses `deliver`/`shipped`; `current_seal` is kind-agnostic; append-only means no cleanup is ever required).
- No REST endpoint or UI for re-seal in this change (arrives with a later change); no automatic re-seal-on-rebuild; no research-agent or machine-initiated re-seal; no Model B staged-proposal flow (it builds on this primitive later).
- The `was_finished` race fix on the edit path is a separate follow-up change; this change does not reopen that race class.

## Scope note (retroactive formalization)

The primitive was implemented on branch `add-document-versioning` in commits `8a56ccc`..`486ebf8` (design at `.scratch/changes/re-seal/design_draft-v2.md`, v2 FINAL, Goldfish-reviewed) and live-verified by leg `ba-20261212-013656-894c11`. This change record + spec delta were authored 2026-12-12 to formalize the shipped work into the OpenSpec record and archive it.
