# Design

## Context

See proposal.md — Why. Current state of `place_labels` (`src/ba_agent/swimlane_router.py`):
candidate spots are scored with soft penalties (node box 1000/overlap, already-placed
label 800/overlap, any route segment 120/overlap, another arrow's segment 40/overlap
plus a `near`-box variant), up to four wrappings per label (single line + the two best
word-pairs + the best triple by longest part), five route fractions (0.5/0.3/0.7/0.15/
0.85), and one centre per side of the segment. The docstring's own guarantee is "clear
of nodes and other labels **where possible**" — a soft one. Live evidence (leg
`leg_es_spanish_20261215`, `process_diagram_1`, review_shots/): one label-on-label
overlap in the dense centre plus labels tight against lines and arrowheads. Constraints:
byte-determinism (golden tests pin SVG digests), bounded runtime (the es flow map
carries 129 text elements), and an existing diagnostics surface for the relaxation
report.

## Goals / Non-Goals

**Goals:**
- A collision-free placement whenever one exists on the label's route (hard, testable).
- Honest relaxation: when no collision-free candidate exists, the fallback is reported.
- Bounded runtime and unchanged determinism.

**Non-Goals:**
- Edge-routing geometry (the router's core guarantee already held live).
- Node-label wrapping/mid-word clipping, the "+ verificación agrupada" repetition
  artifact, C4 container-diagram defects, and the pdf_qa band_cut warning — separate
  findings from the same leg, out of scope here.

## Decisions

1. **Strict-first two-pass search instead of raising penalty weights.** Pass 1 skips
   any candidate overlapping a placed label, a node box, or another edge's segments;
   pass 2 (only if pass 1 found nothing) keeps the current soft scoring. Rationale: a
   boolean contract plus an honest fallback beats an unbounded tuning knob — raising
   the 800 weight stays soft and can push labels out of bounds or onto worse spots.
   Alternatives considered: penalty retuning (rejected), per-label re-placement loops
   (rejected — order-dependent, complicates determinism).
2. **Bounded candidate expansion.** Extend `_wrappings` beyond the fixed 2 pairs + 1
   triple (balanced top-N by part lengths) and add a few route fractions/nudges; caps
   near six wrappings and eight fractions per label keep the worst case bounded
   (~2x current candidate count). Rationale: the dense-centre overlap involves a long
   five-word label whose wrappings may not fit any gap; more bounded options give the
   strict pass somewhere to go. Alternatives considered: full triple enumeration
   (rejected — combinatorial on long labels), renderer-side font metrics changes
   (rejected — out of scope).
3. **Relaxation report through the existing diagnostics surface.** The renderer already
   collects geometry findings; the relaxed-placement count/labels ride that channel
   (or a pdf_qa-style warning if that proves cleaner). The requirement fixes the
   behavior ("report the relaxation"), not the channel — deferred to implementation
   after reading the surface (Open Question below).
4. **Determinism preserved.** Fixed enumeration order, no randomness; identical inputs
   produce identical spots (golden byte-identity requirement).
5. **Golden digest gate.** Any label-position change moves SVG bytes →
   `tests/test_bpmn_c4_kinds.py` digest fails → show the owner the old/new SVGs and
   update the digest only after approval (established 2026-12-15 rule).

## Risks / Trade-offs

- [Runtime growth from candidate expansion] → caps from Decision 2 + a timing check on
  the reference diagrams in the task list.
- [Golden digest churn whenever labels move] → owner gate + vision review before any
  digest update.
- [Pathological density still overlaps under relaxation] → reported finding (Decision
  3); the guarantee is explicitly "whenever a collision-free candidate exists".
- [Strict pass could push a label far from its own edge, weakening edge-label
  association] → scoring still weighs proximity/travelled distance among the remaining
  candidates; the strict pass only removes collisions, it does not reorder priorities.

## Migration Plan

Not applicable — no deployment surface. Rollback = revert the implementation commit.

## Open Questions

- Relaxation report channel: extend the existing renderer diagnostics vs. a
  pdf_qa-style warning. Deferrable to implementation without changing the spec, the
  approach, or the task breakdown.