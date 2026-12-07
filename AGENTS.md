# AGENTS.md

Agent instructions for this repository: the OpenSpec workspace policy
(sections 1 to 12) and the live E2E testing policy (section 13). For E2E, the
full policy, rationale and sprint provenance are in
`docs/e2e_policy_20261205.md` (the single canonical policy), the launch
runbook in `docs/e2e_runbook.md`, and the pending-change ledger in
`docs/e2e_pending.md`. Where the two parts differ about live E2E runs,
section 13 wins.

OpenSpec is the only planning, specification and design workflow. Agents MUST
follow its standard layout and MUST NOT create alternative workflow or
documentation locations unless asked. MUST, MUST NOT and MAY are used as in
RFC 2119.

> If this file contains a block managed by OpenSpec (marker comments), do not
> edit inside it. This policy lives outside it.

## 1. OpenSpec structure (unmodified)

```text
openspec/
├── config.yaml                    # schema, context, rules
├── specs/<capability>/spec.md     # current agreed behavior
└── changes/
    ├── <change-name>/             # one folder per active change
    │   ├── .openspec.yaml
    │   ├── proposal.md
    │   ├── design.md              # optional
    │   ├── tasks.md
    │   └── specs/<capability>/spec.md   # delta specs
    └── archive/YYYY-MM-DD-<change-name>/
```

Optional, managed by OpenSpec: `openspec/schemas/`. Leave a legacy
`openspec/project.md` if present, never create it.

1. MUST NOT add anything under `openspec/` beyond this structure. No scratch,
   memory or artifacts folders there.
2. Everything directly under `openspec/changes/` except `archive/` is an
   active change. Create changes only with the harness's OpenSpec commands or
   skills (for example `/opsx-propose` in opencode, `/openspec-propose` in
   Hermes), never by hand. Names are kebab-case and verb-led (`add-sso`).
3. MUST NOT edit `openspec/changes/archive/`.
4. MUST NOT edit `openspec/specs/` directly for in-progress work. Write delta
   specs in the change. They merge on archive or sync.
5. Archive only with the OpenSpec archive command, and only after section 8,
   step 6.
6. Work that changes behavior, structure or public interfaces MUST have an
   OpenSpec change. Trivial edits (typos, formatting, comments) need none.
   If unsure, ask.
7. Mark a task in `tasks.md` done only with the evidence of section 8, step 6.

## 2. Where everything goes

| What | Where |
|---|---|
| Required behavior | Delta specs, merged into `openspec/specs/` |
| Why and what of a change | `proposal.md` |
| Design decisions | `design.md` of the change |
| Steps and progress | `tasks.md` |
| Project context, conventions, artifact rules | `context:` and `rules:` in `openspec/config.yaml` |
| Temp, scratch, working drafts, reports, test and tool output | `.scratch/` (section 3) |
| Shared tools for agents | Tools directory (section 4) |
| Code contracts per directory | `EGM.md` or `README.md` there (section 7) |
| E2E policy, runbook and pending ledger | `docs/e2e_*.md` (section 13) |

Anything not listed has no home: ask instead of inventing a location.

## 3. The `.scratch/` folder

`.scratch/` at the repository root is the only place for temporary files,
scratch work, working drafts, generated reports and tool output. It is
gitignored and never authoritative.

```text
.scratch/
├── tmp/                    # throwaway; emptied after every task
├── changes/_pending/       # working files before a change exists
├── changes/<change-name>/  # working files for one change
├── reports/drift/          # EGM drift reports
├── reports/test/           # test and coverage output
└── cache/                  # tool caches
```

1. Write temp files, experiments, logs, drafts and tool output under
   `.scratch/`, in the fitting subfolder.
2. MUST NOT create any other new top-level directory. Existing project
   directories are unaffected. Ecosystem directories (`node_modules/`,
   `.venv/`, and so on) are allowed in place and MUST be gitignored.
3. MUST NOT write temp or generated files to `/tmp`, the drive root, the user
   profile, `AppData`, `~` or any absolute path outside the repository. The
   exceptions are section 4, rule 8, and harness state (section 6, rule 3).
4. Run commands from the repository root. Confirm first if another working
   directory is needed, so relative paths cannot resolve elsewhere.
