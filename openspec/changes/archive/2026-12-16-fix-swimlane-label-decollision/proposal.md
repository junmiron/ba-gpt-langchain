# Proposal: fix-swimlane-label-decollision

## Why

Live es leg `leg_es_spanish_20261215` (launched tree `61c16fd`) confirmed the swimlane
router keeps edges out of node boxes, but the shipped `process_diagram_1` still carries
one label-on-label overlap ("Expediente en EN_AJUSTE o COBERTURA" over a second label,
centre) plus labels tight against lines and arrowheads. `place_labels` avoids placed
labels only through a soft penalty (800 per overlap) and tries at most four wrappings
per label, so dense regions still ship overlaps. Entry `6c50e2c` claimed to fix "label
collisions"; the owner filed this follow-up (decision B1, 2026-12-15) to make the
guarantee real.

## What Changes

- Harden `place_labels`: strict-first candidate search — skip any candidate that
  overlaps an already-placed label, a node box, or another edge's route segment while
  a collision-free candidate exists on the label's route.
- Bounded expansion of wrapping and placement candidates (more wrappings for long
  labels, more route fractions/offsets) so dense regions have clear gaps to take.
- Relaxation (no collision-free candidate) is reported through the render diagnostics
  instead of shipping silently.
- Offline regression tests: a dense fixture with zero label-on-label overlaps, a
  relaxation-reporting test, and a determinism test (same input, same spots).
- No change to edge-routing geometry (the router's core guarantee already held live).
  The golden byte-hash digest changes only behind the established owner-approval gate
  (old/new SVG comparison before any digest update).

## Capabilities

- **New Capabilities**: none.
- **Modified Capabilities**: `deliverable-rendering` — one ADDED requirement,
  "Swimlane edge labels never overlap each other". It refines the label clause of the
  ADDED requirement in the active change `fix-swimlane-routing` ("Swimlane edges route
  around node boxes with clear labels"); deliberately no MODIFIED stacking on the same
  requirement before that change archives.

## Impact

- `src/ba_agent/swimlane_router.py` (`place_labels`, `_wrappings`), possibly
  `src/ba_agent/graphviz_swimlane.py` (candidate wiring, diagnostics channel).
- `tests/test_swimlane_router.py` (new tests); `tests/test_bpmn_c4_kinds.py` golden
  digest only if rendering moves, behind the owner gate.
- No prompt/persona surface (FROZEN untouched); no API or config changes; no model
  calls; no dependency changes.