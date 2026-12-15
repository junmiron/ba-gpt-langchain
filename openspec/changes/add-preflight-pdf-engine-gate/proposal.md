# Proposal: add-preflight-pdf-engine-gate

## Why

The leg `leg_es_confirm_20261215` FAILed because its worktree lacks the gitignored
vendored Typst binary: `find_typst()` returned None, the ReportLab fallback ran, and
that lane hit a tall-row `LayoutError` — the deliverable gate reported "no PDF engine
produced a file". The preflight passed 8/8 while the arm was silently destined for the
fallback engine: nothing in the arm gate checked which PDF engine the leg would use.
Owner rule (decision 2026-12-15): future legs must run Typst — `BA_TYPST_BIN` points
at the main checkout's vendored binary at arm time, and the preflight fails fast when
the engine would resolve to ReportLab.

## What Changes

- New preflight check (after "clean tree"): resolve the leg's PDF engine exactly the
  way `ba_agent.artifacts.typst.find_typst` does — `BA_TYPST_BIN` (if it names an
  existing file), then `typst` on PATH, then a binary under the tree's `vendor/typst/`
  — and FAIL with the arming instruction when nothing resolves. The script stays
  standalone (it never imports `ba_agent`; the resolution order is mirrored, not
  imported).
- Offline test for the check (importlib-loads the script; env/PATH/vendor cases).
- Runbook arm-checklist line: set `BA_TYPST_BIN` at arm time.

## Capabilities

- **New capability:** `e2e-leg-arming` — the live-leg arming gate's enforced behavior.

## Impact

- Affected code: `scripts/e2e_preflight.py`, `tests/test_e2e_preflight_pdf_engine.py`
  (new), `docs/e2e_runbook.md` (arm checklist + environment).
- No product code, no config, no prompts. Class: LOW (§13 — harness-script plumbing).