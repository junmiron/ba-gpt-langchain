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
- Tree: main @ d94413d, frozen; commits local, not pushed.
- Status 2026-12-15 ~20:00: REVIEW COMPLETE — Stages 5–8 and consolidation done;
  close-out hygiene done (see close-out record). Awaiting owner decisions: live
  leg, archive, cluster disposition.

## Roster and durability

| Stage | Lens | Status | Report | Payload JSON | Verdict |
|---|---|---|---|---|---|
| 5 | zoom_out | completed | goldfish/zoom_out_raw.md — 21,973 B / 273 lines | goldfish/zoom_out_payload.json | PASS — 1 major, 3 nits |
| 5 | inventive_catalyst | completed | goldfish/inventive_catalyst_raw.md — 15,789 B / 205 lines | goldfish/inventive_catalyst_payload.json | no blocker — 3 majors, 2 nits |
| 6 | comprehension | completed | goldfish/comprehension_report.md — 11,259 B / 171 lines | goldfish/comprehension_payload.json | PASS — 8 nits |
| 7 | design_critic | completed | goldfish/design_critic_raw.md — 108 lines | goldfish/design_critic_payload.json — 9,323 B | no blocker — 1 major, 5 nits, 2 observations |
| 7 | structural | completed | goldfish/structural_raw.md — 60 lines | goldfish/structural_payload.json — 605 B | PASS — 0 findings |
| 7 | style | completed | goldfish/style_raw.md — 193 lines | goldfish/style_payload.json — 9,213 B | PASS — 1 major, 8 nits |
| 8 | zoom_out (intermediate) | completed | goldfish/intermediate_zoom_out_report.md — 178 lines | goldfish/stage8_payload.json | PASS — 0 new findings (follow-ups sufficient; big picture sound) |
| — | synthesizer (consolidation) | completed | goldfish/consolidated_review_report.md — 195 lines | goldfish/consolidated_payload.json | PASS — 0 blockers; tallies parent-verified |

Dispatched 19:31:39 (unit deleg_6e3aaa9a, Stages 5–6), returned ~19:41 (10m12s).
Dispatched 19:43:01 (unit deleg_69c883d1, Stage 7), returned ~19:51 (8m2s).
Dispatched 19:52:01 (unit deleg_291b5f24, Stage 8), returned ~19:53 (52s).
Dispatched 19:53:09 (unit deleg_43f49b87, consolidation), returned ~19:57 (4m18s).
Report files verified on disk BEFORE payload persistence and before every
downstream step: existence, byte size / line count, head/tail spot-check
confirming each report ends with its claimed verdict. Payload JSONs written
verbatim beside each report (compaction durability rule).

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

- S1 (major, factual) + S2 (nit, factual sync) + D5 (nit, factual reword): treated
  as APPLIED TEXT in the Stage 8 dispatch brief; replacement text keyed by section in
  the amendments addendum.
- S3–S9 (nits, presentation): QUEUED in the amendments addendum; the addendum is the
  operative correction set for the final record (no third full copy; v2 stays the
  audited text).
- A9's sibling miss: the artifact-map probe parenthetical was not synced when C3 was
  corrected (style lens S2 caught it — fresh evidence, recorded here so the
  divergence trail is complete).

## Cluster dispositions (vocabulary: applied / already-satisfied / declined / open)

### Stage 5–6 clusters

- **Z1** — design.md's inventory-drift guardrail claim overstates the census
  (Decision 5 / Risks say the census catches literals added later; it counts only
  its pinned list) [major] — **OPEN**: owner decision (Stage 8 default: archive-time
  wording fix; Stage 8 also notes the delta specs merging into openspec/specs/ are
  already honest, so Z1 narrows to design.md wording). Related to D1
  (pinned-but-dead) and IC1 (unpinned/later-added): the three form one "census
  coverage honesty" family.
- **IC1** — es-side guarantee is inventory-driven, not structure-driven: 26 routed
  en-fallback literals lack census coverage; the `_role_permission_matrix`
  no-actions note (spec.py:1120-1124) is unrouted es-reachable English chrome
  [major] — **OPEN**: Stage 8 default: the one-line matrix-note routing bundles
  into the follow-up change; the full AST allowlist/guard framework is YAGNI until
  a second leak class appears.
- **IC2** — the swimlane >3-dropped-ids branch (where the C7 TypeError occurred;
  fixed with `or ""`) has no offline test pinning it, in either language [major] —
  **OPEN**: Stage 8 default: bundle into the follow-up change (en + es unit tests
  with ≥4 drops).
- **IC3** — an English §2 leftover heading matching no needle still ships in es
  documents (e.g. "### Exclusions"); same shape in §4/§6/§11 leftovers [major] —
  **OPEN**, extended by D6; Stage 8 default: bundle into the follow-up change
  (flag, never drop — relocate-never-drop is a product feature).
- **IC4** — traceability none-note: the es dict value drops the italic markers the
  en literal carries (presentation asymmetry, not wording) [nit] — **OPEN**: Stage
  8 default: bundle into the follow-up change (data-side fix + positive es
  assertion).
