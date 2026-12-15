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

> Do not edit inside an OpenSpec-managed block (marker comments) if this file
> has one. This policy lives outside it.

## 1. OpenSpec structure (unmodified)

```text
openspec/
├── config.yaml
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
`openspec/project.md`, never create it.

1. MUST NOT add anything under `openspec/` beyond this structure. No scratch,
   memory or artifacts folders there.
2. Everything directly under `openspec/changes/` except `archive/` is an
   active change. Create and archive changes only through the OpenSpec skills
   (`openspec-propose`, `openspec-archive-change`, and so on), never by hand
   or with bare CLI commands (they skip lifecycle actions). Names are
   kebab-case and verb-led (`add-sso`).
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
| Temp, scratch, drafts, reports, test and tool output | `.scratch/` (section 3) |
| Shared tools for agents | Tools directory (section 4) |
| Code contracts per directory | `EGM.md` or `README.md` there (section 7) |
| E2E policy, runbook, ledger; retrospectives | `docs/e2e_*.md`, `docs/retrospectives/` (section 5) |

Anything not listed has no home: ask, do not invent a location.

## 3. The `.scratch/` folder

`.scratch/` at the repository root is the only place for temporary files,
scratch work, working drafts, generated reports and tool output. It is
gitignored and never authoritative.

```text
.scratch/
├── tmp/                    # throwaway; emptied after every task
├── changes/_pending/       # before a change exists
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
4. Run commands from the repository root; confirm first if another working
   directory is needed.
5. For tools that need temp space, set `TEMP`, `TMP` and `TMPDIR` to the
   absolute path of `.scratch/tmp` for that command. Point reports and caches
   of test runners, linters and coverage at `.scratch/reports/` or
   `.scratch/cache/`. Exception to rule 3:
   pytest's own tmp dir stays on the system temp dir (about 25x slower on D:).
6. Use `.scratch/changes/<change-name>/` for the change the task belongs to
   (ask if unclear). Before archiving, anything worth keeping MUST already be
   in the change's artifacts; then delete that folder.

## 4. Shared tools directory

The tools directory is `D:\Code\Tools` (WSL: `/mnt/d/Code/Tools`), outside
every repository.

1. Install tools the agent needs under `<tools>/<tool-name>/`.
2. Prefer portable installs or installer options that set the location. If a
   tool can only install globally or into the user profile, ask first.
3. Shared tool caches go in `<tools>/cache/<tool-name>/`.
4. MUST NOT install tools into a repository, the drive root, the user profile
   or `AppData`. Project dependencies stay with the project.
