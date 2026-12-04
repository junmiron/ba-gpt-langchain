# Tasks — fix the live-leg instrument defects

## 1. Config resolution is loud, not silent (LEG-F1)

- [x] 1.1 `load_config`: explicit `BA_CONFIG` that resolves to no file raises with the
  `cygpath` hint; missing default file stays tolerated.
  *Verify: `tests/test_provider_profiles.py::test_ba_config_pointing_nowhere_fails_loud`.*
- [x] 1.2 `STRATA_REQUEST_TIMEOUT_S` env mapping (LEG-F2 config gap).
  *Verify: `tests/test_provider_profiles.py::test_strata_request_timeout_is_env_overridable`.*

## 2. Gate integrity: instrument-owned degradation (LEG-F3)

- [x] 2.1 `roles/review.critique` resets a model-authored `degraded=true`; only the
  no-verdict fallback sets the flag.
  *Verify: `tests/test_role_recovery_paths.py::test_a_critic_that_declares_itself_degraded_does_not_fake_an_instrument_failure`.*

## 3. Leg-launch durability

- [x] 3.1 `scripts/e2e_lmstudio.py` logs config source + sha256[:16], `deadline_minutes`,
  provider as the first line after config load.
  *Verify: next live leg's log first lines; grep in `scratch_e2e/<leg>/leg.log`.*

## 3b. Goldfish #31 close-out (round on 01f610f)

- [x] 3b.1 Durability line prints the RESOLVED provider, not the bare CLI arg
  (`provider=<config.provider> (cli override=<args.provider>)`) — #31 F31-8.
- [x] 3b.2 Book every #31 finding (below); #31's model-free probe
  (`cache/scratch/gf31_probe_gate.py`, `gf31_probe_config.py`) is the template for the
  un-run verify clauses on 3.1 and the gate-marker clause of 2.1 (its adversarial fixture
  showed HEAD books no marker, pre-fix books the false one).

## 3c. Goldfish #32 close-out (round on 29e90e7)

