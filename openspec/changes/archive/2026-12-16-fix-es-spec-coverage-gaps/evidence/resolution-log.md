# Resolution log — Goldfish results review (fix-es-spec-language-leak)

## Run metadata

- Review kind: Goldfish RESULTS review — evaluation-brief target (not a design
  document), synthesized by the parent per the egm-review evaluation-of-recommendations rule.
- Preset bound: Preset 2 semantics (Stages 5–8, feature-spec gates; no
  implementation-plan split). Uninterrupted execution per the author's standing
  "run without asking" loop; checkpoint gates auto-advance to Option 0.
- FeatureRange = 1..End of the target; DetailedRange = N/A. Stage 9 (implementation
  readiness) NOT run — Preset 2 halts after Stage 8; it is recorded as not_run,
  never as zero-finding.
- Target: `.scratch/changes/fix-es-spec-language-leak/results-review-brief.md` (v1,
  frozen at dispatch; v2 created 2026-12-15 ~19:45 with the divergence corrections
  below; Stages 7–8 audit v2; `results-review-brief-v3-amendments.md` carries the
  Stage-7 corrections keyed by section — v2 + addendum together are the final
  brief record; no third full copy per skill rule).
- Tree: main @ d94413d at review time, frozen; commits local, not pushed.
- Status 2026-12-15 ~20:20: REVIEW COMPLETE (Stages 5–8 + consolidation).
  POST-REVIEW: S1 retracted at the gate run (see below); owner decisions
  answered; follow-up change `fix-es-spec-coverage-gaps` created; IC1 landed
  with evidence; Z1/Z4/D4 docs corrections applied; archive step next; leg
  launch pending the owner's session-confirmation answer.

## Roster and durability

| Stage | Lens | Status | Report | Payload JSON | Verdict |
|---|---|---|---|---|---|
| 5 | zoom_out | completed | goldfish/zoom_out_raw.md — 21,973 B / 273 lines | goldfish/zoom_out_payload.json | PASS — 1 major, 3 nits |
| 5 | inventive_catalyst | completed | goldfish/inventive_catalyst_raw.md — 15,789 B / 205 lines | goldfish/inventive_catalyst_payload.json | no blocker — 3 majors, 2 nits |
| 6 | comprehension | completed | goldfish/comprehension_report.md — 11,259 B / 171 lines | goldfish/comprehension_payload.json | PASS — 8 nits |
| 7 | design_critic | completed | goldfish/design_critic_raw.md — 108 lines | goldfish/design_critic_payload.json — 9,323 B | no blocker — 1 major, 5 nits, 2 observations |
| 7 | structural | completed | goldfish/structural_raw.md — 60 lines | goldfish/structural_payload.json — 605 B | PASS — 0 findings |
| 7 | style | completed | goldfish/style_raw.md — 193 lines | goldfish/style_payload.json — 9,213 B | PASS — 1 major, 8 nits (S1 retracted post-review — see below) |
| 8 | zoom_out (intermediate) | completed | goldfish/intermediate_zoom_out_report.md — 178 lines | goldfish/stage8_payload.json | PASS — 0 new findings (follow-ups sufficient; big picture sound) |
| — | synthesizer (consolidation) | completed | goldfish/consolidated_review_report.md — 195 lines | goldfish/consolidated_payload.json | PASS — 0 blockers; tallies parent-verified |

Dispatched 19:31:39 (unit deleg_6e3aaa9a, Stages 5–6), returned ~19:41 (10m12s).
Dispatched 19:43:01 (unit deleg_69c883d1, Stage 7), returned ~19:51 (8m2s).
Dispatched 19:52:01 (unit deleg_291b5f24, Stage 8), returned ~19:53 (52s).
Dispatched 19:53:09 (unit deleg_43f49b87, consolidation), returned ~19:57 (4m18s).
Report files verified on disk BEFORE payload persistence and before every
downstream step: existence, byte size / line count, head/tail spot-check
confirming each report ends with its claimed verdict. Payload JSONs written
verbatim beside each report (compaction durability rule). consolidated_review_
report.md and this log were copied 2026-12-15 into the follow-up change's
tracked `evidence/` directory (provenance header there; .scratch prunes).

## v1 → v2 divergence (brief-text corrections only; no code/artifact changes)

