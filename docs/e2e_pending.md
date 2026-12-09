# E2E pending ledger

Changes since the last passing live E2E (`ba-20261204-210952-2b9ac6`).
Cleared per-tree: an E2E verifies only entries whose SHA is contained in
the launched tree; later entries stay pending. Canonical policy:
`docs/e2e_policy_20261205.md`; agent rules in `AGENTS.md`; runbook in
`docs/e2e_runbook.md`.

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
| 2026-12-07 | 17b653b | docs(agents): adopt combined AGENTS.md — OpenSpec workspace policy (sections 1-12) + live E2E policy (section 13, preserved verbatim); add section 11 .gitignore entries | LOW | merge-fidelity: section 13 body verbatim-identical to the prior AGENTS.md (only the 3 allowed diffs); 17,390 chars, under the 18,000 Hermes limit; workspace-hygiene check: gitignore ERROR + safety-net WARN cleared, .scratch/ now ignored; AGENTS.md byte-identical (sha256) to the M1-approved merge source |
| 2026-12-08 | a580d75 | chore(workspace): phase 3 alignment - quarantine scratch trees, redirect tool caches, promote hygiene check | LOW | full re-run after the last edits, every step exit 0: ruff check (exit 0) + ruff format --check (exit 0, 163 files); mypy src (exit 0, 41 files); config_audit (exit 0, 0 dead/0 drift on 77 fields); doc_link_check (exit 0, 50 docs, 0 broken); openspec validate --all (exit 0, 10 passed/0 failed); check_workspace.py --strict (exit 0, 0 errors/0 warnings; AGENTS.md 17,967 chars); full offline suite (exit 0): 966 passed / 1 deselected / 1 warning / 214.36 s. Run covered the tree as it stood at this re-run: a580d75 + dd391c2 (committed) plus the uncommitted working tree (the streamline-egm-openspec-workflow change and its artifacts — AGENTS.md, scripts/check_workspace.py, .gitignore, openspec/config.yaml incl. the operations-guidance YAML fix, docs/retrospectives/ move + README; the align-workspace design.md/tasks.md edits; and this ledger-row draft). e2e_outputs/ (893 files, 81 MB, 2026-11-09 to 2026-12-02) and scratch/ (2,335 files) quarantined under .scratch/changes/align-workspace-with-agents-policy/quarantine/ (out of the tree); scratch_probe/ and .scratch_probe/ quarantined (U2); scratch_e2e/ held at root unchanged; the pagination QA scripts that read scratch/ are a follow-up |
| 2026-12-09 | 0804284 | docs(designs): the four minor anchor/metric notes from the 2026-12-09 §5 drift triage (post-leg :139/:208 → workflow.py:1354; explore-post-update :94 date-note; print-parity :339 date-anchor; 11-28 :99 probe.md.j2 note) + OpenSpec change fix-stale-citations carrying the deliverable-qa R13 anchor delta (askable_text() in _step_review; syncs into the spec at archive time) | LOW | diff audit: exactly the 4 docs, 5+/5−; gates all exit 0 — ruff/format/mypy clean, doc_link_check 50/0, validate --all 9/0, check_workspace --strict 0/0, pytest 966/1/1 in 220.64 s |
| 2026-12-09 | 33aab54 | docs(designs): implementation-status notes — the orphan-row doc now names its shipped change (fix-pdf-table-orphan-rows, archived 2026-12-03; F1-F9 + the 295/295 acceptance re-render) and the post-leg doc names its landing record (bababe4; no change carries it); SITEMAP delivery row-2 → 'applied, live-measured and archived' + the 11-24 index row → 'three authored and archived changes (4-5 named-only, still unauthored)'. Change dir add-implementation-notes-and-fix-minors rides the commit | LOW | docs-only diff (6 files, +77/−2); Tier 2 re-run on the final tree, all exit 0: pytest 966/1/1 in 280.05 s; ruff / format (169 files) / mypy (41 files) / config_audit 77-0-0 / doc_link 50 docs-13 patterns-0 broken / check_workspace 0-0 / validate 11-0 |
| 2026-12-09 | e500b26 | docs(readme): the readme-imprecisions list applied — real __all__ re-exports (tools, server, roles), the ChatContext.mutate lock invariant + the package caps, merge_triage's source_channel, the CRITIC_SPEC_* budget names, the final_pass public surface, build_html cover / audit_pdf engine, renderFinalGateCard, the mermaid_utils + sanitize completions; scripts/README.md qualified (ten scripts never mention sys.path, four lack parents[1]), the qa/ subdirectory claim corrected, and 20 purpose-level entries complete it to all 28. Change dir fix-readme-imprecisions rides the commit | LOW | docs-only diff (10 files, +137/−25); every symbol claim greps-verified in source pre-edit (no .py file touched); the same Tier 2 re-run green |
| 2026-12-09 | c68dd89 | chore(scripts): retire scripts/qa/pagination_flow_acceptance.py + scripts/qa/pagination_rerender_determinism.py — their fixtures died with the scratch/goldfish quarantine, completing the a580d75 follow-up; scripts/qa/pagination_confirm_numbers.py stays (re-run exit 0, bands 31.0-156.0); scripts/EGM.md refreshed to the one probe; two docs/.link-check-allow lines keep the baseline-11 historical citations readable (the citation stays, the files do not). Change dir retire-pagination-qa-scripts rides the commit; the deletions ride this commit | LOW | diff (7 files, +72/−129); the kept probe re-runs exit 0; doc_link 50/0 with 13 allow-listed patterns; the evidence-document gate is green in-suite; the same Tier 2 re-run green |

**Unverified HIGH entries: 0.** bf55fde (2026-12-05, critic schema stops offering
'degraded' + driver-log durability) was **accepted on offline coverage by the owner
2026-12-07** — `test_instrument_durability.py` (4/4) proves the embedded schema no longer
advertises `degraded` and the post-parse reset is the backstop. The owner **endorsed the
named question** — *"Across a full live interview, does the critic stop forging degraded
verdicts under the new schema?"* — **as a double-check if a live leg is ever run for other
reasons**; it is not a trigger to launch one.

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