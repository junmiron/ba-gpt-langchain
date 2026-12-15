# Tasks

## 1. Reproduce offline

- [ ] 1.1 Build a dense synthetic swimlane fixture (or extract the es leg's
  `process_diagram_1` IR into a test fixture) in which `place_labels` currently ships a
  label-on-label overlap; verify the overlap reproduces pre-fix (assert pairwise
  overlap count > 0).

## 2. Hardening

- [ ] 2.1 Implement the strict-first candidate search in `place_labels` (skip
  candidates overlapping placed labels, node boxes, or other edges' segments while a
  collision-free candidate exists; soft scoring as the relaxation fallback); verify
  task 1.1's fixture places zero label-on-label overlaps.
- [ ] 2.2 Expand wrappings and placement candidates within the design caps; verify the
  fixture's long label resolves via a wrapped gap and reference-diagram render times
  stay bounded (timed check on the es flow map fixture).
- [ ] 2.3 Add the relaxation report (count + labels) through the chosen diagnostics
  channel; verify a pathological-density unit input triggers the report and a
  collision-free input does not.

## 3. Regression + verification

- [ ] 3.1 Add offline tests: dense fixture zero-overlap, relaxation reported,
  determinism (same input → same spots twice); verify all pass.
- [ ] 3.2 Re-run `tests/test_swimlane_router.py` and `tests/test_bpmn_c4_kinds.py`; if
  the golden digest moves, show the owner the old/new SVGs and update the digest only
  after approval; verify the golden test state is explained in the task record.

## Workflow follow-up

- `openspec validate "fix-swimlane-label-decollision" --strict` green.
- Tier 2 gates (ruff, format, mypy, full offline suite, guardrails) before closing.
- Archive via the OpenSpec archive workflow after owner sign-off.