# Design

> Condensed from the ratified EGM design draft (`.scratch/changes/consistency-review/design_draft.md`, v3.2,
> owner-ratified 2026-12-11). This file keeps the decisions and rationale; the EGM draft keeps the full
> code-anchored detail. Requirements live in `specs/consistency-review/spec.md`.

## Context

The engine runs interview → review → final gate → deliver, and `document-versioning` (archived, `55a6a5a`)
already records every engine boundary's bytes as append-only `document_versions` rows (`boundary`/`kind`/`sha256`/
full markdown), with a per-kind lineage dedupe and a seal-as-flag. The gap: a post-sign-off ledger edit
(`POST /ledger/{item_id}` → `runtime._apply_ledger_edit` → `_step_deliver`) silently rebuilds deliverables, and
no "what changed since version X" diff or consistency check exists. See `proposal.md — Why` for motivation.

## Goals / Non-Goals

**Goals (design-level):**
- Deterministic-first: the slice-1 report needs no LLM and no new state-machine surface.
- Additive and rollback-safe: zero new `SessionState` fields, zero new `AwaitKind`/transition changes, zero new
  `EventType` members, zero `SCHEMA_VERSION` bump.
- One byte lineage only: never diff assembled (pre-transform) against shipped (post-transform) bytes.

**Non-Goals:** Modes 1 (in-interview), 2 (final-gate), 4 (deep review) and Model B (staged proposal + re-seal)
are deferred to later changes (see the EGM draft's phased order). No LangGraph adoption.

## Decisions

**D1 — Mode 3 is Model A (non-blocking report), not a parked gate.** A v1 "park for CONSISTENCY_ACK" was
withdrawn: the edit is already applied, so confirming "apply the cascade" is a meaningless decision; a park
adds stale-report/`document_is_current` blind windows and a load-bearing new field that a rollback would have to
handle. Model A computes and persists a report with the rebuild, no gate, no park, no ack. *Alternative
(Model B — staged proposal with confirm+re-seal):* deferred, needs an explicit re-seal change first.

**D2 — Diff within one byte lineage.** Export transforms re-mint register ids (measured 290,863 B assembled vs
272,218 B shipped for the same content), so assembled-vs-shipped diffs are spurious whole-document changes.
Mode 3 compares shipped-vs-shipped; later Mode 2 will compare assembled-vs-assembled; never mixed.

**D3 — Mode 3 baseline = same-kind rule, aligned with the dedupe target.** `VersionRecorder.record()`
(`versioning.py:143-146`) dedupes against the latest row of the *exact same kind* (`_latest_lineage_sha` filters
`row["kind"] == kind` — verified per-kind, not per-family). So the report baseline is the latest prior `rebuilt`
row (else the latest `deliver`/`shipped` row), making "deduped ⇒ no change vs baseline" exact.

**D4 — `consistency_reports` ships with NO `SCHEMA_VERSION` bump.** The DDL (`CREATE TABLE IF NOT EXISTS`) goes
into the idempotent `SCHEMA` script, which `Store.__init__` runs on every open (`store.py:277`); the one-way
ratchet (`store.py:365-370`) compares version stamps only, so old builds open the DB unchanged. Reports are
derived data; losing them on rollback is harmless (owner decision 2026-12-10). *Alternative (bump to 5):*
rejected — rollback would require restoring the pre-change backup and the release gate would fail.

**D5 — No new `EventType`; reuse `version` + `log`.** A new `consistency_check_*` type would need registration in
`web/app.js` `STREAM_EVENT_TYPES` (`app.js:546-549`) or be silently dropped, and would trip the reflection test.
The report summary rides the existing `version` event payload (`save_state_and_version`); the no-change /
report-recorded signal rides `EventType.LOG` with a payload discriminator, plus a minimal `case "log"` render
(`handleEvent` currently has no `log` case and its `default:` only `break`s — verified `app.js:808`).

**D6 — Report persisted atomically with the deliver row.** `save_state_and_version` (`store.py:609`) takes one
version row; it is extended with an optional `report_row` so the report inserts in the same transaction with
`target_seq` = the allocated seq (composite FK onto `document_versions(session_id, seq)`, `PRAGMA
foreign_keys=ON` already set). `report_id = sha256(report_schema_version | mode | base_seq | base_sha256 |
target_seq | target_sha256)` makes recomputation for an unchanged triple a no-op.

**D7 — Seals are a row flag, not a boundary.** `BOUNDARY_KIND` has no seal entry; a sealed deliverable is a
`deliver`/`post_edit` row carrying `sealed=1` (`workflow.py:2166`), read via `Store.current_seal()`
(`store.py:726`). The report records the sealed row's seq/sha as `seal_ref` metadata only — it is not the diff
baseline. (Corrects an earlier draft that invented a `seal/sealed` boundary.)

**D8 — Dedupe outcome is disambiguated, never silent.** When `record()` returns `None` (byte-identical rebuild),
the hook looks up whether a report row already exists for the dedupe-target row: if yes, emit
`consistency_report_recorded` (with `report_id`); if no, emit `consistency_no_change`. This closes the
crash-window false-"no change" (state+version+report committed, session not yet DONE).

**D9 — Cover-page metadata is normalized in the diff.** The cover date (`cover_fields`, ISO `YYYY-MM-DD` via
`date.today().isoformat()`) and the title-page status line (`document_status`, phase-sensitive) are cover-page
volatile fields; a section differing only in these is marked `cover_date_only` and excluded from the headline
changed count. Day-zero spike (2026-12-11): a faithful no-op reopen+rebuild ships byte-identical
`functional_specification.md`, and `own_table_ids` is idempotent — the diff premise holds.

**D10 — Detectors are trimmed to what has a producer.** Slice-1 emits only `section_changed` (diff),
`ledger_field_conflict` (edit payload), `duplicate_agreement` (lint carry-over). Numeric/date/enum/owner/
semantic/missing-trace kinds are reserved (no producer yet; enum stays tolerant on load).

**D11 — Mode 3 reports only on `post_edit`/`rebuilt` passes.** A `deliver`/`shipped` pass is the initial
delivery or a non-edit re-delivery — nothing to review against the owner's last edit — so no report is written.

**D12 — Pre-existing `was_finished` race is recorded, not fixed here.** `server/app.py:583` reads `was_finished`
from the live state before the lock (taken inside `manager.edit_ledger`, `runtime.py:231-233`), while `_run`
holds the lock across `engine.advance()`. An edit landing while an in-flight pass completes to DONE reopens
without scheduling `advance`. It affects scheduling (and the `deliverables_rebuilt` return), not report
correctness; a separate change will return the post-lock re-read.

## Risks / Trade-offs

- **Cross-lineage diff (spurious whole-document changes)** → enforce D2 in `diff_section_bodies` and pin with the
  no-op rebuild test.
- **Report/version atomicity** → D6 single-transaction insert; crash window pinned by test (D8).
- **No-change signal not reaching the owner** → D5 minimal `case "log"` render; the authoritative read is
  `ba consistency show` / the read endpoint.
- **Cover-page churn (date/status)** → D9 normalization; mark-not-exclude.
- **Report staleness after detector changes** → `report_schema_version` in the report id (D6).
- **`was_finished` race (pre-existing)** → recorded (D12), pinned by a test documenting current behavior; fix is
  out of scope.

## Migration Plan

- Additive only: new `consistency_reports` table in `SCHEMA` (`CREATE TABLE IF NOT EXISTS`, no version bump), no
  new state fields/enums/transitions.
- Feature flags default off (`consistency_check.enabled` / `mode3_post_edit`): flag off preserves exact current
  behavior (no report computed, no table write).
- Old sessions load unchanged; mid-rebuild sessions (DELIVER, empty `spec_markdown`) resume via the existing
  rebuild-when-empty rule.
- Rollback = disable the flag or revert the hook; the table stays inert. Release gate: a mid-rebuild state saved
  by the new build loads and completes delivery under the old build (holds — state_json and version stamp
  untouched).

## Open Questions

None that change the specs or task breakdown. Deferred scope (Modes 1/2/4, Model B) is a later-change decision,
already bounded in the proposal.