- **Z4** — census docstring claims test coverage that does not exist (deep
  status-model notes; writing-path fallback mirror test for "### Casos de Uso")
  [nit] — **OPEN**: Stage 8 default: docstring correction as an archive-time edit;
  the promised small tests bundle into the follow-up change.
- **Z2, IC5, C1–C8** (nits: call-site count, probe-line attribution, §2
  attribution, R5 citation, review.py path, tree-clean nuance, C8 hook scope,
  §E/ledger/oracle glosses) — **APPLIED in v2** (A1–A13).

### Stage 7 clusters

- **D1** — 19 of 68 pinned census literals are structurally dead: every shipped H3
  is numbered (`number_subsections`, spec.py:3770 call, def :3887), so `'### '`-prefixed
  literals never substring-match `_chrome_hits` (census :286-291); regression
  detection for the live-inventoried H3 classes (§6, §7-status, §10, §11, §14) is
  nil, and the pre-fix RED count (31 classes) never included them [major] —
  **OPEN**: Stage 8 default: bundle into the follow-up change (test-only:
  numbering-tolerant matching — strip the ordinal prefix as census :321-322 already
  does — or prefix-less heading-core literals). Parent spot-check confirmed the
  mechanism (see verification record).
- **D2** — en byte-identity pin covers the rich fixture only; the poor
  (gap-fallback-heavy) en twin is unpinned [nit] — **OPEN**: Stage 8 default:
  bundle into the follow-up change (add an en-poor sha256 twin).
- **D3** — the drafting knowledge-retrieval query (roles/writing.py:64) is built
  from the English section.title in every session, including es [nit] — **OPEN**:
  Stage 8 default: separate future change (behavior change, different risk class;
  not prompts/).
- **D4** — es-only §2 fold absorbs the second drafted block's HEADING TEXT while en
  relocates the same block keeping its heading (undeclared cross-language shape
  asymmetry; answers R2: content never lost, heading text lost in es only) [nit] —
  **OPEN**: Stage 8 default: archive-time note in design.md/brief.
- **D5** — construction claim "an en session never consults the dict" overstated by
  one unconditional reference (lint marker tuple, spec.py:6105 — feeds matching,
  not emission; en byte-identity holds) [nit] — **APPLIED in v3 amendments**
  (brief-text reword); the helper docstring (spec.py:1587-1588) carries the same
  overstatement — code text frozen → follow-up note.
- **D6** — es-synonym leftover headings ("### Alcance", "### Exclusiones",
  "### Indicadores", "### Métricas") match no needle and ship beside the canonical
  es spine; IC3's flag-English-direction remediation would not catch them [nit] —
  **OPEN** folded into IC3 (Stage 8 default: bundle; broaden es needles and/or
  assert the canonical heading count for es §2/§10).
- **D-obs1** — review-loop messages stay English in es sessions (stakeholder-facing
  LintFinding strings are language-invariant; the dual-marker fix keeps the lint
  FIRING, which was the goal) [observation] — **OPEN**: Stage 8 default: record
  only (owner triage; beyond the change's declared assembly-chrome scope; not
  prompts/).
- **D-obs2** — en documents can ship es leftover headings (declared first-wins
  behavior, frozen by the sha256 pin; census checks es documents only) —
  **DECLINED as a defect** (context only; declared behavior).
- **S1** — C8's AGENTS.md figure (18,559 chars) fails its own hook's re-derivation
  (checker reports 18,944) [major] — **APPLIED in v3 amendments** (factual; parent
  verification below). The qualitative claim (one agents-md-size WARN) holds.
- **S2** — artifact-map probe parenthetical contradicts corrected C3 [nit] —
  **APPLIED in v3 amendments** (factual sync).
- **S3–S9** (nits: §2 gloss, path convention, directive scope, bullet split, hook
  commands, split command line, first-wins gloss) — **QUEUED in v3 amendments**
  (operative correction set for the final record).

## Consolidation (synthesizer, unit deleg_43f49b87)

- Report: goldfish/consolidated_review_report.md (195 lines; parent-verified:
  header, tail verdict, status table, tallies). Payload persisted verbatim
  (goldfish/consolidated_payload.json).
- Parent independent recount: `grep -o '"severity"'` occurrences per payload =
  zoom_out 4, inventive_catalyst 5, comprehension 8, design_critic 6, structural 0,
  style 9, stage8 0 → **32 raw findings (6 major + 26 nit)** — matches the
  synthesizer's raw_total and per-lens tallies; every lens payload_match true.
- Consolidated: **10 open items (5 major: Z1, IC1, IC2, IC3+D6, D1; 5 nit: IC4,
  Z4, D2, D3, D4) + 1 open observation (D-obs1)**; 14 raw findings applied
  (v2 A1–A13 covering 11 raw nits / 10 distinct issues; v3 S1/S2/D5); 7 queued
  presentation nits (S3–S9); 1 declined (D-obs2).
