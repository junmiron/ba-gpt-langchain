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

## 4. Booked follow-ups (not implemented in this change)

- [ ] 4.6 **F31-1 (same class as LEG-F3):** `final_pass_not_run` is promised by
  `docs/designs/2026-11-30-post-leg-defect-fixes.md:58/139/258` but no code writes it —
  `roles/final_pass.py:101-112` returns `(None, [], False)` and `workflow.py:1633` discards
  `_succeeded`; `grep not_run src/` hits only comments. Either write the marker (a failed
  final pass is currently invisible at the gate) or amend the design; instrument-owned,
  never model-authored.
- [ ] 4.7 **F31-2:** the explicit-path variant of LEG-F1 stays silent
  (`load_config(tmp/nowhere.yaml)` -> defaults; pinned by
  `tests/test_provider_profiles.py:68-70` as the documented default-file behaviour) and is
  live at `scripts/table_pagination_control.py:45`, `swimlane_probe.py:55`,
  `floor_reachability.py:80` — decide the contract (loud for probe callers too?) rather
  than leave the trap half-armed.
- [ ] 4.8 **F31-3..7 (LOW):** `BA_CONFIG` pointing at a directory raises raw
  `PermissionError`; malformed YAML raises `ParserError` without the file name in our words;
  `degraded` still sits in the model's json_schema (reset happens post-parse — consider
  `model_fields` exclusion so the model is never invited to write it); **`Issue.source` is
  model-authored and gates `askable_text`** (`schemas.py:847`, `workflow.py:1363-1367`) —
  guard it with the pattern already used at `diagram.py:236` and `review.py:311-315`; the
  leg durability line is a bare `print()` (`e2e_lmstudio.py:168-169`), fine while stdout is
  redirected but worth a real log file per leg.

- [ ] 4.1 QA-OBS-2: `nfr_category_census` phrase-exact blindness — "Legal & Regulatory"
  untouched while `legal`/`regulatory`/`GDPR` text exists (`spec.py:4669-4693`); measure a
  needle list per category (corpus file) before changing matching.
- [ ] 4.2 QA-OBS-2b: census universe drift (leg ran 20 titles; `corpus/nfr_categories.yaml`
  now 19) — pin the universe or record its sha256 in metrics.
- [ ] 4.3 OPEN-002 contradiction: the boundary was answered (Q24, printed ×17) yet ships as
  an open question — open-questions assembly must re-check answerable items against the
  ledger before printing (owner 7.3 ruling).
- [ ] 4.5 Re-run a short live leg on this tree with `BA_CONFIG=$(cygpath -w ...)` and save
  `probe stdout + launch command + config line` into the leg root; the durability line from
  3.1 must appear in the log.
