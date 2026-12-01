# Print parity: one figure plan for both lanes, and label markup that stops leaking

Date: 2026-12-01. Evidence base: `docs/baseline/17-live-oracle-leg-findings.md` (v3, commit `25f7472`), which
records one live no-fixtures oracle leg (`ba-20261201-170611-f4d40c`, bundle at
`%LOCALAPPDATA%\Temp\ba_leg_1805\outputs\`) and the probes under `scratch_e2e/diagram_split/` that measured it.
Predecessor: `openspec/changes/fix-diagram-band-cuts-and-page-assembly` (applied), whose `tasks.md` and
`docs/baseline/16-diagram-pagination-goldfish-review.md:187` deliberately left "HTML diagram pagination (Q2)"
open. **This document closes Q2.** It is a proposal for one OpenSpec change, not that change itself.

Reviewer reports on this document: see `## Review trail` at the end.

## 1. What is wrong, in one paragraph each

**The PDF lane got the band plan; the HTML lane never sees it.** `prepare_diagrams`
(`src/ba_agent/artifacts/typst.py:1249`) slices a tall diagram into band SVGs, and the Typst renderer calls it at
`typst.py:1487` — inside the render step, after `build_html` has already run (`src/ba_agent/export.py:99` vs
`export.py:101`). So `deliverable.html` carries one print image per figure pointing at the parent
(`src/ba_agent/artifacts/html.py:379`) while the same bundle holds `process_diagram_1_band_1..3.svg`. Reference
count across the bundle: `.typ` 3, `.html` 0. On paper that costs: the tall flowchart prints as a 146 x 452.7 pt
thumbnail (29 % of the print column; node labels "not legible at print size" under vision review) and the sequence
diagram, which nothing caps horizontally, prints 481.3 pt wide and is cut 0.8 pt past the column edge, losing two
right-edge message labels.

**Print media also carries screen furniture.** The figcaption is the pan/zoom hint
(`html.py:380`) and the `<details class="mermaid-src">` disclosure (`html.py:381`) print as a control that does
nothing on paper; the Chromium print of the live deliverable ends on a sheet with no text and no ink (sheet 67 of
67).

**Nothing in the product would have noticed.** `audit_html` (`src/ba_agent/artifacts/qa.py:194`) passed on that
bundle: 90 TOC links, 90 headings, no unresolved links, no duplicate SVG ids, no text leaks, `ok: true`. Its checks
are structural (anchors, SVG id isolation, Markdown/source leaks) — there is no rule about print geometry at all.

**Label markup reaches readers.** `_wrap_label` (`src/ba_agent/mermaid_utils.py:145`) joins wrapped label segments
with `<br/>` on purpose (Mermaid splits on it into tspans). Those same labels are echoed into the swimlane table
(`swimlane_rows`, `src/ba_agent/spec.py:1101`, cells through `_cell` at `spec.py:1255`) and the canonical status
model (`status_model_rows`, `spec.py:1304`, cells at `spec.py:1364-1368`), and `_cell` (`spec.py:482-486`) escapes
pipes without touching the tag. Measured in one leg: md 112 (96 reader-visible), typ 94, HTML 112 escaped (96
outside the source disclosure), live PDF text layer 57 occurrences on 4 sheets, Chromium print of the same HTML 96
on 3 sheets. Across the 63 stored deliverables the count is zero, so this arrived with label wrapping.

## 2. Decisions

### D1 — The figure plan is computed once, in export, and is passed to every lane

`DiagramFigure` (`typst.py:1158-1178`) already *is* the plan: `files`, `widths`, `captions`, `cuts`, `source_svg`,
`mode`, `diagram_index`, `band_boxes`. It stays that shape.

- `write_deliverables` calls `figures = prepare_diagrams(diagrams, directory)` once, before `build_html`
  (`export.py:84-99`), and threads the result into `build_html(..., figures=figures)`, `write_pdf`/`render_pdf`
  (`typst.py:1466`, new `figures: list[DiagramFigure] | None = None`), `reportlab_pdf.render_pdf`
  (`reportlab_pdf.py:251`) and `audit_pdf` (`qa.py:366`).
- The three lanes stop calling it themselves; each keeps a compute-if-absent fallback so the renderers remain
  callable as libraries and the existing tests keep their current call shape.
- `export.py:85-95` stops writing `process_diagram_{position}.svg` itself — `prepare_diagrams` already writes the
  parent and deletes stale `*_band_*.svg` files (`typst.py:1266-1270`), which is where today's double write comes
  from. The `.mmd` sources and the PNG copy stay in the export loop.
- Band files remain in the deliverable folder (`prepare_diagrams`' `directory`), so HTML can reference them by
  relative path. The `reportlab_pdf.py:248-252` guard ("band SVGs must not be written to the caller's cwd") stays:
  the fallback still requires a working directory, it just receives the plan when one exists.

Rejected: *compute the plan inside the renderer and have HTML guess the band file names.* The band count comes out
of the packer, so guessing means re-running the packer in a second lane — the exact duplication that made HTML and
PDF disagree. Rejected: *an on-disk `band_plan.json` consumed by both lanes.* A JSON round-trip adds a schema to
version and a file for QA to keep in sync, and there is no second process reading it; the in-memory list is already
shared by all four lanes.

### D2 — HTML print emits one image per band, with the plan's own caption

`_diagram_figure` (`html.py:363-384`) gains the figure's band list and emits, inside the existing
`<figure class="diagram">`:

```html
<img class="diagram-print" src="process_diagram_1_band_1.svg" alt="…">   <!-- one per band -->
<figcaption>Figure 1 — <title> — page 1 of 3</figcaption>
<p class="figure-continue screen-and-print">From Page … / Continue on Page …</p>
```

The strings come from `DiagramFigure.captions` — the same list the Typst lane renders through
`figures_to_typst` (`typst.py:1355`) — so the wording cannot drift between lanes; that drift is defect 1 in the
findings doc. Band numbers are per figure page, and HTML has no page counter of its own: it prints the plan's
page index, and QA (D4) is what proves the printed page and the caption agree, not the browser.

The screen iframe/frame (`html.py:366-371`, hidden in print by `html.py:87`) is untouched.

### D3 — Print CSS gets a width cap and a non-final page break

`html.py:88` becomes:

```css
figure.diagram .diagram-print { display:block; max-width:100%; max-height:240mm; width:auto }
figure.diagram .diagram-print:not(:last-of-type) { break-after: page }
```

`max-width: 100%` is relative to the figure, which is inside `article` — the same box the existing print rule
already un-pins (`html.py:85`, `article { max-width:none; padding:0 }`), so the cap is the printed text column: a
wide band is scaled into the column instead of running 0.8 pt past it, and the 240 mm height cap still bounds tall
bands. `:not(:last-of-type)` keeps a page break from following the last band, which is the mechanism most likely to
reproduce the trailing blank sheet. The pan/zoom hint moves into `<span class="screen-only">` inside the caption,
with `@media print { .screen-only { display:none } }`; `details.mermaid-src` gains `display:none` in print media
(the Mermaid source stays available on screen and as the shipped `.mmd` file).

Rejected: *`break-before: page` on every band after the first.* Same effect on paper, but it interacts badly with a
figure that starts at the top of a sheet (a forced break before an element already at the top of a page produces a
blank sheet in Chromium), which is the defect we are trying not to re-create.

### D4 — The shipped QA gate grows print-lane rules, browser-free

`audit_html(html_path, figures=…)` gains, per figure (inputs: the HTML text and the plan from D1):

| Check | Fails when |
|---|---|
| print image count | a figure's `<img class="diagram-print">` count != `len(figure.files)` |
| image targets | a print image points at the parent SVG while the plan is banded |
| caps present | the print CSS lacks `max-width` **or** `max-height` on `.diagram-print` |
| band fits the box | a plan band exceeds the column (469 pt) or the cap (636 pt) at its recorded `band_boxes`/`widths` |
| screen furniture | `drag to pan` / `to zoom` appears outside a `.screen-only` span, or `details.mermaid-src` is not print-hidden |
| caption parity | a figure's print captions are not the plan's `captions` strings in order |

The band-fit check is arithmetic on the plan, not a rasterisation, so it runs in the offline suite with no browser.
The two things only a browser can see — the actual printed sheet count, and a sheet with no ink — stay in a
Playwright script (`scripts/check_print_lane.py`, committed, opt-in: it renders a fixture deliverable through
Chromium print and asserts sheet count == band count + prose pages, no zero-ink sheet, and every label at or above
a floor derived from the plan's fit). Findings-doc probe output in `scratch_e2e/diagram_split/live_audit/` is the
reference for what it must catch.

### D5 — Labels stop carrying HTML into prose

- New `_unwrap_label(text)` next to `_wrap_label` (`mermaid_utils.py:145`): `"<br/>"` → `" "` (collapsing double
  spaces), exported with the wrapping helper so the two stay together and one is the inverse of the other.
- `_cell` (`spec.py:482-486`) unwraps before collapsing whitespace and escaping pipes. That single point covers
  every spec table cell (swimlane, status model, requirements) *and* the prose lines that come from labels, which
  the two prose occurrences at md line 659 are.
- Surfacing choice for tables: a space, not a line break. Typst and HTML both wrap cell text themselves; the
  findings doc's 160-character `_cell` truncation is what decides cell height, not the tag.
- QA leak scan: `_text_leaks` (`qa.py:182-191`) gains the tag in both forms — `<br/>` for the Typst/PDF text layer,
  `&lt;br/&gt;` for HTML, since HTML's tag-stripping pass (`qa.py:215`) removes the raw form before the scan. Fenced
  Mermaid source is out of scope: `<br/>` there is correct source text, and the fence is already excluded by the
  scan's tag stripping.

Rejected: *store labels as line segments at the source and let each lane render its own break.* Cleaner data shape,
but it changes diagrammer output, the committed SVG fixtures and their tests; it stays the right move for the
source-level-splitting change (Change B), where label geometry is being re-plumbed anyway.

### D6 — Out of scope for this change (named, not forgotten)

| Deferred | Why | Where it is tracked |
|---|---|---|
| Rung-hang cost (~26 min of a 140-min leg in 120 s hangs; `_learned_rung` at `models.py:191-194` is not penalised by hangs) | Not a deliverable-surface defect; it changes provider-failure policy and needs its own recording rules | findings doc §1.1 + plan item 4 |
| Per-band re-layout to fill the column (band 1 draws at 52.7 % of the column because its 389 x 1000.8 aspect meets the 636 pt cap) | Changes what QA matches cuts against (cuts are computed on the source SVG) | findings doc §2; Change B (`add-source-level-diagram-splitting`) |
| Sequence-diagram paging (D8 of the previous design) | Independent geometry work | `openspec/changes/fix-diagram-band-cuts-and-page-assembly/tasks.md` |
| Reader-facing open-issues appendix (the review warning promises a blocker list the deliverable does not carry; the 4 blockers live in `metadata.json.open_issues`) | Document-content decision, not print geometry | findings doc §5 + plan item 5 |

## 3. Acceptance, per requirement

Each candidate requirement needs its own bar before it is written into the change; these are the bars this proposal
proposes.

1. **Figure plan produced once.** A test that instruments `prepare_diagrams` (counter fixture) and asserts exactly
   one call per export across the Typst lane, the ReportLab fallback and the QA audit — today it is three. Plus:
   band file names and captions in the HTML equal those in the `.typ` source for the same fixture.
2. **HTML print parity.** Fixture deliverable (the three committed diagram fixtures) rendered through the product's
   HTML lane: print image count == band count, per-band caption text matches `DiagramFigure.captions`, page break
   rule present on all but the last band, `max-width` and `max-height` both present.
3. **Print geometry.** Plan-band arithmetic check in `audit_html` (column 469 pt, cap 636 pt): the two live-leg
   defects must fail it when replayed — the 481.3 pt wide band (overflow) and, in the PDF lane, nothing (bands
   there are 247.2/462.8/469.0 x 636 pt, all inside).
4. **Print furniture suppressed.** `audit_html` fails the *as-shipped* live HTML (hint inside figcaption,
   disclosure not print-hidden) and passes the fixed one.
5. **No label markup in prose.** `_cell` unit test (`"corporate<br/>SSO"` → `"corporate SSO"`), the two named prose
   surfaces (swimlane, status model) asserted `<br/>`-free end to end, `_text_leaks` flags the tag in both raw and
   escaped form, and a full-document test on a fixture with a wrapped label proves zero reader-visible occurrences
   while the fenced Mermaid block keeps its 16.
6. **Print lane stays fixed.** `scripts/check_print_lane.py` green on the fixture deliverable: sheet count equals
   prose pages + band pages, no zero-ink sheet, minimum legible label size derived from the plan's fit ≥ the floor
   it asserts. This is the only rule that would have caught all three findings-doc defects without a live leg, so
   it is part of the change, not an afterthought.

## 4. Risks

- **Chromium-vs-Typst page arithmetic differ.** HTML page breaks are decided by the browser; the caption says
  "page k of n" from the plan. If a band plus its caption overflows one printed sheet, the caption lies. Mitigation:
  the 240 mm cap plus one image and one caption per sheet, and `check_print_lane.py` compares printed sheet count
  with the plan's page count — a mismatch is a gate failure, not a warning.
- **`max-width: 100%` changes on-screen appearance?** No: the rule lives inside `@media print`; screen keeps the
  existing iframe/frame fit behaviour.
- **Stale band files from earlier runs.** `prepare_diagrams` already unlinks `process_diagram_{i}_band_*.svg`
  (`typst.py:1266-1270`); with D1 it is the only writer, so the folder cannot hold a mix of old and new bands.
- **ReportLab fallback has no captions for bands today** (it prints "<title> — part k of n" and no From/Continue).
  D1 gives it the plan; keeping its wording is deliberate (its page arithmetic is its own), and the acceptance bar
  for it is the one-call counter plus "band count agrees", not caption parity.
- **Two lanes, one plan, more plumbing.** The `figures=None` fallback keeps every current call site valid, so the
  change lands as: plan in export → three renderers and QA accept it → HTML emits it → gate checks it. If any lane
  is missed, acceptance item 1's call counter fails the test rather than shipping a third partial lane.

## 5. Sequencing inside the change

1. Plan plumbing (`prepare_diagrams` call moved; four consumers accept `figures`; call-counter test).
2. HTML print emission + CSS (D2, D3) with the fixture-level tests (acceptance 2).
3. `audit_html` rules (D4, acceptance 3-4) — lands with 2, since it is 2's bar.
4. Label unwrap + leak scan (D5, acceptance 5) — independent of 1-3, can land in parallel.
5. `scripts/check_print_lane.py` (acceptance 6), then the offline suite, a live oracle leg, and the vision/Playwright
   pass on the new bundle, in that order.

## Review trail

To be filled by the EGM review of this proposal (loop step 6): reviewer reports land in
`scratch/goldfish/18-print-parity-stage_*.md` and a resolution log follows here.
