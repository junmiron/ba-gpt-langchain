# E2E Testing Policy: Revised Sprint Retrospective + Agent Instructions

*Date: 2026-12-05. Reviewer: revised against this repo's actual sprint history, not accepted as-is. Part 1 = retrospective discussion; Part 2 = agent instructions (paste into AGENTS.md once approved); Part 3 = ledger seeded with this sprint's real entries.*

---

## Part 1: Retrospective (sprint 2026-12-04 → 2026-12-05)

### What happened (real numbers, from the leg logs)

| Leg | Window | Duration | Outcome |
|---|---|---|---|
| `rearm_leg_20261204` attempts (17:22 + 18:15) | 17:22 → 19:07 | ~1h 45m | ended EXIT=1; harness problems debugged with more legs |
| `leg_r34_20261204` — `ba-20261204-210952-2b9ac6` | 22:09 → 00:02 (log; session id says 21:09 — see ledger caveat) | ~1h 53m | **PASS** (141 pp, QA all green) |
| `leg_fulltext_20261205` attempt 1 | 01:38 → 01:39 | ~1m | died: empty leg `prompts/` dir (my arm mistake) |
| `leg_fulltext_20261205` attempt 2 | 01:41 → 01:44 | ~3m | stopped by user |
| `leg_fulltext_20261205` final | ~01:47 | killed | stopped by user |

