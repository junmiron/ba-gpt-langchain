# Tasks

The day-zero determinism spike (rebuild-twice → identical shipped sha) already passed — see
`design.md` D9 and `.scratch/reports/test/spike_determinism.md`. Tasks below implement the slice-1
non-blocking Mode 3 report.

## 1. Store: `consistency_reports` table and atomic save

- [ ] 1.1 Add `_CONSISTENCY_REPORTS_DDL` (session FK cascade, `target_seq` composite FK onto `document_versions(session_id, seq)`, `report_json`) to the idempotent `SCHEMA` script with NO `SCHEMA_VERSION` bump; verify a store opened by a build without the table still opens (the ratchet compares stamps only) via a test that removes the block from `SCHEMA` and reopens.
- [ ] 1.2 Extend `save_state_and_version` with an optional `report_row` (inserted in the same transaction, `target_seq` = allocated seq); verify report and deliver row commit atomically — a forced mid-transaction failure leaves neither.
- [ ] 1.3 Add a read helper for reports (by `report_id`, and list per session); verify `GET`-style read returns the report JSON round-tripped.

## 2. Diff contract (`src/ba_agent/consistency.py`)

- [ ] 2.1 Implement `diff_section_bodies` (section-level, deterministic, no model calls); verify a byte-identical input yields an empty change set and an assembled-vs-shipped input is rejected (never compared across lineages).
- [ ] 2.2 Implement the same-kind baseline selector (latest prior `rebuilt` row, else latest `deliver`/`shipped`); verify it returns exactly the row `VersionRecorder` dedupes against (a rebuilt pass with no prior rebuilt row falls back to the shipped row).
- [ ] 2.3 Implement cover-page normalization (cover date + status line) with the `cover_date_only` marker; verify a diff confined to those fields is marked cover-page-only and excluded from the headline changed count.
- [ ] 2.4 Implement the three deterministic detectors (`section_changed`, `ledger_field_conflict`, `duplicate_agreement`) with a tolerant enum; verify an edit payload produces a ledger-field-conflict finding and no other kinds are emitted.

## 3. Mode 3 hook (feature-flagged)

- [ ] 3.1 Add the report hook inside `_step_deliver` after `write_deliverables()`/shipped-bytes read, gated on `consistency_check.mode3_post_edit`; verify flag-off preserves the exact current reopen+rebuild path (no report, no table write) and flag-on persists a report row in the same save as the rebuilt row and still completes to DONE.
- [ ] 3.2 Implement the dedupe outcome: when `record()` returns `None`, emit `consistency_report_recorded` (with `report_id`) if a report row already exists for the dedupe-target row, else `consistency_no_change`; verify both branches, including the crash-window case (row+report committed, session not DONE).
- [ ] 3.3 Emit the additive `consistency` summary on the existing `version` event payload; verify the summary (report id, changed count, status) rides the `version` event with no new event type and the reflection test still passes.

## 4. Read surface and UI

- [ ] 4.1 Add the read-only `ba consistency show <session_id> [<report_id>]` CLI verb (mirrors `ba versions`); verify it prints a report read-only and never mutates state.
- [ ] 4.2 Add the read-only report endpoint (`GET /api/sessions/{id}/consistency/reports/{report_id}`); verify it returns the report + findings and 404s on an unknown id.
- [ ] 4.3 Add a minimal `case "log"` to `web/app.js` `handleEvent` rendering `payload.message` as a muted line; verify a `log` event with a `consistency_*` discriminator and `message` shows the message in the UI (offline browser check).

## 5. Owner-specified scenarios and gates

- [ ] 5.1 No-op rebuild test: rebuild the same state twice and assert identical shipped sha + empty change set, and that the second pass emits the no-change signal (not silence).
- [ ] 5.2 Cross-day rebuild test: rebuild on a later day and assert the cover-date-only diff is marked and excluded from the headline count.
- [ ] 5.3 In-flight-pass race test: document the pre-existing `was_finished` read-before-lock behavior (`app.py:583`) — an edit landing while a pass completes to DONE reopens without scheduling `advance` (no fix in this slice; the test pins current behavior).
- [ ] 5.4 No-effect edit test: an edit that changes no shipped bytes produces either an empty report row (first rebuild) or the no-change event (later rebuilds) — the owner is never met with silence.
- [ ] 5.5 Run the full offline suite, `ruff check`, `ruff format --check`, `mypy src`, `openspec validate --all`, and `python scripts/check_workspace.py`; all green.

## Workflow follow-up

- Archive the change (with the archive skill) after implementation and the project's review requirements are satisfied.
- Verify the archived result: delta merged into `openspec/specs/consistency-review/spec.md`.
