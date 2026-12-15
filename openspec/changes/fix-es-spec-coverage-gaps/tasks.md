# Tasks: fix-es-spec-coverage-gaps

Provenance: Goldfish results review 2026-12-15 of `fix-es-spec-language-leak`
(`evidence/consolidated_review_report.md` and `evidence/resolution-log.md` in this
change; clusters Z1/IC1/IC2/IC3/D1/D2/D4/D6/IC4/Z4). Owner
decisions 2026-12-15: IC1 first (pre-leg); bundle after the leg; main checkout
only. Class of the IC1 commit: MEDIUM (es chrome routing, offline-covered; live
reachability observable in the authorized leg).

## 1. IC1 — permission-matrix no-actions note routing (FIRST commit, pre-leg)

- [x] 1.1 Add `roles.matrix_no_actions` to `ASSEMBLY_CHROME_ES` (es value keeps
  the italic markers and the `TBD:` prefix per the established es chrome pattern;
  "aprobación" is the established sign-off translation).
- [x] 1.2 Route the no-actions branch in `_role_permission_matrix` (spec.py:1120)
  through `_es_text(lang, "roles.matrix_no_actions")` with the en fallback
  byte-identical (`or` idiom).
- [x] 1.3 Dedicated test `test_es_matrix_no_actions_note_localized_with_en_twin`
  in `tests/test_spanish_support.py` — the census fixtures cannot reach the
  branch, so it is a direct unit call: es note localized, en twin byte-identical
  to the pre-routing literal.
- [x] 1.4 Evidence (2026-12-15): targeted run 6 passed (new test + census 5,
  0.37 s); full offline suite 1435 passed / 0 failed / 1 deselected (398.63 s);
  ruff check ✓; mypy 57 files ✓; ruff format --check: all edited files clean
  (the single flagged file is a pre-existing violation in an archived
  design.md — edit-frozen per AGENTS §1.3); `openspec validate --all --strict`
  19/19; check_workspace 0 errors / 1 warning (agents-md-size 18,559 — the
  brief's original C8 figure; S1 retracted, see the review's v3 addendum).

## 2. Bundle (AFTER the live leg, main checkout only)

- [ ] 2.1 IC2 — swimlane >3-dropped-ids branch test (en + es, ≥4 dropped ids).
- [ ] 2.2 D1 — numbering-tolerant census heading matching (strip the ordinal
  prefix as census :321-322 does) or prefix-less heading-core literals for the
  19 `### ` entries.
- [ ] 2.3 D2 — en-poor-fixture sha256 twin beside the rich pin.
- [ ] 2.4 IC3+D6 — flag English-looking and es-synonym leftover headings in es
  documents (§2/§4/§6/§10/§11); never drop.
  Live evidence (leg `leg_es_confirm_20261215`, 2026-12-15): the model-drafted
  role name "Repositorio corporativo de datos y table" shipped in the es
  document as §5.12 plus its role-persona twin — an English leftover inside a
  drafted name while the census inventory itself stayed at 0 hits. Flags,
  never drops.
- [ ] 2.5 IC4 — italic markers in the traceability es values (data-side fix +
  positive es assertion).
- [ ] 2.6 Z4-tests — writing-path fallback mirror test + deep status-model note
  unit tests (the coverage the census docstring once claimed).

## 3. Verification & close

- [ ] 3.1 Tier 2 after the last edit (lint, types, full suite, guardrails,
  `openspec validate`) + the `docs/e2e_pending.md` ledger entry for this change.