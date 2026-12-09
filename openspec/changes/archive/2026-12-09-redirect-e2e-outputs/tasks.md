# Tasks

## 1. Re-point the writers, driver and preflight

- [x] 1.1 `scripts/e2e_offline.py`: `--keep` root → `ROOT / ".scratch" / "reports" / "e2e" / "offline"` with explicit `mkdir(parents=True, exist_ok=True)`; help text follows. Verify: `uv run python -m py_compile scripts/e2e_offline.py` rc=0 + `uv run python scripts/e2e_offline.py --help` shows the new `--keep` text. (evidence 2026-12-09: py_compile rc=0; `--help` shows ".scratch/reports/e2e/offline")
- [x] 1.2 `scripts/baseline_sample.py`: default `--root` → `.scratch/reports/e2e/baseline`; help text follows; explicit `mkdir(parents=True, exist_ok=True)` on the kept root. Verify: `uv run python -m py_compile scripts/baseline_sample.py` rc=0 + `uv run python scripts/baseline_sample.py --help` shows the new default. (evidence 2026-12-09: py_compile rc=0; `--help` shows ".scratch/reports/e2e/baseline")
- [x] 1.3 `scripts/e2e_lmstudio.py`: driver dir → `.scratch/reports/e2e/` (`mkdir(parents=True, exist_ok=True)`); log filename pattern unchanged. Verify: `uv run python -m py_compile scripts/e2e_lmstudio.py` rc=0 + exact readback of the patched lines (CRLF-aware). (evidence 2026-12-09: py_compile rc=0; readback confirms `_e2e_dir` re-point)
- [x] 1.4 `scripts/e2e_preflight.py`: check 6 → create `.scratch/reports/e2e/` + glob `e2e_driver_*.log` there; record wording follows; docstring `:22-23,36` + usage `:28` updated. Verify: `uv run python -m py_compile scripts/e2e_preflight.py` rc=0 + readback + smoke: `uv run python scripts/e2e_preflight.py --leg-root .scratch/tmp/pf_dummy` — observe check 6's line references `.scratch/reports/e2e/` (earlier checks may fail on the dummy; if preflight is fail-fast, the readback stands in); then delete the dummy and confirm `.scratch/tmp/` is empty (§3). (evidence 2026-12-09: py_compile rc=0; dummy-leg smoke ran all 7 checks, check 6 "[PASS] e2e reports dir + driver log -- .scratch/reports/e2e/ present"; dummy deleted, .scratch/tmp empty)

## 2. Quarantine and gate cleanup

- [x] 2.1 Record pre-move counts (`find scratch_e2e -type f | wc -l`, `du -sh scratch_e2e`; expect 1,770 / 303 MB), then `mkdir -p .scratch/changes/redirect-e2e-outputs/quarantine && mv scratch_e2e .scratch/changes/redirect-e2e-outputs/quarantine/scratch_e2e`. Verify: post-move counts match pre-move; `ls scratch_e2e` absent; cited run present at `.scratch/changes/redirect-e2e-outputs/quarantine/scratch_e2e/leg_r34_20261204/outputs/ba-20261204-210952-2b9ac6`. (evidence 2026-12-09: pre 1,770 files/303M = post 1,770/303M; cited run present at the quarantine path; root scratch_e2e gone)
- [x] 2.2 `scripts/check_workspace.py`: remove the `"scratch_e2e"` allowlist entry + its temporary comment block (`:69-72`). Verify: `uv run python scripts/check_workspace.py --strict` rc=0 with 0 violations (root is clean post-move). (evidence 2026-12-09: `check_workspace.py --strict` rc=0, 0 errors / 0 warnings)
- [x] 2.3 `.gitignore`: remove the `e2e_outputs/` line (`:9`) only (D7). Verify: readback; `uv run python scripts/doc_link_check.py` rc=0. (evidence 2026-12-09: readback — line removed; doc_link rc=0)

## 3. Stale references (recorded scope)

- [x] 3.1 `scripts/doc_link_check.py`: remove the dead `"e2e_outputs"` entry from `_SKIP_DIRS` (`:52`). Verify: `uv run python scripts/doc_link_check.py` rc=0; record the reported counts. (evidence 2026-12-09: doc_link rc=0, 50 docs / 13 patterns / 0 broken; scripts/ `e2e_outputs` sweep = 0 hits)
- [x] 3.2 `scripts/ceiling_postmortem.py`: docstring usage example (`:29`) — dead roots (`e2e_outputs`, `scratch_e2e`) → current roots (`.scratch/reports/e2e`, `state`, `outputs`). Verify: `uv run python -m py_compile scripts/ceiling_postmortem.py` rc=0 + readback. (evidence 2026-12-09: py_compile rc=0; readback — example uses current roots)
- [x] 3.3 `scripts/README.md` (`--keep` sentence, ~`:115`) + root `README.md` (`:254` by-products sentence): new locations, incl. an E2E-outputs clause in the root README. Verify: `uv run python scripts/doc_link_check.py` rc=0 + readback. (evidence 2026-12-09: doc_link rc=0; readback of both sentences)
- [x] 3.4 `docs/e2e_runbook.md` (`:15`): arm-checklist item → leg root staged under `.scratch/reports/e2e/<run-id>/` (align with the `_pending/inputs/e2e_runbook.md:15` draft note). Policy doc untouched (design D9). Verify: readback + `uv run python scripts/doc_link_check.py` rc=0. (evidence 2026-12-09: readback — new checklist item in place; doc_link rc=0; policy doc untouched per D9)

## 4. Integration verification

- [x] 4.1 Statics: `uv run ruff check .` + `uv run ruff format --check .` rc=0; `uv run mypy src` rc=0. (evidence 2026-12-09: ruff passed; format 341 files; mypy Success, 41 files)
- [x] 4.2 Full offline suite: `unset BA_CONFIG && uv run pytest` (addopts carry `-m 'not live'`; never pass own `-m`). Verify: record pass/fail counts (baseline 966/1/1). (evidence 2026-12-09: 966 passed, 1 deselected, rc=0 in 229.52s; run after the last behavioral edit, matches baseline)
- [x] 4.3 Guardrails: `openspec validate redirect-e2e-outputs` (expect the skip_specs INFO) + `uv run python scripts/check_workspace.py --strict` + `uv run python scripts/doc_link_check.py` rc=0; `git status` audit (no strays; `.scratch/tmp/` empty). (evidence 2026-12-09: validate rc=0 (skip_specs INFO); check_workspace --strict 0/0; doc_link 50 docs/13 patterns/0 broken; git audit 11 modified + change dir, no strays; .scratch/tmp empty)

## Workflow follow-up

- Commit (authorized by the owner's "land redirect-e2e-outputs first", full-cycle reading stated 2026-12-09) — one class: LOW (harness plumbing + records); then push `chore/align-workspace`.
- Append the §13 LOW ledger row post-commit (date, commit SHA, one-line description, class LOW, offline coverage), ≤300 chars, naming the quarantine move + the cited run's post-move path; commit separately (ruling #6 SHA/wording pattern).
- Arm and launch the owner-ordered live oracle leg under the new regime (named question in `launch_record.txt` BEFORE launching; preflight must pass; caps deadline ≤240 / target ≤150 min; persist_on_release).
- Archive only after Tier 2 passes after the last edit AND the owner decides quarantine retention (delete vs relocate vs backup — G4 precedent: approval required before the change folder, holding the 303 MB evidence, is deleted).