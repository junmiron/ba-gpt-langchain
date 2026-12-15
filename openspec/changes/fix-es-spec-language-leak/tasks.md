# Tasks

## 1. Reproduce offline

- [ ] 1.1 Build an es-session fixture (stored es session state or a deterministic
  generator) that assembles an FSD carrying the inventoried leaks; assert a census
  detects English H3s, chrome literals, and the §2 dual set (counts > 0). Verify:
  the census test fails pre-fix with non-zero counts.

## 2. Route literals through i18n

- [ ] 2.1 Add es entries to the existing i18n dicts for the ~18 inventoried heading
  constants, section-mapping tuples (incl. `Permission Matrix` `spec.py:978` and
  `Dependencies` `spec.py:2732`), chrome literals, and fallback/marker strings;
  route the `spec.py` constants through lookups. Verify: en byte-identity tests
  green; the es census drops to zero for every routed item.
- [ ] 2.2 Keep gap marking visible: localized fallbacks still flag missing
  acceptance criteria and role evidence. Verify: a unit test asserts the localized
  fallback appears (no silent omission) in es output.

## 3. Section-2 normalization

- [ ] 3.1 Normalize model-drafted English §2 headings onto the Spanish i18n keys
  using the existing mapping (`spec.py:691-695`), merge content into the
  ledger-driven set, and report unmapped headings. Verify: a single-set test passes
  (one heading set, bullets preserved, no English/Spanish duplication).

## 4. Language-aware guidance

- [ ] 4.1 Pass the `SECTION_ES` guidance tuples into es-session drafting guidance;
  leave en guidance byte-identical. Verify: a test asserts Spanish heading names in
  es guidance and unchanged English guidance for en.

## 5. Regression

- [ ] 5.1 Run the full offline suite: `tests/test_spanish_support.py` (160 tests)
  plus the new es-chrome, §2 single-set, and en byte-identity tests; the census
  test passes with zero fixed-English literals. Verify: pytest exit 0 with pass
  counts recorded in the task evidence.

## Workflow follow-up

- `openspec validate "fix-es-spec-language-leak" --strict` green.
- Tier 2 gates (ruff, format, mypy, full offline suite, guardrails) before closing.
- Archive via the OpenSpec archive workflow after owner sign-off.
- Post-fix es live leg only on a §13 trigger (HIGH change; named question required).