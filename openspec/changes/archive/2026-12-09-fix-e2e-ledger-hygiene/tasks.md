# Tasks

## 1. Ledger edits (docs/e2e_pending.md)

- [x] 1.1 Replace the `a580d75` row — the 1,336-char outlier — with the review's exact replacement text (verbatim from `review-input.md`; the review sanctions "use the text above"):

  ```text
  | 2026-12-08 | a580d75 | chore(workspace): phase 3 alignment, quarantine scratch trees, redirect tool caches, promote hygiene check | LOW | all exit 0: ruff check + format, mypy src, config_audit (0 dead/0 drift), doc_link_check (0 broken), openspec validate --all (10/0), check_workspace.py --strict (0/0), full offline suite 966 passed / 1 deselected (214 s). Run on a580d75 + dd391c2 with change-1 edits still uncommitted. |
  ```

  Verify: every cited count matches the original row's recorded evidence — validate 10/0, 966 passed / 1 deselected, 214 s (the row records 214.36 s), config_audit 0 dead/0 drift, doc_link 0 broken, check_workspace 0/0 — all confirmed against the pre-edit row text; the provenance caveat is present; no new commands or counts introduced. Note: "change-1" is the review's label for the change committed as `281b88b` (streamline-egm-openspec-workflow); kept verbatim per the instruction — the owner may prefer naming it.
  (evidence 2026-12-09: row replaced verbatim from review-input.md; post-edit length 427 chars — over the ~300 cap, but it is the review's own sanctioned text and the cap rule grandfathers pre-rule rows; every cited figure cross-checked against the pre-edit row's records: validate 10/0, 966 passed / 1 deselected, 214 s (row records 214.36 s), config_audit 0 dead/0 drift, doc_link 0 broken, check_workspace 0/0; provenance caveat "Run on a580d75 + dd391c2 with change-1 edits still uncommitted" present; inventory strings (893 files / 2,335 files / scratch_e2e note) removed from the ledger — they live in the archived align-workspace design.md :103/:106)

