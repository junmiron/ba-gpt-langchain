# Live oracle leg — what the shipped diagram pipeline produced, measured

Session `ba-20261201-170611-f4d40c` ("Broker Claims Portal"), driven by `scripts/e2e_lmstudio.py --persona oracle
--simulate-all --brief-index 0` against the local provider (`strata`, model `iq3_s`), leg root
`%LOCALAPPDATA%\Temp\ba_leg_1805`, bundle `...\ba_leg_1805\outputs\ba-20261201-170611-f4d40c`. Persona:
`prompts/personas/human_oracle.md.j2`, sha256 `a09f41beeefee1c7`, recorded in `persona_hash.txt` and
`metadata.json.simulator_persona`; the recorded value is `sha256` truncated to 16 hex digits
(`scripts/e2e_lmstudio.py:278`). No fixtures: the one-paragraph brief is the only scripted input.
HEAD at run time: `799b447` (offline suite 877 passed, 1 deselected).

Every number below was produced by a probe under `scratch_e2e/diagram_split/` against the bundle, or read
directly from the bundle. Points are PostScript points on a 595.3 x 841.9 pt A4 sheet unless stated otherwise;
"drawn" means after the renderer's fit, "source units" means the SVG's own coordinate space.

## 1. The leg ran, and the pipeline reached sign-off

| Phase | Start | Phase | Start |
|---|---|---|---|
| intake | 18:06:11 | draft (2nd) | 20:14:06 |
| interview | 18:06:21 | review (3rd) | 20:15:12 |
| clarify | 19:18:21 | diagram | 20:22:16 |
| summary | 19:56:04 | final gate | 20:24:47 |
| approval (2 rounds) | 19:57:28 | done | 20:26:42 |
| draft (1st) | 20:00:32 | | |

Wall clock 2 h 20 min 31 s against a 210-minute budget. Interview alone took 72 minutes and clarify 38; a
55-minute leg cannot reach export on this model, which is what killed the two earlier attempts
(`ba_leg_170131` died at intake on a mis-staged prompts tree, `ba_leg_170410` died at 55 minutes mid-clarify).

Outcome: `E2E RESULT: PASS — full pipeline reached done; all artifacts downloadable`. Spec 215,944 characters,
16 sections, Typst PDF 102 sheets, 2 diagrams, 21 generated stories, final gate `rounds=2 proposed=2 applied=2`.
`pdf_qa.json` reports `ok: true` with an empty warning list, and the HTML sub-audit is clean too
(90 TOC links, 90 headings, no unresolved links, no duplicate SVG ids, no text leaks).

### 1.1 What the run cost in retries

18 warnings, all but three from structured output:

| Count | Kind |
|---|---|
| 9 | a structured-output rung timed out at 120 s (roles: triage x9, critic, diagrammer, summary) |
| 1 | "every rung timed out (3 attempts) — the backend is unresponsive, not picky about the output method" (`triage:Scope boundary`) |
| 1 | the same answer "stored verbatim as a fact so nothing is lost" |
| 2 | phase budgets exhausted: `clarify` gap-round budget (2) with 1 gap left open; `review` round budget (3) with 4 unresolved blockers |
| 5 | other (approval change requests, section rebuild notices) |

The rung ladder behaves correctly under a slow local model — it degrades to verbatim storage instead of losing
the answer — but it burns 3 x 120 s per step before admitting the backend is unresponsive. That is roughly 18
minutes of the 140-minute leg spent re-asking a provider that had already timed out nine times.

## 2. The PDF lane did what the change promised

`pdf_qa.json` for the live deliverable:

- `pages: 102`, `diagram_bands: 4`, `diagram_figures: [{bands: 3, mode: band}, {bands: 1, mode: single}]`
- `continuation_errors: []` — every From/Continue line cites the adjacent sheet.
- Two cut records, and the elements each cut passes through are all weight 1 (connector strokes):
  `L_pol_ok_pol_fail_0`, `L_pol_ok_upload_0`, `L_triage_assign_0`, `L_adj_docreq_upload_0`,
  `L_queue_status_screen_0`. No node box and no label is sliced, so the gate correctly stays silent.
