# Tasks

## 1. Reproduce offline

- [x] 1.1 Dense fixture frozen into `tests/test_swimlane_router.py`
  (`_DENSE_LABEL`/`_DENSE_BOUNDS`/`_DENSE_BOXES`/`_DENSE_ROUTES`): es-leg label shape
  "Aprobación documento perito", 4 node boxes, 7 routes, found by the seeded-random
  search (seed 20261216, iteration 417; 66/998 scenes reproduced a pre-fix
  label-on-label overlap — this one ships pair (5,6) pre-fix). Frozen verbatim so the
  overlap shape and the post-fix guarantee live in the same fixture.
  Owner instruction 2026-12-16 (follow-up): seeded scene searches are capped at
  30 minutes; if a search finds nothing, the fixture falls back to the real
  12-node/23-edge screen-flow diagram. For any synthetic scene the test asserts
  zero overlaps at the labels' first-choice (chosen) spots, a fixed cap on the
  relaxed count (`_DENSE_MAX_RELAXED`), and logs the relaxed count. The completed
  search finished inside any such cap (998 scenes tried, 4 winners) and the
  frozen scene satisfies all three requirements (0 relaxed, 0 overlaps in all
  three classes).

## 2. Hardening

- [x] 2.1 Strict-first candidate search implemented in `place_labels`:
  `_strict_blockers` hard-checks label/node/line kinds (own edge exempt); soft scoring
  (node 1000 / taken 800 / segment 120 / near-other-arrow 40) is retained only as the
  relaxation fallback. The frozen fixture places zero label-on-label overlaps, zero
  node-box hits and zero foreign-line hits (test suite 9/9).
- [x] 2.2 Wrappings expanded to pairs[:3] + triples[:2] (<=6) and fractions to
  0.5/0.3/0.7/0.15/0.85/0.4/0.6/0.25; the fixture's long label resolves via a wrapped
  gap (edge e5 -> 3 lines, no relaxation). Timing (`.scratch/tmp/timing_probe.py`,
  project venv py3.12.11, 3 runs each): screen-flow es (10 edges) 358/355/356 ms per
  render; golden process fixture 338/328/350 ms; dense-scene `place_labels` 3.7 ms
  per call — bounded, neato subprocess dominates.
- [x] 2.3 Relaxation report: `LabelPlacement.relaxed` (count + labels) is the
  diagnostics channel; the pathological-density input triggers it and the
  collision-free inputs report `relaxed == ()` — both pinned by tests.

## 3. Regression + verification

- [x] 3.1 Five new offline tests (strict-first placement, relaxation trigger +
  silence, determinism x2, wide-spot control); `tests/test_swimlane_router.py` 9/9
  passed.
- [x] 3.2 Golden digest MOVED and owner-approved (follow-up 2026-12-16): old
  `3f8537597f0dd12fb2b03797d796df295b0f602fc5c29c7ad1ee3a3619df22be` -> new
  `e3048243ff016827d96dd3c7254feca8cb81e53f94182ef76c33b079fbfa0c96`; exactly one
  changed line (L19: edge-2 label "missing", x 202.36 -> 207.96); both SVGs 5,989 B /
  66 lines. Owner follow-up 2026-12-16: digest APPROVED for the reviewed pair,
  conditional on cross-version evidence. Matrix on the installed Graphviz 16.1.3
  (`C:\Program Files\Graphviz`, digest_matrix_probe.py): pre-fix code renders
  3f8537597f0d... == recorded pin (16.1.0 provenance, byte-identical per
  VALIDATED_GRAPHVIZ_VERSIONS); post-fix code renders e3048243ff01... ==
  reviewed digest. Pin updated; byte-hash test PASSES on Graphviz 16.1.3 (2/2 with
  the skip guard); no other golden file touched. Graphviz 16.1.0 is NOT installed on
  this machine — its cells could not be rendered or test-run locally; flagged to the
  owner 2026-12-16, resolved option (a): the 16.1.3 matrix (pin digest reproduces
  byte-identically on 16.1.3) plus the recorded VALIDATED_GRAPHVIZ_VERSIONS identity
  accepted as the cross-version evidence; no local 16.1.0 run. Full suite after the
  pin update: 1455 passed / 1 deselected
  (368.06 s, project venv py3.12.11, addopts `-m 'not live'`); statics clean
  (ruff check + format --check 226 files, mypy src 57 files Success).

## Workflow follow-up

- `openspec validate "fix-swimlane-label-decollision" --strict` green.
- Tier 2 gates (ruff, format, mypy, full offline suite, guardrails) before closing.
- Archive via the OpenSpec archive workflow after owner sign-off.