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

- 2026-12-13 | `4253e93` | Batch Stage 1 `RowClassificationBatchWire` (`<=60` rows) + `GatewayStrictJsonCaller` uncapped retry on `finish_reason=="length"` (`q7-verify-and-docs`) | HIGH | Offline `40 passed` (`authoring`+`ir`) incl. 440-row/275-cov batch & truncation retry tests, ruff/mypy clean; addresses live failure on `ba-20261213-173600-dedbfe`.
- 2026-12-13 | `790db7b` | Walk computed `overflow-x` ancestors in Chromium geometry QA (`prototype_qa_chromium.mjs`) + wide-table & broken-`.stats` tests (`q7-verify-and-docs`) | LOW | Offline `19 passed` (`test_prototype_renderer` w/ `HeadlessChrome/156.0.8078.47`) + Q5 smoke re-probe `qa_ok=True`, ruff/mypy clean.
- 2026-12-13 | `5a4fe11` | Add prototype feedback bundle schema, `ir_sha256` mismatch warning, scoped `el-{screen}--{el}` join, `ingest-feedback` CLI, and Chromium round-trip test (`add-prototype-feedback`) | LOW | Offline `1234 passed, 1 skipped [AutoGen ref], 1 deselected` incl. `HeadlessChrome/156.0.8078.47` round-trip, ruff/mypy/openspec clean.
- 2026-12-13 | `d965f83` | Add on-demand Stage 1/2 `PrototypeConfig`/authoring prompts, `<=2`-round fix loop, optional grounded review, flat `prototype_*` bundle, CLI & HTTP route (`add-prototype-authoring`) | HIGH | Offline `1229 passed, 1 skipped [AutoGen ref], 1 deselected` w/ scripted `StrictJsonCaller`, ruff/mypy/openspec clean; live Q5 E2E not yet run.
- 2026-12-13 | `541f9c0` | Block `empty_screen_slots` in IR lint, fix `.stats` wrapping/`timeline-end` CSS, and enforce Chromium geometry overflow/wrapping QA (`add-prototype-renderer`) | LOW | Offline `1221 passed, 1 skipped [AutoGen ref], 1 deselected`, `HeadlessChrome/156.0.8078.47`, ruff/mypy/openspec clean.
- 2026-12-13 | `1bc3e0a` | Enforce `ScreenWire.states` bounds/dedupe, lint text length caps and session script hygiene, drop dup events w/ warning, add `.stats` wrapping (`add-prototype-renderer`) | LOW | Offline `1219 passed, 1 skipped [AutoGen ref], 1 deselected`, mypy/ruff/openspec clean.
- 2026-12-12 | `9b65910` | Add deterministic `daisyui@5.8.3` HTML prototype renderer, 7 archetypes, `UI_STRINGS` (`lang` param), gallery, and QA gates 1-7 (`add-prototype-renderer`) | LOW | Offline `13 passed` (`test_prototype_renderer` w/ `HeadlessChrome/156.0.8078.47` + FastAPI CSP) + full suite `1211 passed, 1 skipped`, statics clean.
- 2026-12-12 | `931af22` | Add Prototype IR schemas, list-with-id wire models, `strict_json_schema`, deterministic lint/budgets, `FR-`/`US-`/`KPI-` coverage, and `plan_to_flow_ir` -> `ProcessDiagram` (`add-prototype-ir`) | LOW | Offline `22 passed` (`test_prototype_ir`) + full suite `1198 passed, 1 skipped`, `strict: true` 3/3 HTTP 200 probe on `Qwen4-35B-A3B`.
- 2026-12-12 | `8894a73` | Escape nested/unbalanced Mermaid delimiters in `process_ir._escape_mermaid_label` + quote paren-bearing edge labels in `to_mermaid` + add standalone regression tests for `hard_21`/`hard_22` labels, `normalise_c4_boundaries`, 6 hard cases, and platform/version-gated Graphviz byte-hash golden (`p7-verify-and-docs`) | LOW | Offline targeted `25 passed` twice (`test_process_diagram_ir`, `test_bpmn_c4_kinds`, `test_s2_spike`) + 6/6 `B_ir` hard_21/hard_22 retest `acceptance_ok`, ruff/mypy clean.
- 2026-12-13 | `a07a7d0` | First-class neutral formal Spanish (es) across prompts, elicitation, spec assembly, diagram IR, HTML/PDF deliverables, QA and web UI; en behavior and baseline prompt hashes unchanged (`add-spanish-support`: `835525f`+`977d59d`+`a07a7d0`) | HIGH | Offline: full suite 1359 passed (test_spanish_support.py 160 tests, contract parity 25, 20-template en byte-identity zero-diff, 62/62 es/en probes), ruff/mypy clean; es full-flow integration test + en control.