- Per figure page, the audit records the fit: `shrink_pct` 47.3 / 1.3 / 0.0, drawn boxes
  247.2 x 636.0 pt, 462.8 x 636.0 pt, 469.0 x 367.4 pt.

Pixel check, `docs/baseline/assets/17-live-leg/live-pg29-top.png` (top 720 pt of sheet 29, band 1 of 3):
no node box or label is sliced at the bottom edge — only the two connector strokes leaving the
"Policy validated?" diamond cross it — labels are legible ("Broker submits standard claim with 20 required
data fields"), and no markup leaks inside the drawing. The band is centred in about 38 % of the sheet width,
which is the visible consequence of the 47.3 % fit: the widest element in that band is roughly half a text
column wide, so the width-driven fit scales the whole band down and the rest of the column stays white.
Sheets 29-31 also carry 101/129/108 words of prose each, so the page break per figure page costs no sheet of
its own here — consistent with the mixed-document probe (8 bands that each draw at the 636 pt cap need 8
sheets under any packing).

## 3. The HTML lane is the one that ships a broken diagram

The same bundle's `deliverable.html` was driven through Chromium (Playwright): on screen, in print media, and
printed to a real 67-sheet PDF (`scratch_e2e/diagram_split/live_audit/print/print.pdf`).

Three separate defects, all measured:

1. **The print route ignores the band plan.** The bundle contains the parent SVGs
   (`process_diagram_1.svg`, `process_diagram_2.svg`) *and* the band SVGs the renderer produced
   (`process_diagram_1_band_1.svg` .. `_band_3.svg`) — the latter land there because `write_pdf` hands the
   deliverable folder to the renderer as its working directory (`export.py:266`). But `build_html` runs earlier
   (`export.py:99`) and never learns the band plan: `html.py:379` emits exactly one print image per figure and
   points it at the parent. The bundle contains zero references to `_band_`: the band geometry the PDF lane paid
   for is on disk and unused. Printed, the
   tall flowchart (natural 967 x 2951 px) becomes a 79 x 240 mm strip — vision on
   `docs/baseline/assets/17-live-leg/print-pg20-top.png`: about a fifth to a quarter of the sheet width, node
   labels "not legible at print size". Nothing on that sheet says the figure continues, because HTML has no
   band captions and no From/Continue lines at all.
2. **A width cap does not exist, so wide diagrams clip.** The sequence diagram (natural 2196 x 1312 px) lays
   out at 402 x 240 mm in print media against a ~178 mm column. Vision on
   `docs/baseline/assets/17-live-leg/print-pg21-top.png` confirms the consequence on paper: the drawing runs
   past the content frame and two right-edge message labels are cut off ("Completeness check on the submit…",
   "Triage into a…"). The `@media print` rule in `html.py:88` caps height only (`max-height:240mm; width:auto`).
3. **Screen affordances print.** The figcaption is the on-screen helper text
   ("… — fitted to the frame; drag to pan, +/− to zoom", `html.py:380`), and it prints; the collapsed
   `<details class="mermaid-src">` disclosure (`html.py:381`) prints as a "▶ Diagram source (Mermaid)" control
   that does nothing on paper. The Chromium print also ends with a sheet that has no text and no ink at all
   (sheet 67 of 67).

The stored corpus bounds how often this bites. Applying the print CSS as arithmetic to all 72 stored diagram
SVGs (`scratch_e2e/diagram_split/corpus_print_route.py`; the 63 older `deliverable.html` files predate the
`img.diagram-print` markup, so they cannot be measured in a browser): **5 of 72 hit the 240 mm cap**, and those
five print at 23-42 % of the column width with node labels at 2.9, 4.4, 4.7, 5.6 and 6.5 pt. Ten of 72 print
with labels under 8 pt; the median is 10.5 pt, so the damage is concentrated in exactly the tall diagrams the
PDF lane now bands. The two committed fixtures are both in the capped set
(`tall_flowchart` 40.3 x 240 mm, `wrapped_label_flowchart` 75.6 x 240 mm).

## 4. Raw line-break markup reaches the reader in both lanes

The diagrammer wraps long node labels by joining segments with `<br/>` (`mermaid_utils.py:146-167`, deliberate:
Mermaid splits a label on `<br/>` into stacked tspans). Those wrapped labels are then echoed into prose —
the swimlane table (`spec.py:1101`, `spec.py:1255`) and the canonical status model (`spec.py:1352`,
`spec.py:1359`) — and the cell sanitizer `_cell` (`spec.py:482-486`) collapses whitespace and escapes pipes but
leaves `<br/>` verbatim. Measured in this bundle:

| Surface | Visible `<br/>` |
|---|---|
| `functional_specification.md` | 112 occurrences (53 in 7.3 Swimlane Summary, 43 in 7.4 Canonical Status Model, 16 in 7.2 Process Diagram); 94 inside table rows |
| `functional_specification.typ` | 94 |
| `deliverable.html` | 112, all as `&lt;br/&gt;`, i.e. rendered as text |
| live Typst PDF text layer | 57 occurrences on 4 sheets ("corporate<br/>SSO with") |
| live HTML printed through Chromium | 96 occurrences on 3 sheets ("Broker logs in via corporate<br/>SSO with MFA") |

Zero occurrences across the 63 stored corpus deliverables, so this is new with label wrapping — a regression,
not a legacy wart. A reader of the printed PDF sees `<br/>` inside a table cell.

## 5. One traceability gap worth naming

The review warning says "review round budget (3) reached — 4 unresolved blocker(s) are listed in the
deliverable". The deliverable contains no such list: `blocker`, `Blocker` and `unresolved` do not occur in
`functional_specification.md` at all, and the only review residue in `metadata.json` is
`lint_report_at_review`, which names internal warnings such as
`untraceable_requirements: Requirements not referenced in the document body: NFR-046, NFR-048`. A warning that
tells the reader where to find something that is not there is a defect in its own right.

## Detailed Implementation Plan

These are candidate directions, not an approved plan — the proposal for them is loop step 5, and each needs its
own acceptance bar before anything is written.

1. **Give the HTML deliverable the band plan it already has on disk.** Compute the band plan once in the export
   step (the machinery exists: `prepare_diagrams` in `artifacts/typst.py`), pass it to `build_html`, and emit one
   print image per band (`process_diagram_N_band_M.svg`) with `break-after: page` between band images and a
   printed caption carrying the same "Figure i — title — page k of n" wording the PDF lane uses. Cap the fit by
   width as well as height so a wide band cannot overflow the sheet.
2. **Keep screen affordances on screen.** Print a caption without the pan/zoom hint, and suppress
   `details.mermaid-src` (or state that the source is printed as an appendix and make that true).
3. **Unwrap `<br/>` where diagram labels become prose.** One sanitizer at the choke point where diagram nodes
   enter spec tables, plus a hardening pass in `_cell`, and an assertion that no deliverable surface contains a
   visible `<br/>`.
4. **Stop re-asking a dead backend.** Once consecutive rung timeouts pass a threshold, skip to the verbatim rung
   for the rest of the phase and record the circuit-break once instead of three times per step.
5. **Make the review warning point at something real** — either list the unresolved blockers in the deliverable,
   or say where they actually live (`metadata.json`, the review events).

## What is not a defect

- The band cut records are correct: the only elements crossed are connector strokes.
- One figure page per sheet costs nothing on a real document (sheets 29-31 carry prose; 8 bands capped at 636 pt
  need 8 sheets regardless of sharing).
- The structured-output ladder's degradation path (store verbatim, keep going) is right; only its timeout budget
  is expensive.
