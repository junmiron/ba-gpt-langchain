# Swimlane Actor-Source Counting

* **Author:** junmi
* **Status:** Approved (2026-11-30) — sponsor directive: finish the remaining P3 points so work continues to implementation
* **Date:** 2026-11-30
* **Scope:** P3 point 3 (`swimlane_actor_sources` has nowhere to be counted) of the 2026-11-29 deliverable defect review. Not the node→row link (point 1, approved 2026-11-30), not the readable matrix (point 2), not story generation (point 4).

---

## Overview

`_swimlane_rows` already computes the honest evidence tally for every step — how many lanes come from a stakeholder role named in section 6 (`role`), how many from the wording of the node itself (`label`), how many name no actor at all (`unnamed`) — and returns it. The tally is consumed by one code path only: the footer note inside `render_swimlane_summary`. It appears nowhere else: not in `spec_stats`, not in `metadata.json`, not in any checker. So a sponsor reading the manifest cannot see how much of the actor column is actually known, and the defect review's point 3 — "this has nowhere to be counted" — is accurate as the existing code goes.

This design makes the tally visible in the surfaces the sponsor already reads: the stats and the manifest. It deliberately adds no new lint finding, no new section, and no change to the actor column — it surfaces what the code already knows.

## The Problem

1. `metadata.json` reports counts of every other register, but not how much of the actor column is evidence. A reader of the PDF sees role/label/unnamed columns; a reader of the manifest sees counts that do not include this.
2. The two-leg evidence (C: 15 unnamed; D: 26 of 28) already came from hand-written greps — numbers outside the code's sight. The tally computed on the same rows should be the canonical count.
3. Any downstream checker that wants to gate on "too many unnamed steps" has nothing to read.

## Goals

* `spec_stats` gains `swimlane_actor_sources` — `{"role": n, "label": n, "unnamed": n}` — derived from `_swimlane_rows`, with no new passes over the diagram.
* `metadata.json` prints the new key verbatim (the manifest already prints `spec_stats` verbatim).
* A test pins the key, its values against a known fixture, and that it is additive to the existing stats dict.
* Legacy legs render unchanged apart from the new key — no schema change, no new lane, no new footer sentence.

## Non-Goals

* Not a new lint finding — the existing footer note and `swimlane_unattributed_steps` gate already carry the signal; the stats key is the missing report surface.
* Not a change to `_swimlane_rows`, the actor column, or the test at `tests/test_units.py:2229-2232` — the tally is already computed there.
* Not the node→row link (P3 point 1) — this counts how the actor is known, not which row authorised the step.

## Critical User Journeys (CUJs)

### CUJ 1: Audit a manifest

*   **Given**: The sponsor opens `metadata.json` for a delivered run.
*   **When**: They read the `swimlane_actor_sources` block alongside the existing counts.
*   **Then**: Role/label/unnamed counts are visible and match the footer's claim; a leg with 26 of 28 unnamed is visible in the manifest at a glance.

### CUJ 2: Legacy leg

*   **Given**: A stored leg with no new fields.
*   **When**: It is re-rendered.
*   **Then**: The footer and stats are additive to what it printed; nothing crashes; nothing crashes.

## Technical Plan

### Data flow

```text
_swimlane_rows(state) ──▶ (rows, unattributed, sources)
        │                    │
        │                    ├──▶ render_swimlane_summary (existing footer note — unchanged)
        │                    └──▶ spec_stats ──▶ metadata.json (new key: swimlane_actor_sources)
        └──▶ swimlane_unattributed_steps (unchanged)
```

### Components and files

1. **`src/ba_agent/spec.py`** — `spec_stats` gains `swimlane_actor_sources`: one extra read of `_swimlane_rows(state)[2]` (the tally), returned verbatim in the dict. No new pass over the diagrams, no new dependency.
2. **`tests/test_units.py`** — pin the key: a known fixture (the existing swimlane fixture) produces `{"role": 1, "label": 0, "unnamed": 2}`-shaped counts; the new key is additive to the stats dict (nothing else changes).
3. **`src/ba_agent/artifacts/qa.py` / `export.py`** — unchanged: the manifest prints `spec_stats` verbatim today, so the new key rides through with no other edit.

### Failure modes

* **No diagram** — `_swimlane_rows` returns `([], 0, {"role": 0, "label": 0, "unnamed": 0})`; the key reports zeros, not missing — that is the honest statement that the steps cannot be read.
* **Diagram with unnamed steps** — the tally is accurate and monotonic with the footer note; no new arithmetic.

## Alternatives Considered

### Alternative A: surface the tally only in the footer (rejected)

The defect review's framing is "has nowhere to be counted" — the fix is the missing report surface, not another footer sentence. The footer note exists and is unchanged.

### Alternative B: new lint warning (rejected)

A `swimlane_unnamed_steps` warning would fire on every delivered leg (C: 15 unnamed, D: 26 of 28) and add a checker to distinguish from the existing `swimlane_actors` gate for no new capability. Recorded as a deliberate non-decision: if coverage should block, it is a product call (same posture as P7's blocker gate), not a code fix.

### Alternative C: change the tuples (rejected)

`_swimlane_rows` already returns `(rows, unattributed, sources)`; the review's "2-tuples" premise is stale. No signature change.

## Non-Functional Requirements (NFRs)

* **Performance** — one tuple already computed on the render path; zero extra passes.
* **Determinism** — the counts are pure functions of the ledger and diagrams already in `state`; replay-stable.
* **Backward compatibility** — additive stats key; stored legs round-trip unchanged.

## Detailed Implementation

### Target Files to Create/Modify

#### 1. `src/ba_agent/spec.py` (Modify)

*   **Type / Scope**: Python package — stats/assembly
*   **Proposed Changes**: `spec_stats` gains `swimlane_actor_sources`; helpers unchanged.

#### 2. `tests/test_units.py` (Modify)

*   **Type / Scope**: Unit tests
*   **Proposed Changes**: pin the new key on the existing swimlane fixture; pin that the key is additive to the existing dict.

### Verification Plan

*   **Unit Tests**: the new anchor test; `pytest` (repo addopts `-m 'not live'`).
*   **E2E/Integration**: a rendered bundle's `metadata.json` carries `swimlane_actor_sources`; stored-leg re-render shows the additive key.
*   **Acceptance criteria**: every statistic the sponsor reads in the manifest is in the manifest; nothing else changes byte-for-byte.

*Drafted with EGM*
