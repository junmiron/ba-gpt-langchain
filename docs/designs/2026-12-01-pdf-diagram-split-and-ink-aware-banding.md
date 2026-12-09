# Split long diagrams at their edges, not through their labels

Status: **draft v3, 2026-12-01 — Change A implemented and archived 2026-12-02 as `fix-diagram-band-cuts-and-page-assembly`; Change B remains deferred (D0, D8)** — the plan section was rewritten against the Stage 9 reviews (implementation
readiness, codebase details, plan style); Stages 5-8 findings were already applied. Corpus counts are defined
once, in Terms, and re-derived by `scratch_e2e/diagram_split/corpus_definition.py`; every measured cut table is
produced by `scratch_e2e/diagram_split/shape_fix_repro.py`, which swaps the specified scan semantics into the
product bander. Consolidated review: `docs/baseline/16-diagram-pagination-goldfish-review.md`.
Evidence: `docs/baseline/15-diagram-pagination-evidence.md`. Prototype: `scratch_e2e/diagram_split/`
(gitignored; imports product code read-only; changes nothing).

**Scope.** This document specifies one of two changes. See **D0** under "Decisions": Change A (the
deterministic band-cut, band-geometry, page-assembly and QA fixes) lands here; Change B (splitting the diagram
from its Mermaid source, with off-page connectors) is named and deferred.
## Terms this document uses (all named in code)

- **the scan** — `_shape_bboxes` (`src/ba_agent/artifacts/typst.py:583-657`): one `(y_min, y_max, weight)` box
  per drawn SVG element. **Weight** is on that scale throughout: 1 for a connector stroke, 3 for a node box or
  a text label.
- **the profile** — `_ink_profile` (`src/ba_agent/artifacts/typst.py:660-679`): the scan's boxes summed into ink
  weight per scan row.
- **the picker** — the cut-snapping loop inside `prepare_diagrams`
  (`src/ba_agent/artifacts/typst.py:796-814`), which ranks rows by `_window_weight`
  (`src/ba_agent/artifacts/typst.py:729-731`).
- **the cut score** — `cut_ink` (`src/ba_agent/artifacts/typst.py:734-757`) and QA's `band_cut_weight`
  (`src/ba_agent/artifacts/qa.py:287-292`) compute the same number; the design's "≥3" and "weight 6" both refer
  to it. QA writes it to `pdf_qa.json` (`src/ba_agent/export.py:290`).
- **the page box** — `MAX_DIAGRAM_HEIGHT_PT` = 664pt (= `CONTENT_HEIGHT_PT` 706 − `DIAGRAM_CAP_PT` 42) at
  `CONTENT_WIDTH_PT` = 469 (`src/ba_agent/artifacts/typst.py:35-38`).
- **shrink** — the fraction of the page box a figure page is drawn at, after fitting: a page at "68% shrink"
  prints at 68% of the height the page box allows. The prototype's floor for accepting a page is
  `MIN_PAGE_SHRINK = 0.65`; Change B inherits that problem (Q1).
- **the stored corpus** — `outputs/*/process_diagram_N.svg` (21 deliverable directories, 30 source SVGs) plus
  `scratch/arms/*/outputs/*/process_diagram_N.svg` (8 source SVGs): 38 sources, 22 of them banded. Band-fragment
  files (`process_diagram_1_band_2.svg`) and prototype re-renders under `scratch_e2e/` are counted separately
  and named where used; nothing in this list is in git (`.gitignore:8`), so the counts are reproducible only on
  this working tree, which is why WP1 commits fixtures.
- **the figure cap for Change B** — the prototype's `SPLIT_FIGURE_CAP_PT` = 636pt = the 664pt page box less a
  28pt allowance for the annotation lines D3 puts in the flow. It is a prototype constant, not a shipped one.
- **nominal break** — the row a band boundary would take if the diagram were cut into equal bands
  (`band × height / bands`, `src/ba_agent/artifacts/typst.py:798-803`). D1b ranks around it.
- **search window vs scoring window** — two different windows. The picker's *search* window is the half-band
  span it will move a cut inside (`src/ba_agent/artifacts/typst.py:802`, half a band height in rows);
  `_window_weight`'s *scoring* window is the ±`CUT_WINDOW_SPAN` (2) rows whose **worst** weight counts for one
  candidate row (`src/ba_agent/artifacts/typst.py:724-731`) — the same number QA reports at a cut.
- **dead row** — a scan row inside a band's cut span that no drawn element covers. Today a band keeps its whole
  cut span, dead rows included (`src/ba_agent/artifacts/typst.py:818-823`).
- **label block box** — one box spanning every row of a wrapped label (all rows of one `<text>`), weight 3.
  Distinct from the per-row box; without it a cut between two rows of one label scores 0.
- **golden cut manifest** — `tests/fixtures/diagrams/cuts.json`: per committed fixture, `bands`, `cut_rows`,
  `label_rows` and `label_blocks` extents, reviewed against the rendered page once at commit time and the only
  yardstick the regression tests use (WP1 step 7).
- **balance metric** — `sum(|band_pt − nominal_band_pt|)` over a diagram's bands; D1b's benefit stated as a
  number the tests can check (321 → 269 on the oracle, 271 → 112 on 11-27-D, measured points).
- **the reference sessions** — `ba-20261130-203440-1f8f3c` ("11-30-oracle", artifacts in
  `scratch_e2e/e2e_oracle_20261130/`), `ba-20261127-184925-8978b1` ("11-27-D",
  `scratch/arms/D/`), `ba-20261127-064608-690046` ("11-27-D2", `scratch/arms/D2/`). "11-27-D2" is a different
  session from "11-27-D", not a variant of it.

