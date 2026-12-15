# Proposal: fix-es-spec-coverage-gaps

## Why

The Goldfish results review of `fix-es-spec-language-leak` (2026-12-15;
consolidated report and resolution log copied into `evidence/` in this change,
full goldfish set under `.scratch/` until cleanup) left 10 open items plus 1
observation, no blockers. Owner decisions 2026-12-15: this change carries the
review's follow-up bundle; **IC1 lands first** (the permission-matrix no-actions
note — raw English chrome, es-reachable, unreachable by both census fixtures) as
the first commit, ahead of the owner-authorized live es confirmation leg, so the
leg's "zero fixed-English chrome literals" observable runs against the complete
inventory. The rest of the bundle waits until after the leg and is done only in
the main checkout.

## What Changes

1. **IC1 (first commit, pre-leg):** route `_role_permission_matrix`'s no-actions
   note through `ASSEMBLY_CHROME_ES` (key `roles.matrix_no_actions`) with the en
   fallback byte-identical; dedicated es + en-twin unit test.
2. **IC2:** offline test pinning the swimlane >3-dropped-ids branch (where the
   `or ""` TypeError fix landed) in both languages.
3. **D1:** make census heading matching numbering-tolerant (strip the ordinal
   prefix, as the §2 structural test does) or convert the 19 `### `-prefixed
   literals to prefix-less heading-core literals.
4. **D2:** add an en-poor-fixture sha256 twin beside the rich pin.
5. **IC3+D6:** flag English-looking AND es-synonym leftover §2/§4/§6/§10/§11
   headings in es documents; never drop (relocate-never-drop is a product
   feature).
6. **IC4:** restore italic markers in the traceability es values (data-side).
7. **Z4-tests:** the small tests the census docstring once promised (writing-path
   mirror; deep status-model notes).

Explicitly NOT in this change (owner decisions): D3 (retrieval query language —
separate future change, different risk class), D-obs1 (record-only observation),
the full AST allowlist/guard framework (YAGNI until a second leak class appears),
Z1/Z4-docstring/D4 (archive-time edits to `fix-es-spec-language-leak`, landing
there instead).

## Impact

- Affected spec: `localization` — delta ADDS the matrix no-actions note
  requirement now; extended when the bundle tasks land.
- Code: `src/ba_agent/spec.py` (IC1 routing), `src/ba_agent/i18n.py` (new es
  key); tests `tests/test_spanish_support.py`, `tests/test_es_chrome_census.py`.
- No prompt/persona changes (FROZEN). No en output changes — byte-identity
  invariant holds by construction (the `or` idiom, Decision 1 of
  `fix-es-spec-language-leak`).