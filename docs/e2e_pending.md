# E2E pending ledger

Changes since the last passing live E2E (`ba-20261218-012717-731226`).
Cleared per-tree: an E2E verifies only entries whose SHA is contained in
the launched tree; later entries stay pending. Canonical policy:
`docs/e2e_policy_20261205.md`; agent rules in `AGENTS.md`; runbook in
`docs/e2e_runbook.md`.

Rows are one-line descriptions (AGENTS.md section 13 step 4): about 300 characters
max; the narrative belongs in the commit message or the change record. Rows
committed before this rule stay as written.

## Pending

- 2026-12-15 | `cb70bdc` | fix-es-spec-coverage-gaps task 1 (IC1): permission-matrix no-actions note localized (roles.matrix_no_actions via _es_text); en twin byte-identical; census fixtures cannot reach the branch — direct unit test added | MEDIUM | Offline: targeted IC1+census 6 passed; full suite 1435 passed at 311eeb0 (src identical to cb70bdc); statics clean. Leg leg_es_confirm_20261215 completed (FAIL on the unrelated pdf lane); IC1 branch not covered live as predicted (role evidence captured); offline test deterministic; stays Pending (owner 2026-12-15). Reconfirm leg `leg_es_reconfirm_20261216` (PASS 2026-12-16) cited it: still not covered — the no-actions branch was unexercised (the matrix had actions; "ningún rol" ×0 in the shipped spec); stays Pending. Owner decision 2026-12-16: kept Pending for the release gate; no confirmation leg now.
- 2026-12-16 | `8e0108f` | fix-swimlane-label-decollision: strict-first label placement + 3-class geometry audit; dense fixture frozen; golden digest e3048243 re-recorded, owner-approved (Graphviz 16.1.3) | LOW | Offline: swimlane 9/9, suite 1455 passed, statics clean, byte-hash golden passes
- 2026-12-16 | `def24c2`+`369b67d` | CI portability: libgvplugin-neato-layout8 + functional render check (resolute splits engines; neato -V passed while renders died); mmdc guard in es session PDF QA; py3.11 slice-exception tolerance in harness repro; 369b67d drops -n2 from the check (demands input positions) | LOW | Offline: suite 1455 passed at def24c2; plain-check render verified locally on Graphviz 16.1.3; branch CI run validates both legs
- 2026-12-16 | `bbeb1cd..209d0e6` | add-idea-brief-ir: IdeaBrief IR (records, strict wire schema, converters), readiness gate, lint, ledger-row mapping, golden briefs; offline-deterministic; strict-decode probed live; schema for future refiner dialogue | MEDIUM | Offline: test_idea_brief 49 passed; full suite 1492; statics clean
- 2026-12-18 | `035c468..ff2ca26` | harden-idea-refiner: clip marks + clipped_count metric (mark outside bounded text, JSON stays wire), hypothesis guard (gate extraction + addressing marker + material-change re-proposal), auto-mode readiness notice + refine-anyway re-entry (caller-enforced INTERVIEW->REFINE edge); shipped default stays off | HIGH | Offline: refiner shards + spanish 335 passed; full suite 1611 passed / 13 skipped / 1 deselected (live); statics clean; openspec validate 20/20; check_workspace 0/0. No leg scheduled (section-13 budgets consumed); the change record archives after EGM review + owner sign-off.
- 2026-12-18 | `051fd25..6a7ffb2` | harden-idea-refiner-verify-addressing: C2 content-level gate addressing (normalized SequenceMatcher >= 0.85, the `_booking_near_duplicate` shape; paraphrase stays in verify) + C3 verify-subject retirement at the re-entry handoff | MEDIUM | Offline: refiner flow+workflow 55 passed; idea shard + spanish 286 passed; full suite 1617 passed / 13 skipped / 1 deselected; statics clean; openspec 20/20; check_workspace 0/0

## Owner-accepted offline (decision 2026-12-16, no confirmation leg)

