# Diagram pagination evidence — what the shipped bander does to real diagrams

Measured 2026-12-01 on this machine (`vendor/typst/typst-x86_64-pc-windows-msvc/typst.exe`, mmdc 12.2.0,
Mermaid 11). Every number below was produced by the scripts listed at the end, against artifacts that
already exist in the repo — no fixture was written to make a point. All scripts read `src/ba_agent` as
shipped; none of them modify product code.

## 1. The shipped bander is the common path, not the edge case

`prepare_diagrams` (`src/ba_agent/artifacts/typst.py:760`) bands any diagram taller than
`MAX_DIAGRAM_HEIGHT_PT` = 664pt at the 469pt content width (`src/ba_agent/artifacts/typst.py:35-38`).

The corpus this document counts is defined once, and re-derived by
`scratch_e2e/diagram_split/corpus_definition.py`: `outputs/*/process_diagram_N.svg` (21 deliverable
directories, 30 sources) plus `scratch/arms/*/outputs/*/process_diagram_N.svg` (8 sources). Band fragments
(`process_diagram_1_band_2.svg`), `_render*` copies and the `scratch_e2e/` re-renders are excluded here and
named where used. None of it is in git (`.gitignore:8`), so every count below is a property of this working
tree, not of a clean checkout.

| measure | value |
|---|---|
| stored source SVGs scanned | 38 |
| fit one page (not banded) | 16 |
| **banded onto several pages** | **22** (47 band cuts in total) |
| worst shipped cut score 0 (whitespace) | 3 of 22 |
| worst shipped cut score 1–2 (across a connector stroke) | 12 of 22 |
| **worst shipped cut score ≥3 (through a node box or label)** | **7 of 22** |
| stored sources whose labels are `<foreignObject>` (Typst drops them: boxes render empty) | 20 of 38 |
| stored sources with vector `<text>` labels | 18 of 38 |
| banded sources containing any `<text>` element | **2 of 22** |
| stored sources with `em` offsets on `<tspan>` rows (the wrapped-flowchart-label form) | **0 of 38** |
| stored sources with `em` offsets on `<text>` (sequence `messageText`/`noteText`, `dy="1em"`) | 18 of 38, 367 rows; 2 of them banded |
| stored SVGs with a `%` on a shape's `width`/`height`/`x`/`y` | 0 |

QA's number was recorded all along and never read. Across the stored deliverables
(`outputs/*/pdf_qa.json` — 21 files — and `scratch/arms/*/outputs/*/pdf_qa.json` — 6 more):

| `band_cut_weight` in a stored `pdf_qa.json` | sessions |
|---|---|
| key present | 27 (every stored file carries it) |
| non-zero | 17 |
| ≥3 (through a box or label) | 5 — weights 9 (`ba-20261124-051342-4b9832`), 5 (`ba-20261124-223458-449791`), 3 (`ba-20261123-194920-99cb29`, `ba-20261124-062828-4ecd92`, `ba-20261124-130147-cb396b`) |
| of those 5, weighted high enough to warn (>6) | 1 (the 9) |
| `pages` and `diagram_bands` both recorded and never compared | 27 of 27 |
| of those, `"ok": true` | 5 of 5 — a band-cut warning is not a hard failure (`src/ba_agent/artifacts/qa.py:371-379`) |

This also closes the loose end recorded as "`band_cut_weight` as a finding" in
`docs/baseline/13-post-leg-evaluation-brief.md`: the field exists, is populated, and is unattributable — one
number per deliverable with no figure, page or element attached, and a threshold above the weight that means
"through a box".

QA's band gate warns only above weight 6 (`src/ba_agent/artifacts/qa.py:352`), so the diagrams whose cut the
shipped scan scores 3-6 produce no warning at all, and even a warning would not have failed the deliverable.
The same 26 files record `pages` (18-105, the whole document) and `diagram_bands` (1-6, the figure pages the
bander emitted) side by side and never compare them, so the one number that could reveal a figure page that
doubled or vanished is stored and unused.

