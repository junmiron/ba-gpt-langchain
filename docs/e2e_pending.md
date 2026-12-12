# E2E pending ledger

Changes since the last passing live E2E (`ba-20261212-013656-894c11`).
Cleared per-tree: an E2E verifies only entries whose SHA is contained in
the launched tree; later entries stay pending. Canonical policy:
`docs/e2e_policy_20261205.md`; agent rules in `AGENTS.md`; runbook in
`docs/e2e_runbook.md`.

Rows are one-line descriptions (AGENTS.md section 13 step 4): about 300 characters
max; the narrative belongs in the commit message or the change record. Rows
committed before this rule stay as written.

## Pending

- 2026-12-12 | `324e29e..ec2a8de` | Per-kind diagram renderer chain, shared SVG acceptance predicates, producer-independent normalisation, and QA/manifest provenance (`fix-remote-diagram-renderer-lane`) | LOW | Full offline suite 1142 passed (incl. 37 in `test_diagram_renderer_chain.py` + byte-identical `mmdc` golden fixtures), ruff/mypy/config_audit/workspace/openspec strict clean.
- 2026-12-12 | `a634500..539c0e9` | ProcessDiagram IR authoring (`diagram.authoring: ir`, default `mermaid`), opt-in `process_review` (`semantic_review`), traceability walk, and IR/DOT QA checks (`add-process-diagram-ir`) | HIGH | Offline 1164 passed (1 live deselected), smoke S2 12/12 (`0` FP, `2/2` seeded), ruff/mypy/config_audit/workspace/openspec strict clean.
- 2026-12-12 | `320ce76..6c5b6a9` | Graphviz `16.1.0` `neato -n` BPMN-style process lane, C4 IR/calibrated `mmdc` lane, `737 pt` width & `9`-elem budgets, Check 8 geometry gate, and per-kind `cuts.json` fixtures (`add-bpmn-c4-diagram-kinds`) | HIGH | Offline 1172 passed (1 live deselected), cuts/determinism verified, ruff/mypy/config_audit/workspace/openspec strict clean.
- 2026-12-12 | `82034f5..5ba1c9e` | Normalise undeclared external boundaries in `C4Diagram` before `to_mermaid_c4` + update `README.md`/`docs/DESIGN.md` for IR/Graphviz/eval modes (`p7-verify-and-docs`) | MEDIUM | P7 synthetic E2E verified on `Qwen4-35B-A3B` (`mermaid` & `ir`), determinism twice, ruff/mypy/config_audit/workspace clean.

**Unverified HIGH entries: 2. Pending entries: 4.** The fix-ci-portability batch
(2026-12-09: 7 batch rows + the uv-pin fix row + the canonical-hash fix row + the
e2e-script drift row) + the Node-20 bump row + the README refresh row + the SHA-pin
correction row + the design-v5 row + the LangGraph-lift row + the document-versioning
implementation row (2026-12-10) + the consistency-review implementation row
(2026-12-11) + the was_finished race-fix row + the re-seal implementation row + the
Mode 2 final-gate advisory row (2026-12-12) — all 20 cleared by leg
ba-20261212-013656-894c11 (2026-12-12, PASS, launched tree 2f02570, owner lane
http://127.0.0.1:8080/v1 / Qwen4-35B-A3B, oracle persona, --simulate-all). Before
that batch: all rows cleared by leg ba-20261209-121438-526c30 (2026-12-09, PASS,
launched tree 33c4082); bf55fde was accepted on offline coverage (owner
2026-12-07) and is live-confirmed by that leg (zero 'degraded' verdicts). The
2026-12-12 leg's named question (Mode 2 advisory fires live + re-seal/race-fix
non-regression) is spent — a future leg needs a fresh trigger.

## Verified

| Verified on | E2E run id | Tree config sha | Launched tree git SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |
| 2026-12-09 13:14:12 → 13:41:35 local, 27.4 min (PASS) | ba-20261209-121438-526c30 | c702f76c4f83608e | 33c4082d59b70280482d699549ce5c50e5b12278 | All 31 pending SHAs (fe5b385…4977d72 — the rows this commit removes; every one an ancestor of the launched tree), incl. HIGH bf55fde — named question held live: 0 'degraded' verdicts in log/DB |
| 2026-12-12 02:36:31 → 03:03:38 local, 27.1 min (PASS) | ba-20261212-013656-894c11 | 2396a12808ffa171 | 2f0257009a461ce37dc61f02477d9150f7bba5ad | All 20 pending entries (d462faf…0cd9f78..47eadbd — the rows this commit removes; every one an ancestor of the launched tree), incl. the two owner-ordered confirmations: Mode 2 final-gate advisory live — exactly 1 final_gate-mode report (target_seq 9 == the gate row's seq, base_seq 8 = latest prior stored, status complete, changed_count 4 / findings_count 77, seal_ref null) + the additive consistency summary on the gate's version event (event id 387) and on no other; deliver seq 12 sealed=1 with no re-seal act; versions surface clean (re-seal non-regression) |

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