- 2026-12-16 | `3e8c70c`+`2ce4af5` | fix-es-spec-coverage-gaps bundle (tasks 2.1–2.9): es chrome gaps — writing fallback heading, status-model notes, §10.2 cadence chrome, swimlane surplus branch, traceability italics, leftover-heading lint (flag-never-drop), §10.1 KPI trace cells; date-frozen census pins; en byte-identical | MEDIUM | Offline: census 6/6, suite 1448 passed at 0bd748c, statics clean. The 2.9 trace-cell leak was found LIVE by leg_es_reconfirm_20261216 (24 English cells) and fixed post-leg. Owner decision 2026-12-16: offline evidence accepted, no confirmation leg; a future §13-triggered es leg must include "zero English cells in the es §10.1 trace columns" in its named question.
- 2026-12-16 | `186f638` | fix-reportlab-tall-row-reflow: the ReportLab fallback reflows table rows taller than the page frame into consecutive frame-fitting pieces (id column repeats, word-boundary splits via the Typst lane's `_split_cell`, budgets measured against reportlab's real frame geometry 458.55x693.83pt) instead of raising LayoutError and failing the deliverable gate; both legs' shipped specs re-rendered offline through the fixed lane | MEDIUM | Offline: fallback group 9/9, es census 6/6, full suite 1450 passed at 186f638 (= 1448 at 0bd748c + 2 new reflow tests; the 1 deselected is the single live-marked test, addopts `-m 'not live'`); statics clean (ruff/format/mypy, 57 files). Re-render evidence (change tasks.md 2.1/2.2): old-leg spec ok=True 193pp with the 448-char defect row fully surviving (defect-row words missing=0; ';' census 550=550); new-leg spec ok=True 166pp. Deterministic renderer change — offline-coverable; no §13 live trigger fired. Owner decision 2026-12-16: offline evidence accepted after reading the row wording, no confirmation leg.