## 2. The cut picker cannot see wrapped label rows, and cuts them

`_shape_bboxes` reads a `text`/`tspan` element's box from its numeric `y` and `font-size` attributes
(`src/ba_agent/artifacts/typst.py:646-653`), and `_attribute_number` takes the leading number of the
attribute value (`src/ba_agent/artifacts/typst.py:578-580`). Mermaid 11 writes wrapped labels as
`<tspan class="text-outer-tspan row" y="1.1em" dy="1.1em">` — so each row's offset parses as **1.1 user
units** instead of 1.1 × the font size, and every row below the first is placed a unit from the node
origin instead of where it is drawn.

On the live session `ba-20261130-203440-1f8f3c` (labels as `<text>`, no `<foreignObject>`, 51 em-unit
tspan rows), the shipped bander produces, scored against the label rows a unit-aware scan puts where they
paint:

```
native=503x2403  pages=4  shipped cuts=[693, 1370, 1802]  cut_ink=1
label-row boxes: shipped scan=165 (mostly 1.1 units tall, next to node origins)  repaired scan=80
cut 1370: inside label row 1359 .. 1373   -- repaired scan moves this cut to 1374, which clears it
cut  693: no label row spans 693; the repaired scan leaves the cut where it is
cut 1802: clean
```

Earlier drafts of this document claimed two sliced labels here, including one at 693. That came from a
helper that added em-aware boxes on top of the blind profile at one hardcoded font size; the numbers it
produced are superseded by the ones above (see §3, "How these tables are measured"). The defect is real,
the count was not.

`cut_ink` reports 1 for the cut at 1370 — the score for crossing a connector stroke. The picker optimises
the same window QA scores (`src/ba_agent/artifacts/typst.py:724-731`), so the gate and the choice agree with
each other and disagree with the page.

The worse shape of the same failure is on a re-rendered copy of the 11-27-D flowchart (1034×3282 user units,
128 em-unit tspan rows). Its shipped cut at y=1094 has **no** straddler in either scan's row model, and the
page shows a label cut in half:

```
node shape (hexagon <polygon>): 743.8 .. 1080.2  weight 3  (both scans see it)
its wrapped label, 10 rows at 15.4 pitch: 1002.4 .. 1155.0
cut at 1094: 0.8 units above the row spanning 1094.8 .. 1108.8 -> inside the label, outside every box
```

The label hangs below the node's own shape box, so a model that weights only shapes and single rows scores
that cut as clean. A cut **between two rows of one wrapped label** is not the same event as a cut between
two labels: to the reader it splits a label. Adding one box per wrapped label (spanning all rows of one
`<text>`) makes it a weight-3 event, and the picker then moves that cut to 1157 — the first row clear of it.
That rule belongs in the scan fix, not on top of it.

## 3. Making the scan see labels is enough to move the cut, and it is cheap

### How these tables are measured

The scan under test is swapped inside the product module (`_shape_bboxes` monkeypatched), and the cuts are
then produced by the product's own bander — `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:760-834`)
and the shipped picker ranking at `src/ba_agent/artifacts/typst.py:796-814` — over the live session SVGs. The
replacement implements the specified semantics: `y`/`dy` resolved against the element's effective font-size
(own `font-size` attribute, else its own `style`, else the shipped 14.0 default), `dy` accumulated across
rows inside one `<text>`, the shipped text boxes **replaced** rather than supplemented, and one extra box
per wrapped label. Probe: `scratch_e2e/diagram_split/shape_fix_repro.py`. "Labels sliced" is judged against
the repaired scan's row boxes — the shipped scan's own text boxes cannot be the yardstick for a defect about
those boxes.

| picker rule | cuts on the live oracle diagram | label rows sliced | band heights |
|---|---|---|---|
| shipped rule (`src/ba_agent/artifacts/typst.py:809-811`), shipped scan | `[693, 1370, 1802]` | 1 | 646/631/403/560 pt |
| shipped rule, repaired scan | `[693, 1374, 1802]` | 0 | 646/635/400/560 pt |
| nearest-nominal ranking, repaired scan | `[693, 1150, 1802]` | 0 | 646/426/609/560 pt |

