# Goldfish Review Report

**Target:** `docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md` — "Split long diagrams at their edges, not through their labels" (Change A: ink-aware band cuts, band-box rewrite, figure-page assembly, QA gates). Reviewed across four drafts: v1 (220 lines; spec 1–107), v2 / v2.1 (366 lines), v3 (476 lines; plan 273–395 as reviewed).

**Evidence reviewed against:** `docs/baseline/15-diagram-pagination-evidence.md`, the rendered pages under `docs/baseline/assets/15-diagram-pagination/`, shipped code (`src/ba_agent/artifacts/typst.py`, `src/ba_agent/artifacts/qa.py`, `src/ba_agent/mermaid_utils.py`, `src/ba_agent/artifacts/reportlab_pdf.py`) and the stored corpus. Two probes produce the numbers this review re-measured: `scratch_e2e/diagram_split/shape_fix_repro.py` (every measured cut table) and `scratch_e2e/diagram_split/corpus_definition.py` (corpus counts and the `pdf_qa.json` census).

**Stage list:** pipeline Stages 5–9. Eleven reviewer passes dispatched, ten reported, one interrupted — hence "nine review stages, ten completed reviewer passes". Raw reports are kept verbatim under `scratch/goldfish/` (gitignored); the author agent's disposition log is `scratch/goldfish/resolution_log_v3.md`.

## Reviewer Status

| # | Stage | Reviewer | Raw report | Status |
|---|---|---|---|---|
| 1 | 5 | zoom-out (spec 1–107) | `scratch/goldfish/stage5_zoom_out.md` | completed |
| 2 | 5 | inventive catalyst (spec 1–107) | `scratch/goldfish/stage5_inventive_catalyst.md` | completed |
| 3 | 6 | comprehension (no standards; paraphrase + gaps) | `scratch/goldfish/stage6_comprehension.md` | completed |
| 4 | 7 | style (spec 1–149) | `scratch/goldfish/stage7_style.md` | completed |
| 5 | 7 | structural (spec 1–149) | `scratch/goldfish/stage7_structural.md` | completed |
| 6 | 7 | design critic (spec 1–149) | `scratch/goldfish/stage7_design_critic.md` | completed |
| 7 | 7 | design critic (whole document, second pass) | none | **not run** — the re-dispatch of the completed Stage 7 pass was interrupted 30s in while waiting for a model response; deliberately not retried, because that pass had already reported (persona `egm-review/references/agents/design_critic.md`) |
| 8 | 8 | intermediate zoom-out (full document, draft v2.1) | `scratch/goldfish/stage8_zoom_out_v2.md` | completed |
| 9 | 9 | implementation readiness (plan 273–395) | `scratch/goldfish/stage9_impl_readiness_verbatim.md` | completed |
| 10 | 9 | codebase details (plan 273–395) | `scratch/goldfish/stage9_codebase_details_v2.md` | completed |
| 11 | 9 | style, plan only (273–395) | `scratch/goldfish/stage9_style_plan.md` | completed |

Raw severities across the ten reports: 5 Blocker, 60 Major, 5 Minor, 46 Nit (116 findings). Two reviewers used a Minor tier; it is folded into Nits here. After deduplication: **5 Blockers, 16 Majors, 10 Nits.**

Dispositions: **v2** — applied in draft v2; **v3** — applied in draft v3, after the claim was re-measured rather than reworded; **Change B** — deferred to the source-level-splitting change (D0, D8); **trade-off** — accepted and recorded in the document.

## Consolidated action items

### Blockers

#### B1 — The review was fed a spec copy that is not the file on disk
* **Evidence:** `scratch/goldfish/stage5_zoom_out.md` F0. The briefing text cited symbols with zero hits repo-wide (`_pick_band_bounds`, `_paginate`, `_fit_svg_to_band`, `run_typst`, `DEFAULT_MAX_TOTAL_HEIGHT_PX`) and mis-placed `typst.py:29-30` and `qa.py:60-82`.
* **Disposition: v2.** Every later pass was re-bound to the on-disk document and re-derived its own numbers; anything verified against the briefing copy is void, and the measured record below supersedes it.