| # | Correction | Source finding | Line impact |
|---|---|---|---|
| A1 | "tree clean" → "tree clean except uv.lock (any uv run rewrites it; excluded from the change)" | C-nit3 | in-line |
| A2 | §2 dual-set attribution: live leg = 5 en + 4 es (2.6–2.9); offline fixture shape = 5 en + 1 es leftover | C-nit1 | paragraph rewrite |
| A3 | "§E" → "§E of the leak-findings report" | C-nit6 | in-line |
| A4 | oracle gloss added (the live E2E leg is the measurement instrument; AGENTS.md §13) | C-nit8 | in-line |
| A5 | "ledger entry a07a7d0" → "pending-E2E ledger entry" | C-nit7 | in-line |
| A6 | "ledger-driven Spanish sets" → "requirements-ledger-driven Spanish sets" | C-nit7 | in-line |
| A7 | call sites 119 → 118 (AST: 120 matching lines = 118 calls + def + docstring example) | Z-nit2, IC-nit5 | in-line |
| A8 | C1 hook note: verify_results_claims.py prints the raw 120-line regex count | Z-nit2 | in-line |
| A9 | C3 probe-line attribution: "0/66" is the poor fixture; rich prints 1/66 via the probe's loose persona regex; census (68 entries, strict pattern) = 0 on both | Z-nit3 | in-line |
| A10 | "review.py:104" → "src/ba_agent/roles/review.py:104" | C-nit5 | in-line |
| A11 | R5 source for the 33/2-variants figure → leg_es_spanish_20261215/launch_record.txt:170-175 (+ e2e_pending ledger row) | C-nit2 | in-line |
| A12 | C8 hook: full-suite re-run OPTIONAL under the read-only constraint; targeted census run is the minimum | C-nit4 | in-line |
| A13 | known-limitations: the window regex counts def + docstring example as hits (AST truth = 118) | Z-nit2 | in-line |

Line numbers may shift slightly inside the rewritten paragraph (A2); findings citing
v1 lines re-anchor by text. All other v1 lines are stable in v2.

## v2 → v3 amendments (Stage 7 corrections; see results-review-brief-v3-amendments.md)

- S1 (major, "factual"): SUPERSEDED BY RETRACTION at the post-review gate run —
  the actual check_workspace.py run reports 18,559, the brief's ORIGINAL figure.
  No brief-text change; C8 stands as written. See the S1 cluster entry and the
  gate-run record below.
- S2 (nit, factual sync) + D5 (nit, factual reword): treated as APPLIED TEXT in
  the Stage 8 dispatch brief; replacement text keyed by section in the
  amendments addendum. Both stand.
- S3–S9 (nits, presentation): QUEUED in the amendments addendum; the addendum is
  the operative correction set for the final record (no third full copy; v2
  stays the audited text).
- A9's sibling miss: the artifact-map probe parenthetical was not synced when C3
  was corrected (style lens S2 caught it — fresh evidence, recorded here so the
  divergence trail is complete).

## Cluster dispositions (vocabulary: applied / already-satisfied / declined / open / retracted)

### Stage 5–6 clusters

- **Z1** — design.md's inventory-drift guardrail claim overstates the census
  (Decision 5 / Risks say the census catches literals added later; it counts only
  its pinned list) [major] — **OPEN → resolved at archive prep**: the owner
  ordered the design.md wording fix as an archive-time edit; applied 2026-12-15
  as superseded notes in place (both claim sites) in the Z1/Z4/D4 docs commit.
  Related to D1 (pinned-but-dead) and IC1 (unpinned/later-added): the three form
  one "census coverage honesty" family.
- **IC1** — es-side guarantee is inventory-driven, not structure-driven: 26 routed
  en-fallback literals lack census coverage; the `_role_permission_matrix`
  no-actions note (spec.py:1120-1124) is unrouted es-reachable English chrome
  [major] — **OPEN → IC1 matrix-note routing IMPLEMENTED 2026-12-15** as the
  first commit of `fix-es-spec-coverage-gaps` (owner decision: land before the
  leg). The 26 blind-spot literals stay open inside the bundle change (AST
  guard framework deferred YAGNI per owner).
- **IC2** — the swimlane >3-dropped-ids branch (where the C7 TypeError occurred;
  fixed with `or ""`) has no offline test pinning it, in either language [major] —
  **OPEN**: bundle task 2.1 (after the leg, main checkout only).
