# Tasks: fix-es-spec-coverage-gaps

Provenance: Goldfish results review 2026-12-15 of `fix-es-spec-language-leak`
(`evidence/consolidated_review_report.md` and `evidence/resolution-log.md` in this
change; clusters Z1/IC1/IC2/IC3/D1/D2/D4/D6/IC4/Z4). Owner
decisions 2026-12-15: IC1 first (pre-leg); bundle after the leg; main checkout
only. Class of the IC1 commit: MEDIUM (es chrome routing, offline-covered; live
reachability observable in the authorized leg).

Additions 2026-12-16 (probe finding, owner asleep + "use defaults"): task 2.7
(§10.2 unstated-rhythm chrome routing) and task 2.8 (D5 docstring correction).
The bundle was implemented in the main checkout during the running
confirmation leg `leg_es_reconfirm_20261216` — offline work during a run is
allowed by the runbook; the leg tree stayed untouched. Task 2.9 was added
after that leg PASSED (2026-12-16): its shipped es spec carried live evidence
of the leak — 24 "TBD — see evidence: ambiguous" trace cells in §10.1.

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

## 2. Bundle (main checkout only; implemented 2026-12-16 during the confirmation leg)

- [x] 2.1 IC2 — swimlane >3-dropped-ids branch test (en + es, ≥4 dropped ids).
  Evidence: `test_swimlane_dropped_ids_surplus_branch_localized_with_en_twin` —
  4 dangling step_refs; en "(FR-901, FR-902, FR-903, +1 more)", es mirrors
  through `swimlane.more_suffix` ("+1 más"); the verified-link footer sentence
  pinned in both languages.
- [x] 2.2 D1 — numbering-tolerant census heading matching. Evidence:
  `_chrome_hits` now strips the ordinal prefix (`^### \d+(\.\d+)*\.?\s+` →
  `### `) exactly like the §2 structural check, so numbered leftovers cannot
  read as misses.
- [x] 2.3 D2 — en-poor-fixture sha256 twin beside the rich pin. Evidence:
  `EN_POOR_BASELINE_SHA256 = 1602f737…` (recorded 2026-12-16 under the freeze)
  + `test_en_poor_assembly_is_byte_identical`. The freeze (`PIN_REFERENCE_DATE`
  = 2026-12-15, `frozen_clock` fixture) also fixed the rich pin's calendar
  drift: the 2026-12-16 rollover failed it on nothing but the title-page date.
- [x] 2.4 IC3+D6 — flag English-looking and es-synonym leftover headings in es
  documents (§2/§4/§6/§10/§11); never drop.
  Live evidence (leg `leg_es_confirm_20261215`, 2026-12-15): the model-drafted
  role name "Repositorio corporativo de datos y table" shipped in the es
  document as §5.12 plus its role-persona twin — an English leftover inside a
  drafted name while the census inventory itself stayed at 0 hits. Flags,
  never drops.
  Evidence: `_es_leftover_heading_findings` (spec.py) — es-only, one warning
  finding per section, ordinal-stripped cores, exact-fold es synonyms
  (alcance/exclusiones/indicadores/metricas) + a narrow English spine
  vocabulary; `question_for_user` in Spanish. Test:
  `test_es_leftover_headings_flagged_never_dropped` (content ships, finding
  names both headings, en twin raises nothing).
  Correction 2026-12-16 (leg `leg_es_reconfirm_20261216` post-run forensics):
  the `personas?` token was dropped from `_ENGLISH_LEFTOVER_RE` — Spanish
  «Persona(s)» is a legitimate heading component (the es canonical persona
  heading is «### <Rol> — Persona»); the leg's shipped spec carried 11 such
  headings and the token false-positived on them. Guard added to the test
  (es-shaped «Personas involucradas» in §4 ships, raises nothing).
- [x] 2.5 IC4 — italic markers in the traceability es values (data-side fix +
  positive es assertion). Evidence: `traceability.none` →
  "_No se capturaron requisitos._";
  `test_es_traceability_none_note_keeps_italic_markers` pins both twins.
- [x] 2.6 Z4-tests — writing-path fallback mirror test + deep status-model note
  unit tests (the coverage the census docstring once claimed). Evidence:
  `test_writing_fallback_heading_mirrors_language` (es "### Casos de Uso" /
  en "### Use Cases", drafted body under either) +
  `test_es_status_model_notes_localized_with_en_twin` (canonical recorded note
  + flowchart-proposed flags note, both languages). Census docstring updated
  to point at the new tests.
- [x] 2.7 (added 2026-12-16) §10.2 unstated-rhythm chrome routing. Probe
  finding: the es document shipped the raw English "Cadence not stated" group
  label and the all-uncadenced note ("…without a review rhythm… will not be
  looked at") — both unrouted, and the census inventories neither, so its
  es-rich test passed over the leak. Evidence: `kpi.cadence_not_stated_label`
  + `kpi.unstated_rhythm` in `ASSEMBLY_CHROME_ES`; the group label renders
  through the en-literal-fallback idiom (the `_UNSTATED_CADENCE` key stays as
  the join key); census literals + gap fragments +
  `test_es_kpi_unstated_rhythm_localized_with_en_twin` (es positive, en
  byte-identical). RED confirmed pre-routing (census 2 failed / 4 passed),
  GREEN post-routing (6/6).
- [x] 2.8 (added 2026-12-16) D5 — `_es_text` docstring correction: the
  byte-identity claim is about emission, not every read (the lint marker tuple
  consults the dict unconditionally to feed MATCHING; it never emits).
- [x] 2.9 (added 2026-12-16, post-leg) §10.1 metric-trace cell routing.
  Live evidence (leg `leg_es_reconfirm_20261216`, PASS, 2026-12-16): the
  shipped es spec carried 24 "TBD — see evidence: ambiguous — …" cells —
  `_metric_trace_for` returned raw English chrome for all three
  evidence-bearing branches (no-words, no-match, ambiguous); the "Traces to"
  header was already es-routed, the cell bodies were not. Evidence:
  `kpi.trace_no_words` / `kpi.trace_no_match` / `kpi.trace_ambiguous` in
  `ASSEMBLY_CHROME_ES`; all three returns routed through the en-literal
  fallback idiom (the resolved branch returns a ledger id — language-neutral
  by construction). Census: "TBD — see evidence" literal added (the rich
  fixture reaches the no-match branch — RED confirmed pre-routing: census 2
  failed / 4 passed) + gap fragment. Test:
  `test_es_kpi_trace_cells_localized_with_en_twin` (all four branches, es/en
  twins; GREEN post-routing: census 6/6 + 175 targeted passed).

## 3. Verification & close

- [x] 3.1 Tier 2 after the last edit (lint, types, full suite, guardrails,
  `openspec validate`) + the `docs/e2e_pending.md` ledger entry for this change.
  Evidence (2026-12-16): full offline suite **1448 passed / 0 failed / 1
  deselected (live)** at `0bd748c` (368 s; 1435 at `311eeb0` + 13 new tests:
  5 preflight-gate + 6 bundle twins + 1 census pin + 1 trace twin); ruff check
  + ruff format --check + mypy src clean (57 files); `openspec validate --all
  --strict` 20/20; `scripts/check_workspace.py` 0 errors / 1 warning
  (agents-md-size). Ledger: bundle row `3e8c70c`+`2ce4af5` MEDIUM added to
  `docs/e2e_pending.md` (live confirmation waits for a §13-triggered leg; the
  2.9 trace-cell leak was found live by `leg_es_reconfirm_20261216` and fixed
  post-leg).