5. MUST NOT put project documents in the tools directory or modify any other
   repository under `D:\Code\`.
6. Record every install in `<tools>/MANIFEST.md` (name, version, date, why).
7. If the tools directory does not exist, ask.
8. Tools that need working files outside the repository (`egm-bootstrap`
   workers, pinned E2E worktrees) use `<tools>/scratch/<project>/<tool>/`.
   Delete the contents when the run ends.

## 5. No parallel documentation

OpenSpec is the only home for plans, requirements, designs, tasks and
decisions. MUST NOT create plans, designs, notes, ADRs, TODO lists, drafts or
reports as files outside the locations in section 2, including the repository
root and `docs/`.

**Permanent exceptions:** `docs/e2e_*.md` (policy, runbook, pending ledger;
edit only as section 13 says) and `docs/retrospectives/` (only on request,
format in its README). On explicit request only: the project's own `README.md`, an already
existing docs folder, and the directory contracts of section 7.

## 6. Harnesses and subagents

This policy applies in opencode and Hermes Agent, and to every subagent.

1. Start the harness from the repository root (Hermes reads one context file,
   from the working directory).
2. Subagents may not receive this file: put the location rules of sections 3
   and 4 in the delegation prompt. They return text unless told to write a
   file at a given path.
3. Harness state (`~/.hermes/`, `~/.config/opencode/`, memory and skill
   stores) belongs to the harness. Never store project files there.
4. Keep this file under 18,000 characters: Hermes truncates above 20,000 and
   drops the middle.
5. Hermes prefers `.hermes.md` and `AGENTS.override.md` over this file. Do not
   create them.

## 7. EGM and OpenSpec

EGM skills run alongside OpenSpec. Lifecycle actions in `openspec/config.yaml`
place them in the flow: when an OpenSpec skill offers one, follow it.

**Authorization.** An EGM run needs the human's yes to an offer naming the
skill and target; yes, ok or an option number authorizes that one run. A
standing approval ("auto-review this change, up to 2 rounds") covers only what
it names. Agents MUST NOT start an EGM skill nobody offered or asked
for, exceed what was accepted, or answer the skill's own approval questions
(for example more than 15 directories): pass those to the human.

**Checkpoints.** When a step ends, report the result in two lines, offer the
next step with a default and alternatives, and wait for a one-word answer.
Never make the human type commands or paths; do not ask about steps this
policy requires (such as Tier 2).

EGM writes to the repository root or `docs/designs/` by default. Give the
skill these locations explicitly (`hermes-egm` may differ):

| Output | Required location |
|---|---|
| Brief, draft, review reports | `.scratch/changes/<change>/` or `_pending/` |
| Final design | `openspec/changes/<change>/design.md` |
| `*_DRIFT_REPORT.md` | `.scratch/reports/drift/` |
| `EGM.md` or `README.md` (bootstrap) | Each source directory |
| Bootstrap worker logs | `<tools>/scratch/<project>/egm-bootstrap/` |

MUST NOT use "Publish as RFC" (writes to `docs/designs/`); a brief becomes a
proposal via `openspec-propose`. After a run, check the root and `docs/`.

**Bootstrap:** a named subtree, not the root; `target_filename=EGM.md` if it
has READMEs; clean tree; the human commits. **Drift** is read-only and skips
active changes; fix a spec through an OpenSpec change, never in
`openspec/specs/`. Contracts hold no requirements.

## 8. Testing, CI and verification

Fast feedback while developing, evidence before any claim of success. Use the
project's existing runner, linter and type checker; ask before adding tools.

**Step 1. Read first.** Inspect the code, tests and fixtures around the
target and decide what proves the change. For bugs, reproduce first with the
smallest command.

**Step 2. Inner loop.** Make the minimal diff and run only the targeted
tests. Fix failures at the root: MUST NOT weaken assertions, skip tests, mock
away the bug or raise timeouts blindly.

**Step 3. Fast static checks (before closing a task).** Run the linter,
formatter and type checker, then the guardrails (`openspec validate`,
`python scripts/check_workspace.py`). Audit `git status` and `git diff` for
debug logs, temp files and unintended edits.

**Step 4. Broader regression (once, at the end).**
1. Run the full offline suite once after all edits.
2. Live E2E is never part of this flow: section 13 governs it. Offline
   browser or integration checks run once per fix chain or milestone,
   isolated under `.scratch/tmp/`, output in `.scratch/reports/test/`.
3. Ask before anything that costs money, uses real credentials or calls live
   external services.

**Step 5. Tiered gates.**

| Tier | When | Checks |
|---|---|---|
| 1 | Every edit | Targeted tests, syntax and type check (seconds) |
| 2 | Before closing a task, every PR push | Lint, types, full offline suite, guardrails, `openspec validate` (under 2 min) |
| 3 | Pre-merge, milestone | Packaging, offline browser and integration flows. Live E2E only per section 13, never scheduled |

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
`<tools>/scratch/<project>/` except entries protected by 9a, remove abandoned
experiments, and check `git status --ignored` (nothing outside section 2, no EGM
output in the root). MUST NOT commit `.scratch/` or force-add ignored files.

9a. **Protected E2E worktrees.** Cleanup MUST NOT delete, unlock or empty a
pinned leg worktree under `<tools>/scratch/<project>/e2e/<sha>/` that is
`git worktree lock`ed or named by a running leg's `launch_record.txt` —
including a blanket "empty `<tools>/scratch/<project>/`" pass. Only its owning
session removes it post-run (unlock, then `git worktree remove`). A cleanup
session lists that `e2e/` dir, skips locked entries, and reports every skip. A
directory containing a `.git` file is never an "abandoned experiment" unless its
owning session says so.

## 10. Source of truth

Highest to lowest: production code (what the system does); `openspec/specs/`
(what is agreed); active change artifacts and delta specs (proposed, not
authoritative until merged); `config.yaml`, contracts, READMEs, other docs
(context only); EGM, test and other reports (findings); `.scratch/`
(nothing). On a change, its delta specs
override `openspec/specs/` for the capabilities they touch. If code and specs
disagree, report it and propose a change, or ask.

## 11. Required `.gitignore` entries

```gitignore
.scratch/
/concepts_brief.md
/discussion_summary.md
/design_draft.md
/*_report.md
/*_DRIFT_REPORT.md
```

## 12. If unsure

1. Temporary or generated file: `.scratch/`. Tool: ask, or use the tools
   directory. Document: OpenSpec, or ask.
2. Cost, credentials, live services or live E2E: ask, unless section 13
   pre-authorizes it.
3. Never create a directory to resolve doubt.
4. Missing or garbled input (for example an unfilled placeholder): if the
   facts to fill it exist in the repo or the conversation, draft it, mark what
   you derived and ask for confirmation in the same reply; do not stop. Stop
   only for a missing decision, secret or evidence you cannot verify. Never
   invent evidence (commands, counts, run ids).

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
- The user asks for it, including a request to confirm a list of pending
  entries.

The pending ledger is a justification list a proposed leg cites, NEVER the
trigger: the agent never launches because entries are pending. There is no
pending-count trigger and no scheduled runs.

### The named question (required before ANY launch)
Write it in the leg's launch_record.txt BEFORE launching:
1. The question, answerable only by a live run.
2. What result would change what we do next, and how.

"Confirm the fix works live" does not qualify. A good question names the
behaviour and the observable, for example: "Does the critic stop emitting
'degraded' under the new schema across a full interview?"

For a leg the user asked for to confirm a batch of entries, the agent writes
the question itself in launch_record.txt before launching: which entries
(SHAs), the observable that shows each holds live, and what it does if one
fails. The user's request supplies the purpose; the agent supplies the
specifics.

### Rules for running one
- Ask the user before launching, unless the user just asked or an unattended
  authorization below covers it. State: the trigger, the named question, the
  pending entries cited, and the expected duration.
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

### Unattended legs (pre-authorization)
The user may authorize one leg in advance, for example overnight:
"Authorized unattended leg: confirm <entries or all pending>, endpoint
<url and model, or as in the runbook>, window <start to deadline>." The agent
then launches without asking, within these bounds:
- One run and the hard caps above. No re-run, no second leg.
- Endpoint and model exactly as authorized, via a leg-local config copy under
  the leg root, never by editing the repository config. If the endpoint is
  down or serves another model, stop and report.
- A dirty tree is not a blocker: launch from a pinned worktree at HEAD. Never
  commit, stash or edit the user's changes.
- The preflight must pass. If it fails, stop and report; do not repair
  repository files.
- No prompt or persona changes.
The authorization ends with its window and covers that run only. Agents MUST
NOT assume one; at the end of a session with pending entries they MAY offer
one and wait for the answer.

### Reporting
In every status report, state the number of unverified HIGH entries and the
age of the oldest. If there are any, ask whether to propose a leg. Never
launch one without the user's answer or an authorization above. After an
unattended leg, report the run id, the launched SHA, a verdict per entry
(confirmed, failed or not covered) and the next action.