## The problem, measured

A flowchart taller than the page box (664pt at the 469pt content width, `src/ba_agent/artifacts/typst.py:35-38`)
is sliced into horizontal bands and each band becomes one `#figure` (`src/ba_agent/artifacts/typst.py:841-843`).
Banding is the right mechanism. The slice positions, the band geometry and the page assembly are all wrong in
ways the existing metrics score as clean — and nothing in the assembly or QA pins the assumption the reader
depends on, that one band occupies one page: the emitted figures carry no page control of their own, and the
27 stored QA files keep `pages` and `diagram_bands` side by side without ever comparing them. Four defects. Defects 2-4 reproduce on the stored corpus (`outputs/*/process_diagram_N.svg` and `scratch/arms/*/outputs/*/process_diagram_N.svg`);
defect 1 reproduces only on SVGs rendered by the current config, which live in a gitignored session database
and in the prototype's re-renders — see the caveat under defect 1.

1. **The cut picker cannot see wrapped label rows, so it cuts through them.** `_shape_bboxes` reads a
   `text`/`tspan` box from its numeric `y` and `font-size` (`src/ba_agent/artifacts/typst.py:646-653`,
   via `_attribute_number` at `src/ba_agent/artifacts/typst.py:578-580`). Mermaid 11 writes label rows as
   `<tspan y="1.1em" dy="1.1em">`, so a row's offset parses as 1.1 *user units* rather than 1.1 × font
   size and lands a unit from the node origin, not where it draws. On the live session
   `ba-20261130-203440-1f8f3c` the shipped picker's cut at y=1370 sits inside a label row (1359–1373) while
   `cut_ink` reports 1, the score a cut through a connector stroke gets. The scan is not simply blind — it is
   misplaced: on that diagram it emits 165 text boxes, each ~1.1 units tall and parked next to a node origin
   where nothing paints, where the unit-aware scan emits 80 boxes at the rows the reader sees (266 boxes in
   total against 181). A second live diagram shows the same defect cutting a label **between two of its rows**
   (`docs/baseline/15-diagram-pagination-evidence.md` §2): the wrapped label hangs below its node's shape box,
   so no shape or row box straddles the cut and the score is clean while the page is not.
   Across the stored corpus, 22 of 38 sources band (47 cuts), and the product's own `cut_ink` scores the worst
   cut at ≥3 on 7 of those 22 (3, 3, 3, 3, 5, 7, 8, 9 — eight scored lines, seven diagrams). QA's gate warns only
   above 6 (`src/ba_agent/artifacts/qa.py:352`): 3 of the 7 clear it and 4 do not. The number was recorded all
   along — 27 stored `pdf_qa.json` files (21 under `outputs/`, 6 under `scratch/arms/`), every one carrying
   `band_cut_weight`, 17 non-zero, 5 at ≥3 (9, 5, 3, 3, 3, and only the 9 above the warn threshold) — and all
   five still report `"ok": true`, because a band-cut warning is
   not a hard failure (`src/ba_agent/artifacts/qa.py:371-379`). It was never chased, partly because the field is
   one number per deliverable with no figure, page or element attached to it, so it cannot be attributed.
   **Corpus caveat, measured by `scratch_e2e/diagram_split/corpus_definition.py`:** the wrapped-flowchart form
   of the bug — `em` offsets on `<tspan>` rows — has **no persisted instance**: 0 of the 38 stored sources carry
   it, because those artifacts predate the vector-label fix (CR-01 in
   `docs/baseline/12-egm-code-review-report.md:72`); 20 of 38 label entirely through `<foreignObject>` XHTML
   that Typst does not draw, and only 2 of the 22 banded sources contain a `<text>` element at all. The unit
   misparse itself **is** persisted in another form: 18 of 38 sources (367 rows) carry `em` offsets on `<text>`
   — sequence-diagram `messageText`/`noteText` with `dy="1em"` — and 2 of those are banded. Two consequences
   this document now owns: D1 will move cut rows on stored sequence diagrams, which needs its own test rather
   than a scope exclusion; and the wrapped-label class can only be regression-tested on the *current* config's
   output, whose only copies are a gitignored SQLite session blob and the prototype's re-renders — which is why
   WP1 checks fixtures in.
2. **Bands keep the parent's width and their full cut span, dead rows included**
   (`src/ba_agent/artifacts/typst.py:818-823`). The cut is snapped to a quiet row, which leaves slack inside
   the band; the slack sits on one side, so a page whose image box is perfectly centred reads off-centre,
   and the width fit is computed from the dead span instead of the drawn one. Trimming the box to the drawn
   extent removed 9% dead width on the worst band and 5–7% on the sequence pages, and let those pages be
   re-fitted 5–8% larger.
3. **The reader gets no pagination semantics.** Captions read "(part 2 of 3)"
   (`src/ba_agent/artifacts/typst.py:829`) and `figures_to_typst` (`src/ba_agent/artifacts/typst.py:837-845`)
   places nothing at the slice: no "Continue on Page k+1", no "From Page k", and no stub showing *where* the
   flow left off. A banded diagram therefore reads as unrelated partial diagrams — three of them on the
   11-27-D flowchart.
