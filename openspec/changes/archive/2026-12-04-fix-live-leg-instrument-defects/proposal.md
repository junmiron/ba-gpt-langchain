# Proposal: fix-live-leg-instrument-defects

## Why

The first live oracle leg on the hardened tree (`ba-20261204-060703-4bb476`, analysis in
`docs/baseline/12-live-leg-20261204.md`, verified by Goldfish #30) shipped a PASS while its
instrumentation lied three times about itself:

1. **LEG-F1** — the leg's `BA_CONFIG` never took effect (git-bash delivers the POSIX path
   un-converted; `load_config` read "missing file" as "use defaults"). Every later claim
   about what the leg ran on had to be reconstructed. A leg that silently runs on the wrong
   config also cross-talks with the offline lane (persona staging collided with the suite:
   919/1 vs 920/1 depending on leg state).
2. **LEG-F3** — the gate booked "review: every critic rung failed — the document was
   checked by the deterministic linter only" while the event stream shows the critic ran in
   all four rounds with model-sourced issues. Root cause: `degraded` is part of the model's
   own `CriticVerdict` schema, so a model-authored `degraded=true` masquerades as an
   instrument failure.
3. **Durability** — no artifact recorded the config that loaded, the deadline flag, or the
   pre-launch probe; both had to be recovered from memory, which #30 correctly ruled
   unfalsifiable.

Plus the measured config gap from LEG-F2: `BA_REQUEST_TIMEOUT_S` reaches only the lmstudio
profile, so a strata leg cannot raise its per-chunk read timeout without editing YAML.

## What changes

- `load_config`: an **explicit `BA_CONFIG` that resolves to no file raises** with the
  `cygpath -w` hint (the missing *default* file stays tolerated, as documented).
- `STRATA_REQUEST_TIMEOUT_S` env mapping (parity with `BA_REQUEST_TIMEOUT_S`).
- `roles/review.critique`: `degraded` becomes an **instrument-owned flag** — model output
  claiming `degraded=true` is reset to False; only the no-verdict fallback sets it.
- `scripts/e2e_lmstudio.py`: the leg log begins with a durable launch record — config
  source path + sha256[:16], `deadline_minutes`, provider.
- Booked but NOT yet implemented in this change (tracked tasks): the category-census
  phrase-exact blindness + universe drift (QA-OBS-2, `spec.py:4669-4693`) and the
  OPEN-002 answered-but-still-open contradiction.

## Impact

- Affected specs: `deliverable-qa` (leg-launch durability, gate-acknowledgement integrity,
  config-resolution failure).
- Affected code: `src/ba_agent/config.py`, `src/ba_agent/roles/review.py`,
  `scripts/e2e_lmstudio.py`; tests in `tests/test_provider_profiles.py`,
  `tests/test_role_recovery_paths.py`.
- No deliverable (md/html/PDF) content changes; PDF/HTML lanes untouched — md hash
  `003c2cc6…` parity unaffected (no typst/spec-assembly edits in this change).
