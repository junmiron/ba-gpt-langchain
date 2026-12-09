# Design

## Context

See proposal.md — Why. Current state re-verified against the tree on 2026-12-09:

- `scripts/e2e_offline.py:258,261` — `--keep` writes to `ROOT / "e2e_outputs"`; `scripts/baseline_sample.py:318,322-323,328` — `--root` defaults to `"e2e_outputs/baseline"`.
- `scripts/e2e_lmstudio.py:265-266` — driver mkdir + `e2e_driver_<ts>_<pid>.log` under root `scratch_e2e/` (CRLF file; patch readback required). These two lines are the G1-named blockers for the quarantine.
- `scripts/e2e_preflight.py` — check 6 (`:226-237`) creates `scratch_e2e/` and globs `e2e_driver_*.log` there; `DRIVER_LOG_RE` (`:55`) matches the PID-suffixed name; record path `leg_root / "launch_record.txt"` (`:177`); docstring `:22-23,36` + usage `:28` name `scratch_e2e/`.
- `scripts/check_workspace.py:69-72` — temporary `"scratch_e2e"` allowlist entry with the recorded removal comment ("after redirect-e2e-outputs is archived"; ruling #3 moves that duty into this change).
- `scratch_e2e/` measured 2026-12-09: 1,770 files / 303 MB; the ledger-cited run `leg_r34_20261204/outputs/ba-20261204-210952-2b9ac6` is present.
- `doc_link_check.py` scans `docs/**/*.md` only (`_iter_docs`, `:80-88`) and bare-name resolution flags only empty hit lists (`:134-156`) — new content under `.scratch/` cannot create new gate failures. Its `_SKIP_DIRS` still carries the dead `"e2e_outputs"` entry (`:52`) and the open QA follow-up's `"scratch"` entry (`:61`, untouched here).
- Recorded mandate: archived `2026-12-09-align-workspace-with-agents-policy/design.md` §U1 + §12 scope inputs + ruling #3 (immutable).

## Goals / Non-Goals

**Goals:**

- Every E2E run artifact (leg root, outputs, `launch_record.txt`, driver log, probe artifacts) lives under `.scratch/reports/e2e/` per U1; the root stays clean; the `check_workspace` allowlist entry is removed.
- `scratch_e2e/` quarantined reversibly with recorded counts; retention deferred to the owner at archive time.
- The ordered live leg can arm and launch under the new regime with preflight enforcing it.

**Non-Goals:**

- No product code, test, CI or spec changes; no prompt/persona edits (FROZEN).
- No re-point or retirement of historical frozen-evidence readers (D8); no removal of the dead `"scratch"` `_SKIP_DIRS` entry (open QA follow-up); no AGENTS.md edits (ruling #5); no line-ending normalization (settled).
- No deletion of quarantined evidence without owner approval (G4 precedent: that approval covered align-workspace's quarantine only).

## Decisions

- **D1 — Leg-root layout.** `.scratch/reports/e2e/<run-id>/`, run-id = engine-format `ba-YYYYMMDD-HHMMSS-<6hex>` generated at arm time as a label; bundles nest under `outputs_dir` and the engine may mint its own session id (the label goes in `launch_record.txt`). The four absolute `paths:` (state/outputs/logs/prompts) stay under the leg root, so preflight check 2b is unchanged; `launch_record.txt` stays at `<leg-root>/launch_record.txt` (`:177` unchanged) and thereby lands in the new home. Alternative rejected: engine-id-first naming — arm-time labeling is the established pattern (`leg_r34_20261204`, `rearm_leg_20261204`, ...).
- **D2 — Driver-log placement (recorded deviation).** `e2e_lmstudio.py` writes `e2e_driver_<ts>_<pid>.log` into `.scratch/reports/e2e/` (the directory root), not into a `<run-id>/` subdirectory. U1's literal wording is `.scratch/reports/e2e/<run-id>/`; the run-id is an arm-time label the driver never sees, and a flat PID-suffixed name keeps `DRIVER_LOG_RE` (`:55`) and check 6's glob unchanged. Alternative rejected: driver mints or takes the run-id via CLI — extra arm/driver coordination surface for zero observable benefit; preflight already runs before the driver and the record pins the run-id.
- **D3 — Check 6 repoint.** Create `.scratch/reports/e2e/` (`mkdir(parents=True, exist_ok=True)`) and glob `e2e_driver_*.log` there; the record wording becomes "e2e reports dir + driver log". PID-suffix logic untouched.
- **D4 — `--keep` targets.** offline → `.scratch/reports/e2e/offline/`; baseline default → `.scratch/reports/e2e/baseline/`. Explicit `mkdir(parents=True, exist_ok=True)` on the kept root (config wiring may not create missing parents); help strings updated in the same edit.
- **D5 — Allowlist removal.** Delete the `"scratch_e2e"` entry plus its temporary comment from `check_workspace.py` in the same change as the move (ruling #3); `.scratch` stays allowed (`:39`). Post-move, `--strict` must report 0/0.
- **D6 — Quarantine.** `mv scratch_e2e/ .scratch/changes/redirect-e2e-outputs/quarantine/scratch_e2e/` (same-drive rename, instant, reversible). Counts and size recorded before/after in tasks (expect 1,770 files / 303 MB). Retention (delete vs relocate vs backup) is an owner decision gated before archive deletes the change folder. The cited run's post-move path goes in the LOW ledger row.
- **D7 — `.gitignore` minimality.** Remove only the G1-named `e2e_outputs/` line (`:9`). The `scratch_e2e/` line (`:44`) and its five sub-entries (`:50-54`) stay: dead but harmless after the move, removal is outside the recorded scope, and root cleanliness is enforced by `check_workspace` regardless of gitignore. Owner may extend.
- **D8 — Historical readers stay.** `pagination_confirm_numbers.py:15` (hardcoded `scratch_e2e/final_oracle_review_20261202/...`), `table_pagination_control.py` STORES, `arm_census.py` docstrings, `src/ba_agent/artifacts/typst.py:1204` + `src/ba_agent/schemas.py:251` provenance comments: all describe reads that become dead-on-move, the accepted historical class (align-workspace accepted `docs/baseline` mentions on the same grounds). Re-pointing to a transient quarantine destination is pointless; retire/re-point is an owner follow-up bundlable with the QA follow-up. `scripts/EGM.md:92-94` describes the probe's read behavior (unchanged) and stays.
- **D9 — Policy doc untouched.** `docs/e2e_policy_20261205.md` Parts 3-4 are dated provenance snapshots (the 2026-12-05 runbook copy and ledger seed); the live documents are `docs/e2e_runbook.md` + `docs/e2e_pending.md`. Only the runbook's arm-checklist item changes.

## Risks / Trade-offs

- [Quarantine moves 303 MB that historical readers cite] → counts recorded before/after; move is reversible; retention owner-gated; cited-run path named in the ledger row.
- [First live leg under the new regime could trip an unpatched reference] → every `scratch_e2e` writer/gate reference is repointed in this change; preflight check 6 enforces the new home at launch; offline suite + gates run before commit.
- [CRLF file (`e2e_lmstudio.py`) patch drift] → exact readback before patch; `py_compile` + statics after.
- [`--keep` roots not auto-created] → explicit `mkdir(parents=True)` in D4; `--help` + code readback verify the text; the full writer exercise needs a live corpus — the ordered leg covers it.

## Migration Plan

1. Repoint code (D1-D4) → statics + readbacks.
2. Quarantine move (D6) → counts verified → allowlist removal (D5) → `check_workspace --strict` 0/0 → `.gitignore` line (D7).
3. Stale-reference updates (recorded scope list) → gates.
4. Tier 2 (ruff, format, mypy, full offline suite, validate, doc_link, check_workspace) → commit (authorized by the owner's "land" instruction, full-cycle reading stated 2026-12-09) → push → LOW ledger row post-commit (§13 + ruling #6 SHA/wording pattern) → arm and launch the ordered leg.
Rollback: code edits are git-revertible; the quarantine is a rename (move back); the `.gitignore` line is re-addable. No data is deleted in this change.

## Open Questions

- Quarantine retention (delete vs relocate vs backup) — owner decision at archive time; does not change the approach or tasks.
- Whether to retire or re-point `pagination_confirm_numbers.py` + `table_pagination_control.py` — owner follow-up, bundlable with the open QA follow-up; out of this change's recorded scope.