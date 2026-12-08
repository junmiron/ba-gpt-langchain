# Design — streamline-egm-openspec-workflow

## Context

`AGENTS.md` sections 1-12 still carry the pre-update text; `scripts/check_workspace.py`
is the old copy; the `.gitignore` section-11 block is the pre-phase-3 7-entry list;
`openspec/config.yaml` has no lifecycle/rules/operations blocks; the retrospective is
outside `docs/retrospectives/` with a link that breaks after the move.

## Decisions

- **D1 — AGENTS.md:** apply `AGENTS.updated.md` sections 1-12 verbatim; keep the
  repo's section 13 untouched (deferred to change 2). Result = updated head
  (sections 1-12) + current section 13. Must stay under 18,000 chars (Hermes warn)
  and 20,000 (hard limit).
- **D2 — check_workspace.py:** take the new version's structure/modernization
  (`list[]` typing, docstring, comments) but keep this repo's G1-frozen allowlist
  constants verbatim with their current comments: `ALLOWED_TOP_LEVEL_DIRS`,
  `TOLERATED_TOP_LEVEL_DIRS` (empty), `ALLOWED_ROOT_MARKDOWN`. The new file's generic
  allowlists are wrong for this repo (they drop `prompts/vendor/corpus/data/state/logs/outputs/uploads/__pycache__/scratch_e2e`
  and re-add tolerated caches). Every difference outside the allowlist sets is
  reported before applying. `EGM_STRAY_FILES/GLOBS` and `GITIGNORE_*` come from the
  new version (they match updated section 11: `/*_report.md`, `/*_DRIFT_REPORT.md`).
  - **Flagged interpretation:** `TOLERATED_TOP_LEVEL_DIRS` is not literally named
    `ALLOWED_*`, but it is part of the repo's frozen allowlist config (empty at the
    end of phase 3) — kept current so tolerated caches are not re-introduced. Owner to confirm.
- **D3 — .gitignore:** replace only the section-11 block (current lines 56-63) with the
  six updated entries; leave every other line intact.
- **D4 — openspec/config.yaml:** keep `schema:` and `context:`. Append the additions'
  `rules:`, `operations:`, and exactly one `lifecycle:` block. No lifecycle/rules/
  operations block currently exists, so this is append, not extend. Exactly one
  top-level `lifecycle:` (a second makes the block invalid).
- **D5 — retrospectives:** create `docs/retrospectives/`, copy the input README to it
  as `README.md`, `git mv docs/RETROSPECTIVE-2026-11-10.md` into it. The moved file's
  only markdown link `(.../designs/archive/2026-11-09-...v1.md)` resolves from
  `docs/` but not from `docs/retrospectives/` — rewrite to `../designs/archive/...`.
  Grep for inbound links to the old path and update them. Run `doc_link_check`.

## Verification

Per task: show the diff; run `ruff`, `check_workspace.py --strict`,
`openspec lifecycle actions`, `openschema validate --all`, `doc_link_check`, and the
full offline suite (section 8 step 4). Report exact commands, exit codes, pass/fail
counts. Re-run proving commands after the final edit.

## Risks / notes

- The keep-ALLOWED_* interpretation (TOLERATED included) is flagged for owner confirmation.
- After this change merges the lifecycle config, creating change 2 will trigger
  lifecycle actions (`adopt-pending-files` is auto; the rest are `suggest`). No EGM
  run is authorized for either change; `offer-ideation` skips LOW-class changes, and
  no EGM skill is started without explicit authorization (AGENTS.md section 7).