The same three rules on the re-rendered 11-27-D flowchart (1034×3282 user units, 128 em-unit tspan rows):

| picker rule | cuts | label rows sliced | band heights | worst cut score |
|---|---|---|---|---|
| shipped rule, shipped scan | `[1094, 1953]` | 0 (see §2: the label is cut between rows) | 496/389/603 pt | 1 |
| shipped rule, repaired scan | `[1157, 1953]` | 0 | 525/361/603 pt | **6** |
| nearest-nominal ranking, repaired scan | `[1157, 2311]` | 0 | 525/523/440 pt | 6 |

The middle row is the one to read: the same diagram's worst cut goes from a recorded score of 1 to 6 once
the scan can see where its labels actually paint — and QA's gate warns only above 6
(`src/ba_agent/artifacts/qa.py:352`), so the repaired score still passes. Cutting through a wrapped label is
invisible twice over.

The scan fix moves cuts out of labels; the ranking change is what evens the bands out (635pt next to 400pt
becomes 426/609 on the oracle, 361pt next to 603pt becomes 523/440 on 11-27-D). The earlier numbers in this
section (`[711, 1394, 1802]`, 663/637/381/560, `[1176, 1953]`, 533/352/603) came from
`scratch_e2e/diagram_split/freeze_check.py`, which adds a helper's label boxes on top of the blind profile at
a fixed 14px instead of replacing the scan's own text branch; they are kept in the git log and superseded
here.

Two different SVGs are called "the 11-27-D flowchart" in this document, and the difference matters: the file
stored on disk for that session (`scratch/arms/D/outputs/ba-20261127-184925-8978b1-render2/process_diagram_1.svg`)
is **1034×3660** with 70 `<foreignObject>` labels and no `<text>` at all — the legacy XHTML render, whose boxes
Typst paints empty — while every cut number above comes from the prototype's **re-render** of the stored Mermaid
`code` under the current config, which is 1034×3282 with em-unit `<text>` rows. The session's `state_json` entry
for that diagram carries an empty `svg` string, so the stored copy is only reachable on disk.
Cleanliness is also font-size sensitive: the label boxes here are computed at 14px, and at 16px one of them
swallows a cut row — a reason the shipped scan, which reads `font-size` from the SVG, should be the one doing
this arithmetic.

Band count is unchanged (4), every band stays inside the 664pt cap, and the fix is cheap: adding the em-aware
label boxes to `_shape_bboxes` changes nothing else in the band-count arithmetic, the crop or the width fit.

Blast radius, measured: with `_shape_bboxes` patched to also return the em-aware label boxes, the two
diagram test modules pass unmodified — **46 passed** (`tests/test_pdf_export.py`,
`tests/test_svg_geometry.py`). No test pins a cut row on a real Mermaid SVG; the fixtures that do exist
(`tests/test_pdf_export.py:205`, `tests/test_pdf_export.py:217`, `tests/test_pdf_export.py:244`) are
synthetic SVGs without wrapped labels, so they cannot catch this class.

## 4. Band geometry wastes the page it lands on

`prepare_diagrams` writes each band with the parent diagram's full width and the band's full cut span
(`src/ba_agent/artifacts/typst.py:818-823`), and sizes it from that cut span. The cut is snapped to a
quiet row, so a band usually carries dead rows at one or both ends; dead width on one side makes a
"centred" figure read off-centre. Trimming each band's `viewBox` to its own drawn extent, then re-fitting
the page width, measured on the last full run of the three sessions (`scratch_e2e/diagram_split/run6.log`):

| session | page | file | viewBox before → after | dead width removed | refit |
|---|---|---|---|---|---|
| 11-27-D | 1 | d1_band1.svg | already tight | 1% | — |
| 11-27-D | 2 | d1_band2.svg | already tight | 1% | — |
| 11-27-D | 3 | d1_band3.svg | 1034 → 945 | 9% | ×1.09 |
| 11-27-D2 | 4 (sequence) | d2.svg | 767 → 713 | 7% | ×1.08 |
| 11-30-oracle | 4 (sequence) | d2.svg | 971 → 926 | 5% | ×1.05 |