4. **The QA gate cannot see any of this.** `band_cut_weight` (`src/ba_agent/artifacts/qa.py:287-292`)
   re-runs the same bander and scores the same blind profile, so the gate agrees with the picker and both
   disagree with the rendered page. QA counts PDF pages and fails on zero
   (`src/ba_agent/artifacts/qa.py:277-278`, `src/ba_agent/artifacts/qa.py:379`), but never checks the count
   against the number of figure pages it emitted, and never reports the shrink it applied.

Measured before/after for the prototype (same three sessions, same fonts, same vendored Typst at
`vendor/typst/typst-x86_64-pc-windows-msvc/typst.exe`): 8 PDF pages for 4 figure pages, with a literal
`{`/`}` on every page → 4 pages and no stray glyphs; the figure box is centred within 0–2pt of the column centre
on 9 of the 12 figure pages, +7pt on one 11-27-D2 band and +13/+14pt on the two widest 11-27-D bands — there
Mermaid's own internal layout is lopsided, not the box.
Centring is measured from the placed image's own matrix in the PDF, not from the page's whole ink bbox — the
caption and the From/Continue lines are wider than the figure, and the same page measured −45pt off-centre by
page ink and −2pt by matrix. The 11-30-oracle flowchart went 4 pages → 3 pages at 68–78% shrink with the flow
carried by connector nodes (that part is Change B). The rendered pages are in
`docs/baseline/assets/15-diagram-pagination/contact_split_11-30.png` (split) and
`docs/baseline/assets/15-diagram-pagination/contact_bands_11-27-D.png` (band fallback). Defects 2 and 3, and the
blank-page/stray-brace traps, were found by looking at pages; defects 1 and 4 by enumerating what each cut
straddles against the shipped score. The prototype lives in ignored directories
(`.gitignore:44`), so no number in this document is reproducible from a clean checkout — the change has to carry
its own fixtures and harness (WP1 step 5, "Evidence that must be committed").

## Decisions

**D0 — Split the work in two; only Change A is this change.**

- **Change A — band cuts, band geometry, page assembly, QA** (this design): deterministic fixes. No Mermaid
  render is added anywhere.
- **Change B — source-level splitting with off-page connectors** (named follow-up, not specified here): it
  would put `mmdc` into paths that today never call it (`src/ba_agent/artifacts/qa.py:287-292`,
  `src/ba_agent/artifacts/reportlab_pdf.py:251`), and its measured payoff on the reference set is one saved
  page on one of three diagrams, so it needs its own caching, determinism and HTML-parity answers first.

**D1 — Fix the geometry scan; do not bolt a shape check on top.**
`_shape_bboxes` resolves the units SVG allows for `y`/`dy` (`em` multiplied by the effective `font-size` — own
`font-size` attribute, else its own `style`, else the shipped 14.0 default — `px`/bare as today) and
accumulates successive `dy` rows inside one `<text>`, tracking the parent `<text>`'s own `y`, so a wrapped
label contributes the rows it actually paints **and** one box spanning the whole wrapped label. The block box
is not decoration: measured on the 11-27-D diagram, a cut 0.8 units above a row and 90 units inside the label
scores 0 straddlers under a row-only model (`docs/baseline/15-diagram-pagination-evidence.md` §2). Replace the
scan's text branch; do not supplement it. Rejected: a separate shape validator layered over the existing
metric — QA would still report the old metric, still wrong, and the two would disagree in `pdf_qa.json`.
Blast radius measured: patching `_shape_bboxes` this way leaves `tests/test_pdf_export.py` and
`tests/test_svg_geometry.py` green (46 tests, unmodified), because no current test contains a wrapped Mermaid
label — the test gap is why this shipped.

Measured acceptance for D1 alone. The repaired scan is swapped into the product module and the cuts are then
produced by shipped code — `prepare_diagrams` and the shipped picker ranking — over the live artifacts
(`scratch_e2e/diagram_split/shape_fix_repro.py`):

| diagram | shipped cuts → repaired-scan cuts | label rows sliced | band heights | worst cut score |
|---|---|---|---|---|
| 11-30-oracle d1 (503×2403) | `[693, 1370, 1802]` → `[693, 1374, 1802]` | 1 → 0 | 646/635/400/560 pt | 1 → 1 |
| 11-27-D d1 (1034×3282, re-rendered) | `[1094, 1953]` → `[1157, 1953]` | 0 → 0 (the row model sees neither) | 496/389/603 → 525/361/603 pt | 1 → **6** |

Two numbers in earlier drafts of this document — `[711, 1394, 1802]` with "2 → 0" and `[1176, 1953]` with
"1 → 0" — were produced by a helper that *added* label boxes on top of the blind profile at one hardcoded
14px. They are superseded; the difference is not cosmetic, since the cut at 693 was never slicing anything and
the count of sliced labels was double. A second, independent re-derivation during review — same repaired scan, **shipped** picker ranking, no block
box — landed on 1160 for a cut near 1150, where the table above, with the block box, gives 1150 under the D1b
ranking and 1374 under the shipped ranking. Two honest
prototypes of the same specified rule disagree by one scan row, which is the argument for pinning acceptance
on the properties (no straddling row, no straddling block, band count, ≤664pt) plus a committed fixture and
cut manifest, not on numbers carried by hand between documents. What the corrected measurement also adds is
the last column: repairing the scan raises that diagram's worst cut score from 1 to 6 — the same cut set,
scored honestly — which is why D6's threshold has to land with D1 rather than after it.

