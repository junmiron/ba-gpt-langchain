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

## 4. Booked follow-ups (not implemented in this change)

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
