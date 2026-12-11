# Proposal

## Why

A post-sign-off ledger edit silently rebuilds deliverables — no changed-sections list, no conflict report, no owner visibility into the cascade. The `document-versioning` substrate now records every engine boundary's bytes, but there is still no "what changed since version X" diff and no consistency review. This change adds the reviewable layer: a deterministic, non-blocking change-impact report persisted with the rebuilt deliver row, so a post-update rebuild is no longer silent.

## What Changes

- Add a deterministic section-level diff (`diff_section_bodies`) over version rows, comparing **within one byte lineage** (shipped-vs-shipped; assembled-vs-assembled; never mixed — export transforms re-mint register ids, so cross-lineage diffing shows spurious whole-document changes).
- Add a **non-blocking post-update report** (Mode 3, "Model A"): after a post-sign-off edit reopens deliverables, compute a changed-sections + conflicts report from the shipped bytes and persist it in a new append-only `consistency_reports` table in the **same save transaction** as the rebuilt deliver row; the report summary rides the existing `version` event payload.
- Emit a **no-change / report-recorded signal** when a rebuild is byte-identical (deduped), so the owner is never met with silence — an existing `log` event with a payload discriminator, plus a minimal `case "log"` render in the web UI.
- Add a read-only `ba consistency show` CLI verb so the owner can read a report.
- Ship `consistency_reports` with **no `SCHEMA_VERSION` bump** (DDL in the idempotent `SCHEMA` script; old builds keep working — reports are derived data and losing them is harmless).

Out of scope for this change (deferred to later changes): Mode 1 (in-interview check), Mode 2 (final-gate advisory check), Mode 4 (deep-review job), and Model B (staged proposal with re-seal). A day-zero determinism spike already validated the diff premise before any detector work.

## Capabilities

### New Capabilities

- `consistency-review`: deterministic change-impact diff and post-update consistency report over the versioned specification document (slice 1: the non-blocking Mode 3 report on `post_edit`/`rebuilt` passes).

### Modified Capabilities

<!-- none — document-versioning requirements are unchanged; this capability builds on them -->

## Impact

- `src/ba_agent/consistency.py` (new): `diff_section_bodies`, baseline selector, deterministic detectors, report builder.
- `src/ba_agent/store.py`: `consistency_reports` DDL in `SCHEMA` (no version bump); `save_state_and_version` gains an optional `report_row` (same transaction, `target_seq` = allocated seq).
- `src/ba_agent/workflow.py`: Mode 3 hook inside `_step_deliver` after `write_deliverables()` (feature-flagged).
- `src/ba_agent/server/app.py`: read-only report endpoint.
- `src/ba_agent/cli.py`: `ba consistency show` verb (mirrors the existing read-only `ba versions`).
- `src/ba_agent/web/app.js`: minimal `case "log"` rendering `payload.message`.
- `src/ba_agent/config.py`: `ConsistencyCheckConfig` (defaults off).
- No new `EventType` members, no new `SessionState` fields, no `AwaitKind`/transition changes, no `SCHEMA_VERSION` bump.
- Tests: `test_consistency_diff.py`, `test_consistency_mode3.py` (incl. the four owner-specified scenarios: no-op rebuild, cross-day rebuild, in-flight-pass race, no-effect edit).