5. For tools that need temp space, set `TEMP`, `TMP` and `TMPDIR` to the
   absolute path of `.scratch/tmp` for that command. Point reports and caches
   of test runners, linters and coverage at `.scratch/reports/` or
   `.scratch/cache/` (for example pytest `--basetemp` and `-o cache_dir=`).
6. Use `.scratch/changes/<change-name>/` for the change the task belongs to.
   If it is unclear which change, ask.
7. Before archiving, anything worth keeping MUST already be in the change's
   OpenSpec artifacts. Then delete `.scratch/changes/<change-name>/`.

## 4. Shared tools directory

The tools directory is `D:\Code\Tools` (in WSL: `/mnt/d/Code/Tools`). It is
outside every repository. Repositories live in `D:\Code\<project>`.

1. Install tools the agent needs under `<tools>/<tool-name>/`.
2. Prefer portable installs or installer options that set the location. If a
   tool can only install globally or into the user profile, ask first.
3. Shared tool caches go in `<tools>/cache/<tool-name>/`.
4. MUST NOT install tools into a repository, the drive root, the user profile
   or `AppData`. Project dependencies stay with the project.
5. MUST NOT put project documents in the tools directory or modify any other
   repository under `D:\Code\`.
6. Record every install in `<tools>/MANIFEST.md` (name, version, date, why).
7. If the tools directory does not exist (another machine, CI), ask.
8. Tools that need working files outside the repository (`egm-bootstrap`
   workers, pinned E2E worktrees) use `<tools>/scratch/<project>/<tool>/`.
   Delete the contents when the run ends.

## 5. No parallel documentation

OpenSpec is the only home for plans, requirements, designs, tasks and
decisions. MUST NOT create plans, designs, notes, ADRs, TODO lists, drafts or
reports as files outside the locations in section 2, including the repository
root and `docs/`. Do not create `docs/designs/` or a `SITEMAP.md`.

**Permanent exceptions:** `docs/e2e_policy_20261205.md`,
`docs/e2e_runbook.md` and `docs/e2e_pending.md`. Edit them only as section 13
says. On explicit request only: the project's own `README.md`, an already
existing docs folder, and the directory contracts of section 7.

## 6. Harnesses and subagents

This policy applies in opencode and Hermes Agent, and to every subagent.

1. Start the harness from the repository root. Hermes loads one project
   context file from the working directory only.
2. Subagents may not receive this file. When delegating, put the location
   rules of sections 3 and 4 in the task prompt. Subagents return text unless
   told to write a file at a given path.
3. Harness state (`~/.hermes/`, `~/.config/opencode/`, their memory and skill
   stores) belongs to the harness. Never store project files there.
4. Keep this file under 18,000 characters. Hermes truncates context above
   20,000 and drops the middle.
5. Hermes prefers `.hermes.md` and `AGENTS.override.md` over this file. Do not
   create them.

## 7. EGM and OpenSpec

EGM skills run only with explicit human authorization. The human's message
names the skill and the target (for example "run egm-bootstrap on `src/foo`").
Authorization covers that one run: not other subtrees, not follow-up skills
the run offers. Agents MUST NOT start EGM skills on their own initiative,
chain or schedule them, or answer the skill's own approval questions (for
example more than 15 directories): pass those to the human. The harness asks
before loading `egm-*` skills (opencode) or uses manual activation (Hermes
`hermes-egm`).

EGM writes to the repository root or `docs/designs/` by default. This policy
is its artifact directory, so use these locations and give them explicitly
(`hermes-egm` may differ; the locations apply either way):

| Output (skill) | Required location |
|---|---|
| `concepts_brief.md` (brainstorm), `design_draft.md` (draft), review reports (review, resolve) | `.scratch/changes/<change>/` or `_pending/` |
| Final design (draft) | `openspec/changes/<change>/design.md` |
| `{YYYY-MM-DD}_DRIFT_REPORT.md` (drift-report) | `.scratch/reports/drift/` |
| `EGM.md` or `README.md` (bootstrap) | Each source directory |
| Worker logs (bootstrap) | `<tools>/scratch/<project>/egm-bootstrap/` |

1. Give the skill the explicit path from the table, and the explicit path of
   `concepts_brief.md` as context file.
2. MUST NOT use "Publish as RFC" (writes to `docs/designs/`). To turn a brief
   into a proposal, write `proposal.md` through the OpenSpec propose flow.
3. After every EGM run, check that nothing landed in the root or `docs/`.
   Move or delete strays.

Workflow: brainstorm, then the change and a short `proposal.md`; draft
finalized as `design.md` (requirements go in delta specs); review and resolve
on `design.md`; derive `tasks.md` from its "Detailed Implementation" and track
progress only there; archive after section 8, step 6; drift after archive or
on demand.

**Bootstrap** writes contract files (interface, invariants, side effects).
Use a named subtree, not the root. If it has any `README.md`, use
`target_filename=EGM.md`, or ask first if the skill lacks the option. Run on a
clean tree, show the diff, the human commits. Contracts MUST NOT hold
requirements.

**Drift** is read-only. Targets: one directory at a time under
`openspec/specs/`, contract directories, an existing `docs/designs/`; not
active changes (an unimplemented design reads as missing). Code wrong: fix it
through a normal change. Spec wrong: through an OpenSpec change, never by
editing `openspec/specs/`. Contract or README wrong: edit it directly.

## 8. Testing, CI and verification

Fast feedback while developing, evidence before any claim of success. Use the
project's existing runner, linter and type checker. Ask before adding tools.

**Step 1. Read first.** Inspect the code, tests and fixtures around the
target and decide what proves the change. Each `#### Scenario` in a delta spec
MUST map to a test, or `tasks.md` states why not. For bugs, reproduce first
with the smallest command.

