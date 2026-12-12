# Spec Delta

## MODIFIED Requirements

### Requirement: The seal pins the shipped bytes with honest provenance

The FINAL-gate approval SHALL seal the deterministically derived **shipped** bytes (post-transform, `WrittenArtifact.sha256`) — never a re-assembly — as `sealed=1` on the `kind=shipped` row at the `deliver` boundary: when the pass follows a FINAL-gate accept, or when an explicit owner-initiated re-seal appends it over the latest `rebuilt` row. It carries `source` (`human` | `simulated`), `approved_at`, and `notes`.

#### Scenario: A human sign-off reads as human

- **WHEN** a session reaches FINAL on the human lane and is accepted and delivered
- **THEN** the sealed row shows `source=human`, `approved_at`, the approval notes, and the shipped sha, and the sealed sha equals the sha of the downloaded `functional_specification.md`

#### Scenario: A machine sign-off never launders as human

- **WHEN** the simulated lane auto-approves and delivers
- **THEN** the seal carries `source="simulated"`

#### Scenario: A reject stamps nothing

- **WHEN** the FINAL gate is rejected
- **THEN** no row is sealed and no seal intent is set

#### Scenario: Two sessions cannot swap intents

- **WHEN** two sessions interleave FINAL-accept and deliver passes
- **THEN** each deliver pass consumes only its own session's seal intent, and no `source` is stamped onto the wrong session's seal

#### Scenario: A crash between gate and deliver loses the intent, loudly

- **WHEN** the process dies after the FINAL gate persisted but before the deliver pass runs
- **THEN** the deliver pass records an unsealed `shipped` row, and the APPROVAL accept event remains in the event log as the documented recovery source (notes are not recoverable — the accept event does not carry them)

#### Scenario: A re-seal seal is stamped by owner act, not a gate accept

- **WHEN** the owner re-seals a DONE session whose document drifted after sign-off
- **THEN** a sealed `deliver`/`shipped` row is appended carrying the latest `rebuilt` row's recorded sha256 and markdown, with `source=human` and a seal act type of `re-seal`, and no FINAL-gate accept is involved

## ADDED Requirements

### Requirement: An owner-initiated re-seal appends one sealed row over the latest rebuild

A re-seal is a deliberate, owner-initiated act that re-approves the current bytes of a document the owner already signed off on. On a session whose document has drifted since its seal, the system SHALL append exactly ONE sealed `deliver`/`shipped` row carrying the latest `rebuilt` row's recorded `sha256` and `markdown`, in one transaction with a durable record of the act. The old seal row stays byte-identical; supersession happens via the staleness derivation, not erasure.

#### Scenario: A re-seal flips a stale document current

- **WHEN** the owner re-seals a DONE session whose latest `rebuilt` row differs from its seal (the document reports stale)
- **THEN** one sealed `deliver`/`shipped` row is appended over the latest `rebuilt` row, the staleness predicate flips to `current` under the unchanged any-row rule, and the earlier seal row stays byte-identical

#### Scenario: A revert is a legitimate re-seal

- **WHEN** a rebuild reverts to the sealed sha (S1→S2→re-seal) so the latest rebuilt bytes equal the old seal's sha
- **THEN** the re-seal is still performed, because the drift gate checks `document_is_current() is False`, not sha equality

#### Scenario: A second re-seal with no intervening rebuild is refused

- **WHEN** the owner re-seals again after a committed re-seal with no rebuild between
- **THEN** the act is refused by the drift gate (the document already reads current), so the gate doubles as an idempotency/retry guard

#### Scenario: A re-seal leaves the session DONE and the state untouched

- **WHEN** a re-seal commits
- **THEN** the session stays in phase DONE, no `state_json` is written, and no `updated_at` bump occurs

### Requirement: A re-seal is refused fail-closed by a merged precondition matrix

The re-seal SHALL enforce one merged, fail-closed precondition matrix evaluated in order, with the FIRST failure winning: session exists; phase is DONE; a current seal exists; drift exists; the max-seq row is `rebuilt`; no reopen marker is pending beyond it; the session is not busy; and the on-disk deliverable sha matches the rebuilt row's sha. Every precondition read SHALL occur inside the appending transaction; on refusal, NO row and NO act-record is written.

#### Scenario: A refused re-seal leaves nothing stamped

- **WHEN** any precondition fails
- **THEN** no version row is appended and no act-record event is written — the transaction rolls back or never starts — and the session and document are untouched

#### Scenario: The act-record is written atomically with the row

- **WHEN** a re-seal commits
- **THEN** an act-record event (an existing `LOG` event type with a `re-seal` payload discriminator — no new event type) is inserted in the SAME transaction as the sealed row, so the act is recorded atomically with the row

### Requirement: Re-seal refusals are typed with a closed code enum

Every re-seal refusal SHALL be a typed `ReSealRefused(ValueError)` carrying a `code` from a closed enum — `no_such_session`, `not_done`, `never_sealed`, `no_drift`, `not_rebuilt`, `reopen_pending`, `busy`, `byte_mismatch` — and a human-readable `detail`. Callers and tests branch on `code`, never on message strings. The CLI SHALL print a stable stderr token carrying the code and exit non-zero, distinct from usage errors.

#### Scenario: A refusal carries exactly one code

- **WHEN** a re-seal is refused
- **THEN** the raised `ReSealRefused` carries exactly one `code` from the closed enum and a human-readable `detail`

#### Scenario: The CLI reports a refusal with a stable code token

- **WHEN** the CLI re-seal verb is refused
- **THEN** it prints `re-seal refused (code=<code>): <detail>` to stderr and exits non-zero, distinct from usage errors

#### Scenario: The code enum is honest

- **WHEN** the precondition matrix gains or loses a row
- **THEN** the enum-honesty test fails unless the `ReSealRefused` code enum's members equal exactly the set of refusal codes the precondition checks can raise

### Requirement: The seal act type distinguishes gate seals from re-seal seals

A session can carry more than one sealed row, so every sealed row SHALL carry a **seal act type** — `gate` or `re-seal`, with room reserved for a future `model-b-accept` — as a structured `notes` payload (`{"seal_act": "<value>"}`; no migration). A new seal-producing actor registers its value in a spec delta. The read side stays tolerant: a missing or malformed payload reads as `(unknown)`. The discriminator is surfaced in `ba versions` and the versions endpoint.

#### Scenario: The two seal kinds are told apart

- **WHEN** a session has both a FINAL-gate seal and a re-seal seal
- **THEN** the CLI `versions` output and the versions endpoint distinguish them by seal act type, not merely by sequence order

#### Scenario: A malformed payload reads as unknown

- **WHEN** a sealed row's `notes` carry no `seal_act` payload or a malformed one
- **THEN** the seal act type reads as `(unknown)` — never a guess, never an error
