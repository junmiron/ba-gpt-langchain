# Live oracle leg — what the shipped diagram pipeline produced, measured

Session `ba-20261201-170611-f4d40c` ("Broker Claims Portal"), driven by `scripts/e2e_lmstudio.py --persona oracle
--simulate-all --brief-index 0 --deadline-minutes 210` against the local provider (`strata`, model `iq3_s`), leg
root `%LOCALAPPDATA%\Temp\ba_leg_1805`, bundle `...\ba_leg_1805\outputs\ba-20261201-170611-f4d40c`. Persona:
`prompts/personas/human_oracle.md.j2`, hash `a09f41beeefee1c7`, recorded in `persona_hash.txt` and
`metadata.json.simulator_persona`; the recorded value is `sha256` truncated to 16 hex digits
(`scripts/e2e_lmstudio.py:278`). No fixtures: the one-paragraph brief is the only scripted input.
HEAD at run time: `799b447`, pinned by `git rev-parse` in this session; the bundle records no HEAD and no test
result. The suite figure quoted for it (877 passed, 1 deselected, three separate runs) is this session's `pytest` run
at that HEAD.

Words this document leans on, in one line each:

- **leg** — one end-to-end run of the product driven by the simulator harness, with its own state/outputs tree.
- **oracle persona** — the scripted interviewee, `prompts/personas/human_oracle.md.j2`: an operations lead who has
  every number in front of them, reuses earlier figures, and is forbidden from saying "not decided" or "it depends".
  "No fixtures" means only the one-paragraph brief is scripted; the answers come from this persona, so the run
  measures the pipeline against a complete answer set.
- **band** — a page-height slice of a tall diagram, produced by `prepare_diagrams`
  (`src/ba_agent/artifacts/typst.py:1249`); the PDF lane puts one band on each of a figure's pages.
- **rung ladder** — the ordered structured-output attempts the gateway makes for one request: `json_schema`,
  then `function_calling` (when the model's tool capability is known-true or unknown), then `prompt`
  (`src/ba_agent/models.py:409-433`), each bounded by the profile's `request_timeout_s` (120 s at
  `ba_leg_1805/config.yaml:21`, where `max_retries: 2` at `:28` allows three attempts per rung for failures that are
  not timeouts). A rung that *hangs* gets exactly one attempt and the ladder moves to the next rung
  (`models.py:568-606`); when every rung hangs, the call returns `method: "unreachable"` and the step stores the
  answer verbatim as a fact instead of losing it. A rung recorded as the last success (`_learned_rung`) is moved to
  the **front** of the next ladder (`models.py:429-433`), which is why log lines can show `function_calling` before
  `json_schema` even though the default order is the other way round.
- **cut weight** — what the band-cut check charges an element for being crossed: 1 for a connector stroke, 3 for
  a node box or a label. A band cut becomes a QA finding only when an element of weight ≥3 straddles it
  (`src/ba_agent/artifacts/qa.py`, `straddling_weight`).

What this document is for, and its bar: record what one live no-fixtures run produced, with measurements a
reader can re-run (every number names the file or probe that produced it), and list candidate directions for the
next change. Bare module names mean `src/ba_agent/artifacts/` for `typst.py`, `html.py`, `qa.py`, `reportlab_pdf.py`
and `src/ba_agent/` for `spec.py`, `export.py`, `models.py`, `mermaid_utils.py`. Counts of stored artifacts are
properties of **this working tree**, per the house rule (`docs/baseline/15-diagram-pagination-evidence.md:18`,
`docs/baseline/16-diagram-pagination-goldfish-review.md:185`): the 68 parents in §3.5, the 84 `deliverable.html` files
and the band SVGs a probe left in `scratch_e2e/diagram_split/mixed/` all sit under gitignored paths, so none of them
survives a clean checkout.

Deliverable intent, stated by the owner on 2026-12-01 and binding on how every finding below is classified: the
HTML deliverable is for easy reading on a PC or mobile device — **its diagrams are right as they are and are not to be
changed**; the PDF is for sharing, printing and signing, and **the ink-aware band splitting the previous change shipped
is approved**. Printing `deliverable.html` is not a supported route. That reclassifies §3 (v7): its measurements stay,
because they are the reason the ruling is cheap to accept, but they describe an unsupported route rather than defects.
What survives from that lane is what a reader sees on screen — §4. This document is not a design document and not an
approved plan — the plan section's items each need their own
acceptance bar first, and `## What is not a defect` (below) names four things a reader might otherwise report.
Forward pointers: the change under test is `openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly` (design:
`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md`, evidence:
`docs/baseline/15-diagram-pagination-evidence.md` section 8). "The gate" below means the band-cut check in
`audit_pdf` (`src/ba_agent/artifacts/qa.py`), whose records appear as `band_cut_weight`, `diagram_cuts`,
`diagram_pages`, `diagram_figures` and `continuation_errors` in `pdf_qa.json`.

Every number below names its instrument. **Points** are PostScript points on a 595.3-595.9 x 841.9-842.9 pt A4
sheet. **Layout box** means what CSS gives an element in print media (`getBoundingClientRect` under
`page.emulate_media("print")`). **Ink** means non-white pixels on a rasterised sheet (`pypdfium2` at raster scale
1.5, so 1 raster pixel = 1/1.5 pt — `scratch_e2e/diagram_split/ink_blocks.py`, `pdf_ink_measure.py`). A layout
box is not ink: an SVG's viewBox carries margins, so the drawing is smaller than the box that holds it. Two widths
come up repeatedly and are easy to confuse: the Typst lane's text column is **469 pt**
(`CONTENT_WIDTH_PT`, `src/ba_agent/artifacts/typst.py:35`), and the Chromium print column in these probes is
**505.2 pt** (the probe's rendered sheet is 595.9 pt wide; `playwright_print_pdf.py:55` sets 16 mm side margins, so
595.9 − 2 x 45.35 = 505.2). A figure band is capped at **636 pt** tall
(`SPLIT_FIGURE_CAP_PT` = `MAX_DIAGRAM_HEIGHT_PT` 664 minus `ANNOTATION_PT` 28, `typst.py:44`), which is the height
left for the drawing once the caption and the From/Continue line are paid for.

## 1. The leg ran, and the pipeline reached sign-off

Phase starts are the 14 `[HH:MM:SS] phase=<name> …` markers in `ba_leg_1805/leg.log` (`grep -c 'phase='` = 14; all
listed, none dropped); "(1st)"/"(2nd)" means the nth marker for that phase name. Log times are local (UTC+1); the
session id `…-170611-…` is UTC, which is why it reads an hour earlier than row 1.

| # | Phase marker | Time | | # | Phase marker | Time |
|---|---|---|---|---|---|---|
| 1 | intake | 18:06:11 | | 8 | draft (1st) | 20:00:32 |
| 2 | interview | 18:06:21 | | 9 | review (1st) | 20:09:20 |
| 3 | clarify | 19:18:21 | | 10 | draft (2nd) | 20:14:06 |
| 4 | summary (1st) | 19:56:04 | | 11 | review (2nd) | 20:15:12 |
| 5 | approval (1st) | 19:57:28 | | 12 | diagram | 20:22:16 |
| 6 | summary (2nd) | 19:57:34 | | 13 | final | 20:24:47 |
| 7 | approval (2nd) | 20:00:28 | | 14 | done | 20:26:42 |

`approval` and `review` each ran twice by this count. Two other counters must not be read as this one: the review
round *budget* of 3 (`max_review_rounds: 3` in the leg's `config.yaml:69`, quoted by the `review` warning at
`leg.log:6239`), and the **final gate**'s `rounds=2 proposed=2 applied=2` (`leg.log:6249`,
`metadata.json.final_gate`) — it is not an approval counter.

