# Tasks

Commit order (AGENTS.md §13 + the repo's authoring convention): the artifacts commit first
(`chore(openspec): change artifacts for add-mode2-final-gate-advisory`), then code commits per
the groups below, then the `docs/e2e_pending.md` row citing the code commit SHA(s). Risk class
MEDIUM (state handling; offline mocks cover the behaviour). Offline suite only — the
named-question gate for E2E legs is not engaged.

Knob-order note: `tests/test_config_audit.py::test_no_config_field_is_dead` fails on a config
field nothing reads, so 1.1 (the flag) and 3.1 (the hook that reads it) must land in the SAME
commit — landing the flag alone would break the suite.

## 1. Config flag (design D4)

- [x] 1.1 Add `mode2_final_gate: bool = False` to `ConsistencyCheckConfig` (config.py:266-267)
  and extend the class docstring's mode note (the "Mode 1/2/4 flags" sentence — Mode 2 lands
  here). Verification: new `tests/test_consistency_mode2.py` asserts the default is off and the
  flag reads from the loaded config (lands with 3.1 per the knob-order note).

## 2. Consistency helpers (design D2, D6)

- [x] 2.1 Stored-only baseline selection in `consistency.py`: the latest prior `stored` row,
  with NO shipped-family fallback (`select_baseline_row`'s fallback returns deliver/post_edit
  rows — cross-lineage, refused by the lineage rule). Verification: unit tests — the latest
  stored row wins over older ones; an empty stored family yields None even when deliver/post_edit
  rows exist. Scenario coverage: "Assembled is never compared to shipped" (selection side).
- [x] 2.2 Generalize the report builder for mode `final_gate` (Mode 3 builder shape; the
  deterministic producers run where their gate-time input exists; cover-page normalization;
  canonical `report_id` includes the mode; `target_seq` computed under the session lock).
  Verification: unit tests — the mode value is `final_gate`; an unchanged triple recomputes to
  the same report_id (insert-or-ignore); a None baseline yields no report (the signal path, D2).
  Scenario coverage: "Content changed since the last recorded assembled state" (diff side) plus
  the cross-day cover-date case.

## 3. Workflow hook (design D1, D3, D5)

- [x] 3.1 Hook at `workflow.py:1917-1918` (flag gate = `enabled` AND `mode2_final_gate`; lands
  with 1.1): `gate_row` None -> no-change signal; a written row with a baseline -> the advisory
  `report_row` rides the same `save_state_and_version` call; no baseline -> no-baseline signal.
  Verification: unit tests for the four outcomes (changed / deduped / no-baseline / flag-off
  byte-identical with no computation and no store) plus the advisory never touching
  `state.awaiting` / `state.status`. Scenario coverage: "A byte-identical gate emits a no-change
  notice", "The first gate round emits a no-baseline notice", "The flag off preserves current
  behavior", "An advisory never blocks approval".
- [x] 3.2 Signal discriminators pinned: `consistency_gate_no_change` and
  `consistency_gate_no_baseline` on the registered `log` event with `payload.message` (D5 — the
  slice-1 `_emit_dedupe_signal` pattern). Verification: unit tests assert EventType.LOG + the
  discriminator + message presence; the `tests/test_stream_event_types.py` guard passes (no
  STREAM_EVENT_TYPES change).
- [x] 3.3 Store atomicity + event-summary test: the advisory report row and the gate row commit
  in one transaction (mirror the Mode 3 store-test pattern); the gate row's `version` event
  carries the additive consistency summary. Verification: pytest shard green. Scenario coverage:
  "Report and gate row commit together", "The advisory is observable on the version event".

## 4. Documentation correction (design D3)

- [x] 4.1 Correct the `schemas.py:1585` docstring line ("stays ``None`` for unsaved evidence
  (Mode 2)") to describe the persisted gate advisory; the decision, its competing hint, and the
  revert path are recorded in design.md D3. Verification: grep shows the old wording gone;
  `scripts/doc_link_check.py` passes.

## 5. Integration gate

- [x] 5.1 Full offline suite + `ruff check .` + `ruff format --check .` + `mypy src` + the
  config audit + the doc gates. Verification: 1059+ passed, statics clean,
  `test_no_config_field_is_dead` green with the new flag read by the hook.

## Workflow follow-up

- The `docs/e2e_pending.md` row cites the code commit SHA(s) (pending count 18 -> 19).
- Archive after the review requirements are satisfied: `openspec archive
  add-mode2-final-gate-advisory --yes`; confirm the promoted `consistency-review` spec carries
  the four new requirements and `openspec validate --specs --all --strict` passes; commit the
  promoted specs + archived tree as `chore(openspec):` in the same action chain.