Total live-lane cost: ~3h 40m. ~1h 49m of it died or was stopped (the rearm
attempts on harness problems, plus today's three short attempts); the
113-minute PASS leg was legitimate — but its own artifacts then *revealed*
a defect (R7 truncation) whose fix had not yet landed.

### What the sprint proved

1. Offline re-renders from a stored session answered nearly every post-leg question without a single model call: full-text re-render (141 → 167 pp), ellipsis lines 302 → 122, wrapped-leak replay (0 → 7 on the broken leg, 0 on the clean leg), QA class conservation, lint replay (22 findings, 0 header family).
2. A live leg's *value* is not re-confirmation — it is a **named question** the offline lanes cannot answer. The last PASS leg's value was confirming the reviewer/instrument chain live; everything after it was measured offline.
3. Legs die on setup, not on measurement: attempt 1 died on an empty leg `prompts/` directory. The arm checklist must be part of the policy, not folklore.

### Principles

1. The live E2E is slow and expensive; it runs **only with a named question** the offline lanes cannot answer, stated before launching.
2. Offline tests are the default verification for every change.
3. The words "verify", "test", "confirm" in a task are NOT a request for an E2E run.
4. Small changes never get their own E2E; they accumulate in the pending ledger as a **justification list**, not as a trigger.
5. A scheduled E2E exists only for a release gate or a HIGH change with a stated goal — never as routine re-confirmation.

### Risk classes (grounded in THIS repo, not generic)

| Class | This repo's surfaces | Offline enough? |
|---|---|---|
| LOW | deterministic renderer/QA/lint changes (`spec.py`, `qa.py` report-only), docs/openspec artifacts, harness script plumbing (unit-tested), wording/counters | Yes — suite + re-render from stored session |
| MEDIUM | front-matter fills, booking dedupe, state handling where offline mocks cover behaviour but may not match the live LLM exactly | Yes, with some doubt — log it, cite it in a proposed leg |
| HIGH | prompt surface/schemas (`CriticVerdict` schema), review roles, agent-loop/gap/critic budgets, interview elicitation, model config | No — only a live lane shows model behaviour |
| Never | prompts/personas (`human_oracle.md.j2`) — the oracle is an instrument (E5, frozen); no change, no leg | n/a |

When unsure: classify one level higher. That alone does not permit a leg.

### Discussion answers (for the meeting)

1. Classes: the generic examples in the original draft misclassify everything HIGH here; use the repo-grounded table above.
2. Threshold: **remove the "10 pending entries" trigger.** The pending ledger is cited by a proposed leg, never triggers one. Trigger = named question + (HIGH change finished | release gate | user ask).
3. Runtime/budget caps: deadline ≤ 240 min (as configured); target ≤ 150 min for a proposed leg; rung timeout override 300 s; at deadline, stop and report what completed.
4. Cheap tier: **offline, not live mini-UAT.** Re-render from the stored session (`assemble_spec` → render → `audit_pdf`) + read-only DB probes + vision sweep. This tier answered almost everything today with zero model calls. Live smoke reserved for rare moments when live behaviour itself must be confirmed.
5. Nightly/weekly scheduled E2E: **NO.** Scheduled runs are re-confirmation — the pattern this sprint killed. Keep only a release gate before merge-to-main.

### Action items

- Remove "always run E2E" wording from AGENTS.md/memory/notes (done: memory standing-loop corrected 2026-12-05).
- Add Part 2 to AGENTS.md — DONE 2026-12-05: `AGENTS.md` created at repo root with the testing policy verbatim.
- Create `docs/e2e_pending.md` from Part 3, seeded below — DONE 2026-12-05.
- Set runtime/budget caps above.
- Adopt the offline cheap tier as the default "live-ish" check.
- Review after two sprints: runs per week, and how many caught something offline missed.

### How we will know it works

- E2E runs per week drop to ≤ 1 (release gate + named-question legs only).
- Every E2E failure traces to ledger entries with commit SHAs.
- An offline-safe bug that escapes live → reclassify that class HIGH.
- Pending ledger entries each carry a commit SHA; "Verified" names the launched tree's SHA + run id, not "all pending".

---

## Part 2: Agent instructions (paste into AGENTS.md)

```markdown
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
```

---

## Part 3: Ledger (docs/e2e_pending.md, seeded with this sprint's real entries)

```markdown
# E2E pending ledger

Changes since the last passing live E2E (`ba-20261204-210952-2b9ac6`).
Cleared per-tree: an E2E verifies only entries whose SHA matches the
launched tree; later entries stay pending.

## Pending

| Date | Commit | Change | Class | Offline coverage |
|---|---|---|---|---|
| 2026-12-05 | fe5b385 | R7 — register tables carry the record, uncut (full-text cells) | LOW | test_register_full_text.py + re-render 141→167 pp, ellipsis 302→122 |
| 2026-12-05 | d42104b | tasks 4.3+4.5 — band records name the physical page; leak scan sees wrapped rows | LOW | wrapped-leak replay 0→7 on broken leg, 0 on clean leg |
| 2026-12-05 | 37fafba | task 4.4 + #37-F1 — row-boundary splits not suspects; single figures recorded | LOW | test_qa_continuation_classes.py (5); re-audit splits 5 / unverified 2 |
| 2026-12-05 | bf55fde | queue 4.1 — critic schema stops offering 'degraded' (HIGH); driver log survives lost redirection (LOW) | HIGH + LOW | test_instrument_durability.py (4); schema-override unit-proved |
| 2026-12-05 | 39580fe | census line prints row_boundary_splits (#38-F4) | LOW | report-only, harness cli test |
| 2026-12-05 | f0aba2b | #39-F1/F2 — driver-log PID suffix; scratch_e2e mkdir | LOW | harness cli test |
| 2026-12-05 | 8d25544/0603895/e6b4dd1 | archive commits (openspec housekeeping) | LOW | validate --strict --all 7/7 |

## Verified

| Verified on | E2E run id | Config sha | Tree SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |

Note: every covered commit predates the 22:09:25 launch (git: 94c6372 21:25, 77b3bfe 21:28, b100be5 21:35, 60ece46 21:42), and the launched tree's git SHA was not recorded at launch — only the config sha (9827e84617811cba). Confirmed by config sha + run id + commit times; from now on launch_record.txt must include the git SHA.

Caveat found in review: the session id / output dir are named `210952` (21:09:52) while the leg log's own first line is `[22:09:25]` — a ~1 h discrepancy. The log is authoritative (its last line `[00:02:23]` matches the artifact mtimes), so the commits above predate the run. But had 21:09:52 been the real launch, 77b3bfe/b100be5/60ece46 would fall INSIDE the runtime window and their live coverage would be indeterminate — the store forensics (19 booked/17 rendered, sponsor blank) are consistent with both states. This ambiguity is exactly why the tree SHA must be recorded at launch.

## Offline cheap tier (default "live-ish" check)

Re-render from the stored session (assemble_spec → render → audit_pdf) +
read-only DB probes + vision sweep. Zero model calls. Used daily this sprint.
```