**Step 2. Inner loop.** Make the minimal diff and run only the targeted
tests. Fix failures at the root: MUST NOT weaken assertions, skip tests, mock
away the bug or raise timeouts blindly.

**Step 3. Fast static checks (before closing a task).** Run the linter,
formatter and type checker, then the fast guardrails: contract checks,
`openspec validate` and `python scripts/check_workspace.py`. Audit
`git status` and `git diff` for debug logs, temp files and unintended edits.

**Step 4. Broader regression (once, at the end).**
1. Run the full offline suite once after all edits.
2. Live E2E (LLM-driven UAT) is never part of this flow: section 13 governs
   it. Offline browser or integration checks, when UI or integration paths
   changed, run once per fix chain or milestone with clean isolated state
   under `.scratch/tmp/`. Output goes to `.scratch/reports/test/`.
3. Ask before anything that costs money, uses real credentials or calls live
   external services.

**Step 5. Tiered gates.**

| Tier | When | Checks | Target |
|---|---|---|---|
| 1 | Every edit | Targeted tests, syntax and type check | 1 to 10 s |
| 2 | Before closing a task, every PR push | Lint, types, full offline suite, guardrail scripts, `openspec validate` | 15 s to 2 min |
| 3 | Pre-merge, milestone | Packaging, offline browser and integration flows. Live E2E only per section 13, never scheduled | Minutes+ |

Run locally what CI runs. MUST NOT use `--no-verify` or disable a failing
check.

**Step 6. Sign-off.** MUST NOT call work fixed, passing or ready from reading
code alone.
1. Re-run the proving commands after the final edit. A later edit voids the
   run.
2. Report per command: the exact command, exit code, pass and fail counts.
3. State what was verified and what was not run.
4. Before `archive`, Tier 2 MUST have passed after the last edit and the
   report MUST go to the human, in the reply or PR description, not a new
   file.

## 9. Cleanup

Before finishing a task, MUST empty `.scratch/tmp/` and
`<tools>/scratch/<project>/`, remove abandoned experiments, and check
`git status --ignored`: nothing outside section 2, no EGM output in the root.
MUST NOT commit `.scratch/` or force-add ignored files.

## 10. Source of truth

Highest to lowest: production code (what the system does); `openspec/specs/`
(what it is agreed to do); active change artifacts and delta specs (proposed,
not authoritative until merged); `config.yaml`, contracts, READMEs and other
docs (context only); EGM, test and other reports (findings until resolved
through a change); `.scratch/` (nothing). On a change, its delta specs override `openspec/specs/` for the capabilities
they touch. If code and specs disagree, do not silently pick one or silently
fix the other: report it and propose a change, or ask.

