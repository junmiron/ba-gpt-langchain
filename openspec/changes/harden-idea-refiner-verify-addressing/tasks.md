# Tasks

## 1. C2 - content-level addressing

- [ ] 1.1 Rework `merge_gate_claims`: stamp an inferred claim with the gate turn only when an extracted confirmed claim's text matches it at high confidence (normalized `difflib.SequenceMatcher` ratio >= 0.85, the `_booking_near_duplicate` shape). Verify: a near-identical correction stamps the inferred claim and excludes it from verify; an unmatched same-field sibling stays unstamped.
- [ ] 1.2 Pin the safe direction with tests: an unaddressed sibling stays in verify; a near-identical correction is excluded; a paraphrase of an addressed claim stays in verify. Verify: new tests pass.

## 2. C3 - verify-subject retirement at re-entry

- [ ] 2.1 At the re-entry handoff, retire first-pass verify subjects whose claim the gate grounded (remove the subject whose why matches the grounded claim text). Verify: a re-entry after a gate correction drops the grounded subject.

## 3. Shared reachability test

- [ ] 3.1 One shared reachability test covers C2 + C3: notice-path handoff seeds a verify subject, a gate correction grounds its claim by content match, re-entry retires the seeded subject, and an unaddressed sibling remains. Verify: the test passes.

## 4. Integration gates

- [ ] 4.1 Statics: `ruff check src tests`, `ruff format --check src tests`, `mypy src`. Verify: clean exit codes.
- [ ] 4.2 Full offline suite once. Verify: exit code 0; counts recorded.
- [ ] 4.3 `openspec validate --all --strict` and `python scripts/check_workspace.py`. Verify: both green.

## Workflow follow-up

- RS2 must record how often a verify question repeats something the user already corrected (owner ruling, 2026-12-18).
- This change is the named follow-up for C2 and C3 of the post-impl EGM review of `harden-idea-refiner` (consolidated_review_report.md, 2026-12-18).
