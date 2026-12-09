# Proposal

## Why

The repository structure predates the combined `AGENTS.md` workspace policy (adopted in `17b653b`): scratch-like top-level directories and tolerated tool caches sit outside the policy's `.scratch/` locations, planning and design material lives outside OpenSpec, and one EGM stray was still tracked in the root when the policy landed. The hygiene check currently reports 13 errors / 4 warnings — every remaining error is a disposition item that needs a human-approved migration list before anything moves.

## What Changes

Executes `WORKSPACE_ALIGNMENT_PLAN.md` as one change, gate by gate:

- **Phase 1** — this OpenSpec change (proposal, design, tasks; specs skipped, no behavior change).
- **Phase 2** — read-only audit: classify top-level entries, inspect `openspec/`, documents outside OpenSpec, tool output, harness files, READMEs, tests/CI tier mapping; record Tier 2 baselines; produce the disposition table in `.scratch/changes/align-workspace-with-agents-policy/audit.md`. **Gate G1:** owner approves the table in writing.
- **Phase 3** — execute only G1-approved actions: untrack anything that should be ignored, handle non-standard `openspec/` content and design documents outside OpenSpec per the table, quarantine scratch-like directories, redirect tool output into `.scratch/` (smallest config edits), promote `check_workspace.py` into `scripts/` with the approved allowlist and wire it into Tier 2. Owner commits.
- **Phases 4–5** — EGM bootstrap directory contracts and EGM drift reports; each run separately authorized in writing by the owner (**Gates G2, G3**).
- **Phases 6–7** — verification per `AGENTS.md` section 8, then close and archive (**Gate G4**).

Already done ahead of this change, on direct owner instruction: `.gitignore` §11 entries (`17b653b`), the tracked root EGM stray untracked (`8b4a0c6`) and moved to `.scratch/reports/drift/`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

This change alters no system behavior — it aligns workspace structure, documentation location and tool-output configuration with `AGENTS.md`. Its `.openspec.yaml` therefore declares `skip_specs: true`. The seven existing capabilities (`confirmation-session`, `deliverable-qa`, `deliverable-rendering`, `functional-specification-document`, `interview-elicitation`, `knowledge-retrieval`, `spec-traceability`) are unaffected.

## Impact

- **No production code behavior change** (plan scope constraint; prompts/personas remain FROZEN).
- Folder structure: scratch-like top-level directories and tool caches migrate, quarantine or get allowlisted per the G1 disposition table; tool output moves under `.scratch/`.
- `.gitignore`: section 11 already in place; phase 3 untracks anything further the table approves.
- Tool configuration: pytest `cache_dir`/`--basetemp`, mypy `cache_dir`, ruff `cache-dir` — smallest edits to redirect output into `.scratch/`.
- Added: `scripts/check_workspace.py` (promoted from the plan inputs) with the G1-approved `ALLOWED_TOP_LEVEL_DIRS`, wired into the local Tier 2 command; directory contracts in phase 4.
- Out of scope (follow-up changes): spec backfill, fixing drift findings, production code.