Two caveats only pixels showed. The split pages report *negative* dead width (−6% to −12%): their drawn
content runs slightly past the viewBox the sub-diagram was rendered into, so nothing is trimmable and some
ink already sits on the box edge. And an earlier run, before the vertical trim was folded into the pipeline,
recovered 4–12% on all three 11-27-D bands — trimming vertically changes where the slack sits, so the
recovered width is not stable across runs and the table above is the current one.

Vertical trim of the **last** band's bottom edge must not follow the scanned extent. The shipped shape scan
reads the lowest box on the 11-27-D diagram correctly (3191.0 .. 3278.2 of a declared 3282.2), but the band
writer's own extent pass reported that band's bottom as 3203, and Mermaid's `look=neo` drop shadows are drawn
outside the shape boxes entirely. Trimming the last band to the pass sliced that box's lower border — the
defect banding exists to avoid, reproduced by our own trim and caught only by the vision pass. Pixels caught it; the
geometry scan did not.

## 5. Page assembly: the metrics that lie

A hand-built figure page in Typst hit two traps that no fit metric reported:

- `#block(width: 100%, height: 100%) { … }` printed a literal `{` and `}` on the page (markup braces,
  not a code block) **and** put a blank page in front of every figure when followed by `#pagebreak()`:
  8 PDF pages for 4 figures.
- Measuring centring from the page's whole ink bbox is wrong, because the caption and the
  "From Page N" line are wider than the figure: the same page measured −45pt off-centre by page ink and
  −2pt by the placed image's own matrix.

