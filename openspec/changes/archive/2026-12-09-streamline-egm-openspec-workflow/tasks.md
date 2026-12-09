# Tasks — streamline-egm-openspec-workflow

- [x] 1. Show diff of AGENTS.md vs AGENTS.updated.md excluding section 13; apply it
      (updated sections 1-12 + current section 13). Verify: char count < 18,000;
      `check_workspace.py --strict`.
- [x] 2. Keep `scripts/check_workspace.py`'s current file (docstring, typing,
      formatting, all three `ALLOWED_*` sets; `TOLERATED` stays empty); change
      only `EGM_STRAY_FILES`, `EGM_STRAY_GLOBS` and `GITIGNORE_SAFETY_NET` as
      in the updated version. Verify: `ruff`, `check_workspace.py --strict`.
- [x] 3. Update `.gitignore` to the six section-11 entries. Verify:
      `check_workspace.py --strict` (gitignore checks).
- [x] 4. Merge `openspec-config-additions.yaml` into `openspec/config.yaml` (extend
      existing blocks; exactly one top-level lifecycle block). Run:
      `openspec lifecycle actions`, `openspec validate --all`,
      `check_workspace.py --strict`.
- [x] 5. Create `docs/retrospectives/` + README; `git mv
      docs/RETROSPECTIVE-2026-11-10.md` into it; fix relative + inbound links;
      run `doc_link_check`.
- [x] 6. Full offline suite (AGENTS.md section 8, step 4). Report per command:
      exact command, exit code, pass/fail counts.
- [x] 7. Tell the owner to run `openspec config profile (add verify)` and
      `openspec update` (owner's actions, not the agent's).

## Owner actions after this change (not the agent)

- `openspec config profile (add verify)`
- `openspec update`