## 11. Required `.gitignore` entries

```gitignore
.scratch/
/concepts_brief.md
/discussion_summary.md
/design_draft.md
/consolidated_review_report.md
/goldfish_review_report.md
/*_DRIFT_REPORT.md
```

The last six catch stray EGM output.

## 12. If unsure

1. Temporary or generated file: `.scratch/`.
2. Tool to install: ask, or use the tools directory.
3. Document: OpenSpec, or ask.
4. Cost, credentials, live services or any live E2E: ask.
5. Never create a new directory to resolve doubt.

## 13. Testing policy: live E2E (UAT) tests

The live E2E test (two personas driven by an LLM) is slow and expensive.
Never run it automatically after a change. Offline tests are the default
verification. The words "verify", "test" or "confirm" in a task are NOT a
request for an E2E run.

### Workflow after every change
1. Run the offline tests relevant to the change, and the full offline suite
   before finishing (addopts carry `-m 'not live'`; never pass your own `-m`).
2. Run statics: ruff, ruff format --check, mypy src.
3. Classify the change LOW / MEDIUM / HIGH (table below). FROZEN is a
   prohibition, not a class: prompts/personas are never changed without
   explicit user approval. One class per commit: split mixed changes.
4. Append an entry to docs/e2e_pending.md: date, commit SHA, one-line
   description, class, offline coverage.
5. Stop. Do not start an E2E unless a trigger below is met, and ask first.

### Risk classes (this repo's surfaces)
- LOW: deterministic renderer/QA/lint changes, docs/openspec artifacts,
  harness-script plumbing, report-only counters/wording.
- MEDIUM: front-matter fills, booking dedupe, state handling where offline
  mocks cover behaviour but may not match the live LLM exactly.
- HIGH: prompt surface/schemas, review roles, agent-loop/gap/critic budgets,
  interview elicitation, model config. Offline tests cannot fully confirm.
- FROZEN: prompts/personas (the oracle is an instrument). Do not change
  without explicit user approval.
- If unsure, classify one level higher. This does not by itself permit a leg.

### Triggers (when to PROPOSE an E2E)
- A named question the offline lanes cannot answer.
- A HIGH change finished, offline tests pass, AND the named question below
  is written down.
- A release gate: before a merge to main.
- The user asks for it.

The pending ledger is a justification list a proposed leg cites, NEVER the
trigger. There is no pending-count trigger and no scheduled runs.

### The named question (required before ANY launch)
Write it in the leg's launch_record.txt BEFORE launching:
1. The question, answerable only by a live run.
2. What result would change what we do next, and how.

"Confirm the fix works live" does not qualify. A good question names the
behaviour and the observable, for example: "Does the critic stop emitting
'degraded' under the new schema across a full interview?"

### Rules for running one
- Ask the user before launching, unless the user just asked. State: the
  trigger, the named question, the pending entries cited, and the expected
  duration.
- One run at a time; never back-to-back.
- Launch from a clean working tree (or a pinned git worktree) and record the
  tree's git SHA in launch_record.txt. Do not edit the launched tree while
  the leg runs; do offline work in another checkout or after launch.
- Pinned worktrees go in `<tools>/scratch/<project>/e2e/<sha>/`, not inside
  the repository. Remove with `git worktree remove` when the leg ends.
- Run scripts/e2e_preflight.py before launch. Details: docs/e2e_runbook.md.
- Hard caps per run: deadline <= 240 min, target <= 150 min. At the
  deadline, stop and report what completed.
- Verification semantics: a PASS confirms only entries whose commit SHA is
  contained in the launched tree. Later entries stay pending. "Verified"
  names the launched tree's SHA + run id, never "all pending".
- A failing E2E: do not start another live run. Use the ledger (HIGH entries
  first), reproduce offline, fix, add an offline test, then re-run once only
  if a trigger still applies.

### Reporting
In every status report, state the number of unverified HIGH entries and the
age of the oldest. If there are any, ask whether to propose a leg. Never
launch one without the user's answer.