- [x] 1.2 Rewrite the HIGH-count paragraph (currently "**Unverified HIGH entries: 0.**" plus detail) to the review's headline, keeping the verbatim named question and the test detail below it, deduplicated:

  ```text
  **Unverified HIGH entries: 0. Accepted on offline coverage: 1** (`bf55fde`, owner,
  2026-12-07). The named question is carried as a double-check if a live leg runs for
  other reasons; it is not a trigger. Status reports: "0 open, 1 accepted (age N days)".
  Supporting record: `test_instrument_durability.py` (4/4) proves the embedded schema
  no longer advertises `degraded` and the post-parse reset is the backstop; the owner
  endorsed the named question — *"Across a full live interview, does the critic stop
  forging degraded verdicts under the new schema?"* — so a future leg can reuse it
  without re-deriving it.
  ```

  Verify: the first two sentences are the review's text verbatim; the bf55fde Pending row is untouched; the convention sentence ("0 open, 1 accepted (age N days)") is present; hard wrap matches the surrounding style. Interpretation flagged for the owner: the review's compression would drop the verbatim endorsed question, which section 13 wants a future leg to carry — strike this task to use the review text alone.
  (evidence 2026-12-09: headline + convention sentence + "not a trigger" clause are the review's text verbatim; the verbatim named question is kept below as the task prescribes — wrap-tolerant substring check True (it wraps across two lines); bf55fde Pending row byte-identical (present exactly once, 290 chars, no diff hunk touches it); test_instrument_durability.py 4/4 detail retained; hard wrap ~80 chars matches the surrounding paragraph style)

- [x] 1.3 Add the row-cap rule to the ledger header (after the existing header paragraph, before "## Pending"):

  ```text
  Rows are one-line descriptions (AGENTS.md section 13 step 4): about 300 characters
  max; the narrative belongs in the commit message or the change record. Rows
  committed before this rule stay as written.
  ```

  Verify: the header carries the cap as a format rule; no narrative added. (The review recommends "a cap of roughly 300 characters, with the narrative left in the commit message.")
  (evidence 2026-12-09: cap rule inserted after the existing header paragraph, before "## Pending"; read-back confirms it is a format rule only — no narrative added)

- [x] 1.4 [Extension beyond the review's letter — owner-strikeable] Apply the cap to the three rows written 2026-12-09 (currently 777/759/755 chars), replacing each with:

  ```text
  | 2026-12-09 | 33aab54 | docs(designs): implementation-status notes for the orphan-row + post-leg docs; SITEMAP row-2 'archived' + 11-24 'three authored changes' | LOW | docs-only (6 files +77/−2); Tier 2 all exit 0: pytest 966/1/1, ruff/format/mypy/config_audit/doc_link/check_workspace/validate |
  | 2026-12-09 | e500b26 | docs(readme): collected inaccuracies fixed in seven READMEs + scripts/README completed to 28 entries | LOW | docs-only (10 files +137/−25); every symbol claim greps-verified in source; Tier 2 all exit 0 (pytest 966/1/1) |
  | 2026-12-09 | c68dd89 | chore(scripts): retire two fixture-less pagination QA probes (completes the a580d75 follow-up); confirm_numbers stays; EGM.md + allowlist refreshed | LOW | probe re-run exit 0; doc_link 50/0/13; evidence-document gate green; Tier 2 all exit 0 (pytest 966/1/1) |
  ```

  Verify: each row <= ~300 chars; date/SHA/class/coverage fields all present; every count cited was actually run this session (the Tier 2 re-runs, the probe run, doc_link); the dropped narrative lives in the archived change records and the commit messages. Older rows (including `0804284` at 587 chars) are grandfathered — the owner may extend the cap to them with one word.
  (evidence 2026-12-09: three rows replaced with the task's exact text; post-edit lengths 298/246/286 — all ≤ ~300; date/SHA/class/coverage fields intact; every cited count was actually run this session (Tier 2 re-runs 966/1/1, the confirm_numbers probe re-run, doc_link 50/0/13 — all recorded in the archived change records); dropped narrative lives in the archived change records + commit messages; 0804284 (587 chars) grandfathered per the task note)

- [x] 1.5 Read back the full ledger and diff: verify the Pending table still has 17 rows (edited, none added/removed), no broken pipes or wrapped cells, the bf55fde row byte-identical, the Verified and Offline-cheap-tier sections untouched, and `git diff docs/e2e_pending.md` shows only intended edits.
  (evidence 2026-12-09: read-back + diff — Pending table 17 commit rows (the file's 18th `| 2026-` line is the `ba-20261204-210952-2b9ac6` run-id row under `## Verified`, untouched); zero broken pipes (every row 6 cells); bf55fde byte-identical (present exactly once, 290 chars, no diff hunk touches it); Verified + Offline-cheap-tier sections untouched (diff hunks cover only the header, the Pending rows and the HIGH paragraph); `git diff docs/e2e_pending.md` = 17 insertions / 12 deletions, exactly the five intended edits; the LF→CRLF git warning is cosmetic per the settled ruling)

## 2. Gates (single Tier 2 run after edits)

Shared evidence 2026-12-09 (single run, every command exit 0): doc_link_check 50 docs / 13 allow-listed patterns / 0 broken; check_workspace --strict 0 errors / 0 warnings (INFO: AGENTS.md 17,967 chars; validate passed); openspec validate --all 9 passed / 0 failed (this change carries the skip_specs INFO); ruff check "All checks passed!", ruff format --check 338 files, mypy src 41 files; pytest 966 passed / 1 deselected / 1 warning in 282.46 s.

- [x] 2.1 doc_link_check exit 0 (the ledger is one of the checked documents; expect 50 docs / 13 allow-listed patterns / 0 broken citations).
- [x] 2.2 check_workspace --strict: 0 errors / 0 warnings.
- [x] 2.3 openspec validate --all: 9/0 expected (7 specs + config/lifecycle + this change carrying the skip_specs INFO marker).
- [x] 2.4 ruff check + ruff format --check + mypy src: all exit 0 (vacuous for a .md-only diff; run per Tier 2).
- [x] 2.5 Full offline suite once: pytest exit 0, expect 966 passed / 1 deselected.

## 3. Owner-decided follow-ups (2026-12-09: "do both housekeeping-row consolidation, a row for 281b88b")

- [x] 3.1 Consolidated housekeeping row (review finding 3): replace the individual `17b653b` + `a580d75` rows with a single "workspace policy alignment (docs/chore, no product surface)" row listing `17b653b/a580d75/d2635e7/8e5fbe7` (slash-joined multi-SHA style per the `8d25544/0603895/e6b4dd1` precedent), extended as further housekeeping commits land. Reconciliation recorded: the review's finding-3 list includes change-1, but finding 1 + the owner's "a row for 281b88b" give it the standalone row of task 3.2 — double-listing would be redundant, so the consolidated row excludes it. `d524206` also excluded: it carried the deliverable-qa R13 spec sync — a spec event, not pure housekeeping; the owner may add it with one word.
  (evidence 2026-12-09: consolidated row at line 28 — 280 chars, ≤ ~300 cap; individual `17b653b` + `a580d75` rows replaced (both gone, read-back confirmed); slash-joined SHAs per the `8d25544/0603895/e6b4dd1` precedent; date cell "2026-12-07..09" — 17b653b=12-07, a580d75=12-08, d2635e7/8e5fbe7=12-09, all confirmed via `git show -s --date=short`; pipes intact; Pending row count 18 unchanged)
- [x] 3.2 Row for `281b88b` (review finding 1's deferred item): own row, class LOW. Evidence: the recorded 214.36 s run (966/1) whose tree covered change-1's content as uncommitted edits — the same provenance standard the sanctioned `a580d75` row uses ("Run on a580d75 + dd391c2 with change-1 edits still uncommitted"). File set verified via `git show --stat 281b88b`: 11 files (+462/−142) — AGENTS.md, openspec/config.yaml, scripts/check_workspace.py, .gitignore, docs/retrospectives/README.md + one retro, one design-doc path fix, the archived streamline change record; no src/, prompts/, tests/ or model config. The review preferred a clean-tree run ("ideally"); rejected here: a worktree at 281b88b would resolve `ba_agent` through the main venv's editable install (wrong tree), and a fresh run of a docs-only commit 19 commits back adds nothing — the recorded run's tree contained the commit's content, and the row states the provenance explicitly.
  (evidence 2026-12-09: row at line 29 — 280 chars, ≤ ~300 cap; file set verified via `git show --stat 281b88b`: 11 files +462/−142, all docs/config/harness — AGENTS.md, openspec/config.yaml, scripts/check_workspace.py, .gitignore, docs/retrospectives/README.md + RETROSPECTIVE-2026-11-10.md, one design-doc path fix, the archived streamline change record (×4); no src/, prompts/, tests/ or model config; date 2026-12-08 confirmed; evidence cites the recorded 214.36 s run (966/1) under the same provenance standard as the sanctioned a580d75 row)
- [x] 3.3 Verify + gates: read-back (Pending row count, new-row lengths <= ~300 per the header cap, pipes intact, `git diff` = intended edits only), then Tier 2 (doc_link, check_workspace --strict, validate --all, ruff/format/mypy, full pytest).
  (evidence 2026-12-09: read-back — Pending 18 rows (net zero: −2 individual rows replaced by +2), both new rows 280 chars ≤ ~300 cap, zero broken pipes (all 6 cells), bf55fde/HIGH headline/cap rule intact, `git diff` = exactly the three intended files (ledger 4++, proposal 6, tasks +6); Tier 2 single run all rc=0: doc_link 50/13/0, check_workspace --strict 0/0, validate --all 9/0, ruff check passed + format 338 files, mypy 41 files, pytest 966 passed / 1 deselected in 280.73 s)

## Workflow follow-up

- No commit from the agent (the review's "not commit" instruction plus the standing rule) — the owner commits.
- After the commit SHA exists: append the section-13 ledger row for this change (LOW, <= ~300 chars per the new cap — dogfooding), committed separately per the established pattern. Section 13 step 4's letter says append after every change; the review's point-3 spirit (housekeeping cannot justify a leg) makes the row arguably optional — default: append; the owner may waive it.
- Archive after the owner's word (skip_specs -> no delta specs -> sync not expected; reload openspec-archive-change and openspec-sync-specs before archiving — both were pruned at compaction).