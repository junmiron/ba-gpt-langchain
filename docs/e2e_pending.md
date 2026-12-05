# E2E pending ledger

Changes since the last passing live E2E (`ba-20261204-210952-2b9ac6`).
Cleared per-tree: an E2E verifies only entries whose SHA matches the
launched tree; later entries stay pending. Policy: `AGENTS.md` § Testing
policy; provenance: `docs/RETROSPECTIVE-E2E-POLICY.md`.

Since 2026-12-05 every launch_record.txt must also carry the tree's
`git rev-parse HEAD` — the last leg's record shows why (session id says
21:09:52, the leg log says 22:09:25; the ambiguity is unresolvable after
the fact).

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

Note: every covered commit predates the 22:09:25 launch (git: 94c6372 21:25,
77b3bfe 21:28, b100be5 21:35, 60ece46 21:42), and the launched tree's git SHA
was not recorded at launch — only the config sha (9827e84617811cba).
Confirmed by config sha + run id + commit times; from now on
launch_record.txt must include the git SHA.

Caveat found in review: the session id / output dir are named `210952`
(21:09:52) while the leg log's own first line is `[22:09:25]` — a ~1 h
discrepancy. The log is authoritative (its last line `[00:02:23]` matches the
artifact mtimes), so the commits above predate the run. But had 21:09:52 been
the real launch, 77b3bfe/b100be5/60ece46 would fall INSIDE the runtime window
and their live coverage would be indeterminate — the store forensics
(19 booked/17 rendered, sponsor blank) are consistent with both states. This
ambiguity is exactly why the tree SHA must be recorded at launch.

## Offline cheap tier (default "live-ish" check)

Re-render from the stored session (assemble_spec → render → audit_pdf) +
read-only DB probes + vision sweep. Zero model calls. Used daily this sprint.