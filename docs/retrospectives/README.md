# Retrospectives

How we run one, and the format it takes. A retrospective is a meeting. The agent prepares the evidence and drafts. The people decide what it means.

## Where files go

- Final retrospectives: `docs/retrospectives/RETROSPECTIVE-<date>.md`, dated by the last day of the window. Committed. Created only on request (AGENTS.md section 5).
- Draft and evidence pack: `.scratch/reports/retro/<date>/`. Never committed, never in the repository root.
- Retrospectives written before this standard stay as they are, apart from moving into this folder.

## Roles

- **Agent, before the meeting:** collects evidence, writes the draft with every number sourced, and lists open questions. It does not decide lessons or actions.
- **People, in the meeting:** correct the draft, decide the lessons and the actions.
- **Agent, after the meeting:** writes the final file, and turns each action into an OpenSpec change proposal when told to. It does not start the work.

## Evidence the agent collects (read-only, no model calls)

1. Window: previous retrospective date (or the first commit) to today. Commit range with first and last SHA.
2. Changes archived in the window (`openspec/changes/archive/`), and changes still active.
3. Ledger rows added and verified (`docs/e2e_pending.md`), live legs run with their run ids, and unverified HIGH entries with their age.
4. Test, type and lint results from the last full run: the command, exit code and counts. Re-run them if any file changed since.
5. Drift reports in `.scratch/reports/drift/` and their open findings.
6. Open follow-ups listed in the `design.md` of recently archived changes.
7. Commits and rework: reverts, fixups, files changed many times in the window.
8. Status of the previous retrospective's actions: done (with the change name), dropped, or open.

## Format

```markdown
# Retrospective: <first day> to <last day>

Window: <first SHA>..<last SHA>, <N> commits. Previous retrospective: <date or none>.
Changes archived: <names>. Live legs: <run ids or none>.

## Numbers
| Measure | Before | Now | Source (command or file) |
Every number has a source. A number without one is removed or marked [VERIFY],
and no [VERIFY] survives into the committed file.

## Previous actions
| Action | Status | Change or reason |

## What worked
Short items, each pointing to evidence.

## What did not work
Short items, each pointing to evidence. Facts first, causes second.

## Lessons
L1, L2, ... One sentence each. A lesson is something we would do differently, not
a description of what happened.

## Decisions made in the meeting
## Actions
Each action is the name of an OpenSpec change to propose, an owner, and
"proposed" or "dropped". No checklists and no TODO items live in this file.

## Promotions
For each lesson: config.yaml context, config.yaml rules, AGENTS.md, or none, and why.

## How we will know it works
A measurable signal with the command or file that shows it.
```

## Rules

1. **Evidence, not memory.** A claim about a number, a speedup, a count or a cause cites a command, a file or a run id. Matched measurements only: same input, same conditions. If it was not measured, the honest sentence says so.
2. **Short.** Two pages. Move detail into the change `design.md` files it refers to.
3. **No task lists.** Work becomes an OpenSpec change through the propose flow. The retrospective names the change and nothing else.
4. **Promotion is deliberate.** Only a lesson that is durable and that an agent cannot infer from the code goes into `context:` or `rules:` of `openspec/config.yaml`, at most three per retrospective, through an OpenSpec change. Everything in `context:` is injected into every planning request, so each line must earn its place. A one-off lesson stays in the retrospective.
5. **Policy lessons go to AGENTS.md** only when a rule would have prevented the problem. Check the size limit of AGENTS.md section 6 first and cut something before adding.
6. **Live E2E results** are cited by run id and launched tree SHA, never as "verified" in general (the ledger rule).
7. **Cleanup counts.** Probe data, background servers and leftover scratch files created in the window are listed with what was done about them.
8. **Commit** the final file as one docs-only commit. It is class LOW and gets one ledger row like any commit.

## Agent prompt for a retrospective

```text
Prepare a retrospective for the window since the previous one (or the first commit).
Follow docs/retrospectives/README.md. Collect the evidence listed there, re-run the
checks if any file changed, and write the draft to .scratch/reports/retro/<today>/draft.md
in the format given. Source every number; mark anything you could not verify as
[VERIFY]. Do not decide lessons or actions: list candidates as questions for the
meeting. Stop when the draft is ready and show me the three things you are least sure of.
```

After the meeting, give the agent your corrections and say: "Write the final file to
docs/retrospectives/RETROSPECTIVE-<date>.md and propose one OpenSpec change per action I
approved." Review the diff and commit.