Cut rows are **SVG user units** — the diagram's own viewBox coordinates (so 2403 for the oracle diagram, whose
page box is 664 **points** after fitting to the 469pt width). Band heights in the last column are rendered
points, measured on the produced PDF pages, not user units scaled by hand.

**D1b — Rank cuts near the nominal break, not globally quietest.** The shipped key is
`(_window_weight, |row − centre|)` (`src/ba_agent/artifacts/typst.py:809-811`): the quietest row anywhere in a
half-band window wins, which after D1 leaves lopsided bands — one band printed at 361pt of the 664pt page box
(54%) next to a neighbour at 603pt (91%).
Choosing the row nearest the nominal break among those within +1 of the window's minimum weight keeps zero
sliced labels with balanced bands: cuts `[693, 1150, 1802]` (646/426/609/560 pt) on the 11-30-oracle flowchart
and `[1157, 2311]` (525/523/440 pt) on the 11-27-D flowchart, measured the same way as the D1 table. Its
cleanliness cost is measured too and is nil: the worst cut score under this ranking is 1 on the oracle (same as
the shipped ranking with the same scan) and 6 on 11-27-D (same again). D1b buys page balance, not cleaner cuts,
and it stays a separate commit because a reviewer should be able to read the scan fix alone.
Separate commit, so the scan fix can be read on its own.

**D2 — Band the SVG; do not re-render from the Mermaid source in this change.**
Banding stays the only paging mechanism in Change A. Change B will try the source-level split first and fall
back here; this change makes the fallback safe and reports which mechanism produced each figure page (a `mode`
per page), so B has somewhere to land. The prototype's split numbers are recorded here because B needs them:
11 of 19 and 7 of 11 candidate cut points clean on the 11-30-oracle and 11-27-D2 flowcharts, 5 of 25 on the
11-27-D flowchart. The 11-27-D split still failed past node 'G': a candidate page has to be clean **and** fit
the 636pt figure cap at ≥65% of the diagram's scale, and no clean page after 'G' satisfied both
(`docs/baseline/15-diagram-pagination-evidence.md` §6). The prototype reports the node where the packer gave up
and not the constraint that rejected the page, which is the first thing a source-level split has to record.
Sequence-diagram *paging* stays out of scope (D8) — the geometry decisions below apply to sequence figures like
any other banded figure.

**D3 — Carry the flow across the break with annotations, in the caption and in the margin.**
Captions become "<title> — page k of n", and the figure *number* must stay one number for the whole diagram:
Typst numbers each `#figure` placement, so three band pages today read "Figure 1 … part 1 of 3", "Figure 2 …
part 2 of 3" — three separate figures, which is exactly the defect. The shipped caption already says "part k of
n"; what it lacks is that identity plus the margin lines. So each figure page except the first gets a left line
"From Page k" and each page except the last a right line "Continue on Page k+1". The `k` in those lines is the
**absolute PDF page**, not the figure-relative index the bander knows: the assembly labels each figure page in
Typst (`<d1-p2>`) and writes the line as `From Page #counter(page).at(<d1-p1>)` /
`Continue on Page #counter(page).at(<d1-p3>)`, which Typst resolves across its two passes. A figure-relative
number would send the reader to the wrong page the moment a diagram starts mid-document. Connector *nodes* drawn inside
the picture — the prototype names them `B1`, `B2` after the node they stand for — are Change B's job: with SVG banding there is no node to attach a stub to, and inventing
one in the band's margin gives the reader a mark that leads nowhere.

In Change B the connector nodes come from re-rendering the sub-diagram, and their edges are testable from the
generated source rather than from pixels: for the 11-30-oracle flowchart, page 1 ends with `E --> B1` (the
connector has one edge, incoming) and page 2 opens with `B1 --> H` (one edge, outgoing). A vision read of the
same sheet disagreed about that (it saw B1 as a pass-through), which is why the assertion belongs on the
Mermaid source and the rendered geometry, not on a picture.

**D4 — Trim each band's box to its drawn extent, and never trim the last band's bottom.**
X-trim always; Y-trim inside a band only. The reason it must be a rule and not an optimisation: the trim is
only as good as the scan, and the scan is not complete. On the 11-27-D flowchart the shipped shape scan reads
the lowest box correctly (3191.0–3278.2 of a declared 3282.2), but the prototype's band writer read that
band's own bottom as 3203 — and Mermaid's `look=neo` drop shadows are painted outside the shape boxes
altogether. Trimming to the pass rather than to the picture sliced the lowest box's border; the vision pass
caught it, the geometry did not. So: trim X to the drawn x-extent plus a margin (the prototype measures the
margin as 8 SVG user units, `BAND_PAD_USER` — tune it in the change, it is a breathing-space constant, not a
measurement), trim Y only between cuts, leave the last band's bottom alone, and cap the re-fit upscale at 1.5×
the untrimmed fit — `1 / MIN_PAGE_SHRINK`, WP2 step 13 — which is where the shrink floor of Q1 bites.

**D5 — One centred figure per figure page; annotations in the text flow.**
`#align(center)[#figure(image(…), caption: […])]` between two `#v(1fr)` lines, with the From/Continue lines
as ordinary text. Rejected after measurement: `#place(...)` (lifts the figure out of the flow, so a tall
figure overlaps its annotations) and `#block(width: 100%, height: 100%) { … }` (prints the braces as text, and when the block is followed by `#pagebreak()` inserts a blank page before
every figure, which is how 4 figure pages became 8 PDF pages).