#### B2 — D3 promised a connector the band path cannot render, in no work package
* **Evidence:** `scratch/goldfish/stage6_comprehension.md` F3; `scratch/goldfish/stage7_design_critic.md` finding 7 (the page-separation mechanism asserted is not enforced by shipped code).
* **Disposition: v2** for the caption and margin lines; **Change B** for connector nodes — with SVG banding there is no node to attach a stub to. The source-level edge assertions (`E --> B1`, `B1 --> H`) moved to D3's Change B paragraph.

#### B3 — WP2 kept the parent's width and rewrote the band box in the same breath
* **Evidence:** `scratch/goldfish/stage6_comprehension.md` F2 (step contradicted D4 and evidence §4).
* **Disposition: v3.** WP2 step 11 names `_crop_svg(svg, y0, y1, x0, x1)`, the band loop at `src/ba_agent/artifacts/typst.py:816-823` and `BAND_PAD_USER = 8.0`; step 10 states that `prepare_diagrams` threads `element_boxes` down (today it asks only for the profile, `src/ba_agent/artifacts/typst.py:794`).

#### B4 — D7 (stale-SVG repair) was a decision with no plan
* **Evidence:** `scratch/goldfish/stage6_comprehension.md` F1.
* **Disposition: v2** — moved out of scope as D7, with the live gap named: the kroki render path at `src/ba_agent/mermaid_utils.py:480-507` never applies `VECTOR_MERMAID_CONFIG`; that gap is recorded for **Change B**.

#### B5 — D6's page gate counted a string the shipped footer also prints, and proved self-consistency
* **Evidence:** `scratch/goldfish/stage8_zoom_out_v2.md` findings 1 and 2. The template prints `page N of M` on every page from the second (`src/ba_agent/artifacts/typst.py:71-75`); `qa.py:55-61` joins all pages into one string; captions and band files come from the same loop QA re-runs (`src/ba_agent/artifacts/typst.py:818-829`, `src/ba_agent/artifacts/qa.py:287-292`).
* **Disposition: v3.** D6 and WP3 step 23 now assert per-page citation arithmetic — "From Page j" cites own − 1, "Continue on Page m" cites own + 1 — through a per-page `_extract_text` variant that keeps the joined-string callers working.

### Major

#### M1 — The D1/D1b acceptance tables were measured by a stand-in, not by the specified fix
* **Evidence:** `scratch/goldfish/stage5_zoom_out.md` 2, `scratch/goldfish/stage5_inventive_catalyst.md` 5, `scratch/goldfish/stage7_structural.md` S7, `scratch/goldfish/stage7_design_critic.md` 1. The helper *added* em-aware label boxes to the blind profile at one hardcoded 14px; the shipped picker plus that profile gives `[711, 1394, 1802]`, not the quoted `[711, 1150, 1802]`.
* **Disposition: v3.** Regenerated by `scratch_e2e/diagram_split/shape_fix_repro.py` (repaired scan swapped into the product module, cuts produced by shipped `prepare_diagrams`). Superseded numbers are named in both documents, not deleted. See the measured record.

#### M2 — The measured corpus had no definition, was cited to a path that does not exist, and is not in git
* **Evidence:** `scratch/goldfish/stage8_zoom_out_v2.md` 3 (`outputs/*/diagrams/*.svg` matches nothing); `scratch/goldfish/stage6_comprehension.md` F4; `scratch/goldfish/stage5_inventive_catalyst.md` 1; `scratch/goldfish/stage9_codebase_details_v2.md` 6 (a stale census in a plan step).
* **Disposition: v3.** One Terms definition, re-derived by `scratch_e2e/diagram_split/corpus_definition.py`; WP1 steps 6–7 commit three fixtures plus `tests/fixtures/diagrams/cuts.json`, and the evidence pages are to be committed with the change.