**Unverified HIGH entries: 1. Pending entries: 6 (MEDIUM `cb70bdc` held for the release gate; LOW `8e0108f` swimlane decollision + LOW `def24c2`+`369b67d` CI portability, offline-covered 2026-12-16; MEDIUM `bbeb1cd..209d0e6` add-idea-brief-ir, offline-covered 2026-12-16; HIGH `035c468..ff2ca26` harden-idea-refiner, offline-covered 2026-12-18 — no leg scheduled, section-13 budgets consumed; MEDIUM `051fd25..6a7ffb2` harden-idea-refiner-verify-addressing, offline-covered 2026-12-18). Owner-accepted offline 2026-12-16: 2 (`3e8c70c`+`2ce4af5`, `186f638` — no confirmation leg).** Prior diagram-IR stack entries
(`fix-remote-diagram-renderer-lane`: `324e29e..ec2a8de` LOW; `add-process-diagram-ir`:
`a634500..539c0e9` HIGH; `add-bpmn-c4-diagram-kinds`:
`320ce76..6c5b6a9` HIGH; and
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
tree `33c4082`).
Cleared on 2026-12-15 by leg `leg_es_spanish_20261215` (session
`ba-20261215-121445-b2d549`, launched tree `61c16fddbb75d322ff4f3a0da4c98102ec4d1e7f`,
es, `Qwen4-35B-A3B` on `http://127.0.0.1:8080/v1`, `oracle` persona, `--simulate-all`,
`--language es`): `7674a32` (LOW), `9c89c13` (LOW), `5f4602c` (MEDIUM; owner A1 — not
covered live: the session flow carried no accented actor names
(`mesa_de_intake`/`ajustador`/`mesa_de_siniestros`); offline test deterministic;
lane headers readable live), `6c50e2c` (LOW; owner B1 — named observable held live:
no lines-through-boxes in `process_diagram_1` + `#proto-flow`; findings: 1
label-on-label overlap + tight labels, follow-up change
`fix-swimlane-label-decollision` filed). `a07a7d0` (HIGH) NOT confirmed — the
documented es leak class fully reproduced (33 English H3 headings incl. 2 variants
beyond the inventory + body literals; see the leg's `launch_record.txt` RESULT);
stays Pending; fix implemented offline in `8506e72` (change `fix-es-spec-language-leak`), live confirmation pending a §13-triggered leg.
Any subsequent leg needs a fresh trigger.

Scoping note (owner decision 2026-12-15, leg `leg_es_confirm_20261215` — FAIL on the
unrelated pdf lane, md/html clean): `a07a7d0` and `8506e72` stay Pending with this
scope — md/html layer confirmed live (census 68-literal inventory 0 hits in
functional_specification.md and deliverable.html; exactly one Spanish §2 heading
set); PDF layer NOT covered by a PASS (the leg shipped no PDF: the worktree lacks
the gitignored vendored Typst binary and the ReportLab fallback hit a tall-row
LayoutError — defect tracked in `fix-reportlab-tall-row-reflow`; engine gate in
`add-preflight-pdf-engine-gate`). Unverified HIGH stays 2. Owner authorized one
unattended confirmation leg (endpoint http://127.0.0.1:8080/v1, Qwen4-35B-A3B,
overnight 2026-12-15) once the engine gate lands; a PASS moves exactly the entries
whose SHAs the launched tree contains.

Superseded (2026-12-16): leg `leg_es_reconfirm_20261216` (session
`ba-20261215-230231-ab9737`, launched tree `1b6514e5`, Typst lane via `BA_TYPST_BIN`)
PASSED and covers all three layers — the census 68-literal inventory scores 0 hits in
the md, the HTML AND the 160-page PDF extracted text; exactly one es §2 heading set.
`a07a7d0`/`8506e72` moved to Verified; the PDF-layer scoping gap is closed.

## Verified

| Verified on | E2E run id | Tree config sha | Launched tree git SHA | Entries covered |
|---|---|---|---|---|
| 2026-12-04 22:09:25 → 00:02:23, 113 min (PASS) | ba-20261204-210952-2b9ac6 | 9827e84617811cba | not recorded | 77b3bfe (R1/R2), b100be5 (R6), 60ece46 (R3), 94c6372/9aa4d2c/… (instrument fixes) |
| 2026-12-09 13:14:12 → 13:41:35 local, 27.4 min (PASS) | ba-20261209-121438-526c30 | c702f76c4f83608e | 33c4082d59b70280482d699549ce5c50e5b12278 | All 31 pending SHAs (fe5b385…4977d72 — the rows this commit removes; every one an ancestor of the launched tree), incl. HIGH bf55fde — named question held live: 0 'degraded' verdicts in log/DB |
| 2026-12-12 02:36:31 → 03:03:38 local, 27.1 min (PASS) | ba-20261212-013656-894c11 | 2396a12808ffa171 | 2f0257009a461ce37dc61f02477d9150f7bba5ad | All 20 pending entries (d462faf…0cd9f78..47eadbd — the rows this commit removes; every one an ancestor of the launched tree), incl. the two owner-ordered confirmations: Mode 2 final-gate advisory live — exactly 1 final_gate-mode report (target_seq 9 == the gate row's seq, base_seq 8 = latest prior stored, status complete, changed_count 4 / findings_count 77, seal_ref null) + the additive consistency summary on the gate's version event (event id 387) and on no other; deliver seq 12 sealed=1 with no re-seal act; versions surface clean (re-seal non-regression) |
| 2026-12-12 18:51:23 → 19:17:10 local, 25.8 min (PASS) | ba-20261212-175148-0b853a | e7e8ef447eac51c8 | e091d53cc284a914a0ce6e64fafba89dc0923fea (pre-rebase equivalent of `a3b8a9c`) | Change `fix-remote-diagram-renderer-lane` (`324e29e..ec2a8de`, LOW) — default `mermaid` + localhost Kroki `0.25.0` + real Typst: Kroki `foreignObject` rejected on 2/3 diagrams (`[remote: rejected, mmdc: accepted]`) and accepted on 1/3 (`[remote: accepted]`); `pdf_qa.json` ok=True (196 pages, 0 foreignObject, 0 stale SVGs) |
| 2026-12-12 19:19:19 → 19:47:35 local, 28.3 min (PASS) | ba-20261212-181942-a570ce | 36cbb2eca3700b14 | e091d53cc284a914a0ce6e64fafba89dc0923fea (pre-rebase equivalent of `a3b8a9c`) | Changes `add-process-diagram-ir` (`a634500..539c0e9`, HIGH), `add-bpmn-c4-diagram-kinds` (`320ce76..6c5b6a9`, HIGH), and `p7-verify-and-docs` (`c9ad6bb..27cc7ea` MEDIUM, `13fcfe8..a3b8a9c` LOW; rebased from `e091d53` adding CI `e89a38f` only) — `diagram.authoring: ir`: ProcessDiagram (`1728.9 pt` -> width/node budgets collapsed to `720.1 pt`, `7.16 pt` font) rendered via Graphviz `16.1.0` `neato -n` + C4Diagram via `mmdc 12.2.0`; `process_diagram.json`/`c4_diagram.json` shipped; `pdf_qa.json` ok=True (234 pages, 547/547 reqs, 0 stale SVGs, 0 leaks, 9 label groups); `deliverable.html` ok=True (0 duplicate SVG ids) |
| 2026-12-13 18:35:35 → 19:01:13 local, 25.7 min (full pipeline PASS at `790db7b`) + 20:03:25 → 20:28:21 local (prototype-half + 3 archived PASS at `101c98e`) | `ba-20261213-173600-dedbfe` (plus `ba-20261212-181942-a570ce`, `ba-20261212-013656-894c11`, `ba-20261209-121438-526c30`) | c0552d4b2b65498a (initial pipeline cd29e6adccc72c11) | 101c98e018bb58d28872021a040dab712b82d8a1 (initial pipeline 790db7bc6804e4811905e8c138726f9aa22bb47b) | Changes `add-prototype-ir` (`931af22`, LOW), `add-prototype-renderer` (`9b65910`, `1bc3e0a`, `541f9c0`, LOW), `add-prototype-authoring` (`d965f83`, HIGH; `051fe46`), `add-prototype-feedback` (`5a4fe11`, LOW), `q7-verify-and-docs` (`790db7b` LOW, `4253e93` HIGH, `4384799` HIGH, `e36befe` LOW, `101c98e` MEDIUM), and `8894a73` (LOW): fresh `ba-20261213-173600-dedbfe` completed full Typst pipeline (`pdf_engine=typst`, `pdf_qa ok=True`, `0` diagram failures) then passed CLI `prototype generate` (`294.0s`, `lint_ok=True`, `qa_ok=True`, `shown=74/noted=4/non_ui=194/gap=0`), HTTP `POST /api/sessions/{id}/prototype` (`293.5s`, `lint_ok=True`, `qa_ok=True`, `21` files, `deliverable.html` `audit_html ok=True`, `audit_html ok=True`), ZIP export (`21` files, `deliverable.html` `audit_html ok=True`), Chromium feedback export + `ingest-feedback` (`ir_sha256_match=True`, matched `el-claim_submission--submission_intro`, `state_json` SHA-256 unchanged); plus `generate` passed on all 3 earlier archived `Phase.DONE` sessions (`ba-20261212-181942-a570ce`: `307.6s`, `shown=98/noted=1/non_ui=174/gap=0`; `ba-20261212-013656-894c11`: `277.7s`, `shown=60/noted=1/non_ui=125/gap=0`; `ba-20261209-121438-526c30`: `266.0s`, `shown=79/noted=4/non_ui=172/gap=0`; all `lint_ok=True`, `qa_ok=True`, `max_s2_out <= 3517`, `0` hitting `4096`). |
| 2026-12-14 12:37:27 → 13:01:33 local, 24.1 min (5/5 CLI PASS at `40f2707`) | `proto-e2e-40f2707-20261214` (live CLI across `ba-20261213-173600-dedbfe`, `ba-20261213-154051-8d667f`, `ba-20261212-181942-a570ce`, `ba-20261212-013656-894c11`, `ba-20261209-121438-526c30`) | 44a38791b5e766da | 40f27071bff5f4dd381eaa0a1254adef48c5a1d2 | Clears `53fd1a7` (HIGH, tightened Stage 1 `non-ui` rubric), `40f2707` (MEDIUM, code enforcement keeping `US-` out of `non-ui` with `forced_noted` audit), `a44741c` (LOW, always-visible coverage note + PS2 promotion), and `23c7cbc` (LOW, `+N more screens` flow overview). Pinned worktree `40f2707` with real Typst + `HeadlessChrome/156.0.8078.47` + Graphviz `16.1.3` + `Qwen4-35B-A3B`: all 5 sessions exited `0` with `lint_ok=True`, `qa_ok=True`, `us_remaining_non_ui=[]`, `max_notes_per_screen <= 5`, and unmutated `state_json` (`dedbfe`: `141/6/124/1`, `forced=8`, `partial=True`, `s2_max_out=4267`; `8d667f`: `8/0/1/0`, `screens=7`; `a570ce`: `159/5/109/0`, `forced=1`; `894c11`: `76/2/108/0`; `526c30`: `140/8/107/0`). |
| 2026-12-15 13:14:19 → 13:42:02 local, 27.7 min (PASS) | `ba-20261215-121445-b2d549` (leg `leg_es_spanish_20261215`) | 5477e349bdffffc5 | 61c16fddbb75d322ff4f3a0da4c98102ec4d1e7f | Clears `7674a32` (LOW, Graphviz allowlist — live IR diagrams rendered on the lane machine under the allowlisted Graphviz; `diagram_render_failures=[]`; svg/band artifacts downloadable), `9c89c13` (LOW, driver error-exit + `--language es` — creation-time language + metadata language-match check passed live; error-exit path not exercised, no lost session; offline coverage stands), `5f4602c` (MEDIUM, actor-id accent fold — owner A1: NOT COVERED LIVE, the session flow carried no accented actor names; offline test deterministic; lane-header readability held live), `6c50e2c` (LOW, swimlane router — owner B1: named observable held live, no lines-through-boxes in `process_diagram_1` + `#proto-flow` (vision review); prototype `lint_ok=True` resolving the prior `budget_flow_width` 793.2pt>737pt error; findings: 1 label-on-label overlap + tight labels in `process_diagram_1` → follow-up change `fix-swimlane-label-decollision` filed) — es leg: `pdf_qa ok=True` (350 pp, 626/626 reqs, 0 leaks), sealed deliver seq 9 v1.3 `source=simulated`, prototype `qa_ok=True` (293/175/18/100, gap 0, ratio 1.0, chromium 31 views 0 errors). `a07a7d0` (HIGH) NOT confirmed — documented es leak class fully reproduced (33 English H3 headings incl. 2 variants beyond the inventory + body literals); stays Pending (fix via OpenSpec change, owner go-ahead pending). |
| 2026-12-16 00:02:01 → 00:39:05 local, 37.1 min (PASS) | `ba-20261215-230231-ab9737` (leg `leg_es_reconfirm_20261216`) | 21db23486eec3a10 | 1b6514e54f660a079d0555a06b60c9abe238c21e | Clears `a07a7d0` (HIGH) + `8506e72` (HIGH): census 68-literal inventory 0 hits in functional_specification.md, deliverable.html AND the PDF text layer (Typst lane, 160 pp); exactly one es §2 heading set (2.1–2.5); `pdf_qa` ok=True (371/371 reqs, 0 markdown leaks, 0 diagram render failures); final gate rounds=2 stories=17 (discarded=0); machine loop `clean_first_pass`. Clears `fc90a54` (LOW): preflight 9/9 at arming via `BA_TYPST_BIN` — the engine gate the leg was armed under did its job (the ReportLab fallback that FAILed leg_es_confirm_20261215 never engaged). Ride-along ancestors d94413d, 1583221, 34bbf85, 311eeb0, 39e090b, d661e52, 3d467e0, f2299e8, 1b6514e covered by containment. `cb70bdc` (MEDIUM) NOT covered live — the no-actions branch was unexercised (matrix had actions); stays Pending. Post-leg findings fed bundle task 2.9 (24 English §10.1 trace cells) + the leftover-lint `personas?` correction (2ce4af5). |
| 2026-12-18 02:27:18 → 02:55:21 local, 28.1 min (PASS) | `ba-20261218-012717-731226` (leg `leg_idea_refiner_20261218`) | fd15f7e1c64cc42e | 50d51429984415c25113b15e47203311f44656a4 | Clears `6fc7c9a` (HIGH, add-idea-refiner-critics) + `97f4669..57e31d9` (HIGH, add-idea-refiner-dialogue). The idea-refiner leg (refiner.mode=always, lane http://127.0.0.1:8080/v1 Qwen4-35B-A3B, D4 leg-patched config, brief-index 0 insurance-portal idea, language en, oracle persona, --simulate-all) ran the full pipeline intake→refine→interview→clarify→summary→approval→draft→review→diagram→final→done; `pdf_qa` ok, spec 384,236 chars / 16 sections, final gate rounds=2 stories=50. Refiner observables: Phase.REFINE entered (02:27:26) + handed off to interview (~61 s); triage minted an IdeaBrief (15 claims) with code-stamped provenance (confirmed→`user`+source_turns, inferred→`model`+[]); 3 code-owned field-priority questions (turns 1-3, ≤ max_questions=8); hypothesis gate confirmed (`hypothesis_confirmed_turn=4`); one sequential 5-lens critic round surfaced 1 blocking `scope` objection (counter_argument + question_for_user); handoff minted fact rows for confirmed non-seed claims (c1→FACT-008, c2→FACT-009) and seeded the inferred claims as verify subject-probes (c4/c12/c13 → ZERO ledger rows, D1). D5.4 leak check = 0 (`state.plan.known_facts` = 7 confirmed items, no inferred/verify). Ledger census 1279 rows / 0 duplicate ids (Decision 8/OQ-4). Run 1 (launched `edf2caa`) crashed on the ClaimWire-400 class; fix `50d5142` (`bound_text` clipping) verified live — verbose claim/hypothesis/objection text clipped at word boundaries to the 400-char IR cap. `cb70bdc`/`8e0108f`/`def24c2`+`369b67d`/`bbeb1cd..209d0e6` not exercised by this scoped leg — stay Pending. |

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