**D6 — Make QA report what it can and cannot see, at a threshold that matches the weights.**
Deterministic, no new dependencies:
- warn when a cut's window weight is ≥3 (a box or a label) instead of `> 6`
  (`src/ba_agent/artifacts/qa.py:352`). Of the 7 of 22 diagrams whose worst cut the shipped scan already
  scores as a box or label cut, 3 clear the old threshold (scores 9, 8, 7) and 4 stay silent (5, 3, 3, 3); of
  the 5 stored `pdf_qa.json` files with a weight ≥3 (9, 5, 3, 3, 3), 4 produced no warning at all;
- record per cut: figure, page, cut row, the ids and weights of the elements the scan saw straddling it, **and
  a coverage line** — label rows parsed versus label rows present in the SVG. A blind spot then appears in
  `pdf_qa.json` as an illustrative `label rows scanned 42/71` instead of being invisible;
- check the page structure with the absolute numbers D3 already resolves. QA reads the PDF page by page
  (`src/ba_agent/artifacts/qa.py:55-61` joins the pages into one string today, so this needs the per-page text),
  and asserts that on every page carrying a "<title> — page k of n" caption, the "From Page j" line cites
  j = that page's own number − 1 and the "Continue on Page m" line cites m = its own number + 1. This is
  falsifiable: if Typst splits a figure page, the caption and the cited numbers drift apart. Two mechanisms that
  look easier do not work. Counting "page k of n" occurrences in the joined text counts the page footer too — the
  shipped template prints "page N of M" on every page from the second (`src/ba_agent/artifacts/typst.py:71-75`)
  — and comparing a caption count against `diagram_bands` is self-consistency, since captions and band files
  come from the same loop over bands (`src/ba_agent/artifacts/typst.py:818-829`) that QA re-runs
  (`src/ba_agent/artifacts/qa.py:287-292`). Today QA counts pages only against zero.
- the threshold is not cosmetic. On the 11-27-D diagram the repaired scan scores its worst cut at **6** where
  the shipped scan recorded 1, and `src/ba_agent/artifacts/qa.py:352` warns only above 6 — so a scan fix alone
  would still ship that cut silently.

Not promised here: a pixel check inside `audit_pdf`. Rasterising the finished PDF and measuring the placed
image box is how the prototype found these defects (`scratch_e2e/diagram_split/page_ink_audit.py`), and that
stays a verification harness for the change rather than a shipped gate — pypdfium2 is deliberately not a
project dependency, and a scan-independent gate belongs with the acceptance run of whichever change next
alters what lands on the page.

**D7 — Out of scope for this change: stale-artifact repair.**
20 of 38 stored sources carry `<foreignObject>` labels, but they are the pre-CR-01 legacy described under
defect 1 and QA already treats
them as a hard failure (`src/ba_agent/artifacts/qa.py:316-318`, `src/ba_agent/artifacts/qa.py:371-379`), so
re-rendering them at deliverable time is not what hurts a current run. The live gap is the render path that
never goes through `VECTOR_MERMAID_CONFIG` at all — the kroki endpoint at
`src/ba_agent/mermaid_utils.py:480-507` — recorded for Change B rather than folded in here.

**D8 — Out of scope for this change.**
Source-level splitting and in-picture connector nodes (Change B); **re-cutting sequence diagrams** — the
reference pages show a footer participant box with its bottom border missing and message labels crossing
lifelines (`docs/baseline/15-diagram-pagination-evidence.md` §7, with the page images), which is a layout
problem the bander cannot solve (the bander's paging stays as it is for sequence diagrams, and WP2's geometry fixes do
apply to every figure it bands, sequence included, because banding is mechanism, not diagram type); HTML
deliverable parity for the new page semantics (§ "Open questions" Q2); the ReportLab fallback's own paging
beyond what the shared bander gives it (`src/ba_agent/artifacts/reportlab_pdf.py:238-267`).

**D9 — an extra band is cheaper than a sliced node, and a snapped row is cheaper still (as built).**
The plan's widened-window packing (`_pack_band_cuts`) plus a snap (`_snap_off_boxes`) settled the band count
question with measurements rather than with the plan's formula. On the committed `tall_flowchart` fixture the
nominal 5 bands need only a snap: the DP chose row 417, whose profile window scores 2, while the node box
`basic label-container#3` runs to y=744.8 and the cut sits at 744.4 — the row grid hides a four-tenths-unit
slice. Snapping to the next clean row costs nothing. Where no snapping is possible inside the band-height
bounds, the packer is allowed up to `MAX_EXTRA_BANDS = 2` extra bands: measured on that fixture, 5 and 6 bands
each still crossed one node box before the snap existed, and 7 crossed none. The ceiling exists so a pathological
diagram cannot buy pages forever; it falls back to the fewest crossings at the smaller count.
Charging the annotation budget (D6) to the band *count* instead of to the *fit* was tried and rejected: it pushed
`tall_flowchart` from 5 to 6 bands and the §-fixture page from 3 to 4. The cap `SPLIT_FIGURE_CAP_PT` therefore
applies to the drawn fit (`widths[]`), while `max_band_rows` and the count stay on `MAX_DIAGRAM_HEIGHT_PT`.

**D10 — QA gates on what a slice passes through, not on ink near it (as built).**
`band_cut_weight` is now `straddling_weight(svg, cuts)` — the worst weight among elements the cut actually
crosses — while the picker keeps optimising the nearby-ink window, because proximity ranks candidate rows well
when choosing and misfires as a gate: measured over the 38 stored sources re-banded with shipped code, **13**
diagrams reach nearby-ink 3 or more but only **1** has a cut through a node. The old number warned on bands the
pixel review shows whole. Both records are written: the per-cut record carries the straddler ids and weights,
the per-page record carries `mode`, `shrink_pct` and the band's box in points.