#### M3 — The em-offset census was wrong in one direction
* **Evidence:** `scratch/goldfish/stage8_zoom_out_v2.md` 4: "no em-unit label rows in the stored corpus" holds only for `<tspan>` (0 of 38); 18 of 38 stored sources carry `dy="1em"` on `<text>` (sequence `messageText`/`noteText`, 367 rows, 2 of them banded). Only 2 of 22 banded stored sources contain any `<text>`.
* **Disposition: v3.** D1's fix moves stored sequence cuts; WP1 step 5 adds the stored `dy="1em"` case as a test; the "2 of 22" count became the fixture argument.

#### M4 — New defect class found while re-measuring: a cut inside a wrapped label, outside every box
* **Evidence:** resolution log, Stage 7 (raised from `stage7_design_critic.md` 1): on the 11-27-D flowchart a cut at 1094 sits 0.8 units above a row and 90 units below the node's shape box — 0 straddlers in any row-or-shape model, while the page shows a label cut in half.
* **Disposition: v3.** WP1 step 2 adds one label block box per wrapped `<text>` (weight 3); that rule makes the 1094 cut a weight-3 event and moves it to 1157.

#### M5 — Benefit claims outran their own cited evidence
* **Evidence:** `scratch/goldfish/stage5_zoom_out.md` 3, `stage5_inventive_catalyst.md` 7, `stage6_comprehension.md` F9/F10/F11/F19/F20, `stage7_style.md` M4/M6, `stage7_structural.md` S1/S8: "4–12% width recovered" (the table tops out at 9%; −12% is *negative* dead width), "centred within 1–2pt on every page" and "(was 20–55pt)" (no such measurement in any run log), a sequence-diagram claim with no evidence under `docs/`, and "pixels, not metrics, found defects 1–4" over a document that found two of four by enumeration.
* **Disposition: v3** — re-measured values: 9% worst band, 5–7% on sequence pages, 0–7pt centring except +13/+14pt on the two widest 11-27-D bands; the unsourced before-comparison dropped; per-defect discovery method stated.

#### M6 — The scan fix and the QA threshold are coupled; the gate stayed blind at the repaired score
* **Evidence:** `stage5_inventive_catalyst.md` 2, `stage7_design_critic.md` 3, `stage8_zoom_out_v2.md` 2, `stage9_impl_readiness_verbatim.md` 1, `stage9_codebase_details_v2.md` 4: `src/ba_agent/artifacts/qa.py:352` warns only above 6, and the repaired 11-27-D worst cut scores exactly 6 — so a scan fix alone ships that cut silently, and the threshold sat in WP3 while WP1 claimed independence.
* **Disposition: v3.** WP1 step 4 moves the `qa.py:352` change to `>= 3` into the first commit and names the two assertions that change state there (`tests/test_pdf_export.py:202`, `tests/test_pdf_export.py:372`).

#### M7 — No page-numbering mechanism, figure numbering left as an "or", fallback unhandled
* **Evidence:** `stage7_design_critic.md` 2, `stage9_impl_readiness_verbatim.md` 4, `stage9_codebase_details_v2.md` 1 and 2 (a caption assertion at `tests/test_pdf_export.py:101` outside every named edit range; the ReportLab fallback would print "page k of n" into a document with no page anchors), `stage9_style_plan.md` A6.
* **Disposition: v3.** WP3 steps 16–19 decide all four: captions built in `prepare_diagrams`, `#set figure(numbering: none)` plus the diagram index in the caption (one `#figure` call site, `src/ba_agent/artifacts/typst.py:843`), `counter(page).at(<label>)` for From/Continue, and the fallback keeps its own "part k of n" from the zip index (`src/ba_agent/artifacts/reportlab_pdf.py:253-254`).

#### M8 — Steps that name no function, and a third change the A/B split did not name
* **Evidence:** `stage8_zoom_out_v2.md` 5 (box-grow), `stage9_impl_readiness_verbatim.md` 5 (WP2 steps never name what they edit; the shipped cutter is Y-only), `stage9_style_plan.md` A4/A7, `stage7_style.md` M8 (trim margin and re-fit cap left for the implementer).
* **Disposition: v3.** WP2 steps 10, 11, 13 and 14 name the call sites including the single-figure branches (`src/ba_agent/artifacts/typst.py:779-782`, `src/ba_agent/artifacts/typst.py:787-789`), the constant and the cap; the invisible-ink limit is stated.

