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
| 2026-12-09 | d462faf | OpenSpec change fix-ci-portability artifacts: proposal, design (D1–D6), tasks, deltas (knowledge-retrieval, deliverable-rendering, deliverable-qa) | LOW | docs/openspec only; validate --all --strict 9/9 |
| 2026-12-09 | 12c9bcc | fix(corpus): manifest portability — POSIX paths at the writer seam, tolerant reader, checklist at the configured path; manifest regenerated, only path strings changed | LOW | corpus tests green both lanes; build/check/audit exit 0; WSL indexes the corpus |
| 2026-12-09 | ef137aa | test(mmdc): availability-seam shims — diagram-retry paths run on mmdc-less hosts (CI/WSL); coverage preserved, no skips | LOW | both files green Windows + WSL (subset 107 passed) |
| 2026-12-09 | e71dd43 | ci: workflow installs via uv sync --frozen --extra dev per matrix leg (lock = installer); S10 guard pins the uv shape | LOW | S10 guard green; lock re-proved by WSL recreation; acceptance = CI green on pushed SHA (task 3.1) |
| 2026-12-09 | 3b6ff95 | test(step-cap): detectors match the guard's exact 'stalled:' prefix — bare substring caught 'not installed' in the mmdc-absent diagram warning; trace: 54/307 steps, guard never fired — test-side, not engine | LOW | stall file 5/5 both lanes ×2; forced-stall test still trips; verdict in design.md D4 outcome |
| 2026-12-09 | d333ce9 | fix(pdf,qa): fallback lane typesets reader text (underscore emphasis, mermaid fence dropped); QA names leak/requirement causes; figure-presence signal = renderer's undrawn-band marker (was object-count false positive) | MEDIUM | reportlab+qa subset green both lanes (113/107); full: Win 972 passed, WSL 959+8 lane-divergent |
| 2026-12-09 | d51b071 | fix(scripts): doc_link_check walk skips .scratch + .venv*/venv* prefixes — relocated WSL venv no longer hijacks citations; .gitignore lane entry | LOW | doc_link 50/18/0; citation-evidence test green; check_workspace --strict 0/0 |
| 2026-12-09 | 8fd0eac | ci: install uv pinned (astral-sh/setup-uv@v6, version 0.13.7) — the runner image does not ship it (run 48347544424, exit 127, both legs); S10 guard asserts the pinned install | LOW | yaml parses (9 steps, setup-uv before Install); S10 guard green; version proven against the lock locally (uv 0.13.7) |
| 2026-12-09 | 37658a0 | fix(corpus): manifest hashes canonical bytes — fold CRLF→LF for text (no NUL), raw for binary; the old pin was Windows-worktree-specific (run 48352419042: 9 drift on Linux checkouts, 1 failed/954 passed per leg); regenerated, 10 sha lines | LOW | diff = sha lines only; check rc=0 Windows+WSL; CI simulation (index-blob bytes) 0/22 mismatches; targeted 29+29; full suite 972/1 |
| 2026-12-09 | 4caa709 | fix(scripts): e2e_offline caught up with the product — corpus shipped into the temp root (gate resolves under config.root), QA verdict host-aware (mmdc-less: honest fail naming mmdc), async edit_ledger awaited, embedding pinned off (fastembed outran the round budget); the step CI had never reached (run 48355238048) | LOW | PASSED rc=0 Windows 48 ok + WSL 18.5s; pre-fix crashes reproduced on both lanes |
| 2026-12-09 | c243fd4 | ci: Node-20 actions bumped — checkout v4→v5, setup-uv v6→v10 (node24 majors; the deprecation annotation on runs 48357791358/48360715282 is cleared); the uv binary pin 0.13.7 and its lock re-proof are untouched | LOW | YAML parses; S10 guard passed (it asserts the pinned step, not the major) |
| 2026-12-09 | 67995c0 | docs(readme): refresh — quickstart path + lock-based install, pinned-corpus gate paragraph, test/CI counts (972 passed; mypy 41 files), strata default_model and max_questions_per_subject corrected to the code defaults | LOW | doc_link_check rc=0 (50 docs, 0 broken); check_workspace --strict 0/0 |
| 2026-12-09 | 64d3ddb | ci: setup-uv pinned by commit SHA (36300bab = v10.4.2) — setup-uv publishes no floating v10 tag; run 48365217730 died at job setup ("unable to resolve action"); this entry corrects the c243fd4 row by addition, never by editing it | LOW | ls-remote: tags v10.3.1..v10.4.2, no v10; yaml parses; S10 guard passed |
| 2026-12-09 | b3b37b1 | docs(design): spec-versioning v5 — external review fixes F1–F8 + hygiene; revision history added; scratch citations marked provenance-only | LOW | doc_link_check 50 docs 0 broken; check_workspace --strict 0/0; evidence-documents test 1 passed |
| 2026-12-09 | cd8061e | chore(arch): lift the no-LangGraph prohibition — owner decision; guards keep deepagents ban + umbrella-langchain pin + state-machine rule | LOW | guard tests 3 passed; full offline suite 972 passed; statics + docs gates green |
| 2026-12-10 | f3ab6e4 | document-versioning implementation (phases 1–3, 76da0db..f3ab6e4): document_versions table (schema v4, online-backup migration), VersionRecorder at the six engine boundaries, FINAL-gate seal, derived staleness, metadata-first CLI `versions` verb + read-only server endpoints | MEDIUM | full offline suite 1014 passed; migration rehearsed + restored on a prod-store copy; mypy/ruff + docs gates green; no leg — MEDIUM, named-question gate not engaged |
| 2026-12-11 | c323948..499c175 | consistency-review slice 1 (add-consistency-check-review): post-sign-off edit impact report - consistency.py diff + tolerant detectors, consistency_reports (no schema bump, same transaction with the rebuilt row), flag-gated Mode 3 hook (dedupe never silent), CLI verb + endpoint + log render | MEDIUM | full offline suite 1059 passed; 38 new tests (diff/store/engine/UI); statics + docs gates green; no leg - MEDIUM, named-question gate not engaged; split per AGENTS.md 13: engine MEDIUM (c323948) + read surfaces LOW (499c175) |
| 2026-12-12 | 3e7f4a7 | fix(server,runtime): close the was_finished race (D12 follow-up) — the endpoint's pre-lock phase read is gone; edit_ledger returns the under-lock reopen decision and drives schedule + deliverables_rebuilt from it; race test flipped deliberately | MEDIUM | full offline suite 1059 passed; race/control/no-effect tests green; statics + mypy clean; no leg - MEDIUM, named-question gate not engaged |
| 2026-12-12 | 8a56ccc..486ebf8 | re-seal implementation (owner-ordered): store primitive (row-only BEGIN IMMEDIATE append, 8-code refusal enum, in-transaction act-record) + runtime entry (pre-lock existence check, row-7 busy) + CLI verb (exit 3 + stable code token) + versions CLI/endpoint act discriminator + Mode 3 seal auto-follow pin (design (d)) | MEDIUM | full offline suite 1091 passed (1081 at 8a56ccc + 10 entry-point/surface tests); ruff/format/mypy clean; live leg owner-ordered 2026-12-12 (e2e with oracle, all latest changes) — LAUNCHED 2026-12-12 02:36 as leg_confirm_20261212 (session ba-20261212-013656-894c11, tree 2f02570); result pending |
| 2026-12-12 | 0cd9f78..47eadbd | Mode 2 final-gate advisory (add-mode2-final-gate-advisory): stored-only baseline + builder generalized to mode final_gate + hook at the gate recording boundary (advisory rides the gate row's save; deduped/no-baseline signals on LOG) + flag | MEDIUM | offline suite 1104 passed (1091+13); statics + config audit + doc gates green; live leg owner-ordered — LAUNCHED 2026-12-12 02:36 as leg_confirm_20261212 (session ba-20261212-013656-894c11, tree 2f02570); result pending |

**Unverified HIGH entries: 0. Pending entries: 20.** The fix-ci-portability batch
(rows above, 2026-12-09: 7 batch rows + the uv-pin fix row + the canonical-hash fix row + the
e2e-script drift row) + the Node-20 bump row + the README refresh row + the SHA-pin correction row + the design-v5 row + the LangGraph-lift row + the document-versioning implementation row (2026-12-10) + the consistency-review implementation row (2026-12-11) + the was_finished race-fix row (2026-12-12) + the re-seal implementation row (2026-12-12) + the Mode 2 final-gate advisory row (2026-12-12). Before that batch: all rows
cleared by leg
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