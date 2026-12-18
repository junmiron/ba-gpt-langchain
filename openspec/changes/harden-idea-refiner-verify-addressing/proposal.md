# Proposal

## Why

The post-implementation EGM review of `harden-idea-refiner` (2026-12-18) found two gaps in the verify channel that the owner ruled belong in one follow-up change. C2: `merge_gate_claims` stamps the gate turn onto every inferred claim whose field matches a grounded field, so the verify channel drops an ungrounded sibling inferred claim the user never addressed — the ratified clause "unaddressed inferred claims still seed verify" survives fully only under content-level pairing; the owner ruled option (b), conservative. C3: a notice-path handoff seeds verify subjects before the gate, and a later gate correction never retires them.

## What Changes

- **C2 - content-level addressing (owner ruling, option b conservative)**: stamp an inferred claim as addressed only on a high-confidence content match — a normalized `difflib.SequenceMatcher` ratio at or above 0.85 (the shape of `_booking_near_duplicate`). Ambiguity resolves toward re-probing: do not loosen the threshold to catch paraphrases; an unmatched claim stays unaddressed and keeps seeding verify.
- **C2 tests (safe direction pinned)**: an unaddressed sibling stays in verify; a near-identical correction is excluded; a paraphrase of an addressed claim stays in verify.
- **C3 - verify-subject retirement**: at the re-entry handoff, a first-pass verify subject whose claim the gate grounded is retired from the subject channel.
- **Shared reachability test**: one test covers C2 and C3 together on the notice -> refine-anyway -> gate-correction path.
- **RS2 measurement**: RS2 records how often a verify question repeats something the user already corrected.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `idea-refiner-dialogue`: the hypothesis-gate addressing rule becomes content-level (high-confidence match; ambiguity resolves toward re-probing); a gate-grounded verify subject is retired at the re-entry handoff.

## Impact

- Code: `src/ba_agent/idea_refiner.py` (`merge_gate_claims` addressing stamp; `build_handoff_block` verify filter), `src/ba_agent/workflow.py` (`_refine_handoff` subject reconciliation/retirement).
- Tests: `tests/test_idea_refiner_flow.py`, `tests/test_idea_refiner_workflow.py`.
- No prompt or config changes; refiner default stays off.
