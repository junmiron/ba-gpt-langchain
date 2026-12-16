# E2E runbook (launch details)

Linked from AGENTS.md. Everything here supports a leg the user has approved.
Canonical policy: `docs/e2e_policy_20261205.md`.

## Arm checklist (enforced by scripts/e2e_preflight.py, which must fail fast)
- Config absolute `paths:` repointed to the leg root.
- Full copy of repo `prompts/` staged into the leg root, diff-identical
  (TemplateNotFound kills a leg with an empty dir; a partial copy fails later
  anyway, so the preflight must DIFF the copy, not just check it exists).
- Gateway probe run; its stdout + cmd saved to the leg root.
- launch_record.txt written with: named question, config sha, launched
  tree git SHA, trigger, pending entries cited.
- Driver log opened with PID suffix.
- Leg root staged under `.scratch/reports/e2e/<run-id>/` (created if missing).
- PDF engine resolves to Typst — set `BA_TYPST_BIN` (Windows path) at arm time to the
  main checkout's vendored binary (`vendor/typst/<platform>/typst.exe`); the preflight
  fails when the engine would resolve to ReportLab (owner rule 2026-12-15).
- Working tree clean (or leg running from a pinned worktree).

## Environment (Windows)
- Legs run with persist_on_release.
- Export BA_CONFIG as a Windows path (cygpath -w).
- Export BA_TYPST_BIN as a Windows path to the main checkout's vendored Typst binary —
  `find_typst` reads it first; legs must run Typst (owner rule 2026-12-15).
- Unset BA_CONFIG before offline pytest (env persists). A conftest guard
  should fail offline pytest if BA_CONFIG is set.

## During the run
- Continue offline work in a separate checkout; do not poll live transcripts.
- Per-rung timeout override: 300 s.

## After the run
- PASS: move entries whose SHA is contained in the launched tree to
  Verified, with the run id and the launched tree SHA.
- FAIL: see the failure rule in AGENTS.md.

## Unattended leg (pre-authorization)
Bounds and rules: AGENTS.md section 13, "Unattended legs". The user may
authorize one leg in advance with this format:

> Authorized unattended leg: confirm <entries or all pending>, endpoint
> <url and model, or as in the runbook>, window <start to deadline>.