- **IC3** — an English §2 leftover heading matching no needle still ships in es
  documents (e.g. "### Exclusions"); same shape in §4/§6/§11 leftovers [major] —
  **OPEN**, extended by D6: bundle task 2.4 (flag, never drop —
  relocate-never-drop is a product feature).
- **IC4** — traceability none-note: the es dict value drops the italic markers the
  en literal carries (presentation asymmetry, not wording) [nit] — **OPEN**:
  bundle task 2.5 (data-side fix + positive es assertion).
- **Z4** — census docstring claims test coverage that does not exist (deep
  status-model notes; writing-path fallback mirror test for "### Casos de Uso")
  [nit] — **OPEN → docstring half resolved at archive prep**: the docstring
  corrected 2026-12-15 (Z1/Z4/D4 docs commit) to state what exists; the promised
  small tests stay open as bundle task 2.6. Parent verification confirmed both
  claims were false (no "Casos de Uso" test, no status-note test in tests/).
- **Z2, IC5, C1–C8** (nits: call-site count, probe-line attribution, §2
  attribution, R5 citation, review.py path, tree-clean nuance, C8 hook scope,
  §E/ledger/oracle glosses) — **APPLIED in v2** (A1–A13).

### Stage 7 clusters

- **D1** — 19 of 68 pinned census literals are structurally dead: every shipped H3
  is numbered (`number_subsections`, spec.py:3770 call, def :3887), so `'### '`-prefixed
  literals never substring-match `_chrome_hits` (census :286-291); regression
  detection for the live-inventoried H3 classes (§6, §7-status, §10, §11, §14) is
  nil, and the pre-fix RED count (31 classes) never included them [major] —
  **OPEN**: bundle task 2.2 (numbering-tolerant matching or prefix-less
  heading-core literals). Parent spot-check confirmed the mechanism.
- **D2** — en byte-identity pin covers the rich fixture only; the poor
  (gap-fallback-heavy) en twin is unpinned [nit] — **OPEN**: bundle task 2.3.
- **D3** — the drafting knowledge-retrieval query (roles/writing.py:64) is built
  from the English section.title in every session, including es [nit] —
  **OPEN**: separate future change per owner (behavior, different risk class;
  not prompts/).
- **D4** — es-only §2 fold absorbs the second drafted block's HEADING TEXT while en
  relocates the same block keeping its heading (undeclared cross-language shape
  asymmetry; answers R2: content never lost, heading text lost in es only) [nit] —
  **OPEN → resolved at archive prep**: declared as a shape note in design.md
  2026-12-15 (Z1/Z4/D4 docs commit). No behavior change planned.
- **D5** — construction claim "an en session never consults the dict" overstated by
  one unconditional reference (lint marker tuple, spec.py:6105 — feeds matching,
  not emission; en byte-identity holds) [nit] — **APPLIED in v3 amendments**
  (brief-text reword); the helper docstring (spec.py:1587-1588) carries the same
  overstatement — code text was frozen during the review → noted for the bundle
  change.
- **D6** — es-synonym leftover headings ("### Alcance", "### Exclusiones",
  "### Indicadores", "### Métricas") match no needle and ship beside the canonical
  es spine; IC3's flag-English-direction remediation would not catch them [nit] —
  **OPEN** folded into IC3 (bundle task 2.4).
