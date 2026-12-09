# E2E pending ledger

Changes since the last passing live E2E (`ba-20261204-210952-2b9ac6`).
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
| 2026-12-05 | fe5b385 | R7: register tables carry the record, uncut (full-text cells) | LOW | test_register_full_text.py + re-render 141→167 pp, ellipsis 302→122 |
| 2026-12-05 | d42104b | tasks 4.3+4.5: band records name the physical page; leak scan sees wrapped rows | LOW | wrapped-leak replay 0→7 on broken leg, 0 on clean leg |
| 2026-12-05 | 37fafba | task 4.4 + #37-F1: row-boundary splits not suspects; single figures recorded | LOW | test_qa_continuation_classes.py (5); re-audit splits 5 / unverified 2 |
| 2026-12-05 | bf55fde | queue 4.1: critic schema stops offering 'degraded' (HIGH) + driver log survives lost redirection (LOW). **Mixed commit: treated as HIGH.** | HIGH | test_instrument_durability.py (4); schema-override unit-proved; **accepted on offline coverage (owner 2026-12-07)** |
| 2026-12-05 | 39580fe | census line prints row_boundary_splits (#38-F4) | LOW | report-only, harness cli test |
| 2026-12-05 | f0aba2b | #39-F1/F2: driver-log PID suffix; scratch_e2e mkdir | LOW | harness cli test |
| 2026-12-05 | 8d25544/0603895/e6b4dd1 | archive commits (openspec housekeeping) | LOW | validate --strict --all 7/7 |
| 2026-12-05 | 207733d | scripts/e2e_preflight.py created — the runbook arm checklist enforced instead of prose (policy action item); fixes the red docs gate the e830e2d consolidation introduced (4 broken citations). Landed as a standalone chore(e2e) commit, separate from the docs commits | LOW | doc_link_check exit 0; evidence test green; ruff+format+mypy clean; full suite 966/1; preflight negative-path smoke exit 1 |
| 2026-12-07 | 1d3d6ce | scripts/doc_link_check.py — skip `scratch/` in the bare-cite file index; bare cites resolve against the live tree only, never stale snapshots (Q5.4). Measured: 529/548 bare cites retarget from archived copies, **0 verdict changes** — none stop false-passing, nothing to sweep | LOW | doc_link_check exit 0 (0 broken citations, 49 docs); ruff+format clean; gate test asserts the same exit-0 |
| 2026-12-07 | 885fa11 | uv.lock — sync with pyproject.toml's `local-embed` extra (`fastembed>=0.9`), stale since 2aaa763; `uv lock` (0.13.7) adds fastembed 0.9.1 + its transitive tree (14 packages) | LOW | uv lock in sync (re-run no-op); `import ba_agent` OK; diff = fastembed optional-extra tree only, **no existing package version changed**; full offline suite **966/1 green** (re-run — the first run's single failure was a flaky suite-context HTTP-interview test that passes isolated and on re-run) |
| 2026-12-07 | 9858502 | tests/test_api.py — flaky HTTP-interview test hardened against the transient Windows socket reset (WinError 10054) the `_get` helper already documents: the decisive artifact-detail + download GETs route through `_get`; the answer/approve POSTs re-read loop state on a dropped response instead of failing. Test-only — no product surface; engine busy/duplicate handling unchanged | LOW | full offline suite **966/1 green** post-fix (216s); ruff + format + mypy src clean |
| 2026-12-07..09 | 17b653b/a580d75/d2635e7/8e5fbe7/b1aa5de | workspace policy alignment (docs/chore, no product surface) + archive renames; extended as housekeeping lands | LOW | Tier 2 evidence recorded per commit (change records + commit messages); no src/prompts/model config touched |
| 2026-12-08 | 281b88b | chore(workspace): streamline EGM-OpenSpec workflow (AGENTS.md, config.yaml, hygiene script, gitignore, retrospectives README, archived record) | LOW | suite 966/1 in 214.36 s — recorded run on a580d75 + dd391c2 + these edits uncommitted; docs/chore only |
| 2026-12-09 | 0804284 | docs(designs): the four minor anchor/metric notes from the 2026-12-09 §5 drift triage (post-leg :139/:208 → workflow.py:1354; explore-post-update :94 date-note; print-parity :339 date-anchor; 11-28 :99 probe.md.j2 note) + OpenSpec change fix-stale-citations carrying the deliverable-qa R13 anchor delta (askable_text() in _step_review; syncs into the spec at archive time) | LOW | diff audit: exactly the 4 docs, 5+/5−; gates all exit 0 — ruff/format/mypy clean, doc_link_check 50/0, validate --all 9/0, check_workspace --strict 0/0, pytest 966/1/1 in 220.64 s |
| 2026-12-09 | 33aab54 | docs(designs): implementation-status notes for the orphan-row + post-leg docs; SITEMAP row-2 'archived' + 11-24 'three authored changes' | LOW | docs-only (6 files +77/−2); Tier 2 all exit 0: pytest 966/1/1, ruff/format/mypy/config_audit/doc_link/check_workspace/validate |
| 2026-12-09 | e500b26 | docs(readme): collected inaccuracies fixed in seven READMEs + scripts/README completed to 28 entries | LOW | docs-only (10 files +137/−25); every symbol claim greps-verified in source; Tier 2 all exit 0 (pytest 966/1/1) |
| 2026-12-09 | c68dd89 | chore(scripts): retire two fixture-less pagination QA probes (completes the a580d75 follow-up); confirm_numbers stays; EGM.md + allowlist refreshed | LOW | probe re-run exit 0; doc_link 50/0/13; evidence-document gate green; Tier 2 all exit 0 (pytest 966/1/1) |
| 2026-12-09 | 43337e3 | docs(e2e): ledger hygiene — a580d75 row → sanctioned text, HIGH headline counts accepted bf55fde, ~300-char cap rule, three 2026-12-09 rows trimmed | LOW | Tier 2 all exit 0: doc_link 50/13/0, check_workspace 0/0, validate 9/0, ruff/format/mypy, pytest 966/1 in 270.44 s |
| 2026-12-09 | 834bbd7 | docs(e2e): ledger follow-up — housekeeping consolidation row + standalone 281b88b row (review findings 3+1, owner-decided) | LOW | Tier 2 all exit 0: doc_link 50/13/0, check_workspace 0/0, validate 9/0, ruff/format/mypy, pytest 966/1 in 254.94 s |
| 2026-12-09 | 4254590 | redirect-e2e-outputs: E2E outputs/record/driver log → .scratch/reports/e2e/<run-id>/; scratch_e2e/ (1,770 files/303M) quarantined under the change folder; cited run ba-20261204-210952-2b9ac6 → quarantine/scratch_e2e/leg_r34_20261204/outputs/ | LOW | pytest 966/1/1 |
| 2026-12-09 | 8d43825/92bfb62/c012731 | workspace hygiene batch: archive redirect-e2e-outputs; dead .gitignore cleanup; allow-file entries for retired paths; runtime dirs purged (~413M, owner decision) | LOW | pytest 966/1d in 213.35 s; doc_link 50/18/0; check_workspace 0/0 |
| 2026-12-09 | 8d61641/4977d72 | docs: scripts/EGM.md contract refresh (redirect re-point + qa frozen-input removal, bootstrap run 1/3) + README EGM inventory links the 8 contracts (item 2) | LOW | pytest 966/1d in 222.80 s; doc_link 50/18/0; README link sweep 0 broken |

**Unverified HIGH entries: 0. Accepted on offline coverage: 1** (`bf55fde`, owner,
2026-12-07). The named question is carried as a double-check if a live leg runs for
other reasons; it is not a trigger. Status reports: "0 open, 1 accepted (age N days)".
Supporting record: `test_instrument_durability.py` (4/4) proves the embedded schema
no longer advertises `degraded` and the post-parse reset is the backstop; the owner
endorsed the named question — *"Across a full live interview, does the critic stop
forging degraded verdicts under the new schema?"* — so a future leg can reuse it
without re-deriving it.

## Verified

| Verified on | E2E run id | Tree config sha | Launched tree git SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |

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