**Unverified HIGH entries: 3. Pending entries: 10 (3 HIGH, 7 LOW).** (Note: 2026-12-13 leg `ba-20261213-173600-dedbfe` at `790db7b` passed full Typst pipeline in 25.7 min, then failed in `prototype generate` Stage 1 due to `max_tokens=16384` truncation on 272 coverage rows; fixed offline in `4253e93`, awaiting re-run authorization.) Prior diagram-IR stack entries
(`fix-remote-diagram-renderer-lane`: `324e29e..ec2a8de` LOW; `add-process-diagram-ir`:
`a634500..539c0e9` HIGH; `add-bpmn-c4-diagram-kinds`: `320ce76..6c5b6a9` HIGH; and
`p7-verify-and-docs`: `c9ad6bb..27cc7ea` MEDIUM + `13fcfe8..a3b8a9c` LOW, rebased from
pre-rebase `e091d53` with only `.github/workflows/ci.yml` added at `e89a38f`) were cleared
on 2026-12-12 by two pinned-worktree legs at `e091d53` (`Qwen4-35B-A3B` on
`http://127.0.0.1:8080/v1`, `oracle` persona, `--simulate-all`, `--brief-index 0`):
Leg 1 (`ba-20261212-175148-0b853a`, default `mermaid` + localhost Kroki `0.25.0`,
clearing `fix-remote-diagram-renderer-lane`) and Leg 2 (`ba-20261212-181942-a570ce`,
`diagram.authoring: ir` + Graphviz `16.1.0` + `mmdc 12.2.0`, clearing
`add-process-diagram-ir`, `add-bpmn-c4-diagram-kinds`, and `p7-verify-and-docs`
`c9ad6bb..a3b8a9c`). Note: PR4 `e89a38f` (`.github/workflows/ci.yml` `apt` Graphviz) is a
CI-only workflow commit; `8894a73` (`p7-verify-and-docs`) stays `LOW` pending above.
Before that batch: 20 entries cleared by leg `ba-20261212-013656-894c11` (launched
tree `2f02570`), and 31 entries cleared by leg `ba-20261209-121438-526c30` (launched
tree `33c4082`). Any subsequent leg needs a fresh trigger.

## Verified

| Verified on | E2E run id | Tree config sha | Launched tree git SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |
| 2026-12-09 13:14:12 → 13:41:35 local, 27.4 min (PASS) | ba-20261209-121438-526c30 | c702f76c4f83608e | 33c4082d59b70280482d699549ce5c50e5b12278 | All 31 pending SHAs (fe5b385…4977d72 — the rows this commit removes; every one an ancestor of the launched tree), incl. HIGH bf55fde — named question held live: 0 'degraded' verdicts in log/DB |
| 2026-12-12 02:36:31 → 03:03:38 local, 27.1 min (PASS) | ba-20261212-013656-894c11 | 2396a12808ffa171 | 2f0257009a461ce37dc61f02477d9150f7bba5ad | All 20 pending entries (d462faf…0cd9f78..47eadbd — the rows this commit removes; every one an ancestor of the launched tree), incl. the two owner-ordered confirmations: Mode 2 final-gate advisory live — exactly 1 final_gate-mode report (target_seq 9 == the gate row's seq, base_seq 8 = latest prior stored, status complete, changed_count 4 / findings_count 77, seal_ref null) + the additive consistency summary on the gate's version event (event id 387) and on no other; deliver seq 12 sealed=1 with no re-seal act; versions surface clean (re-seal non-regression) |
| 2026-12-12 18:51:23 → 19:17:10 local, 25.8 min (PASS) | ba-20261212-175148-0b853a | e7e8ef447eac51c8 | e091d53cc284a914a0ce6e64fafba89dc0923fea (pre-rebase equivalent of `a3b8a9c`) | Change `fix-remote-diagram-renderer-lane` (`324e29e..ec2a8de`, LOW) — default `mermaid` + localhost Kroki `0.25.0` + real Typst: Kroki `foreignObject` rejected on 2/3 diagrams (`[remote: rejected, mmdc: accepted]`) and accepted on 1/3 (`[remote: accepted]`); `pdf_qa.json` ok=True (196 pages, 0 foreignObject, 0 stale SVGs) |
| 2026-12-12 19:19:19 → 19:47:35 local, 28.3 min (PASS) | ba-20261212-181942-a570ce | 36cbb2eca3700b14 | e091d53cc284a914a0ce6e64fafba89dc0923fea (pre-rebase equivalent of `a3b8a9c`) | Changes `add-process-diagram-ir` (`a634500..539c0e9`, HIGH), `add-bpmn-c4-diagram-kinds` (`320ce76..6c5b6a9`, HIGH), and `p7-verify-and-docs` (`c9ad6bb..27cc7ea` MEDIUM, `13fcfe8..a3b8a9c` LOW; rebased from `e091d53` adding CI `e89a38f` only) — `diagram.authoring: ir`: ProcessDiagram (`1728.9 pt` -> width/node budgets collapsed to `720.1 pt`, `7.16 pt` font) rendered via Graphviz `16.1.0` `neato -n` + C4Diagram via `mmdc 12.2.0`; `process_diagram.json`/`c4_diagram.json` shipped; `pdf_qa.json` ok=True (234 pages, 547/547 reqs, 0 stale SVGs, 0 leaks, 9 label groups); `deliverable.html` ok=True (0 duplicate SVG ids) |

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