#### M9 — D1b's ranking had no measured cost, a mis-stated benefit, and a rule that broke its own test
* **Evidence:** `stage8_zoom_out_v2.md` 6, `stage9_style_plan.md` A1, `stage9_codebase_details_v2.md` 3 and 5 (an acceptance number contradicting the plan's own tables; WP1 and WP2 not separable per commit).
* **Disposition: v3, after measurement.** Cleanliness cost is nil (worst cut 1 on the oracle, 6 on 11-27-D, same as the shipped ranking with the same scan); the benefit is restated as the balance metric (321 → 269, 271 → 112); `tests/test_pdf_export.py:217-243`'s `achieved == best_possible` survives step 8 unchanged, verified by `scratch_e2e/diagram_split/picker_rule_probe.py`.

#### M10 — The QA payload asked for identity and records the scan cannot emit
* **Evidence:** `stage9_impl_readiness_verbatim.md` 3 and 7, `stage9_style_plan.md` A7, `stage7_design_critic.md` 8: per-cut straddler records need element ids; `pdf_qa.json` record shapes were unspecified; the coverage line's semantics were left to Q3.
* **Disposition: v3.** WP1 step 3 introduces `ElementBox`/`element_boxes` with an id rule (`id` attribute, else class + ordinal, else tag name) and keeps `_shape_bboxes` as a projection; WP3 steps 21–23 pin the per-cut and per-page record shapes. The breadth of the coverage line stays open (Q3).

#### M11 — Scope and renderer coupling
* **Evidence:** `stage5_zoom_out.md` 4 and 5 (a source split inside `prepare_diagrams` would put `mmdc` in the QA audit and the ReportLab fallback, which both re-run it: `src/ba_agent/artifacts/qa.py:287-292`, `src/ba_agent/artifacts/reportlab_pdf.py:251`), `stage5_inventive_catalyst.md` 3 (a "deterministic spine" resting on a documented-flaky headless renderer), `stage6_comprehension.md` F8, `stage7_structural.md` S3 (the A/B split stated inconsistently in the index).
* **Disposition: v2** for the split — D0 names Change A and Change B, and the not-yet-created `src/ba_agent/artifacts/diagram_split.py` is allow-listed in `docs/.link-check-allow`. Caching, determinism, HTML parity and `audit_pdf` re-runs are **Change B** (D8, Q2, Q4).

#### M12 — The split refusal was explained as cleanliness when it is packing
* **Evidence:** `stage5_inventive_catalyst.md` 4 (n=3 overstated; the one refusal is a fit refusal), `stage7_style.md` M5, `stage7_structural.md` S2, `stage7_design_critic.md` 6 (the corrected cause contradicted evidence §6 without an erratum).
* **Disposition: v3.** D2 states both conditions (clean **and** fits the 636pt cap at ≥65% scale), records that the prototype names only the node where the packer gave up, and requires a source-level split to record the rejected constraint.

#### M13 — The document's actors and constants were unnamed or undefined
* **Evidence:** `stage6_comprehension.md` F5–F8, F15–F17, `stage7_style.md` N6, `stage9_style_plan.md` A3: "the scan / the profile / the picker / the bander", `SPLIT_FIGURE_CAP_PT`, the shrink floor referenced three ways, three names for the renderer, session shorthand anchored nowhere.
* **Disposition: v2 then v3.** A Terms section pins each to file:line, and the plan's nouns (nominal break, search vs scoring window, dead row, label block box, golden cut manifest, balance metric) are defined there rather than in passing.

#### M14 — The rollback and sequencing story was not executable
* **Evidence:** `stage6_comprehension.md` F12/F13 (rollback says "force `mode = band`" while the design refuses a flag), `stage9_impl_readiness_verbatim.md` 2 (reverting WP1 alone leaves WP3's tests red), `stage9_style_plan.md` A9.
* **Disposition: v3.** "Sequencing and rollback" states revert-in-reverse-order and what each revert leaves behind, and keeps the no-flag position.

#### M15 — Test surface and the repo's own citation gate
* **Evidence:** `stage5_zoom_out.md` 1 (`scripts/doc_link_check.py` fails the document on `src/ba_agent/artifacts/diagram_split.py`), `stage9_codebase_details_v2.md` 7–11, `stage9_impl_readiness_verbatim.md` 8 (the crop test is at `tests/test_svg_geometry.py:123-136`, not the cited range), `stage9_style_plan.md` A10, `stage8_zoom_out_v2.md` 8 (a step tests code no step writes).
* **Disposition: v3.** Allow-list line with the change named, a test-surface table with one instruction per range (including the caption assertion at `tests/test_pdf_export.py:101`), and `scripts/doc_link_check.py` added to the statics the change runs.

#### M16 — Acceptance was self-certifying and rested on artifacts the plan never committed
* **Evidence:** `stage9_style_plan.md` A2/A8, `stage9_impl_readiness_verbatim.md` 6: WP1's acceptance graded by the same scan that produced the cuts, and named gitignored session artifacts as the yardstick.
* **Disposition: v3.** WP1 step 7 generates `tests/fixtures/diagrams/cuts.json` once, requires the label extents to be reviewed against the rendered fixture page before commit, and asserts against the manifest rather than re-deriving from the scan.

### Nit

#### N1 — `mode` shipped as a constant with one value, and the third figure path left unset
* **Evidence:** `stage7_style.md` M9, `stage8_zoom_out_v2.md` 7, `stage9_impl_readiness_verbatim.md` 9. **Disposition: v3** — `"band" | "single"`, set at all three construction sites (`src/ba_agent/artifacts/typst.py:781`, `:789`, `:824-833`).

#### N2 — A %-unit test for something Mermaid never emits
* **Evidence:** `stage9_codebase_details_v2.md` 10, `stage8_zoom_out_v2.md` 8. **Disposition: v3** — dropped: 0 of 38 stored plus 12 re-rendered SVGs put a `%` on a shape dimension; a new assertion pins that a single-row `<text>` gets no block box.

#### N3 — Colliding labels and bare line-pointers where a property is meant
* **Evidence:** `stage7_style.md` M3/M7, `stage7_structural.md` S6/S9, `stage6_comprehension.md` F15/F17/F18, `stage9_codebase_details_v2.md` 7, `stage9_impl_readiness_verbatim.md` 8: sessions "D"/"D2" against decisions D1–D8, connector nodes "B1"/"B2" against Change B, cut rows (SVG user units) next to band heights (points) with no unit stated, `pre-CR-01` undefined.
* **Disposition: v3.** Terms anchors the three reference sessions by id and path; the unit of every measured column is stated in the table captions.

#### N4 — Sequence-diagram scope stated two ways
* **Evidence:** `stage7_structural.md` S4, `stage6_comprehension.md` F16, `stage7_style.md` M6. **Disposition: v3.** D8 keeps sequence *paging* out of scope while WP2's geometry applies to every figure the bander bands.

#### N5 — Caption numbering split one diagram into three figures
* **Evidence:** `stage6_comprehension.md` F14, `stage7_design_critic.md` 7. **Disposition: v3** — WP3 step 17 (one figure number per diagram, asserted offline and in the live lane).

#### N6 — Prose that evaluates its own candour, and process jargon
* **Evidence:** `stage7_style.md` N3/N9, `stage7_structural.md` S5, `stage9_style_plan.md` N3. **Disposition: v3** — "Corpus caveat, stated plainly", "Limit stated honestly" and the persona-name aside dropped; D0 moved inside Decisions.

#### N7 — Ratios with no denominator and numbers carried across documents unlabeled
* **Evidence:** `stage7_style.md` N1/N2/N4/N5/N8, `stage8_zoom_out_v2.md` 9, `stage9_impl_readiness_verbatim.md` 7, `stage5_zoom_out.md` 8 (a QA message QA never emits; "nothing checks page count" overstates).
* **Disposition: v3** — denominators stated or the claim cut; the "7 of 22" statistic is now "7 of the 22 banded diagrams have a worst cut the shipped scan scores ≥3", reused verbatim in D6.

#### N8 — Two decisions' triggers misaligned with the code they cite
* **Evidence:** `stage5_zoom_out.md` 6 and 7, `stage5_inventive_catalyst.md` 6 (D7's characterisation against the QA classifier it cites; D4's under-read anecdote not reproducing on the stored artifact).
* **Disposition: v2** — D7 restated as legacy plus the kroki gap; D4's anecdote restated against the re-rendered diagram where it does reproduce.

#### N9 — Plan steps that hide several actions or decide nothing
* **Evidence:** `stage9_style_plan.md` N1/N2/N4/N5/N6. **Disposition: v3** — one action per step (1–24), each with its own acceptance, and per-WP acceptance that depends only on that WP and earlier ones.

#### N10 — Stale precedent in the citation allow-list
* **Evidence:** `stage9_codebase_details_v2.md` 11: `src/ba_agent/roles/final_pass.py` now exists, so its allow-list line in `docs/.link-check-allow` is dead weight by that file's own rule.
* **Disposition: trade-off** — left for the OpenSpec change to remove; recorded so the line cannot pass for a live planned path.

## Traceability matrix

| Stage report (raw finding ids) | Consolidated items |
|---|---|
| `stage5_zoom_out.md` (F0; 1–5 Major; 6–8 Nit) | B1; M15; M1; M5; M11; M11; N8; N8; N7 |
| `stage5_inventive_catalyst.md` (1–3 Major; 4–7 Nit) | M2, M3; M6; M11; M12; M1; N8; M5 |
| `stage6_comprehension.md` (F1–F3 Blocker; F4–F13 Major; F14–F17 Minor; F18–F20 Nit) | B4; B3; B2; M2; M13; M13; M13; M11; M5; M5; M5; M14; M14; N5; N3; N4; N3; N3; M5; M5 |
| `stage7_style.md` (M1–M9; N1–N9) | M2; M2; N3; M5; M12; M5, N4; N3; M8; N1; N7; N7; N6; N7; N7; M13; M5; N7; N6 |
| `stage7_structural.md` (S1–S3 Major; S4 Minor; S5–S9 Nit) | M5; M12; M11; N4; N6; N3; M1; M5; N3 |
| `stage7_design_critic.md` (1–3 Major; 4–8 Nit) | M1; M7; M6; N7; M5; M12; N5; M10 |
| `stage8_zoom_out_v2.md` (1 Blocker; 2–6 Major; 7–9 Nit) | B5; B5, M6; M2; M3; M8; M9; N1; M15; N7 |
| `stage9_impl_readiness_verbatim.md` (1–6 Major; 7–9 Nit) | M6; M14; M10; M7; M8; M16; N7; M15; N1 |
| `stage9_codebase_details_v2.md` (1–6 Major; 7–11 Nit) | M7; M7; M9; M6; M9; M2; N3; M15; M15; N2; N10 |
| `stage9_style_plan.md` (A1–A10 Major; N1–N6 Nit) | M9; M16; M13; M8; M9; M7; M10; M16; M14; M15; N9; M2; N6; N9; N9; N9 |

Not raised by any reviewer and added during resolution: M4 (the label block box defect). Findings the reviewers checked and did not report (per their "confirmed accurate" sections) are not listed here.

## What the review changed in the measured record

* **Superseded D1/D1b numbers.** `freeze_check.py`-era tables (`[711, 1394, 1802]`, "2 → 0", `[1176, 1953]`, 663/637/381/560, 533/352/603) came from a helper that added label boxes on top of the blind profile at one hardcoded 14px. Re-measured with the specified semantics swapped into the product bander: 11-30-oracle `[693, 1370, 1802]` → `[693, 1374, 1802]` (1 label row sliced, not 2 — the cut at 693 never sliced anything); 11-27-D `[1094, 1953]` → `[1157, 1953]`, with that diagram's worst cut score rising **1 → 6**. Superseded values are named in `docs/baseline/15-diagram-pagination-evidence.md` and the design rather than deleted.
* **The label-block-box defect.** A cut 0.8 units above a label row, inside the wrapped label and 90 units below the node's shape box, scores 0 under any row-or-shape model; one box per wrapped `<text>` makes it weight 3 and moves the cut. It is now WP1 step 2, and it is the reason 11-27-D's cut moves to 1157.
* **The corpus, defined once.** `outputs/*/process_diagram_N.svg` (21 deliverable directories, 30 sources) plus `scratch/arms/*/outputs/*/process_diagram_N.svg` (8): **38 stored sources, 22 banded, 47 cuts, 7 with a worst cut the shipped scan scores ≥3** (3 already warn at >6, 4 silent), 2 of 22 banded sources contain any `<text>`, 0 of 38 have `%` on a shape dimension. `pdf_qa.json` census: **27 stored files, all carrying `band_cut_weight`, 17 non-zero, 5 at ≥3, 1 warning, all `"ok": true`**, and `pages` next to `diagram_bands` in all 27, never compared.
* **The em-offset census correction.** 0 of 38 stored sources put `em` on a `<tspan>` (the wrapped-flowchart class has no persisted instance), but 18 of 38 put `dy="1em"` on `<text>` — 367 sequence rows, 2 on banded diagrams. The earlier blanket claim of "no instances in the corpus" was wrong in one direction and had hidden the fact that D1 also moves stored sequence cuts.
* **A plan claim re-measured after the rewrite.** The plan had said WP2 must relax `tests/test_pdf_export.py:217-243`; measured with the D1b key on both picker fixtures, the picked rows and `cut_ink` are unchanged (1200/822, 0/3), so the assertion stays and only the balance assertion is added.

## Residual risks and open questions carried forward

* **Two honest prototypes of the same rule disagree by one scan row** (1150 vs 1160). Not resolved by choosing one: acceptance is properties plus a committed fixture and cut manifest whose rows are generated by the first implementation run and pixel-reviewed once — the plan fixes the shape of that manifest, not its values.
* **Cleanliness is font-size sensitive.** At 14px the label boxes used here clear a cut row; at 16px one of them swallows it. The scan reads `font-size`, so the arithmetic must live in the shipped scan, not in a probe.
* **"The 11-27-D flowchart" names two different files.** Stored on disk: 1034×3660 with 70 `<foreignObject>` labels (Typst paints those boxes empty); every cut number above comes from the prototype's re-render under the current config (1034×3282, em-unit `<text>` rows). The session's `state_json` carries an empty `svg` string, so the stored copy is reachable only on disk.
* **Every count is a property of this working tree.** `outputs/`, `scratch/` and `scratch_e2e/` are gitignored; the numbers become durable only when the three fixtures, `tests/fixtures/diagrams/cuts.json` and the before/after pages are committed with the change.
* **Box-grow is bounded by the scan.** It grows only to what the scan sees; `look=neo` shadows and `<use>` references stay clipped, and no QA check claims to catch that. The pixel audit stays a verification harness, not a shipped gate — pypdfium2 is deliberately not a dependency.
* **Open questions the plan ships defaults for:** Q1 shrink floor (0.65 shipped; a legibility rule belongs to Change B's fit rule), Q2 HTML parity (`src/ba_agent/artifacts/html.py:479-483` embeds the un-banded SVG), Q3 coverage line (rows form ships; neither form covers `<use>`), Q4 Change B render timing and the no-re-run-by-`audit_pdf` constraint.
* **One review gap.** The Stage 9 reviews audited the plan at lines 273–395 before it was rewritten: **v3's plan section has not been reviewed by anyone but its author.** The plan's citations were re-derived against the tree afterwards (one of its own claims about `tests/test_pdf_export.py:217-243` was found wrong by measurement and corrected), but a reviewer has not read the rewritten section.

## Verdict

Change A is implementable as specified and its measured record is now produced by shipped code with a defined corpus; the document is at draft v3 with the three Stage 6 blockers and the Stage 8 page-gate blocker closed. What is left is verification debt: an unreviewed v3 plan, a manifest whose values the first run must generate, and fixture commitment as the only thing standing between these numbers and a gitignored working tree.