Wall clock 2 h 20 min 31 s (sum of the 14 phase-marker gaps = 8,431 s; `metadata.json.metrics.wall_seconds` says
8,421.8 s — 9.2 s apart, and no reconciliation of the two instruments is claimed) against a `--deadline-minutes 210` budget (`scripts/e2e_lmstudio.py:230`, default
45.0). Interview alone took 72 minutes and clarify 38 — more than the 55-minute budget the two earlier legs were
given: `ba_leg_170410` ended with `FAIL: deadline (55.0 min) reached; last phase=('clarify', 'running')`, and
`ba_leg_170131` died earlier and for an unrelated reason (`TemplateNotFound: 'plan.md.j2'`). The reason is the inverse
of how I first wrote it: its scratch root had a `prompts/` directory that was **not** empty (it held `human.md.j2`,
2,181 B, staged by the persona copy), and the driver copies the template tree only when that directory is absent
(`scripts/e2e_lmstudio.py:275-276`) — so `plan.md.j2` was never staged.

Outcome: `E2E RESULT: PASS — full pipeline reached done; all artifacts downloadable`. Spec 215,944 characters (the `.md` file's own character count; 218,628 bytes);
sections: 15 by the manifest's counter (`metadata.json.spec_stats.sections_present`) and 16 by the `##` heading count
in `functional_specification.md` — "section" below means the manifest's named set. Typst PDF 102 sheets, 2 diagrams,
21 generated stories (`metadata.json.final_gate.stories`), final gate `rounds=2 proposed=2 applied=2`.
`pdf_qa.json` reports `ok: true` with an empty warning list. Its HTML sub-audit also passes, but it checks
structure only (90 TOC links, 90 headings, no unresolved links, no duplicate SVG ids, no text leaks) — see 3.4,
which is about what that audit does not look at.

### 1.1 What the run cost in retries

`leg.log` ends with an event-count line reading `'warning': 18` (`:6222`) and dumps those events as 18
`  warning [step]:` lines (`:6223`-`:6240`); `scratch_e2e/diagram_split/live_leg_warnings.py` parses them. There is no
uppercase `WARNING` token in the log (`grep -c 'WARNING'` = 0; `grep -c 'warning'` = 20, the two extras being a Python
warnings-filter line at `:2` and the count line itself). Each event was classified once, by the first matching kind in
this order, on message substrings (`live_leg_warnings.py:27-41`): all-rungs > rung timeout > retry notice >
stored verbatim > budget > approval notices > other.

| Count | Kind |
|---|---|
| 12 | a structured-output rung timed out at 120 s — triage carries 8 of them (`Scope boundary` x2, `Project scope boundary` x2, `Backup and recovery`, `Support and maintenance`, `Capacity and integration compatibility`, `Unspecified quality-attribute acceptance`), plus `turn:Non-Functional Requirements`, `summary`, `review:critic`, `diagram:generate` |
| 1 | "every rung timed out (3 attempt(s)) — the backend is unresponsive, not picky about the output method" (`triage:Scope boundary`) |
| 1 | that same answer "stored verbatim as a fact so nothing is lost" |
| 1 | a `structured output failed (function_calling, attempt 1) — retrying` notice (`triage:Support and maintenance`) |
| 2 | phase budgets exhausted: `clarify` gap-round budget (2) with 1 gap left open; `review` round budget (3) with 4 unresolved blockers |
| 1 | the approval change-request notice |

The 12 rung-timeout warnings are 12 x 120 s = **24 minutes of the leg's 140 spent on requests the client gave up
on**, plus one more hung attempt that is only visible inside the all-rungs line: `triage:Scope boundary` hung on
all three rungs, and the third hang is reported by the summary line rather than as its own timeout warning
(`models.py:569-592` — on a hang the code increments `timed_out_rungs`, returns `unreachable` once
`timed_out_rungs >= len(rungs)`, and does not emit the per-rung warning for that last rung). So the floor is 24
minutes and the honest total is about 26, not exactly recoverable from the log.

The ladder's degradation itself is correct: a hung rung is tried **once**, not retried three times
(`models.py:594-608`, "moving to the next rung instead of retrying a hung request"), and the answer is stored
verbatim rather than lost. What is expensive is that nothing about a hang is remembered for the *next* step: the
next step starts its ladder from the top again. An earlier version of this document counted 9 timeouts and
"roughly 18 minutes" because the probe (`scratch_e2e/diagram_split/live_leg_warnings.py`) fell back to a truncated
repr whenever `literal_eval` failed, silently dropping the message text; the counts above come from classifying the
raw log lines, which the probe now matches.

## 2. The PDF lane did what the previous change promised

The bar is that change's own requirements (`openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly/specs/`): a
band cut must not pass through an element of weight ≥3, each figure page must carry a caption and From/Continue
lines that cite the adjacent sheets, and a figure page must hold one figure.

`pdf_qa.json` for the live deliverable:

- `pages: 102`, `diagram_bands: 4`, `diagram_figures: [{bands: 3, mode: band}, {bands: 1, mode: single}]`. The
  banded figure ("Broker Claims Portal — end-to-end claim submission, intake, triage and assignment") occupies
  sheets 29, 30, 31; the single-mode figure ("Claim submission and handling — portal, SSO/MFA provider, policy
  system REST, claims desk, adjuster") occupies sheet 32 — sheet numbers read from the caption text in the PDF's
  text layer, since `diagram_pages.page` is the band index (1-based), not the sheet number.
- `continuation_errors: []` — every From/Continue line cites the adjacent sheet.
- Two cut records (cut rows 988.7 and 2223.4 in figure 1's user units), and the elements each cut passes through
  are all weight 1 connector strokes (`pdf_qa.json` prefixes each id with the figure name, shown below without it):
  `L_pol_ok_pol_fail_0`, `L_pol_ok_upload_0`, `L_triage_assign_0`,
  `L_adj_docreq_upload_0`, `L_queue_status_screen_0`. No node box and no label is sliced, so the band-cut check
  records both cuts and stays silent — its threshold is a weight-≥3 straddler.
- Per figure page, the audit records the drawn box and the leftover column: boxes 247.2 x 636.0 pt,
  462.8 x 636.0 pt, 469.0 x 367.4 pt, with `shrink_pct` 47.3 / 1.3 / 0.0. `shrink_pct` is
  `100 − drawn width share` (`qa.py:405`), i.e. the share of the 469 pt column left white, not a shrink factor.
  `diagram_pages` has no row for the single-mode figure: page records exist only for banded pages.

Pixel check, `docs/baseline/assets/17-live-leg/live-pg29-top.png` (top 720 pt of sheet 29, band 1 of 3, rendered
by `scratch_e2e/diagram_split/sheet_crops.py` from the bundle PDF at raster scale 2.0): no node box or label is
sliced at the bottom edge — only the two connector strokes leaving the "Policy validated?" diamond cross it —
labels are legible ("Broker submits standard claim with 20 required data fields"), and no markup leaks inside the
drawing (searched for `<br/>`, `<b>` and `<span` in the band SVG's text; `</svg>` was dropped from that list because every
SVG ends with its own closing tag, so that term can never fail). Band 1 draws 247.2 pt wide =
**52.7 % of the 469 pt column** (41.5 % of the sheet) because its own aspect binds the height cap, not the width:
`process_diagram_1_band_1.svg`'s viewBox is 389.0 x 1000.8 user units, which at full column width would be
1000.8 x 469/389.0 = 1206.6 pt tall, so `prepare_diagrams` fits it with
`min(100, SPLIT_FIGURE_CAP_PT / drawn_at_full)` = 636/1206.6 = 52.7 % (`typst.py:1332-1336`). The 221.8 pt of column to its right stays white; a 2.57:1 tall band cannot fill a 469 x 636 pt box without being cropped.
Sheets 29-31 are not figure-only sheets either: their text layers hold 101 / 129 / 108 whitespace-separated tokens
(659 / 911 / 719 characters; `pypdfium2` `get_text_bounded()`, the same count `scratch_e2e/diagram_split/live_pdf_pages.py`
prints — it includes in-figure labels and the caption/footer lines, and no prose/label split was attempted). So the
one-figure-page-per-sheet rule costs no sheet of its own here, consistent with the mixed-document probe
(`scratch_e2e/diagram_split/mixed_document_pages.py`: 8 bands need 8 sheets under any packing). Re-measured from the
band SVGs that probe left in `scratch_e2e/diagram_split/mixed/` with the fit formula at
`typst.py:1332-1336`, rows saved to `scratch_e2e/diagram_split/mixed/band_fit.json`: **7 of
the 8 draw at the 636 pt cap**, the eighth (`process_diagram_2_band_4.svg`, viewBox 360.0 x 446.3) at 581.4 pt — so
only that one band had slack — 54.6 pt under the cap — and it buys nothing, since the next-shortest band would need
  581.4 + 636.0 = 1217.4 pt of page box. Sharing saves zero sheets, which is also what the probe's own output shows
  (`mixed.pdf`: 13 sheets, 8 figure pages, each band owning one).

## 3. The HTML print route — measured in v3, reclassified in v7

The same bundle's `deliverable.html` was driven through Chromium
(`scratch_e2e/diagram_split/playwright_html_review.py` for screen and print-media boxes, `playwright_print_pdf.py`
for a real 67-sheet print PDF at `scratch_e2e/diagram_split/live_audit/print/print.pdf`, margins 16 mm side /
14 mm top-bottom, giving a 505.2 pt content column).

**Classification (v7).** 3.1, 3.2, 3.3 and the print-route half of 3.5 describe what happens when a reader prints
`deliverable.html`. The owner has ruled that route out, so those rows are no longer defects and the two plan items
built on them (1 and 2) are withdrawn; the numbers are kept, including the ones the four-lens review spent its effort
on (band-image counts in HTML, `@page` margins, sheet-count bars, the Playwright print gate) — all of it moot, none of
it deleted. What still bites on a screen is 3.4's blind spot for the markup in 4.

### 3.1 The print route ignores the band plan *(not a defect — unsupported route)*

1. **The print route ignores the band plan.** The bundle contains the two parent SVGs
   (`process_diagram_1.svg` = the tall flowchart, `process_diagram_2.svg` = the sequence
   diagram) *and* the band SVGs the renderer produced (`process_diagram_1_band_1.svg` .. `_band_3.svg`) — the
   latter land there because `write_pdf` hands the deliverable folder to the renderer as its working directory
   (`src/ba_agent/export.py:265`). But `build_html` runs earlier (`src/ba_agent/export.py:99`) and never learns the
   band plan: `html.py:379` emits exactly one print image per figure and points it at the parent. Counting
   references to `_band_` in the bundle's text files makes the asymmetry concrete:
   `functional_specification.typ` 3, `deliverable.html` 0, `functional_specification.md` 0, `pdf_qa.json` 0,
   `metadata.json` 0 (`scratch_e2e/diagram_split/verify_v2_claims.py` step 3). So the Typst lane uses the bands and
   the HTML lane cannot see them. This is the parity question the previous change named and left open — Q2, "HTML
   parity (`html.py:479-483`) embeds the un-banded SVG" in
   `docs/baseline/16-diagram-pagination-goldfish-review.md:187`, with
   `openspec/changes/archive/2026-12-02-fix-diagram-band-cuts-and-page-assembly/tasks.md` recording "HTML diagram pagination (Q2) stay
   open". Nothing in this section claims the gap is new; what is new is measuring what it costs on paper.

   What that costs on paper, for the tall flowchart (natural 967 x 2951 px):

   - **Layout box in print media:** 79 x 240 mm (224 x 680 pt) — the `max-height:240mm; width:auto` rule at
     `html.py:88` squeezes it to the height cap.
   - **Ink on sheet 20 of the print PDF:** the drawing's ink spans 146 x 452.7 pt (51.5 x 159.5 mm) — **29 % of
     the 505 pt column, 24 % of the sheet width** — measured by cropping above the caption band (y-stop 495 pt) and
     bounding the dark pixels (`scratch_e2e/diagram_split/drawing_ink.py`; sheet-crop crops in
     `scratch_e2e/diagram_split/live_audit/crops/`). The sheet's total ink box, caption and footer included, is
     396 x 482 pt (`ink_blocks.py`, corrected px→pt conversion).
   - **Vision read** of `docs/baseline/assets/17-live-leg/print-pg20-top.png`: node labels "not legible at print
     size", the drawing "hugs the left margin", about a fifth to a quarter of the page width.
   - Nothing on that sheet says the figure continues: HTML emits no band captions and no From/Continue lines.

### 3.2 There is no width cap, so wide diagrams clip *(not a defect — unsupported route)*

The sequence diagram (natural 2196 x 1312 px) gets a **layout box of 402 x 240 mm** — 2.26x the ~178 mm printed
column — because the print rule at `html.py:88` caps height only (`max-height:240mm; width:auto`). On sheet 21 of
the print PDF the figure's ink block spans y=[41.3, 480.0], x=[70.0, 551.3] pt: 481.3 pt wide (95 % of the column)
with its right edge **0.8 pt past the 550.5 pt content edge** (the column's right edge sits at x = 595.9 − 45.35 = 550.55 pt: the probe's rendered sheet is 595.9 pt wide and
`playwright_print_pdf.py:55` sets 16 mm = 45.35 pt margins), i.e. the
drawing is cut at the column edge rather than scaled to it. Vision on `docs/baseline/assets/17-live-leg/print-pg21-top.png` names the consequence on paper: two
right-edge message labels are truncated ("Completeness check on the submit…", "Triage into a…").

### 3.3 Screen affordances print, and one sheet is blank *(not a defect — unsupported route)*

The figcaption is the on-screen helper text ("… — fitted to the frame; drag to pan, +/− to zoom", `html.py:380`)
and it prints; the collapsed `<details class="mermaid-src">` disclosure (`html.py:381`) prints as a
"▶ Diagram source (Mermaid)" control that does nothing on paper. The print PDF also ends on sheet 67 with no
text rects and no ink at all.

### 3.4 The shipped HTML audit checks structure only *(this one still matters: it is blind to on-screen text)*

"the gate" in this document means the PDF band-cut check. The HTML audit that ran on this bundle (`audit_html`)
checks structure only: `pdf_qa.json.html.checks` = 90 TOC links, 90
headings, `unresolved_links: []`, `diagram_frames: 2`, `inline_svg: 1`, `duplicate_svg_ids: []`,
`mermaid_source_blocks: 2`, `text_leaks: []`, `ok: true` — on a deliverable that prints a 51.5 mm thumbnail (146 pt, §3.1) and a
clipped wide figure. The checks that would have caught the defects (print-image count equals band count; both a
width and a height cap exist; no pan/zoom caption or disclosure control in print media; no zero-ink sheet) exist
only in `scratch_e2e/diagram_split/`, which is gitignored.

### 3.5 How often the print route bites, across the stored diagrams *(kept for the record; the route is unsupported)*

"the stored diagrams" here means one specific population, defined by the glob in
`scratch_e2e/diagram_split/corpus_print_route2.py` (population defined with the corpus globs in
`scratch_e2e/diagram_split/corpus_definition.py`): `e2e_outputs/**/process_diagram_<n>.svg` plus
`tests/fixtures/diagrams/*.svg`, **excluding** `process_diagram_<n>_band_<m>.svg` because those are crops the PDF
lane already fitted — **68 parents**, of which three are the committed fixtures. This is not "the corpus" as
`docs/baseline/05-retrieval-corpus-measurement.md` and `07-corpus-indexed-measurement.md` use that word (the pinned
reference *requirements* corpus); the two live-leg diagrams in section 3 are not members of this population either.
The 63 stored `deliverable.html` files predate the `img.diagram-print` markup, so the print route is modelled from
the CSS as arithmetic rather than re-rendered per session.

| Class | Count | Detail |
|---|---|---|
| Height-capped by the 240 mm rule | 5 of 68 | printed width 40.3-315.9 mm; the two narrowest are 23 % and 42 % of the column |
| Wider than the ~178 mm column (overflow; nothing caps width) | 3 of 68 | 233.9 mm, 315.9 mm, 363.5 mm — 131 %, 177 % and 204 % of the column |
| Either class | 7 of 68 | one document (`ba-20261111-221203-9d2910/process_diagram_2.svg`) is in both |
| Every font size in the SVG prints below 8 pt | 4 of 68 | worst: `wrapped_label_flowchart.svg` at 2.5 / 2.9 / 3.7 pt for its 12 / 14 / 18 px fonts |

Label sizes come from each SVG's own `font-size` declarations (the product's vector SVGs use 12/14/16/18 px), not
from an assumed 14 px, and both classes are computed under the CSS that actually ships: a height cap with no
width cap. Two column denominators are in play and must not be mixed: the census divides by **178.0 mm = 504.6 pt**
(`corpus_print_route2.py:22`, A4 less the probe's 16 mm side margins), while the rendered print lane measures a
**505.2 pt** column (`playwright_print_pdf.py:55`: 595.9 − 2 x 45.35). They are 0.1 % apart; every share in the table
above rides the first, every ink figure in §3.2 rides the second. The 8 pt legibility floor is **this probe's choice**, not a product rule: the design document
(`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md`) argues from a 0.65 shrink floor
(`MIN_PAGE_SHRINK`) instead, and no constant in `src/` names a minimum printed label size. An earlier probe (`corpus_print_route.py`) shrank each image to the column before capping height —
which the shipped rule does not do — and counted 4 band crops; its "5 of 72 capped, 23-42 % of column, 10 under
8 pt, median 10.5 pt" is superseded by the table above. All three committed fixtures are in this population — two height-capped, one overflowing the column
(`html_audit/corpus_print_route2.json`):
`tall_flowchart.svg` height-capped at 40.3 x 240 mm (23 % of the column; fonts 12/14/18 px → 3.8/4.4/5.7 pt),
`wrapped_label_flowchart.svg` height-capped at 75.6 x 240 mm (42 %; 12/14/18 px → 2.5/2.9/3.7 pt — the worst label
sizes in the population), and `sequence_labels.svg` overflowing the column at 233.9 x 164.8 mm (131 %; 14/16 px →
10.5/12.0 pt). They are the fixture set the next change's print acceptance bar should run.

## 4. Raw line-break markup reaches the reader in both lanes

The diagrammer wraps long node labels by joining segments with `<br/>` (`_wrap_label`,
`src/ba_agent/mermaid_utils.py:145` — deliberate: Mermaid splits a label on `<br/>` into stacked tspans). Those
wrapped labels are then echoed into prose: the swimlane table (`_swimlane_rows` at `spec.py:1101`, rows emitted
through `_cell` at `spec.py:1255`) and the canonical status model (`status_model_rows` at `spec.py:1304`, rows
emitted through `_cell` at `spec.py:1364-1368`). The cell sanitizer `_cell` (`spec.py:482-486`) collapses
whitespace and escapes pipes but leaves `<br/>` verbatim. Measured in this bundle:

Counts per surface, with the instrument for each in the last column. "Reader-visible" excludes source text that
is deliberately shown as source (the fenced Mermaid block, and the HTML `<details class="mermaid-src">` disclosure).

| Surface | Total | Reader-visible | Instrument |
|---|---|---|---|
| `functional_specification.md` | 112 | 96 (94 inside table rows, 2 in prose at md line 659) | direct count; 16 more sit inside the ```mermaid fence in §7.2 of the deliverable, where they are correct source text |
| `functional_specification.typ` | 94 | 94 | direct count |
| `deliverable.html` | 112 | 96 | direct count of `&lt;br/&gt;`; 16 of them sit inside the 2 source-disclosure `<details>` blocks (`verify_v2_claims.py` step 4) |
| live Typst PDF text layer | 96 (57 as a literal string) | 96 | `scratch_e2e/diagram_split/pdf_br_count.py` counts the literal `<br/>` and returns 57 on 4 of 102 sheets (e.g. sheet 34 "within 2<br/>seconds"). Counting the opening token `<br` returns 96, and so does collapsing whitespace in the text layer first: 39 markups are broken across text-layer line boundaries, so they are printed but invisible to a literal-string count. Per sheet (`<br`): 32→17, 33→30, 34→28, 35→21 |
| live HTML printed through Chromium | 96 | 96 | same probe over `live_audit/print/print.pdf` — 3 of 67 sheets |

The two printed renderings agree at 96 — the 57-vs-96 gap was my instrument, not the renderer, and an earlier
version of this document explained it with a mechanism that does not exist. The truncations that are real
(`_cell`'s width limit (`limit: int | None = 160`, `spec.py:482-486`), the swimlane cap of 25 of 26 rows at `spec.py:1254-1259`) sit upstream of
the markdown that **both** lanes typeset — the string "truncated at 25 of 26 steps" occurs once in the `.md` and once
in the `.typ` — and `deliverable.html` is built from that same `spec_markdown` (`src/ba_agent/export.py:99`).

Across stored deliverables, the class is older than the mechanism, and my earlier sentence named no glob. The
population I counted — `e2e_outputs/**/deliverable.html`, 63 files — carries zero occurrences. The repo holds 84
`deliverable.html` files (`outputs/` plus `e2e_outputs/`), and exactly one of the other 21 has any:
`outputs/ba-20261124-051342-4b9832/deliverable.html` (2026-11-24, four days before this leg) with 9 escaped `<br/>`,
7 of them inside swimlane `<td>` cells — reader-visible. `_wrap_label` first appears in `c03f48e` (2026-11-28), so the
*mechanism* is new while the *defect class* is not: that instance is model-authored Mermaid source reaching prose
rather than product wrapping. The conclusion the next change needs is unchanged — a reader of the printed PDF sees
`<br/>` inside a table cell, and a guard is warranted — but it now says which population it looked at.

**Status (2026-12-01): fixed**, by `openspec/changes/archive/2026-12-02-fix-diagram-label-markup-in-reader-text`. Proof without a second
live leg: the leg's own session was re-assembled and re-rendered from its store
(`scratch_e2e/diagram_split/rerender_live_state.py`, no model calls). Reader-visible markups went 96 → **0** in the
HTML, 94 → **0** in the Typst source, 96 → **0** in the PDF text layer across the same 102 sheets, while the 16 inside
the fenced diagram source stayed and the three band SVGs plus `process_diagram_2.svg` came back **byte-identical**. The
gate is now load-bearing rather than blind: `audit_html` over the *shipped* bundle reports `['<br/> x96']` and
`ok: false`; over the re-rendered one, `ok: true` with no leaks. The re-render also surfaced a residual this document
had not named: the writer **snapshot** path (`src/ba_agent/export.py:70`) carries the same 112, so a stored session
re-shipped after the fix would still print them — the export step now unwraps the way out, fence-aware (112 → 16).

## 5. One traceability gap, stated against the right record

The claim to test first: the review warning says "review round budget (3) reached — 4 unresolved blocker(s) are
**listed in the deliverable**". That assertion is false, and the blockers do exist one file over. Two facts:

- `metadata.json.open_issues` holds 12 entries, **exactly 4 with `"severity": "blocker"`**: an unaddressed legal
  and regulatory section, `11.1` Policy-service returned fields not enumerated, `11.4` Email Exception Intake
  criteria undefined, and `11.5` Integration Summary/Dependencies omitting SSO/MFA and email intake.
- `functional_specification.md` contains no blocker list: `blocker`, `Blocker` and `unresolved` do not occur in
  it at all.

So the blockers are recorded — in the manifest, not in the reader-facing document — and the defect is a warning
that points the reader at a document that does not contain them. An earlier version of this section claimed the
manifest held no blocker residue at all; that was wrong, and it came from a probe that grepped only the spec.

## Detailed Implementation Plan

These are candidate directions, not an approved plan — the proposal for them is loop step 5, and each needs its
own acceptance bar before anything is written. Mapping, both directions, with the severity this document assigns:

Severity is the author's call against one rubric, stated because two rows read inverted without it: **major** = the
deliverable misleads a reader, or the product would not notice a regression; **minor** = costs time or money without
misleading anyone. Item 3 is the only defect the current change targets
(`openspec/changes/archive/2026-12-02-fix-diagram-label-markup-in-reader-text`), and its acceptance bars are that change's scenarios; items
1, 2 and 6 were withdrawn with the print route in v7; item 4 is tracked as the rung-timeout direction; item 5 stays
deferred to a document-content change.

| Defect | Section | Severity | Closed by |
|---|---|---|---|
| Print route ignores the band plan — tall flowchart prints 146 pt wide (29 % of the column), too small to read on the crop (vision read of
`docs/baseline/assets/17-live-leg/print-pg20-top.png`; the font-pt census in 3.5 was not run on this live figure) | 3.1 | not a defect (v7: HTML printing is not a route) | item 1 withdrawn |
| No width cap — sequence diagram prints 481.3 pt wide and is cut 0.8 pt past the column, two labels lost | 3.2 | not a defect (v7) | item 1 withdrawn |
| The shipped audit passes that bundle (`ok: true`) with `text_leaks: []` over the 96 occurrences in §4, so a fix could regress unnoticed | 3.4 | major | 3 |
| **Diagram label markup visible to readers** — 96 occurrences in the HTML a reader opens on a PC or phone, and in the PDF text layer; 9 of them in one stored deliverable four days before this leg | 4 | major | 3 |
| Screen affordances print; trailing sheet carries no ink | 3.3 | not a defect (v7) | item 2 withdrawn |
| Review warning promises a blocker list the deliverable does not contain | 5 | minor | 5 |
| Hung rungs are re-discovered at every step: 24-26 of the leg's 140 minutes | 1.1 | minor (cost, not correctness) | 4 |

1. **Withdrawn in v7 — one figure-page plan consumed by every lane.** HTML is not a print route, so there is no second
   lane to feed; the PDF lane already computes its plan where it needs it. Kept as written because the analysis of
   triple re-derivation (`typst.py:1487`, `reportlab_pdf.py:249-251`, `qa.py:364-366`) and the parent-file ownership
   question are real, and any future print work should start here. `prepare_diagrams` already runs
   independently three times — inside the Typst renderer, inside the ReportLab fallback
   (`reportlab_pdf.py:249-251`), and inside the QA audit in a temporary directory (`qa.py:364-366`). The export
   step should compute the plan once (band file names, drawn fit, "Figure *i* — <title> — page *k* of *n*"
   caption, From/Continue lines) and hand the same plan to Typst, HTML, ReportLab and QA. HTML then emits one
   print image per band with a page break between bands, and the fit gains a width cap so a wide band cannot cross
   the content edge. This also settles an ownership problem the first draft of this plan dodged: band files reach
   the customer folder only as a side effect of `write_pdf` naming the deliverable folder as the renderer's working
   directory (`export.py:265`), which is why HTML — built at `export.py:99` — cannot see them. The change this
   direction implies is a move, not an addition: banding leaves the Typst renderer for the export step, export owns
   band geometry and names the band files, and all four lanes (Typst, HTML, ReportLab, QA) become consumers of one
   plan instead of each re-deriving it. Acceptance bar to write before implementing: a fixture HTML printed through
   Chromium must show one image per band, no image crossing the print column, and captions matching the PDF lane's
   page arithmetic.
2. **Withdrawn in v7 — keep screen affordances on screen, and do not create a blank sheet.** Both are print-media
   concerns on an unsupported route. Print a caption without the pan/zoom
   hint and suppress the source disclosure in print media (or print the source deliberately as an appendix). Scope
   the band page-break so it does not follow the last band — an unconditional `break-after: page` is the mechanism
   most likely to reproduce the trailing blank sheet this run already produced.
3. **Unwrap label markup once, where labels leave the diagram.** One helper beside `_wrap_label`
   (`mermaid_utils.py:145`) that turns the diagram's `<br/>` breaks back into line segments or a space, applied at
   the diagram-to-prose boundary — both prose tables already funnel their cells through one function, so one
   boundary helper plus hardening in `_cell` covers the surfaces. The assertion needs an owner in the shipped audit,
   and today it has none: `_text_leaks` (`qa.py:182-191`) scans `MARKDOWN_LEAKS` = `("|---|", "```", "**")` plus
   source patterns, and has no line-break pattern in either form — which is why `text_leaks: []` on a bundle whose
   printed HTML carries 96 visible `&lt;br/&gt;`. The rule must test both spellings: raw `<br/>` for the Typst/PDF text
   layer, and `&lt;br/&gt;` for HTML, because `audit_html` strips tags before the leak scan (`qa.py:215`) and would
   otherwise never see the raw form. The assertion is scoped: fenced Mermaid source and the printed source disclosure
   are excluded because `<br/>` is correct source text there. `_cell` alone does not cover the 2 prose occurrences at
   md line 659.
4. **Make rung timeouts penalise the ladder state the gateway already keeps.** `_learned_rung`
   (`models.py:191-194`, read at `models.py:429-433`, written on success at `models.py:533`) exists precisely so
   a rung that failed is not re-probed on every step of a run, and it is already exported in the manifest
   (`export.py:206-209`). What the 12 timeouts show is that a *timeout* does not penalise that state. Fix that,
   rather than adding a second, phase-scoped breaker with its own recording.
5. **Render the open issues once, and aim the warning at them.** The review event already records them
   (`metadata.json.open_issues` with severities); the export step should render the reader-facing subset into the
   document, and the warning should name that section instead of claiming a list that is not there. One filter
   question to settle first: which `open_issues` severities are reader-facing (4 blockers today, out of 12 entries),
   so internal lint ids do not leak into the deliverable.

6. **Withdrawn in v7 — a shipped gate for the HTML print lane** (this was the acceptance bar for items 1-2, so it went
   with them). One rule survives, and it is the one item 3 needs: the leak-scan rule over reader-visible text, with no
   browser in it. The old split, kept for the record, was:
   - *`audit_html`, text + plan arithmetic, no browser* (`qa.py:194-231` is regex over the HTML file): print-image count
     equals the figure's band count, no print image pointing at a parent SVG when the plan is banded, both a width and
     a height cap present in the print CSS, no interaction hint or disclosure control visible in print media, printed
     captions equal the plan's caption strings, and a band-fit check computed from the plan's `widths`/`band_boxes`
     against the 469 pt column and the 636 pt cap. This half is what runs in the offline suite.
   - *A committed rendered-print probe, opt-in*: zero-ink sheets, printed sheet count equals band count plus prose
     pages, and a label-size floor derived from the plan's fit. Only a browser can see these; the equivalent of this
     lane for the current build is `playwright_print_pdf.py` + `ink_blocks.py` in gitignored scratch, which is exactly
     why the finding is that the check is not shipped.
   Without both halves the fix ships unverified in the first half and unverifiable in the second, and the regression
   returns silently.

### Alternatives considered, not taken

Recorded so the proposal does not re-open them from scratch:

- **One print authority — HTML print embeds the Typst lane's rendered pages.** Removes lane divergence by
  construction, but puts a PDF→image step and the Typst renderer in the HTML artifact path, and loses selectable
  text in printed HTML. Not taken; the cheaper fix is to make both lanes consume one plan (item 1).
- **Per-band re-layout to fill the column** (instead of the global fit that leaves 47.3 % of the column white on a
  2.57:1 band, §2). Attractive for wide bands, but it changes cut-record verification — QA matches cuts to the
  source SVG's geometry, not a re-laid-out one. Deferred to the source-level splitting change.
- **A session-scoped timeout breaker shared by all phases** (instead of penalising `_learned_rung`, item 4). Rejected:
  it adds a second piece of ladder state that then needs its own recording in `metadata.json`, and the existing
  per-model cache already spans phases.
- **Store node labels as line segments at the source** so each lane renders its own break (instead of unwrapping at
  the diagram-to-prose boundary, item 3). The cleaner data shape, but it changes diagrammer output, the committed
  SVG fixtures and their tests. Worth its own change; item 3 is the narrow fix.
- **Calibrate phase budgets and the 120 s rung timeout to measured provider latency** (a pre-flight calibration ping,
  or per-round caps scaled by remaining leg budget). Tempting because one leg died at the 55-minute seam (`ba_leg_170410`, above) and 24-26
  minutes of a 140-minute leg went into hangs, but it makes interview depth machine-dependent — deliverables stop being
  comparable across runs — and it belongs with the rung-timeout direction, not with print parity. Out of scope;
  recorded so the next proposal does not re-open it as if new.
- **Promote the print probes into a durable offline gate** (fixture HTML → Chromium print → label-pt floor, no column
  overflow, no zero-ink sheet). This is the only way the fix stays fixed without re-running a 140-minute live leg;
  it costs a Playwright dependency in the test lane, so item 6's shipped rules should be written to mirror the
  probe assertions rather than duplicate them.

## What is not a defect

- The band cut records are correct: the only elements crossed are connector strokes.
- One figure page per sheet costs nothing on a real document (sheets 29-31 carry prose), and 8 bands need 8 sheets
  regardless of sharing: 7 of the 8 draw at the 636 pt cap and the eighth at 581.4 pt (`mixed/band_fit.json`), so the
  lightest pair is 581.4 + 636.0 = 1217.4 pt against a figure-page box no taller than 664 pt
  (`MAX_DIAGRAM_HEIGHT_PT` = `CONTENT_HEIGHT_PT` 706 − `DIAGRAM_CAP_PT` 42, `src/ba_agent/artifacts/typst.py:36-38`) — two bands can never share a sheet, which is why the
  packing probe's "8 bands need 8 sheets under any packing" is arithmetic, not just a measurement.
- The structured-output ladder's degradation path (store verbatim, keep going) is right; only its timeout budget
  is expensive.
- The 16 `<br/>` occurrences inside the Mermaid source fence are correct source text.

## Bundle hygiene, noted but not measured above

The bundle also ships renderer intermediates the customer never references: `_render/diagram.mmd` and
`_render/diagram.svg` (37,841 B, against the shipped `process_diagram_2.svg` at 37,799 B), and a
`process_diagram.mmd` that differs from `process_diagram_1.mmd` only in a header date line. QA's `stale_svgs`
check returned `[]`, so it does not currently consider those.

## Revision log

**v1** was committed as `2c41a2f`. The Goldfish stage 5/6 reviewers (`scratch/goldfish/17-live-leg-stage_zoom_out.md`,
`scratch_e2e/diagram_split/review-17-comprehension.md`, and the inventive-catalyst report under the Hermes
profile's `cache/scratch/`) attacked its numbers. Every correction below was re-derived by me against the bundle
and the probes before being applied. They are what **v2** changed — with one caveat added in v6: rows below that quote
print-lane figures (`155.5 pt`, `297 pt`, `373`, `31 %`) cannot be v1's, because `git show 2c41a2f` of this file
(11,433 chars) contains none of those strings — those figures were introduced and corrected during v2's own writing.
The v1 rows about layout boxes, sheet counts and the gate verdicts do verify against v1.

| v1 claim | Correction | Found by |
|---|---|---|
| print-lane ink figures (155.5 pt = 31 % of column; 297 pt; 373 pt) | `playwright_print_pdf.py` converted raster px to pt as `72/(96*1.5)`; `render(scale=1.5)` paints at 72x1.5 dpi, so the factor is `1/1.5`. Corrected: 207.3 pt = 41 % (fixture pg02), 245.3 pt = 49 % (pg03), live pg20 396 pt, pg21 498 pt. Probe fixed; `pdf_ink_measure.py` and `ink_blocks.py` carry the correct rule. | zoom-out reviewer, reproduced here |
| "the tall flowchart prints 79 x 240 mm" | That is the **print-media layout box**, not ink. The drawing's ink on sheet 20 is 146.0 x 452.7 pt (51.5 x 159.7 mm), 28.9 % of the column — the log previously said 450 pt / 159 mm, which the body had already superseded. Both are now labelled with their instrument. | zoom-out reviewer + `ink_blocks.py` |
| "5 of 72 hit the cap; those five print at 23-42 % of the column; 10 of 72 under 8 pt; median 10.5 pt" | Model 1 shrank to the column before the height cap (the shipped CSS does not) and counted 4 band crops. Model 2 (`corpus_print_route2.py`, 68 parents): 5 height-capped, 3 overflowing, 7 distinct affected, 4 with every font under 8 pt; shares 23-177 %; label pt from each SVG's own fonts. | zoom-out reviewer, re-derived here |
| §1.1 "9 rung timeouts, roughly 18 minutes, 5 other" | 18 warning lines classified exclusively: 12 rung timeouts (at least 24 minutes), 1 all-rungs, 1 stored verbatim, 1 retry notice, 2 budgets, 1 approval. The probe's `literal_eval` fallback had truncated the reprs, hiding messages from the classifier. Rule and per-step breakdown now in the section, and `live_leg_warnings.py` prints the same split. | both reviewers, re-counted here |
| §5 "the only review residue in metadata.json is lint_report_at_review" | Wrong: `open_issues` holds 12 entries with exactly 4 `severity: blocker`. The defect is the warning pointing at the deliverable, which lists none. | both reviewers, verified in the manifest |
| §2 "about 38 % of the sheet width" | 247.2 pt is 52.7 % of the 469 pt text column (41.5 % of the sheet); 38 % came from dividing by the 636 pt height cap. | zoom-out reviewer |
| §4 "112 visible `<br/>`" | 96 visible (94 table rows, 2 prose) + 16 inside the Mermaid source fence, where they belong. | zoom-out reviewer |
| citations `export.py:266`, `mermaid_utils.py:146-167`, `spec.py:1352`/`1359` | `export.py:265`, `_wrap_label` at `mermaid_utils.py:145`, `status_model_rows` at `spec.py:1304` with cells at `spec.py:1364-1368`. | comprehension reviewer |
| section 3 presented the HTML gaps as newly discovered | They are Q2, the HTML-parity question the previous change named and deferred; now said so, with the two records that show it. | zoom-out reviewer |
| plan item 4 proposed a new phase-scoped breaker | The gateway already owns `_learned_rung`; timeouts should penalise that state instead of a second breaker. | zoom-out + inventive catalyst |
| plan item 1 phrased as "compute the band plan in export" | Restated as one plan consumed by all four lanes, with the side-effect ownership problem named; QA and ReportLab re-computation recorded. | inventive catalyst |
| trailing blank sheet named but not addressed by the plan | Plan item 2 scopes the page break; item 6 adds a zero-ink-sheet check to the shipped gate. | inventive catalyst |
| prose word counts 101/129/108 on figure sheets | **v2 broke this, v3 restores it.** v1's 101/129/108 was reproducible (`get_text_bounded().split()`); v2 replaced it with 226/225/221 taken from a reviewer report without re-measuring. Re-measured here: 101/129/108 tokens (659/911/719 characters), including in-figure labels and caption/footer lines; no prose/label split is claimed. | design_critic, re-measured here (`verify_v2_claims.py` step 1) |
| no glossary, and "the change" unnamed in §2 | Added the three definitions the document depends on and named the change, its design doc, and the QA check "the gate" means. | comprehension reviewer |

**v3** answered the second review round (`scratch/goldfish/17-live-leg-stage_design_critic.md`,
`…stage_structural.md`, `…stage_style.md`, `scratch/goldfish/17-live-leg-stage_zoom_out.md`,
`scratch/goldfish/17-live-leg-stage_inventive_catalyst.md`,
`scratch_e2e/diagram_split/review-17-comprehension.md`). Again: every correction below was re-derived against the
bundle or a named probe before being applied, and the probe that produced most of them is
`scratch_e2e/diagram_split/verify_v2_claims.py`.

| v2 claim | Correction | Found by |
|---|---|---|
| §2 fit: "the widest element in the band is roughly half a column wide, so the width-driven fit scales the whole band down" | Wrong mechanism. The band's **aspect** binds the height cap: viewBox 389.0 x 1000.8 units → 1206.6 pt tall at full column width → fit = 636/1206.6 = 52.7 % (`typst.py:1332-1336`). And `shrink_pct` is `100 − drawn width share` (`qa.py:405`), the leftover column, not a shrink factor. | design_critic, reproduced here |
| "The bundle contains zero references to `_band_`" | Only true of HTML/markdown/manifest. `functional_specification.typ` references the band files 3 times — which is the point: Typst uses them, HTML cannot. Now counted per file. | design_critic, `verify_v2_claims.py` step 3 |
| §3.2 "1.0 pt past the 550.5 pt content edge" | 0.8 pt (x_max 551.3 − 550.55). | design_critic |
| §1.1 "at least 24 minutes … true wait is higher and not exactly recoverable" | Made checkable: 12 logged hangs = 24 min, plus the one hang the all-rungs line absorbs (`models.py:565-592` returns before emitting the per-rung warning) → ~26 min, and the mechanism is named instead of hedged. | design_critic + structural |
| Glossary rung order "`function_calling`, `json_schema`, prompt, verbatim" | Wrong order and a phantom rung: the ladder is `json_schema`, `function_calling` (when tool capability is true or unknown), `prompt` (`models.py:413-433`); "verbatim" is the degradation path after the ladder, not a rung. A hung rung gets one attempt (`models.py:563-570`). | structural |
| "the gate correctly stays silent" / "No shipped gate looks at any of this" | "the gate" named one thing in §2 and another in §3.4. §2 now says the band-cut check records both cuts and stays silent (threshold weight ≥3, glossary); §3.4 is titled "The shipped HTML audit checks structure only". | style + structural |
| "the HTML sub-audit is clean too" in §1 | Reads as "the HTML lane passed". It passed its structure checks; 3.4 says what those are not. | design_critic |
| §2 "226/225/221 words" | Restored to 101/129/108: v2 replaced v1's reproducible count with a reviewer's number
  without re-measuring, so v2's edit was the regression (`verify_v2_claims.py` step 1). | design_critic |
| §3.5 "the stored corpus" | Renamed "the stored diagrams", glob and exclusions inline; "corpus" already means the pinned requirements corpus in `docs/baseline/05-…` and `07-…`. §3.5's heading likewise ("How often this bites, across the stored diagrams"), and the 8 pt floor is now marked as this probe's choice, not a product rule. | style |
| §4 header "Visible `<br/>`" over rows that are totals | Table restructured: Total / Reader-visible / Instrument per surface, with the HTML 112 = 96 + 16 inside the source-disclosure `<details>` blocks measured rather than assumed, and the 57-vs-96 printed split explained next to the rows. | style + comprehension |
| §5 opened with the warning, and the plan items had no pointers or bars | §5 leads with the contested claim; the plan maps items ← sections, states that banding *moves* to export (who owns band geometry), gives item 1 an acceptance bar, and adds `### Alternatives considered, not taken` so the proposal does not re-litigate the single-print-authority, per-band re-layout, session-scoped-breaker and source-level-label options. | design_critic + inventive catalyst |
| "leg", "band", "rung" defined; "oracle" assumed | "oracle persona" added to the glossary with what "no fixtures" does and does not pin. | style |

**v4** answered the synthesis of all six reports (`scratch/goldfish/17-live-leg-synthesis.md`), which classified
each reviewer finding against v3 as fixed, partly fixed or open. What v4 changed:

| v3 state | v4 change | Raised by |
|---|---|---|
| §1 phase table dropped two markers and labelled 20:15:12 "review (3rd)" while defining the label as a marker count | All 14 markers listed with ordinals (review and approval are (1st)/(2nd)); the budget counters are called out as a different basis; log-vs-session-id timezone stated | structural, confirmed by `grep -c 'phase='` = 14 here |
| "16 sections" in §1 with no counter named | 15 by `metadata.json.spec_stats.sections_present`, 16 by `##` headings; the manifest's set is what "section" means below | design_critic + structural |
| "HEAD at run time `799b447` (877 passed)" read as a bundle artifact | Stated as this session's `git rev-parse` and `pytest` runs; the bundle records neither | design_critic + structural |
| "The two committed fixtures land in different classes" while §3.5 says the population holds three | All three classed with printed size, column share and label pt from `corpus_print_route2.json` | structural |
| "8 bands that each draw at the 636 pt cap" | 7 of 8 draw at the cap; the eighth is 581.4 pt — re-measured from the band SVGs the probe left in `scratch_e2e/diagram_split/mixed/` with `typst.py:1332-1336` | synthesis (it disagreed with my earlier note; it was right) |
| 505.2 pt derived as "210 mm − 2 x 16 mm" (that is 504.6) | Derived from the probe's rendered sheet width, 595.9 − 2 x 45.35 = 505.2 (`playwright_print_pdf.py:55`) | synthesis |
| Plan item 6 asked `audit_html` for zero-ink and label-pt rules | Split into the text + plan-arithmetic half (offline) and the rendered-print half (opt-in probe), each with its rule list | zoom_out + inventive catalyst |
| Plan item 3 asserted "no visible line-break markup" with no owner | Named `_text_leaks` (`qa.py:182-191`, patterns at `qa.py:41`) as the owner, with both spellings required because `audit_html` strips tags first (`qa.py:215`) | inventive catalyst + zoom_out + comprehension |
| Findings pointed at plan items only one way, and no severity | Defect-to-item table with severities at the head of the plan | design_critic + structural |
| Glossary ladder order taken as fixed | Added that `_learned_rung` re-permutes the ladder (`models.py:429-433`), which is why the log can show `function_calling` first | synthesis |
| Deadline/timeout calibration absent from the alternatives record | New row: calibration rejected here (comparability of deliverables), tracked with the rung-timeout direction | inventive catalyst |

**Reviewer-record note, corrected in v6.** Two of the three reports I declared lost are on disk in full, and this
note was wrong about them until the design-critic re-run pointed at them: `design_critic` at
`scratch_e2e/diagram_split/review-17-design-critic.md` (14,854 B) and `structural` at
`…/review-17-structural.md` (18,967 B). What my recovery script
(`scratch/goldfish/recover_stage7.py`, with `recover_stage7_v2.py` reporting no parseable full object) did was truncate
the copies under `scratch/goldfish/` to ~530 bytes; the children had also written complete copies elsewhere, which is
why two lenses survived. **`style` (19,035 B) is genuinely lost** — no second copy was written. Both surviving reports
are titled against lines 1-214 of v2, so v3's response to them is reconstructed from the review conversation, and the
statement that "the three lenses are re-run against v3" was unsupported: the re-runs happened against **v4** in this
round (`scratch/goldfish/19-v4-stage_structural.md` 13,642 B, `…-style.md` 11,042 B,
`…-design_critic.md` 24,137 B). Complete files from the earlier round: `zoom_out` 18,162 B,
`inventive_catalyst` 7,818 B, `comprehension` (`…/review-17-comprehension.md`) 10,140 B.

**v5** answers the third review round, which re-ran the two lenses whose earlier reports my recovery script had
truncated: `scratch/goldfish/19-v4-stage_structural.md` and `scratch/goldfish/19-v4-stage_style.md`. A design-critic
re-run of v4 is still in flight; whatever it adds lands as a v6 row, and no claim below depends on it. What v5 changed:

| v4 state | v5 change | Raised by |
|---|---|---|
| §1 credited `rounds=2 proposed=2 applied=2` to `approval` while §1's own outcome line credited it to the final gate | Named one owner: the final gate (`leg.log:6249`, `metadata.json.final_gate`), with `max_review_rounds: 3` (`config.yaml:69`) kept separate | structural F1 |
| §3.2 derived the 550.55 pt column edge as "210 mm − 2 x 16 mm" (that is 504.6 pt) | Re-derived as sheet width minus one margin, 595.9 − 45.35 = 550.55 — the same class of error v4 had fixed for 505.2 and left standing one line later | structural F2 |
| Revision log read v1 → v4 → v3, and a v3 row pointed "above" across two tables | Blocks ordered v1/v2 → v3 → v4 → v5; the pointer is now self-contained | structural F3 |
| "18 `WARNING` lines" — an instrument that returns 0 | Named the real instruments: the event-count line (`leg.log:6222`, `'warning': 18`), the 18 dumped events (`:6223`-`:6240`) and `live_leg_warnings.py`, with the grep counts that show why the old phrasing was wrong | structural F4 |
| "the parent SVGs the two parent SVGs" (and two other edit artifacts) | Sentence repaired; the "(four of them)" hedge in the preamble replaced with the real count | structural F5, style F4 |
| "each [fixture] in a different class" | Two of the three are height-capped; the classes are now stated as two capped + one overflowing | style F1 |
| "two legs died at the 55-minute seam" | One (`ba_leg_170410`); the other died on `TemplateNotFound` for an unrelated reason, as §1 already said | style F2 |
| Non-defect row repeated the superseded "8 bands capped at 636 pt" | Restated with v4's 7-of-8 correction *and* the arithmetic that makes sharing impossible (lightest pair 581.4 + 636.0 = 1217.4 pt vs a 664 pt page box) | style F3 |
| Rounding drift (1206.8 vs 1206.6, 2.58 vs 2.57), "51 mm" vs 51.5, unqualified "7.2", straddler wording | Corrected at every occurrence; one line of the viewBox derivation had been duplicated by my own v5 edit and was de-duplicated | structural + style nits |
| "Spec 215,944 characters" with no instrument | Named the file and its byte count (218,628) | structural nit |
| "labels illegible" resting on an unattributed vision read | Cited the crop and stated that the §3.5 font-pt census was not run on the live figure — the claim stays a vision read, now owned | style nit |
| Bare `html.py` / `reportlab_pdf.py` citations | One preamble line fixes the directory convention instead of 20 edits | structural nit |

Declined, with reason: unifying the reference style across the document (cosmetic, high diff churn). The straddler
ids are now flagged as abbreviated rather than quoted in full, which keeps them greppable without restating the figure
name four times. The pre-v5 style report (19,035 B) remains lost; that loss stays recorded above rather than being
written out of history, and the v5 round exists precisely because the style and structural lenses were re-run rather
than assumed closed.

**v6** answers the design-critic re-run of v4 (`scratch/goldfish/19-v4-stage_design_critic.md`, 24,137 B), which
re-derived ~120 figures and cleared §1-§3.5 to the decimal. Its majors were each reproduced by me against the bundle,
the repo or the probe before being applied:

| v4/v5 state | v6 change | Raised by |
|---|---|---|
| "the two printed renderings differ (57 vs 96)" with a truncation mechanism | Both lanes print **96**. `pdf_br_count.py` counts the literal `<br/>`; the opening token `<br` gives 96 and so does whitespace-normalising the text layer — 39 markups are split across text-layer line breaks. The mechanism sentence (cell width limit, 25-row cap) was mine, is not what the numbers show, and is gone: those truncations are upstream of the markdown both lanes typeset ("truncated at 25 of 26 steps" occurs once in the `.md` and once in the `.typ`) | design_critic F1, reproduced: 57 / 96 / 96, sheets 32-35 = 17/30/28/21 |
| "Zero occurrences across the 63 stored `deliverable.html` files" | Glob named (`e2e_outputs/**`, 63 files); the repo holds 84 (`outputs/` + `e2e_outputs/`), and `outputs/ba-20261124-051342-4b9832/deliverable.html` (2026-11-24) carries 9 escaped `<br/>`, 7 inside swimlane `<td>` cells. Mechanism new (`_wrap_label` first in `c03f48e`, 2026-11-28), defect class older | design_critic F2, counted with `grep -o` |
| §1.1's classification precedence quoted from memory | Restated as the probe's actual order and substring rule (`live_leg_warnings.py:27-41`) | design_critic F3 |
| One column denominator | Both named where each is used (504.6 pt census vs 505.2 pt rendered) | design_critic F4 |
| "its scratch root had an empty `prompts/` directory" | Inverse of the code: the directory existed holding `human.md.j2` (2,181 B), and `e2e_lmstudio.py:275-276` copies the template tree only when absent | design_critic F5 |
| Revision log credited v1 with print-lane figures | Caveat added: `git show 2c41a2f` (11,433 chars) contains none of `155.5` / `297 pt` / `373` / `31 %`; those were introduced during v2's own writing. The log's ink row also carried the superseded 450 pt / 159 mm | design_critic F6 |
| "the `design_critic`, `structural` and `style` reports no longer exist in full" | **Wrong about two of three.** `review-17-design-critic.md` (14,854 B) and `review-17-structural.md` (18,967 B) survive intact — my recovery script only truncated the `scratch/goldfish/` copies. Only `style` is lost. And the claim that the lenses "are re-run against v3" had no on-disk support: they were re-run against v4 in this round | design_critic F7 |
| No working-tree caveat, no severity rubric | Both added, in the house wording and against the two prior documents that state it | design_critic F8, F13 |
| Nits | Wall clock now names both instruments and leaves the 9.2 s gap unreconciled; stories counter named; `</svg>` dropped from the leak-search list (it cannot fail); the sheet-saving claim corrected from "at most one" to zero (581.4 + 636.0 = 1217.4 pt vs a 664 pt box, and `mixed.pdf` shows 8 figure pages); `_cell` cite tightened to `spec.py:482-486` | design_critic 9-16 |

Not taken: rewriting §3.5's shares onto the 505.2 pt denominator (it would invalidate every stored row against its own
probe output; the two denominators are now labelled instead). Still open from that round: F14 asked for acceptance bars
on plan items 3-5 in this document — items 1/3/6 have them in the change's scenarios, and the rubric paragraph now says
which items deliberately have none here.

**v8** closes §4: the label-markup change was implemented and proven by re-rendering this leg's own session offline
(reader-visible 96/94/96 → 0/0/0, fence intact, band SVGs byte-identical, `audit_html` now reporting `['<br/> x96']`
over the shipped bundle). It also recorded a defect this document had missed, found by that probe: the writer snapshot
path in `src/ba_agent/export.py` ships stored prose unchanged. Evidence and wording: §4's status paragraph.

**v7** is a scope correction, not a measurement: the owner stated the deliverable intent (HTML = reading on PC/mobile,
diagrams unchanged; PDF = sharing, printing, signing; the PDF band splitting is approved), which voids the HTML print
lane this document had been driving toward. The four-lens review of the withdrawn proposal, the Playwright print-lane
gate, the `@page` decision and every sheet-count bar in that change were aimed at an unsupported route. What changed:
the intent paragraph in the preamble; §3's heading and subsection labels now say *not a defect — unsupported route*
while keeping every measurement; the defect table re-sorted so the label-markup leak and the audit's blindness to it
lead; plan items 1, 2 and 6 marked withdrawn with the reason; and the change replaced by
`openspec/changes/archive/2026-12-02-fix-diagram-label-markup-in-reader-text`. Nothing was deleted: `docs/designs/2026-12-01-print-parity-and-label-markup.md`
carries the withdrawn design in full, with the review trail, so the analysis is reusable if a print route is ever
declared. Lesson recorded where it belongs: **classify a defect against the declared route before designing a fix for
it** — three review rounds of real work went into a lane nobody asked for.