**D11 — the Typst cite needs `context`, `.first()` and an unbreakable block (as built).**
`counter(page).at(<label>)` is rejected outside a context expression ("can only be used when context is known"),
returns the per-level page array — printed raw as `(2,)` — until `.first()`, and a `#block[…]` holding the
figure and its cites is breakable by default, which left `From Page 4` stranded at the bottom of the sheet
before its figure. `#block(breakable: false)` is what makes a figure page move as one unit; QA's citation
arithmetic caught it (WP3 step 23 doing its job on the first run).

## Detailed Implementation Plan

One pull request, three commits, in this order. Each commit's tests pass on its own, and each work package's
acceptance below depends only on that package and the ones before it. Step numbers are continuous; one action
per step.

### WP1 — the scan sees label rows and label blocks (with the QA threshold that makes the fix visible)

1. `_shape_bboxes`' `text`/`tspan` branch (`src/ba_agent/artifacts/typst.py:646-653`) resolves units through
   one new helper placed next to `_attribute_number` (`src/ba_agent/artifacts/typst.py:578-581`): `em` × the
   effective `font-size` (own attribute → own `style` → enclosing `<text>` → the shipped 14.0 default), `px` and
   bare as today, and `dy` accumulated across the `tspan` rows of one `<text>` against that element's own `y`.
   The transform stack is unchanged and no other tag changes behaviour (measured: 0 of the 38 stored plus 12
   re-rendered SVGs put a `%` on a shape's `width`/`height`/`x`/`y`).
2. One extra box per **wrapped** label (a `<text>` with two or more rows), weight 3, spanning the first row's
   top to the last row's bottom. A single-row `<text>` emits no extra box: `tests/test_svg_geometry.py:76`
   (`len(boxes) == 5`) stays green and a new assertion pins that.
3. Give the scan element identity: a dataclass `ElementBox(y_min, y_max, weight, id)` and
   `element_boxes(svg)` as the source of truth, where `id` is the element's `id` attribute, else its `class`
   plus an ordinal, else the tag name; `_shape_bboxes` stays as a projection of it so today's consumers
   (`_ink_profile` at `src/ba_agent/artifacts/typst.py:660-679`, `cut_ink` at
   `src/ba_agent/artifacts/typst.py:734-757`, QA's `band_cut_weight` at `src/ba_agent/artifacts/qa.py:287-292`,
   and the geometry tests) keep their signature.
4. Same commit: `src/ba_agent/artifacts/qa.py:352` warns at `>= 3` instead of `> 6`. A scan fix without this
   line ships the repaired score silently — the repaired 11-27-D cut scores 6 and the old threshold is silent at
   6. Two currently-green assertions change state here and are updated in this commit, not left to a later one:
   `tests/test_pdf_export.py:202` and `tests/test_pdf_export.py:372` (`assert not report["warnings"]`) — each
   asserts the named warning instead when its fixture's worst cut reaches 3.
5. New tests in `tests/test_svg_geometry.py`: two `dy="1.1em"` rows produce boxes at their drawn positions plus
   one block box spanning both; a `font-size` on the parent `<text>` is inherited; a
   `style="font-size: 16px"` is read; and a stored sequence-diagram `<text class="messageText" dy="1em">` case —
   the persisted form of the same misparse (18 of the 38 stored sources, `corpus_definition.py`).
6. Fixtures, named: a new `tests/fixtures/diagrams/` (diagram fixtures are inline strings in
   `tests/test_pdf_export.py` today) holding `oracle_d1.svg` + `oracle_d1.mmd`
   (from `ba-20261130-203440-1f8f3c` diagram 1), `d_rerender.svg` + `d_rerender.mmd` (the 11-27-D flowchart
   re-rendered under the current config) and `stored_sequence.svg` (a stored sequence diagram carrying
   `dy="1em"` message labels, `outputs/ba-20261123-194920-99cb29/process_diagram_2.svg`).
7. The golden cut manifest, `tests/fixtures/diagrams/cuts.json`, one entry per fixture: `fixture`, `bands`,
   `cut_rows`, `label_rows` (row extents), `label_blocks` (block extents). The rows and extents are generated
   once by the WP1 run and **reviewed against the rendered fixture page before commit** — a pixel read, the only
   independent yardstick available — and the test then asserts two things: the picker's cut rows equal
   `cut_rows`, and no extent in `label_rows`/`label_blocks` straddles a `cut_rows` entry. The assertion never
   grades the same scan that produced the cuts.

Acceptance (WP1 alone, on the committed fixtures): every chosen cut clears every manifest label row and label
block; band counts are unchanged from the shipped behaviour; the QA payload for a banded fixture carries a
warning where the worst cut reaches 3.

### WP2 — rank cuts near the break, rewrite the band box, re-fit the width

8. The picker loop in `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:796-814`) replaces its sort key with
   `(max(0, _window_weight(profile, row) - window_min), abs(row - nominal_row))`, computed over the same search
   window, where `window_min` is the minimum `_window_weight` in that window (computed first) and
   `nominal_row` is the band's nominal break row. Ties take the lower row (D1b).
