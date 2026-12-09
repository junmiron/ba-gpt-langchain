# Proposal

## Why

The align-workspace ruling (archived `2026-12-09-align-workspace-with-agents-policy`, design.md §U1 + ruling #3, 2026-12-07) designates `.scratch/` as the only home for E2E run artifacts and ordered this change as the FIRST follow-up to land: E2E leg roots, outputs, `launch_record.txt` and driver logs move to `.scratch/reports/e2e/<run-id>/`, the root `scratch_e2e/` folder (1,770 files / 303 MB of leg roots, driver logs and frozen evidence) gets quarantined, and its temporary allowlist entry in `scripts/check_workspace.py` is removed. The owner-ordered live oracle leg is gated on this landing (U1: "must land BEFORE the next live E2E leg").

## What Changes

- Re-point the opt-in `--keep` writers: `scripts/e2e_offline.py` → `.scratch/reports/e2e/offline/`; `scripts/baseline_sample.py` default `--root` → `.scratch/reports/e2e/baseline/` (explicit parent-dir creation; help text follows).
- Re-point the live driver: `scripts/e2e_lmstudio.py` writes `e2e_driver_<ts>_<pid>.log` into `.scratch/reports/e2e/` (design D2: the run-id is not known at driver start; the flat PID-suffixed name keeps `DRIVER_LOG_RE` and preflight check 6 unchanged).
- Re-point `scripts/e2e_preflight.py` check 6 to create `.scratch/reports/e2e/` and glob driver logs there; docstring and usage examples follow. `launch_record.txt` stays at `<leg-root>/launch_record.txt`; leg roots are now staged under `.scratch/reports/e2e/<run-id>/` (arm-time run-id label, engine format).
- Quarantine `scratch_e2e/` → `.scratch/changes/redirect-e2e-outputs/quarantine/scratch_e2e/` (file counts and size recorded before/after; retention — delete vs relocate vs backup — is an owner decision gated at archive, G4 precedent).
- Remove the temporary `"scratch_e2e"` allowlist entry and its comment block from `scripts/check_workspace.py`; remove the dead `e2e_outputs/` line from `.gitignore` (G1 expansion; the directory itself was already quarantined and deleted in align-workspace G4).
- Update the stale references named in the recorded scope: dead `"e2e_outputs"` entry in `doc_link_check.py` `_SKIP_DIRS`; `ceiling_postmortem.py` docstring example; `scripts/README.md` `--keep` sentence; root `README.md` gitignored-by-products sentence; `docs/e2e_runbook.md` arm-checklist item.
- Leave historical readers untouched (accepted "frozen evidence is historical" class, design D8): `scripts/qa/pagination_confirm_numbers.py:15`, `scripts/table_pagination_control.py` STORES, `scripts/arm_census.py` docstring examples, two `src/` provenance comments. Re-point/retire is an owner follow-up, bundlable with the still-open QA follow-up (dead `"scratch"` `_SKIP_DIRS` entry).
- One LOW ledger row (§13): the quarantine move, naming the post-move path of the cited run `ba-20261204-210952-2b9ac6` (currently `scratch_e2e/leg_r34_20261204/outputs/...`, verified present 2026-12-09).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The spec inventory is the seven product capabilities (confirmation-session, deliverable-qa, deliverable-rendering, functional-specification-document, interview-elicitation, knowledge-retrieval, spec-traceability); none covers harness scripts, docs or records. This change is plumbing + records with no spec-level behavior change, so `.openspec.yaml` sets `skip_specs: true` (no invented requirements).

## Impact

- Scripts: `e2e_offline.py`, `baseline_sample.py`, `e2e_lmstudio.py`, `e2e_preflight.py`, `doc_link_check.py`, `ceiling_postmortem.py`, `check_workspace.py`.
- Docs/records: root `README.md`, `scripts/README.md`, `docs/e2e_runbook.md`, `docs/e2e_pending.md` (one LOW row, post-commit), `.gitignore`.
- New on-disk home: `.scratch/reports/e2e/` (gitignored via the existing `.scratch/` entry). Quarantined tree: `.scratch/changes/redirect-e2e-outputs/quarantine/scratch_e2e/` (303 MB, retained pending the owner decision).
- No product code, tests, CI, `config.yaml` or `pyproject.toml` changes. Gates that must stay green: `check_workspace --strict`, `doc_link_check`, `openspec validate`, ruff/format/mypy, the full offline suite.
- The ordered live oracle leg runs first under the new regime (leg root + outputs + record + driver log all under `.scratch/reports/e2e/`).