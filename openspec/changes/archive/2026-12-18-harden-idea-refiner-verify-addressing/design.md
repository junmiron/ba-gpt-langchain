# Design

## Context

See proposal.md - Why. Post-implementation EGM review (2026-12-18), findings C2 and C3 of `consolidated_review_report.md`. Current code: `merge_gate_claims` stamps every same-field inferred claim; `build_handoff_block` excludes gate-stamped inferred claims from verify; `_refine_handoff` reconciles subjects by `(name, why)` and never retires a first-pass subject.

## Goals / Non-Goals

**Goals:**

- Address an inferred claim only on a high-confidence content match; ambiguity resolves toward re-probing.
- Retire a first-pass verify subject at the re-entry handoff when its claim is gate-grounded.
- One shared reachability test covers C2 + C3.

**Non-Goals:**

- No threshold loosening for paraphrases.
- No changes to the prompt surface, config, or web panel.

## Decisions

1. **Content match = normalized SequenceMatcher >= 0.85** - reuse the shape of `workflow._booking_near_duplicate` (whitespace-collapsed, lower-cased `difflib.SequenceMatcher(None, norm_a, norm_b).ratio() >= 0.85`). High-confidence only: a paraphrase below the threshold keeps the inferred claim unaddressed (verify stays the safe direction).
2. **Ambiguity resolves toward re-probing** - the stamp lands only on inferred claims whose text matches at high confidence; an unmatched sibling is never stamped. Do not lower the threshold to catch paraphrases: a false stamp silently loses a verify probe, while a missed match only repeats a question during RS2 (the measurement records how often).
3. **Retirement** - on re-entry, a verify subject whose `why` matches a grounded claim's text is removed from `state.subjects`; the existing `(name, why)` reconcile still prevents duplicate appends.

## Risks / Trade-offs

- [A paraphrase below threshold stays in verify] -> by design (the safe direction); RS2 records how often a verify question repeats something the user already corrected.
- [Similarity match misses a re-phrasing] -> degrades to "unaddressed stays in verify", the intended safe direction; never a silent drop.