9. `tests/test_pdf_export.py:217-243` asserts `achieved == best_possible` (line 238) against the shipped
   ranking. Measured, it survives step 8 unchanged — on both picker fixtures (`tests/test_pdf_export.py:205-216`
   and `:217-243`) the step-8 key picks the same rows as the shipped key, 1200 and 822, with the same
   `cut_ink` (0 and 3); probe `scratch_e2e/diagram_split/picker_rule_probe.py`. Keep that assertion, and add the
   balance assertion D1b's benefit needs: `sum(|band_pt − nominal_band_pt|)` over the bands must not increase
   (measured on the live diagrams: 321 → 269 on the oracle, 271 → 112 on 11-27-D).
10. `prepare_diagrams` calls `element_boxes(svg)` once per banded SVG and passes that list down to the band
    writer; today it only asks for the profile (`src/ba_agent/artifacts/typst.py:794`), so this threading is a
    stated decision, not an accident.
11. `_crop_svg` (`src/ba_agent/artifacts/typst.py:682-707`) gains the horizontal axis:
    `_crop_svg(svg, y0, y1, x0, x1)`. The band loop (`src/ba_agent/artifacts/typst.py:816-823`) computes
    `x0`/`x1` from the element list — the min/max x-extent of the elements whose y-range overlaps the band,
    widened by `BAND_PAD_USER = 8.0` SVG user units, defined next to `CUT_WINDOW_SPAN`
    (`src/ba_agent/artifacts/typst.py:724-726`) and clamped to the declared viewBox — and keeps `y0`/`y1` as the
    cut span. `widths[]` is then computed from the rewritten box, not from the nominal span (D4).
12. The last band's bottom is never Y-trimmed, with the reason in the code comment (`docs/baseline/15-diagram-pagination-evidence.md`
    §4: the extent pass under-reads the lowest box because `look=neo` shadows hang past it) and the fixture in
    step 15 covering it.
13. Cap the re-fit: `widths[] ≤ 100%`, and no band may be drawn larger than `1 / MIN_PAGE_SHRINK` ≈ 1.54× the
    size its untrimmed span would have been drawn at. `MIN_PAGE_SHRINK = 0.65` becomes a named constant in
    `src/ba_agent/artifacts/typst.py`. Q1 questions that **value**; it does not gate this step.
14. Grow, not only trim: where element extents exceed the declared viewBox, widen the box outward by the same
    pad — for bands (the helper in step 11) **and** for single figures, whose paths return the source SVG
    untouched (`src/ba_agent/artifacts/typst.py:779-782` and `src/ba_agent/artifacts/typst.py:787-789`). The
    measured trigger is negative dead width (−6% to −12%) and a sequence footer box missing its bottom border
    (`docs/baseline/15-diagram-pagination-evidence.md` §7, picture
    `docs/baseline/assets/15-diagram-pagination/sequence-page-11-30-oracle-pg4.png`). Acceptance is geometric on
    the committed `stored_sequence.svg`: the grown viewBox's bottom edge is at or below the lowest drawn box's
    bottom. Limit: it grows only to what the scan sees — shadows and `<use>` references stay clipped, and no QA
    check claims to catch that.
15. Tests: rewrite the tiling test (`tests/test_pdf_export.py:132-145`) so it asserts what is now true — the cut
    rows tile the source exactly, band boxes may be narrower or wider than their cut span, and every element the
    scan sees inside a span lies inside that band's box. Update the crop test
    (`tests/test_svg_geometry.py:123-136`) for the new signature. Add the hang-below fixture: a lowest box that
    extends past the scanned extent still renders whole.

Acceptance (WP2, on top of WP1): cut rows still tile exactly; every band box contains every scanned element in
its span; the step-9 balance metric does not increase; no band is drawn above the step-13 cap; the sequence
fixture's grown box contains its lowest box.

### WP3 — page semantics the reader can follow, and QA that reports what it saw

16. Captions are built where the figure records are built — `prepare_diagrams`
    (`src/ba_agent/artifacts/typst.py:824-833`), not `figures_to_typst`, which renders `figure.captions` at
    `src/ba_agent/artifacts/typst.py:843`: banded figures get "<title> — page k of n", single figures keep the
    bare title.
17. One figure number per diagram, decided: the template sets `#set figure(numbering: none)` — the diagram call
    site at `src/ba_agent/artifacts/typst.py:843` is the only `#figure` in the template, so nothing else depends
    on Typst's figure counter — and the caption carries the number itself: "Figure *i* — <title> — page k of n",
    where *i* is the diagram's index in the deliverable. Test: the pages of one banded diagram carry the same
    number and a second diagram carries a different one, asserted on the emitted Typst source offline and on
    extracted text in the live lane.
18. From/Continue lines in the text flow with absolute page numbers: each figure page is labelled
    `<diagram-i-page-k>` and the lines read `From Page #counter(page).at(<diagram-i-page-(k-1)>)` and
    `Continue on Page #counter(page).at(<diagram-i-page-(k+1)>)` (D3).
19. ReportLab fallback: `src/ba_agent/artifacts/reportlab_pdf.py:253-254` zips `files` and `captions` with
    `strict=True`, so the new caption string would print "page k of n" in a document with no page anchors.
    Decision: the fallback prints its own "<title> — part k of n" derived from the zip index and carries no
    From/Continue lines. Covered by `tests/test_pdf_export.py:648-678`.
20. `DiagramFigure.mode` (`src/ba_agent/artifacts/typst.py:710-721`) with values `"band"` and `"single"`, set at
    all three construction sites (`src/ba_agent/artifacts/typst.py:781`, `:789`, `:824-833` — the last two are
    the no-size and fits-one-page paths); Change B contributes its own value when it lands.
