# AGENTS.md

Agent instructions for this repository. Full policy, rationale and sprint
provenance: `docs/e2e_policy_20261205.md` (the single canonical policy).
Launch runbook: `docs/e2e_runbook.md`. Pending-change ledger:
`docs/e2e_pending.md`.

## Testing policy: live E2E (UAT) tests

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