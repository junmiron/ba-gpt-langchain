# streamline-egm-openspec-workflow

## Why

The merged `AGENTS.md` (commit `17b653b`) is stale in sections 1-12 relative to the
updated policy (`AGENTS.updated.md`): section 11 still lists the pre-phase-3
`.gitignore` entries, section 7 still frames EGM as separate from OpenSpec, and
`scripts/check_workspace.py` is the pre-modernization copy with generic allowlists.
`openspec/config.yaml` carries no lifecycle actions or per-artifact/operation
guidance, and the 2026-11-10 retrospective sits outside `docs/retrospectives/` with
a link that breaks once moved. This change aligns the workflow scaffolding with the
updated policy without touching section 13 or the E2E policy/runbook (change 2:
`allow-unattended-e2e-legs`).

## What

1. Apply `AGENTS.updated.md` sections 1-12 to `AGENTS.md`; keep the repo's section 13 as-is for now.
2. Replace `scripts/check_workspace.py` with the modernized version, keeping this repo's
   G1-frozen `ALLOWED_*` sets and their comments; report every other difference first.
3. Update `.gitignore` to the six entries in `AGENTS.md` section 11.
4. Merge `openspec-config-additions.yaml` into `openspec/config.yaml` (extend existing
   blocks; exactly one top-level lifecycle block). Run `openspec lifecycle actions`,
   `openschema validate --all`, and `check_workspace.py --strict`.
5. Create `docs/retrospectives/` with the README; `git mv
   docs/RETROSPECTIVE-2026-11-10.md` into it; fix relative links; fix inbound links;
   run `doc_link_check`.

Report evidence per command. Tell the owner to run `openspec config profile (add verify)`
and `openschema update` (the owner does those, not the agent).

## Out of scope

- `AGENTS.md` section 13 and the E2E policy/runbook (change 2).
- Prompt/persona changes (FROZEN).
- Any EGM skill run (none authorized for this change).

## Class

LOW — docs/OpenSpec/config artifacts and harness-script plumbing.