21. QA per-cut record: `{figure, page, cut_row, straddlers: [{id, weight}]}`, taken from `element_boxes`
    (step 3) at `src/ba_agent/artifacts/qa.py:287-292`.
22. QA per-page record: `{figure, page, mode, shrink_pct, box_pt: {x_min, y_min, x_max, y_max}}`, the box
    in points on the fitted page.
23. QA coverage and page arithmetic: the coverage line ships in the rows form — `label_rows_scanned` versus
    `label_rows_present` — with `<use>` recorded as a named blind spot (Q3 asks whether to broaden it later).
    `_extract_text` (`src/ba_agent/artifacts/qa.py:55-61`) gains a per-page variant that keeps the joined-string
    callers working, and QA asserts that on every captioned figure page the "From Page j" line cites the page's
    own number minus one and "Continue on Page m" its own number plus one.
24. Tests: update `tests/test_pdf_export.py:292-304` for the threshold (moved in WP1 step 4) and the payload
    schema of steps 21-23; add the offline assertion that the emitted Typst source carries the labels and
    `counter(page).at(...)` calls; add a no-stray-braces text test and a per-figure-page caption/annotation
    presence test. The citation arithmetic itself needs a rendered PDF, so its assertion runs in the
    live-marked lane, not the offline one.

Acceptance (WP3, on top of WP1+WP2): a banded diagram renders as one figure number across its pages with
correct absolute From/Continue numbers; the citation arithmetic fails if a figure page doubles; the fallback
caption stays truthful; `pdf_qa.json` carries the per-cut and per-page records named above.

### Sequencing and rollback

One pull request, three commits, in the order above; each commit green on its own. WP1 must ship with the QA
threshold (step 4): the repaired scan scores a real bad cut at 6 and the old `> 6` gate is silent. Revert in
reverse order — reverting WP1 alone while keeping WP2/WP3 is not a clean state: WP2 trims with WP1's element
list, and the golden manifest's `cut_rows` stop matching the shipped picker, which fails the manifest test
loudly rather than silently. No config flag: the paging mechanism does not change and no path gains a renderer it
does not already call.

### Evidence that must be committed with the change

The corpus behind defect 1 lives in ignored directories, so the change carries its own: the three fixtures named
in step 6, the golden cut manifest of step 7, and the before/after figure pages under
`docs/baseline/assets/` following the pattern of `docs/baseline/15-diagram-pagination-evidence.md`. Change B's
not-yet-created module (`src/ba_agent/artifacts/diagram_split.py`) is already allow-listed in
`docs/.link-check-allow`; this change only has to keep that line valid.

## Test surface touched

What happens to each named range, so no reviewer has to guess whether a test is being edited or protected:

| range | what it is | instruction |
|---|---|---|
| `tests/test_pdf_export.py:92-103` | tall SVG bands; line 101 asserts the `"part 1 of"` caption | edit with WP3 step 16 |
| `tests/test_pdf_export.py:132-145` | band tiling and one-page fit | rewrite with WP2 step 15 |
| `tests/test_pdf_export.py:191-202` | contents/outline, asserts no warnings at 202 | update with WP1 step 4 |
| `tests/test_pdf_export.py:205-216` | cuts land in whitespace (synthetic stacked boxes) | must stay green, do not edit |
| `tests/test_pdf_export.py:217-243` | picker optimises the scored window | keep the equality assertion (measured identical under step 8's key); add the balance assertion |
| `tests/test_pdf_export.py:244-257` | profile is geometry, not raster | must stay green, do not edit |
| `tests/test_pdf_export.py:292-304` | QA bad-cut gate threshold and payload | edit with WP1 step 4 and WP3 step 24 |
| `tests/test_pdf_export.py:346-374` | banded diagram compiles and passes QA (live lane) | update with WP1 step 4 and WP3 step 17 |
| `tests/test_pdf_export.py:648-678` | ReportLab fallback draws bands as vector | edit with WP3 step 19 |
| `tests/test_svg_geometry.py:30-136` | transform composition, element boxes, profile rows, crop (`:123-136`) | edit with WP1 steps 1-2 and WP2 step 11 |

Statics as usual: `ruff`, `ruff format --check`, `mypy src`, `scripts/doc_link_check.py` (this change edits
`docs/.link-check-allow`), and the offline pytest lane (`-m 'not live'` is already in `addopts`).

## Open questions

None of these gate the change; each is a follow-up input with the default this plan ships.

- **Q1 — shrink floor (default 0.65 shipped).** Should the value come from a legibility rule — effective label
  font size in points after shrink — rather than the eye? That decision belongs to Change B's fit rule as much
  as to this cap.
- **Q2 — HTML parity.** The HTML deliverable embeds the un-banded SVG (`src/ba_agent/artifacts/html.py:479-483`)
  and never paginates. Does a 3-page banded figure stay one scrolling figure there, or must the page annotations
  appear too?
- **Q3 — coverage line (default: the rows form).** Label rows parsed versus rows present is precise for this
  defect class; boxes scanned versus node+label elements is broader. Neither covers `<use>` references, for
  which the scan has no branch at all.
- **Q4 — for Change B.** Where does a source-level split run — at deliverable time (cost: N headless-browser
  launches per audit unless memoized by `code_sha256` + renderer version) or at diagram time (cost: it re-runs
  when the diagram is revised)? Either way it must not be re-run by `audit_pdf` or the ReportLab fallback.