- Phrasing correction carried: open items = **10 + 1 observation** (this log's
  earlier "11 items plus 1 observation" double-counted the folded IC3+D6).
- mechanical_fixes: [] — the tree is frozen; every open item is an owner decision
  or a follow-up-change candidate.

## Parent verification record (measurements beat lens self-reports)

- Census `CHROME_LITERALS` = **68** (importlib count, parent, this session) —
  confirms zoom_out's "68 pinned"; comprehension's verified_clean "66" conflated
  the probe's diagnostic list (`probe_es_census.py` prints "0 / 66"). Reconciled in
  A9; no other action.
- `src/ba_agent/review.py` does NOT exist; `src/ba_agent/roles/review.py:104`
  confirmed (ls + grep) — comprehension correct; A10 applied.
- `grep -c "_es_text(" src/ba_agent/spec.py` = **120** lines (parent, this
  session); lenses' AST derivation = 118 calls (def + docstring example excluded);
  sed anchors confirmed: :1584 = `def _es_text(...)`, :1590 = docstring example.
- SECTION_ES consumer inventory re-grepped (parent): consistency.py:37/95/110/117,
  context.py:13/217, roles/review.py:8/104, roles/writing.py:22/48, spec.py:39/254/
  258/268/286/294 — R3's audit list in v2 matches disk. design_critic's R3 audit
  (all consumers legitimate, tests/ delta +392/−0, no test weakened) stands.
- **S1 measurement (parent)**: `wc -m AGENTS.md` = **18,944** under both C.UTF-8
  and en_GB.UTF-8; `wc -l` = **385**; checker semantics confirmed
  (scripts/check_workspace.py:246 `len(path.read_text(encoding="utf-8"))` counts
  newlines; WARN 18,000 / LIMIT 20,000 at :125-126). 18,944 − 385 = 18,559 exactly
  — the previously recorded figure was the newline-excluded character count, not
  the tool's output. Style lens correct; v3 amendment carries the correction.
- **D1 spot-check (parent)**: `sed -n '41,122p'` census block | `grep -c '"### '`
  = **20 lines** carry the `### ` prefix (lens counted 19 unique literals; ±1 from
  block boundary / multiple entries per line — immaterial to disposition).
  Mechanism confirmed: number_subsections called at spec.py:3770 (def :3887);
  shipped headings are numbered (probe_es_doc_POSTFIX.md:161-169 "### 6.1 Supuestos"
  …); `_chrome_hits` is a plain substring count.
- Stage 7 report files verified on disk: design_critic_raw.md 108 lines,
  structural_raw.md 60 lines, style_raw.md 193 lines; tails confirm claimed
  verdicts. Stage 8 report verified: intermediate_zoom_out_report.md 178 lines,
  tail verdict matches payload.
- `uv.lock`: lens and parent `uv run`s rewrote the lock during the review —
  known pre-existing quirk (committed lock predates pyproject's `eval` extra);
  **reverted at close-out** (`git checkout -- uv.lock`).

## Close-out record (2026-12-15 ~20:00)

- Hygiene: uv.lock reverted; tracked tree porcelain CLEAN at d94413d;
  `.scratch/tmp/` emptied (0 entries); probe docs (PREFIX/POSTFIX) and
  verify_results_claims.py copies preserved under
  `.scratch/changes/fix-es-spec-language-leak/`; no stray `*_report.md` /
  `*_DRIFT_REPORT.md` at the repo root; `docs/` untouched by the review (all
  review artifacts live under `.scratch/`); `git status --ignored` shows only
  pre-existing entries (.scratch/, .venv/, __pycache__/, egg-info, state/).
- Artifact index: results-review-brief.md (v1, frozen) ·
  results-review-brief-v2.md (S7/S8 audited text) ·
  results-review-brief-v3-amendments.md (operative corrections: S1/S2/D5 applied
  text + S3–S9 queued) · goldfish/ (7 raw reports, 8 payload JSONs,
  resolution-log.md, consolidated_review_report.md, consolidated_payload.json) ·
  probes + verify_results_claims.py (change dir).
- Awaiting owner decisions (chat; no defaults): (1) live es leg — hold / launch /
  no leg; (2) archive fix-es-spec-language-leak — now / keep open; (3) cluster
  disposition — Stage 8 default proposal recorded above (one follow-up change
  bundling the test-side items + the IC1 matrix-note routing; archive-time edits
  for Z1/Z4-docstring/D4; D3 separate; D-obs1 record-only; AST framework YAGNI).

## Open owner decisions (awaiting answer — do not default)

1. Live es confirmation leg — hold / launch / no leg (NOT authorized yet).
   Ledger status: 2 unverified HIGH entries; oldest a07a7d0 (2026-12-13, 2 days).
2. Archive `fix-es-spec-language-leak` — now / keep open.
3. Disposition of the 10 open clusters + 1 observation (Z1, IC1, IC2, IC3+D6,
   IC4, Z4, D1, D2, D3, D4, D-obs1) — Stage 8 default proposal recorded in the
   consolidation section.