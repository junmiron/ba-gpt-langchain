# E2E pending ledger

Changes since the last passing live E2E (`ba-20261209-121438-526c30`).
Cleared per-tree: an E2E verifies only entries whose SHA is contained in
the launched tree; later entries stay pending. Canonical policy:
`docs/e2e_policy_20261205.md`; agent rules in `AGENTS.md`; runbook in
`docs/e2e_runbook.md`.

Rows are one-line descriptions (AGENTS.md section 13 step 4): about 300 characters
max; the narrative belongs in the commit message or the change record. Rows
committed before this rule stay as written.

## Pending

| Date | Commit | Change | Class | Offline coverage |
|---|---|---|---|---|

**Unverified HIGH entries: 0. Pending entries: 0.** All rows cleared by leg
ba-20261209-121438-526c30 (2026-12-09, PASS, launched tree 33c4082). bf55fde was
accepted on offline coverage (owner 2026-12-07) and is now live-confirmed: across
the full interview the critic emitted zero 'degraded' verdicts (the sole log/DB
occurrence of the word is spec prose plus its fix_hint). The named question is
spent — a future leg needs a fresh trigger.

## Verified

| Verified on | E2E run id | Tree config sha | Launched tree git SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |
| 2026-12-09 13:14:12 → 13:41:35 local, 27.4 min (PASS) | ba-20261209-121438-526c30 | c702f76c4f83608e | 33c4082d59b70280482d699549ce5c50e5b12278 | All 31 pending SHAs (fe5b385…4977d72 — the rows this commit removes; every one an ancestor of the launched tree), incl. HIGH bf55fde — named question held live: 0 'degraded' verdicts in log/DB |

Note: every covered commit predates the 22:09:25 launch (git: 94c6372 21:25,
77b3bfe 21:28, b100be5 21:35, 60ece46 21:42), and the launched tree's git
SHA was not recorded at launch — only the config sha. Confirmed by config
sha + run id + commit times; from now on launch_record.txt must include the
git SHA.

Caveat (from the 2026-12-05 review): the session id / output dir are named
`210952` (21:09:52) while the leg log's first line is `[22:09:25]` — a ~1 h
discrepancy. The log is authoritative (its last line `[00:02:23]` matches the
artifact mtimes), so the commits above predate the run. Had 21:09:52 been the
real launch, 77b3bfe/b100be5/60ece46 would fall inside the runtime window and
their live coverage would be indeterminate — the store forensics (19 booked /
17 rendered, sponsor blank) are consistent with both states. This is why the
tree SHA must be recorded at launch.

## Offline cheap tier (default "live-ish" check)

Re-render from the stored session (assemble_spec → render → audit_pdf) +
read-only DB probes + vision sweep. Zero model calls. Used daily this sprint.