# Tasks

## 1. Reproduce offline

- [x] 1.1 Build an es-session fixture (stored es session state or a deterministic
  generator) that assembles an FSD carrying the inventoried leaks; assert a census
  detects English H3s, chrome literals, and the §2 dual set (counts > 0). Verify:
  the census test fails pre-fix with non-zero counts.
  - Evidence (2026-12-15): `tests/test_es_chrome_census.py` (fixture frozen in-file).
    `uv run pytest tests/test_es_chrome_census.py` pre-fix: 3 failed / 1 passed —
    rich census 31 literal classes + persona compound ×3; poor (gap-fallback) census
    14 classes; §2 dual set = 5 English canonical headings + 1 Spanish leftover.
    en twin byte-identity baseline recorded: sha256
    `9b3bc706b345213d7a97ba06ff501533671dc72216bd538516a906aca4a81a68` (string bytes).

## 2. Route literals through i18n

- [x] 2.1 Add es entries to the existing i18n dicts for the ~18 inventoried heading
  constants, section-mapping tuples (incl. `Permission Matrix` `spec.py:978` and
  `Dependencies` `spec.py:2732`), chrome literals, and fallback/marker strings;
  route the `spec.py` constants through lookups. Verify: en byte-identity tests
  green; the es census drops to zero for every routed item.
  - Evidence (2026-12-15): `ASSEMBLY_CHROME_ES` (~100 keys, i18n.py) + `_es_text`
    helper (spec.py); ~50 emission sites routed (§2–§14 + appendices: headings,
    lifecycle markers, gap notes, table labels, provenance suffixes, KPI/integration
    chrome, `MISSING_ACCEPTANCE`, `roles.matrix_heading`,
    `integrations.dependencies_heading`). Key-coverage audit: every literal `_es_text`
    key and dynamic family (scope.*, boundary.*, kpi titles) exists in the dict.
    `pytest tests/test_es_chrome_census.py`: es rich census 0 hits (pre-fix: 31
    classes + persona pattern), es poor 0 (pre-fix: 14), en twin byte-identical
    (`9b3bc706…` held). Full offline suite 1434 passed.
- [x] 2.2 Keep gap marking visible: localized fallbacks still flag missing
  acceptance criteria and role evidence. Verify: a unit test asserts the localized
  fallback appears (no silent omission) in es output.
  - Evidence (2026-12-15): `test_es_gap_fallbacks_appear_localized` (census file) —
    9 probe-verified es fragments asserted present in the frozen fixtures (missing
    acceptance, no-standalone-stories note, role-without-story, role-without-evidence,
    dependencies/assumptions/constraints/risks gap notes, terminal marker). Lint
    `uc_acceptance_uncaptured` accepts the es marker spelling (`missing_markers`
    tuple) so gap marking keeps firing in es documents instead of silently passing.

## 3. Section-2 normalization

- [x] 3.1 Normalize model-drafted English §2 headings onto the Spanish i18n keys
  using the existing mapping (`spec.py:691-695`), merge content into the
  ledger-driven set, and report unmapped headings. Verify: a single-set test passes
  (one heading set, bullets preserved, no English/Spanish duplication).
  - Evidence (2026-12-15): es heading spellings joined `_SECTION2_MATCH`,
    `_SECTION6_MATCH`, `_SECTION10_MATCH` + the integration-summary/dependencies
    heading regexes; an es session folding a second drafted block that claims a
    canonical bucket merges it into that bucket instead of shipping it beside the
    Spanish set (en keeps first-wins byte-identically).
    `test_es_scope_has_a_single_spanish_heading_set`: exactly the 5 canonical es
    headings, no duplication (the fixture drafts `### Dentro del Alcance` to exercise
    the fold). Unmapped headings keep the relocate-never-drop path — visible in the
    document under their own heading, never dropped.

## 4. Language-aware guidance

- [x] 4.1 Pass the `SECTION_ES` guidance tuples into es-session drafting guidance;
  leave en guidance byte-identical. Verify: a test asserts Spanish heading names in
  es guidance and unchanged English guidance for en.
  - Evidence (2026-12-15): `write_section` (roles/writing.py) now gates the SECTION_ES
    override on `state.language == "es"` (design D5, state-derived language) —
    previously the es override reached en drafting prompts too; en sessions keep the
    template's English title/guidance byte-identically. `write_use_cases` fallback
    heading localized (`uc.fallback_heading`).
    `test_es_drafting_prompt_carries_the_spanish_spec_and_en_keeps_the_template`
    (test_spanish_support.py): es prompt carries the es title+guidance (guidance names
    "Dentro del Alcance"); en prompt carries the template title+guidance and neither
    es string.

## 5. Regression

- [x] 5.1 Run the full offline suite: `tests/test_spanish_support.py` (160 tests)
  plus the new es-chrome, §2 single-set, and en byte-identity tests; the census
  test passes with zero fixed-English literals. Verify: pytest exit 0 with pass
  counts recorded in the task evidence.
  - Evidence (2026-12-15, re-run after the final edit): `uv run pytest -q` →
    1434 passed, 0 failed, 1 deselected (exit 0, 371.5s) — includes
    test_spanish_support.py (+1 guidance-routing test), the 5 census tests, and the
    en byte-identity twin. Statics: ruff check ✓, ruff format --check ✓ (180 files),
    mypy src ✓ (57 files; one `str | None` concatenation in the swimlane es branch
    fixed). `openspec validate --all --strict` → 18/18. `check_workspace.py` →
    0 errors / 1 known warning (agents-md-size). Class: HIGH (drafting-prompt
    routing + assembly chrome); ledger entry appended in the follow-up docs commit
    citing this fix's SHA. A post-fix es live leg needs its own named question and
    an owner trigger (§13) — never launched from this task list.

## Workflow follow-up

- `openspec validate "fix-es-spec-language-leak" --strict` green.
- Tier 2 gates (ruff, format, mypy, full offline suite, guardrails) before closing.
- Archive via the OpenSpec archive workflow after owner sign-off.
- Post-fix es live leg only on a §13 trigger (HIGH change; named question required).