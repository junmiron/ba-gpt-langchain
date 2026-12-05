# AGENTS.md

Agent instructions for this repository. Policy provenance: sprint
retrospective 2026-12-05, `docs/RETROSPECTIVE-E2E-POLICY.md` (approved
revised version). Pending-change ledger: `docs/e2e_pending.md`.

## Testing policy: live E2E (UAT) tests

The live E2E test (two personas driven by an LLM) is slow and expensive.
Never run it automatically after a change. Offline tests are the default
verification. The words "verify", "test" or "confirm" in a task are NOT a
request for an E2E run.

### Workflow after every change
1. Run the offline tests relevant to the change, and the full offline suite
   before finishing (addopts carry `-m 'not live'`; never pass your own `-m`).
2. Run statics: ruff, ruff format --check, mypy src.
3. Classify the change LOW / MEDIUM / HIGH (repo-grounded table, below).
4. Append an entry to the pending ledger (docs/e2e_pending.md): date,
   one-line description, class, offline coverage, and the commit SHA.
5. Stop. Do not start an E2E unless a trigger below is met, and ask first.

### Risk classes (this repo's surfaces)
- LOW: deterministic renderer/QA/lint changes, docs/openspec artifacts,
  harness-script plumbing (unit-tested), report-only counters/wording.
- MEDIUM: front-matter fills, booking dedupe, state handling where offline
  mocks cover behaviour but may not match the live LLM exactly.
- HIGH: prompt surface/schemas, review roles, agent-loop/gap/critic budgets,
  interview elicitation, model config. Offline tests cannot fully confirm.
- Never: prompts/personas — the oracle is an instrument (E5, frozen).
- If unsure, classify one level higher. This does not by itself permit a leg.

### Triggers (when to PROPOSE an E2E)
- A named question the offline lanes cannot answer (stated BEFORE launching).
- A HIGH change finished and offline tests pass, with a stated goal.
- A release gate: before a merge to main.
- The user asks for it.

The pending ledger is a justification list a proposed leg cites — NEVER the
trigger. There is no pending-count trigger.

### Rules for running one
- Ask the user before launching, unless the user just asked. State: the
  trigger, the pending entries cited, the named goal, and expected duration.
- One run at a time; never back-to-back; no scheduled/nightly/weekly runs.
- Hard caps per run: deadline ≤ 240 min, target ≤ 150 min, rung timeout
  override 300 s. At the deadline, stop and report what completed.
- Arm checklist BEFORE launch (a leg must not die on setup):
  config absolute `paths:` repointed to the leg root; full copy of repo
  `prompts/` staged into the leg root (TemplateNotFound dies on an empty dir);
  gateway probe run and its stdout+cmd saved to the leg root; launch_record.txt
  with the config sha AND the tree's `git rev-parse HEAD` (without the tree
  SHA, post-leg verification cannot prove which code ran); driver log opened
  with PID suffix; scratch_e2e/ mkdir'd.
- Legs run with persist_on_release; BA_CONFIG exported as a Windows path
  (cygpath -w), unset before offline pytest (env persists).
- While an E2E is running, continue offline work; do not poll live transcripts.
- Verification semantics: a PASS confirms entries whose commit SHA matches
  the launched tree. Entries landing after the launch stay pending. "Verified"
  names the launched tree's SHA + run id — never "all pending".
- A failing E2E: do not start another live run. Use the ledger (HIGH entries
  first), reproduce offline, fix, add an offline test, then re-run once only
  if a trigger still applies.
- While an E2E is running, do not wait idle: continue offline work or report
  and stop.