- [x] 3c.1 Delta spec now matches the implemented contract (#32 F32-2/F32-3): named-config
  loudness covers explicit `load_config(path)` calls, directory/non-UTF-8/broken-YAML UX; the
  degradation requirement is "Instrument-owned fields on model verdicts" incl. the
  `Issue.source` re-stamp and coercion scenarios; a new "A final pass that never ran holds
  the gate" requirement with the disabled-pass counter-scenario.
- [x] 3c.2 F32-5: non-UTF-8 config raises "not a readable UTF-8 file".
- [x] 3c.3 F32-6: `Issue.source` is a LENIENT Literal (out-of-vocabulary values coerce to
  `critic` instead of poison-parsing the whole verdict into the degraded fallback).
  *Verify: `test_a_critic_that_declares_itself_degraded_does_not_fake_an_instrument_failure`.*
- [x] 3c.4 F32-1: the `gate_items` docstring (and FinalPassConfig) no longer promise marker
  tokens no code writes — they quote the actual prose markers booked by `_step_review` /
  `_step_final`.
- [x] 4.10 **F32-4:** `stop="no_model_lane"` now books an unconditional §14 line — "Machine
  remediation could not run: the remediation lane produced no verdict" — independent of
  whether anything else stayed unresolved at exit (the old honest-exhaustion line required
  open findings). `test_a_dead_remediation_lane_is_disclosed_even_when_lint_happens_to_be_
  green` drives a gateway whose final_pass call returns no verdict and asserts the line is
  booked AND rendered by `render_open_questions`. (Disclosure route chosen over a gate item:
  the loop runs *after* the gate clears, and parking the gate there would re-open the human
  door the machine phase must never re-open.)

## 4. Booked follow-ups (not implemented in this change)

- [x] 4.6 **F31-1 (same class as LEG-F3):** WRITTEN. `workflow._step_final` now books the gate
  item "final: pass not run — the gate proceeds with lint findings and story decisions" whenever
  `run_final_pass` returns `succeeded=False` (the flag the call site always returned and the
  workflow discarded). *Verify: `tests/test_pipeline.py::test_a_final_pass_that_never_ran_books_its_gate_item`.*
  (Historical wording below kept for the trail.) Originally: `final_pass_not_run` is promised by
  `docs/designs/2026-11-30-post-leg-defect-fixes.md:58/139/258` but no code writes it —
  `roles/final_pass.py:101-112` returns `(None, [], False)` and `workflow.py:1633` discards
  `_succeeded`; `grep not_run src/` hits only comments. Either write the marker (a failed
  final pass is currently invisible at the gate) or amend the design; instrument-owned,
  never model-authored.
- [x] 4.7 **F31-2:** CLOSED with the loud contract: ANY named config (env or explicit arg) that
  does not exist raises; only the implicit default file may be absent. Probe call sites
  (`table_pagination_control.py:45`, `swimlane_probe.py:55`, `floor_reachability.py:80`) now fail
  with the cygpath hint instead of measuring defaults. Also F31-3/4: a directory or malformed-YAML
  config raises with the file named in our own words. *Verify: `tests/test_provider_profiles.py`
  (`test_ba_config_pointing_nowhere_fails_loud` extended, `test_config_path_that_is_a_directory_or_broken_yaml_names_the_file`).*
  Originally: the explicit-path variant of LEG-F1 stays silent
  (`load_config(tmp/nowhere.yaml)` -> defaults; pinned by
  `tests/test_provider_profiles.py:68-70` as the documented default-file behaviour) and is
  live at `scripts/table_pagination_control.py:45`, `swimlane_probe.py:55`,
  `floor_reachability.py:80` — decide the contract (loud for probe callers too?) rather
  than leave the trap half-armed.
- [x] 4.8a **F31-5:** `Issue.source` is now SERVER-STAMPED — every parsed critic issue is
  re-stamped `source="critic"` in `review.critique` (the field gates ask/no-ask routing at
  `workflow.py:1363-1367`; a model can no longer borrow the linter's authority). *Verify:
  `test_a_critic_that_declares_itself_degraded_does_not_fake_an_instrument_failure` (now feeds a
  `source="lint"` forgery).* Remaining LOW open: `degraded` still appears in the model's
  json_schema (post-parse reset covers the effect; schema-exclusion is cosmetic); F31-3/4 closed
  in 4.7; the leg durability line is still `print()`-based (task 4.8b).
- [ ] 4.8b **F31-6/7 (LOW, still open):** `degraded` still sits in the model's json_schema
  (post-parse reset covers the effect; excluding it from the schema would stop inviting the
  forgery); the leg durability line is a bare `print()` (`e2e_lmstudio.py:168-169`) — fine while
  stdout is redirected, but a crash before redirection loses the record; give each leg a real
  log file. (Directory/broken-YAML UX and the `Issue.source` stamp are closed in 4.7/4.8a.)

- [x] 4.1 QA-OBS-2 phrase blindness MEASURED then fixed: per-category scan of the leg ledger
  (`scratch_e2e/census_blindness.py`) found 12/19 corpus categories called untouched despite
  >=3 evidence phrases — `Legal & Regulatory` 344 hits (gdpr/regulatory/retention/compliance),
  `Data Management` 178, `Scalability` 82 — because the NFR_TOPICS needle groups match NO
  corpus title (needle hits = 0 for all 19; only the title phrase ever counted). Fix:
  `corpus/nfr_category_needles.yaml` (curated, title-keyed) joined over title + NFR_TOPICS in
  `nfr_category_census`; a missing/broken file falls back to the old behaviour. Replay on the
  leg's stored ledger: touched 7 -> 17 (target 7); only Elasticity/Portability stay untouched
  (genuinely absent in that project). `tests/test_census_needles.py` pins evidence, the blind
  fallback, needle coverage of every corpus title, and the open-question self-cert exclusion.
- [x] 4.2 QA-OBS-2b universe drift: the "leg ran 20 titles" premise does NOT reproduce —
  `corpus/nfr_categories.yaml` is unchanged since `34a868a` (19 entries), and the leg's
  OPEN-001 line implies a 19-title universe (14 untouched + 5 touched). The dispute was
  only unresolvable because the bundle never recorded the universe. Every run now records
  `metrics["corpus"]["nfr_checklist"]` = file, present, entry count, sha256[:16] of the exact
  bytes, generation stamp (`WorkflowEngine._checklist_identity`), and the corpus test pins
  the file's `count:` header against its entries so header/entries cannot drift silently.
- [x] 4.3 OPEN-002 contradiction: `render_open_questions` replayed the booked sentence
  verbatim. `_recount_gap_line` now re-runs the RAISING predicates at render time (boundary,
  decisions, non-functional targets, functional floor, quality-untouched — plus the existing
  census/shortfall): a line whose predicate is green renders as closed, a still-true line
  re-counts its numbers. Generator and recount share named constants so wording cannot drift;
  `tests/test_gap_register_recount.py` proves the leg ordering (booked-then-approved closes)
  and pins identity (recount never alters a line the same state still reports).
- [ ] 4.5 Re-run a short live leg on this tree with `BA_CONFIG=$(cygpath -w ...)` and save
  `probe stdout + launch command + config line` into the leg root; the durability line from
  3.1 must appear in the log.