With one centred `#align(center)[#figure(…)]` per page between two `#v(1fr)` lines: 4 pages for 4
figure-pages, no stray glyphs, horizontal centre drift ±0–7pt on every page except the two widest
11-27-D bands (+13/+14pt, where the figure's own layout is lopsided, not the box).

## 6. What the same diagram looks like split from its Mermaid source

The packer requires both conditions per page (`prototype_split.py:330-351` in the ignored scratch: a candidate
cut must be clean **and** the rendered page must fit the cap without shrinking below `MIN_PAGE_SHRINK = 0.65`,
`prototype_split.py:218,238-243`), and its failure message names only the node where it gave up — not which
constraint rejected the page. The split-path numbers above are counts of *clean* points, which is why the
refusal reads as a cleanliness problem when it is a packing one: whichever change ships a source-level split
must record the rejected constraint.

The prototype in `scratch_e2e/diagram_split/prototype_split.py` re-renders the diagram from its Mermaid
`code` (which the session stores: `state.diagrams[i]["code"]`) into per-page sub-diagrams joined by
off-page connector nodes, with "Continue on Page k+1" / "From Page k" annotations:

| session | diagram | pages shipped (banded) | prototype pages | note |
|---|---|---|---|---|
| 11-30-oracle | flowchart 503×2403 | 4 | 3 | clean cuts 11 of 19 cut points; shrink 68/67/78% |
| 11-27-D2 | flowchart 497×1514 | 3 | 3 | clean cuts 7 of 11; shrink 69% on one page |
| 11-27-D | flowchart 1034×3660 stored (re-rendered 1034×3282) | 3 | 3 (bands) | split refused at node 'G': 5 of 25 cut points were clean, and no clean page tried past 'G' fitted the 636pt figure cap at ≥65% of the diagram's scale |

Rendered pages: `docs/baseline/assets/15-diagram-pagination/split-after-11-30-oracle.pdf` (split pages 1-3
in `docs/baseline/assets/15-diagram-pagination/contact_split_11-30.png`) and
`docs/baseline/assets/15-diagram-pagination/bands-after-11-27-D.pdf` (band pages in
`docs/baseline/assets/15-diagram-pagination/contact_bands_11-27-D.png`).

A vision read of those pages found: labels legible at the applied shrink, nothing sliced at a page edge, and one
residual — the two widest band pages read slightly right of centre because Mermaid puts a long back-edge on one
side of the band.

On the connector arrow directions the two vision reads disagreed (one saw the page-1 `B1` hexagon as an exit
stub, the other as a pass-through with both an incoming and an outgoing edge). The generated Mermaid settles it:
`scratch_e2e/diagram_split/out/11-30-oracle/d1_p1.mmd` ends with `E --> B1` (one edge, into the connector) and
`d1_p2.mmd` opens with `B1 --> H` (one edge, out of it) and ends with `O --> B2`. The lesson for the design is
that connector semantics must be asserted on the source and the rendered geometry, not read off a page.

## 7. Sequence diagrams: a different clip, on a page that is not banded

Vision read of the current renders (not the earlier prototype pages):

| page | observation |
|---|---|
| `docs/baseline/assets/15-diagram-pagination/sequence-page-11-30-oracle-pg4.png` | caption reads "Figure 4: Monthly close integration sequence — page 1 of 1" — **one page, not banded** — yet the footer **BankCSV** box is missing its bottom border and rounded corners, while the Owner/App/SMTP footers are complete; the labels "Allocate and reconcile utilities" and "Match bank lines to invoices" cross the App lifeline and "Import bank statement CSV" crosses the SMTP lifeline |
| `docs/baseline/assets/15-diagram-pagination/sequence-page-11-27-D-pg4.png` | same class: a footer box on the diagram's own edge |

The clipped footer is not a banding artefact: it is the same thing §4 measured as **negative dead width**
(−6% to −12% on single/split pages) — the drawn extent exceeds the declared viewBox, so the renderer paints to
the edge of the declared box and cuts what hangs past it. A page trim that only ever *shrinks* a box cannot fix
that class; the box has to be allowed to grow to the drawn extent.

The label-crossing-lifeline behaviour is Mermaid's own message placement, not the deliverable's layout, and no
shipped metric sees it.

## 8. As built — what shipped, and what it measures now

Everything below is produced by shipped product code (`prepare_diagrams`, `element_boxes`,
`straddling_weight`) over the corpus defined in §3, plus the committed fixtures in
`tests/fixtures/diagrams/`. No probe geometry.

### The scan, on stored diagrams

| diagram | bands | cut rows (user units) | worst cut *through* an element | worst cut *near* an element | label rows | label blocks | boxes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ba-20261130-203440-1f8f3c` d1 (oracle) | 4 | 589, 1230, 1848 | 2 | 2 | 80 | 29 | 160 |
| `ba-20261130-203440-1f8f3c` d2 | 1 | — | 0 | 0 | 15 | 0 | 34 |
| `ba-20261127-184925-8978b1` d1 | 3 | 897, 1994 | 1 | 3 | 163 | 35 | 260 |
| `ba-20261127-064608-690046` d1 | 3 | 491, 1047 | 1 | 2 | 0 | 0 | 23 |
| `ba-20261127-064608-690046` d2 | 1 | — | 0 | 0 | 17 | 0 | 40 |

Across all 38 stored sources (22 of them banded): **1** diagram has a band cut that passes through a node box
or label, while **13** would be flagged by the nearby-ink score the picker uses to rank rows. That gap is why
the gate scores crossings and the picker scores proximity (`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md`
D10) — the stored `pdf_qa.json` census in §5 used the proximity number at a `> 6` threshold and warned once.

Two scan bugs found only by pixels, both fixed in the shared scan:

- an element's own `transform` was ignored, so every Mermaid decision node —
  `<polygon points="122,0 244,-122 122,-244 0,-122" transform="translate(-121.5, 122)">` — was scored 122 units
  above where it is painted. The picker then cut a diamond it believed was elsewhere;
- `<defs>`/`<marker>` subtrees and Mermaid's zero-size placeholder `<rect/>`s were scored as ink, which put
  weight 3 on node-origin rows across the whole profile.

### The committed fixtures (`tests/fixtures/diagrams/cuts.json`)

| fixture | bands | cut rows | label rows | label blocks |
| --- | --- | --- | --- | --- |
| `sequence_labels.svg` | 1 (fits one page) | — | 15 | 0 |
| `tall_flowchart.svg` | 5 | 287.4, 746.2, 1187.1, 1633.4 | 87 | 18 |
| `wrapped_label_flowchart.svg` | 3 | 897.1, 1993.9 | 163 | 35 |

### The rendered figure pages

`docs/baseline/assets/16-diagram-band-cuts/fixtures-after-wp3.pdf` — 11 pages, three committed fixtures
rendered by the product. Vision pass over the band pages:

- every node rectangle and diamond closed with all four vertices at both seams of every band; the only things a
  seam interrupts are connector strokes and an arrowhead stub;
- no text line sliced mid-height, on the wrapped labels as well as the single-row ones;
- band heights 374/598/574/581/663 pt on the tall fixture, inside the 664 pt page box, and the drawings back to
  55–75 % of page width after the horizontal trim (they were 40–45 % hugging one margin before WP2);
- a band page reads `From Page 4` above the drawing, `Figure 2 — tall flowchart — page 2 of 5` under it and
  `Continue on Page 6` below that — the document numbers Typst resolved from the anchors, one apart from the
  sheet the page is actually on. QA re-checks that arithmetic against the extracted text
  (`checks.continuation_errors`), and a fabricated doubled figure page fails it
  (`tests/test_pdf_export.py::test_a_doubled_figure_page_breaks_the_citation_check`).

The QA records from that run:

```json
{"figure": "Triage", "page": 2, "mode": "band", "shrink_pct": 13.0,
 "box_pt": {"x_min": 0.0, "y_min": 0.0, "x_max": 408.1, "y_max": 636.0}}
```

## Reproducing

| script | what it measures |
|---|---|
| `scratch_e2e/diagram_split/band_inventory.py` | §1 corpus counts and worst shipped cut score per diagram |
| `scratch_e2e/diagram_split/live_artifact_probe.py` | §2 cut rows and straddling elements on the live sessions' stored SVGs |
| `scratch_e2e/diagram_split/product_probe.py` | §2 same comparison for the prototype's re-rendered copies |
| `scratch_e2e/diagram_split/real_corpus_survey.py` | §2 blind-cut counts across the stored corpus |
| `scratch_e2e/diagram_split/profile_fix_measure.py` | §3 shipped cuts vs em-aware-profile cuts on live diagrams |
| `scratch_e2e/diagram_split/freeze_check.py` | the shipped scan's max box bottom vs the declared height; the superseded §3 tables |
| `scratch_e2e/diagram_split/shape_fix_repro.py` | §2 and §3 as they now stand: the specified scan semantics swapped into the product bander, cuts produced by shipped code |
| `scratch_e2e/diagram_split/corpus_definition.py` | §1: the corpus definition and every count in its table, plus the `pdf_qa.json` census |
| `scratch_e2e/diagram_split/blast_radius.py` | §3 test blast radius of the profile fix |
| `scratch_e2e/diagram_split/prototype_split.py` | §4-§6 split + band fallback + trim + Typst assembly |
| `scratch_e2e/diagram_split/band_recut.py` | em-aware cut picker and band writer |
| `scratch_e2e/diagram_split/trim_bands.py` | per-page dead-width trim and width re-fit |
| `scratch_e2e/diagram_split/page_ink_audit.py` | page counts, placed-image matrix, ink gaps |
| `scratch_e2e/diagram_split/render_pages.py` | PDF pages → PNG for the vision pass |

The prototype's own summary is `scratch_e2e/diagram_split/out/report.md`; run logs are
`scratch_e2e/diagram_split/run4.log` and `scratch_e2e/diagram_split/run5.log`. The prototype imports
product helpers read-only and writes only under `scratch_e2e/` (gitignored): no product file was
modified to produce any number above.