- **D-obs1** — review-loop messages stay English in es sessions (stakeholder-facing
  LintFinding strings are language-invariant; the dual-marker fix keeps the lint
  FIRING, which was the goal) [observation] — **OPEN**: record only per owner
  (beyond the change's declared assembly-chrome scope; not prompts/).
- **D-obs2** — en documents can ship es leftover headings (declared first-wins
  behavior, frozen by the sha256 pin; census checks es documents only) —
  **DECLINED as a defect** (context only; declared behavior).
- **S1** — C8's AGENTS.md figure (18,559 chars) allegedly fails its own hook's
  re-derivation [major] — **RETRACTED 2026-12-15** at the post-review gate run:
  the actual check_workspace.py run reports **18,559** — the brief's original
  figure IS the tool's output. The lens inferred "checker reports 18,944" from
  `wc -m` arithmetic (18,944 − 385 lines = 18,559) without running the checker;
  `read_text()` universal newlines on the CRLF file explain the exact 385-char
  gap. The v3 amendment for S1 was itself wrong and is retracted in the
  addendum; C8 stands as written. Lesson: run the gate tool itself before
  correcting a figure attributed to it.
- **S2** — artifact-map probe parenthetical contradicts corrected C3 [nit] —
  **APPLIED in v3 amendments** (factual sync). Stands.
- **S3–S9** (nits: §2 gloss, path convention, directive scope, bullet split, hook
  commands, split command line, first-wins gloss) — **QUEUED in v3 amendments**
  (operative correction set for the final record).

## Consolidation (synthesizer, unit deleg_43f49b87)

- Report: goldfish/consolidated_review_report.md (195 lines; parent-verified:
  header, tail verdict, status table, tallies). Payload persisted verbatim
  (goldfish/consolidated_payload.json). Both copied into the follow-up change's
  tracked `evidence/` on 2026-12-15.
- Parent independent recount: `grep -o '"severity"'` occurrences per payload =
  zoom_out 4, inventive_catalyst 5, comprehension 8, design_critic 6, structural 0,
  style 9, stage8 0 → **32 raw findings (6 major + 26 nit)** — matches the
  synthesizer's raw_total and per-lens tallies; every lens payload_match true.
- Consolidated: **10 open items (5 major: Z1, IC1, IC2, IC3+D6, D1; 5 nit: IC4,
  Z4, D2, D3, D4) + 1 open observation (D-obs1)**; 14 raw findings dispositioned
  via v2/v3 (v2 A1–A13 covering 11 raw nits / 10 distinct issues; v3 S2/D5
  stand; **v3 S1 retracted post-review** — see cluster entry); 7 queued
  presentation nits (S3–S9); 1 declined (D-obs2).
- Phrasing correction carried: open items = **10 + 1 observation** (this log's
  earlier "11 items plus 1 observation" double-counted the folded IC3+D6).
- mechanical_fixes: [] at consolidation; the tree was frozen during the review.
  Post-review, the owner authorized the IC1-first sequence (below).

## Parent verification record (measurements beat lens self-reports)

- Census `CHROME_LITERALS` = **68** (importlib count, parent) — confirms
  zoom_out's "68 pinned"; comprehension's verified_clean "66" conflated the
  probe's diagnostic list. Reconciled in A9.
- `src/ba_agent/review.py` does NOT exist; `src/ba_agent/roles/review.py:104`
  confirmed — comprehension correct; A10 applied.
- `grep -c "_es_text(" src/ba_agent/spec.py` = **120** lines; lenses' AST
  derivation = 118 calls (def + docstring example excluded); anchors confirmed:
  :1584 = `def _es_text(...)`, :1590 = docstring example.
- SECTION_ES consumer inventory re-grepped: consistency.py:37/95/110/117,
  context.py:13/217, roles/review.py:8/104, roles/writing.py:22/48, spec.py:39/254/
  258/268/286/294 — R3's audit list matches disk.
- **S1 (SUPERSEDED — see retraction)**: `wc -m AGENTS.md` = 18,944 (both
  locales); `wc -l` = 385 — the wc measurements stand. The INFERENCE drawn from
  them ("the checker reports 18,944; the recorded 18,559 is not the tool's
  output") was WRONG: the actual check_workspace.py run (2026-12-15 gate
  battery) reports 18,559 — `read_text()` universal newlines strip the 385 `\r`
  characters from the CRLF file. The lens's own arithmetic proved the CRLF
  hypothesis; nobody ran the tool until the gate battery did. S1 retracted;
  C8's original figure stands.
- **D1 spot-check**: census block :41-122 contains 20 lines with the `### `
  prefix (lens counted 19 unique literals; ±1 immaterial). Mechanism confirmed:
  number_subsections called at spec.py:3770 (def :3887); shipped headings are
  numbered (probe_es_doc_POSTFIX.md:161-169); `_chrome_hits` is a plain
  substring count.
- Stage 7/8 report files verified on disk (line counts + tail verdicts match
  payloads).
- `uv.lock`: lens and parent `uv run`s rewrote the lock during the review —
  known pre-existing quirk; reverted at each commit boundary.

## Post-review gate run (2026-12-15 ~20:10, IC1 battery)

Commands and results (all after the IC1 edits; §8 Tier 2):
- Targeted: `uv run pytest "tests/test_spanish_support.py::test_es_matrix_no_actions_note_localized_with_en_twin" tests/test_es_chrome_census.py -q`
  → **6 passed** (new IC1 test + census 5), 0.37 s.
- Full offline suite: `uv run pytest -q` → **1435 passed / 0 failed / 1
  deselected**, 398.63 s (1434 at 8506e72 + the new IC1 test).
- `ruff check .` → all checks passed. `mypy src` → 57 files, no issues.
- `ruff format --check .` → 1 file would be reformatted:
  `openspec/changes/archive/2026-12-12-fix-remote-diagram-renderer-lane/design.md`
  — PRE-EXISTING (last touched by 04edf82; empty working-tree diff; archive is
  edit-frozen per AGENTS §1.3). All edited files clean (495/496 formatted).
  Not disabled, not fixed — reported.
- `openspec validate --all --strict` → **19/19 passed** (includes the new
  change + the docs-corrected old change).
- `check_workspace.py` (git-spawn form) → **0 errors / 1 warning**
  (agents-md-size 18,559 — see S1 retraction).
- Lesson recorded: run the gate tool itself before correcting a figure
  attributed to it; on CRLF files `wc -m` and Python `read_text()` disagree by
  exactly the line count.

## Owner decisions (answered 2026-12-15, chat)

1. **Live es leg: LAUNCH after IC1.** IC1 matrix-note routing + offline test
   lands first as the first commit of `fix-es-spec-coverage-gaps`; then pin a
   worktree at that HEAD. Named question: "Does a full live es run ship zero
   fixed-English H3 headings/chrome literals and exactly one Spanish §2 heading
   set?" Plus one observable: the number of headings outside the es set (the
   IC3+D6 case). One run, no re-run, ~30 min expected, deadline 90 min. Run from
   a pinned worktree; leg root/config/outputs/logs in the MAIN checkout under
   `.scratch/reports/e2e/<run-id>/`. Run the preflight. No hygiene or cleanup in
   `D:\Code\Tools\scratch\Ba_langchain\` until the leg ends; ask the owner to
   confirm no other session is running first.
2. **Archive `fix-es-spec-language-leak`: NOW.** First apply the Z1 wording
   fix, the Z4 docstring correction and the D4 note as one LOW docs commit.
3. **Clusters: Stage 8's default, except IC1 goes first.** The rest of the
   bundle (IC2, D1, D2, IC3+D6, IC4, Z4-tests) waits until after the leg and is
   done only in the main checkout. D3 separate future change; D-obs1
   record-only; AST guard framework YAGNI.
- Report afterwards: run id, launched SHA, a verdict per entry, the unverified
  HIGH count and age.

## Close-out record (2026-12-15)

- Review hygiene: uv.lock reverted at commit boundaries; tracked tree clean at
  d94413d pre-commit; `.scratch/tmp/` emptied; probe docs (PREFIX/POSTFIX) and
  verify_results_claims.py preserved under `.scratch/changes/fix-es-spec-language-leak/`;
  no strays at the repo root; `docs/` untouched by the review.
- Follow-up change `fix-es-spec-coverage-gaps` created (proposal, delta spec
  `localization` ADDED requirement, tasks with IC1 ticked + evidence, tracked
  `evidence/` with provenance header; design.md deliberately skipped as the
  conditional artifact — decisions live in the proposal + review artifacts).
- Old-change docs corrections (Z1 superseded notes ×2, D4 shape note, Z4
  docstring) applied as one LOW docs commit ahead of the archive move.
- IC1 implementation: `roles.matrix_no_actions` key + `_role_permission_matrix`
  routing (spec.py:1120) + `test_es_matrix_no_actions_note_localized_with_en_twin`
  — suite 1435 passed.
- Ledger: no new `docs/e2e_pending.md` row for IC1 alone — the IC1 commit rides
  inside `fix-es-spec-coverage-gaps`, whose ledger entry comes with the change
  (task 3.1); the launched leg tree contains the IC1 SHA, so a PASS confirms
  `a07a7d0` + `8506e72` per the per-tree semantics (IC1's own live coverage:
  the matrix note fires only when no role has recorded evidence — observable 1
  covers it if the session reaches that branch; otherwise "not covered").