# Proposal

## Why

The consistency slice (archived `2026-12-11-add-consistency-check-review`) shipped Mode 3 — the
post-edit report — and explicitly deferred Mode 2, the final-gate advisory check: at the moment the
owner approves the assembled document, they get no view of what changed in it since the last
recorded assembled state. The machinery Mode 2 needs now exists: the diff contract already reserves
the `assembled` lineage and refuses mixed lineages (`consistency.py:8-11`, `:58-60`), the
`consistency_reports` table and its read surface are live, and the baseline-availability check
passes — the `final_gate`, `remediation` and `publish` boundaries all record `stored` rows
(`workflow.py:1917`, `:2109`, `:2608`), the same lineage the recorder dedupes against.

## What Changes

- Hook a final-gate advisory into the `final_gate` recording boundary: when the gate writes its
  row, compute a change-impact report comparing the gate's assembled bytes against the latest
  prior `stored` row — assembled-vs-assembled, never cross-lineage, and with no shipped-family
  fallback (the existing `select_baseline_row` fallback returns shipped-lineage rows, which this
  lane must not diff against).
- Persist the advisory under report mode `final_gate` — a value the table DDL comment and the
  finding schema's `source_mode` already anticipate — in the same save transaction as the gate
  row; the additive consistency summary rides the gate row's `version` event, no new event type.
- Never silence: a deduped gate (bytes identical to the latest `stored` row, so no row is
  written) emits a no-change notice; the first gate round with no prior `stored` row emits a
  no-baseline notice. Both ride the registered `log` event with a payload discriminator.
- Add the config flag `consistency_check.mode2_final_gate` (default off). The hook reads it, so
  the config audit's knob rule holds; with the flag off the gate path stays byte-identical to
  today.
- The advisory never gates, parks, or blocks: the gate proceeds to hold-check, remediation, and
  approval regardless of what the report finds.
- Correct the stale `schemas.py` docstring line describing Mode 2 evidence as unsaved — this
  change persists it (design decision D3, recorded with its competing hint and revert path).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `consistency-review`: four ADDED requirements for the final-gate advisory lane — the
  within-lineage assembled-vs-assembled diff and its baseline rule; persistence with the gate row
  (additive, no schema bump); the never-silent notices; and the advisory/off-by-default
  obligation. No existing Mode 3 requirement is restated or changed: the new lane joins the
  capability's obligations and the existing requirements keep their current scope.

## Impact

- Code: `src/ba_agent/workflow.py` (the gate hook, mirroring the Mode 3 hook shape),
  `src/ba_agent/consistency.py` (stored-family baseline selection; report builder for mode
  `final_gate`), `src/ba_agent/config.py` (the `mode2_final_gate` flag),
  `src/ba_agent/schemas.py` (docstring correction only).
- Store: no DDL change and no `SCHEMA_VERSION` bump — `consistency_reports` already exists and
  the canonical `report_id` keeps recomputation an insert-or-ignore no-op.
- No new `EventType`, no session-state fields, no await kinds (slice 1's constraints carry
  over); the web UI is untouched — the `log` case already renders `payload.message`.
- Tests: unit coverage for baseline selection, the report builder, and the hook's outcomes
  (changed, deduped, no-baseline, flag-off); store atomicity for report + gate row.
- Risk class: MEDIUM (state handling; offline mocks cover the behaviour). Offline suite only —
  the named-question gate for E2E legs is not engaged.
