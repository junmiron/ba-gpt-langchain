# Proposal

## Why

The PDF deliverable bands tall diagrams by slicing them into equal-height strips, and the strips are
chosen and cut by a geometry scan that cannot see the labels it cuts. Measured on the stored corpus
(38 stored diagram sources, 22 of them banded, 47 cuts — `docs/baseline/15-diagram-pagination-evidence.md`
§3): the scan resolves an SVG length like `dy="1.1em"` as 1.1 units instead of 1.1 × the label's font size,
and it has no representation of a wrapped label as one object, so a cut can sit inside a multi-line node
label, between two of its rows, and score **zero** straddlers. On `ba-20261130-203440-1f8f3c` the shipped
picker's cut at row 1370 slices label row 1359–1373 in the rendered page; on `ba-20261127-184925-8978b1`
the cut at 1094 falls between the rows of one wrapped decision label with nothing in the scan object to
flag it. The QA gate reports a single number per deliverable (`band_cut_weight`, present in 27 of 27 stored
`pdf_qa.json` files) and warns only above 6, so four of the five stored diagrams whose worst cut scores ≥3
produce no warning while still saying `"ok": true`.

Two further reader-visible defects were found by rasterising the pages rather than by any metric: bands keep
their whole nominal span, so 13–28% of the column width and 14–21% of the page height are shipped as blank
space, and a band whose drawn ink exceeds the declared viewBox loses a border line — measured on an
*un-banded* sequence page, where the dead width is negative (−6% to −12%). Nothing in the document tells the
reader that band *k* of a banded diagram is figure *n*, page *k*; and nothing checks that a band occupies
exactly one page (in all 27 stored QA records the PDF page count is larger than the band count, and the two
numbers are never compared).

## What Changes

- **The geometry scan sees labels as labels.** The text branch of `_shape_bboxes` stops treating an em offset
  as user units: lengths resolve against the font size that applies to them (own attribute → own `style` →
  enclosing `<text>` → the shipped 14.0 default), and a wrapped `<text>` with two or more rows also yields one
  weight-3 **block box** spanning all its rows. `_shape_bboxes` keeps its shape (a projection of a new
  `element_boxes()` that carries element identity), so the picker, the `cut_ink` helper and QA's
  `band_cut_weight` all read the same repaired profile (D1).
- **Cut rows stay near the nominal break when they are equally clean.** The picker ranks by
  `(max(0, window_weight − window_min), |row − nominal_row|)` instead of `(window_weight, |row − nominal_row|)`:
  a 600-row diagram and a 900-row diagram stop both cutting at the same absolute row. Measured, this moves no
  shipped picker test (`tests/test_pdf_export.py:205-216`, `:217-243` pick the same rows, 1200 and 822, with the
  same `cut_ink`), and it improves band balance (321 → 269 pt total deviation on the oracle diagram,
  271 → 112 pt on 11-27-D) (D1b).
- **A band's box becomes the ink it contains.** After the cuts are chosen, each band's `viewBox` is rewritten:
  X to the drawn x-extent of the elements in its span plus a margin (`BAND_PAD_USER = 8.0` SVG user units),
  Y to the cut span minus its dead rows, never the last band's bottom; the box is **grown** where drawn extent
  exceeds the declared viewBox (bands and single figures alike); and `widths[]` comes from the rewritten box,
  capped at 100% and at 1/`MIN_PAGE_SHRINK` ≈ 1.54× the untrimmed fit (D4).
- **Figure pages read as one figure.** Captions become "<title> — page k of n" with **one figure number per
  diagram**, and From/Continue lines are placed in the text flow citing **absolute** page numbers resolved by
  Typst labels and `counter(page).at(<label>)`. The ReportLab fallback, which has no page anchors, keeps its
  own "part k of n" caption (D3, D5).
- **QA can see what it is gating.** The bad-cut warning threshold moves from `> 6` to `≥ 3`, the per-figure
  payload names figure, page, cut row and the straddling elements by id, and a per-page record carries the
  band/`single` mode, the applied shrink and the box in points. QA asserts per figure page that the From line
  cites its own page minus one and the Continue line plus one — a page that silently doubles fails — and
  reports label-row coverage instead of implying the scan saw every label (D6).
- **The cut behaviour stops being self-certifying.** Three diagram SVGs and a golden cut manifest
  (`tests/fixtures/diagrams/cuts.json`: bands, cut rows, label rows and label blocks per fixture, reviewed
  against the rendered fixture page once at commit time) are committed with the change; the regression
  assertions compare against the manifest rather than re-deriving their own expectation from the scan they
  changed (D1c).

Deferred deliberately to a second change (`add-source-level-diagram-splitting`, named in D0/D8 of the design
document): splitting a diagram from its Mermaid source with off-page connector nodes. Measured payoff today
is one saved page on one of three diagrams; the cost — a headless-browser re-render per page in the QA audit
(`src/ba_agent/artifacts/qa.py:287-292`) and the ReportLab fallback (`src/ba_agent/artifacts/reportlab_pdf.py:251`)
— stays out of this change.

## Capabilities

### New Capabilities

- `deliverable-qa`: what the PDF audit measures about diagrams — per-cut and per-page records, the bad-cut
  threshold, page-count and page-citation arithmetic, and the label-coverage it must disclose. Today
  `band_cut_weight` is one number per deliverable with no figure, page or element attached; the four
  `docs/baseline/13-post-leg-evaluation-brief.md` follow-ups ("band-cut weight as a finding") are answered here.

### Modified Capabilities

- `deliverable-rendering`: diagram band cuts, band box geometry, and figure-page numbering in the PDF. No
  existing requirement of that capability is restated — the page measure itself (`CONTENT_WIDTH_PT`,
  `MAX_DIAGRAM_HEIGHT_PT`, A4 margins) does not change, so "Printed and PDF output keeps its own measure"
  holds unchanged.

## Impact

- `src/ba_agent/artifacts/typst.py`: the length/scan helpers (`_attribute_number:578-581`,
  `_shape_bboxes:583-657`, `_crop_svg:682-707`), `DiagramFigure:710-721` (new `mode`, new element list),
  `prepare_diagrams:734-834` (picker ranking `:796-814`, band boxes `:816-823`, captions `:824-833`), the
  figure template `:837-845`, and the shipped footer/`MIN_PAGE_SHRINK` constant.
- `src/ba_agent/artifacts/qa.py`: `_extract_text:55-61` (per-page variant), the diagram audit
  `:287-292`, the finding record `:316-326`, the threshold `:352`, the warnings `:371-379`.
- `src/ba_agent/artifacts/reportlab_pdf.py:238-267`: fallback caption text only (band files unchanged).
- New fixtures: `tests/fixtures/diagrams/` — three committed diagram SVGs plus their Mermaid source, and
  `tests/fixtures/diagrams/cuts.json` (the golden cut manifest).
- Tests updated in place: `tests/test_pdf_export.py` (`:92-103`, `:132-145`, `:191-202`, `:292-304`,
  `:346-374`, `:648-678`), `tests/test_svg_geometry.py:30-136`. `tests/test_pdf_export.py:205-216` and
  `:244-257` stay green unedited.
- Documents: the design (`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md`), its evidence
  (`docs/baseline/15-diagram-pagination-evidence.md`), the consolidated review
  (`docs/baseline/16-diagram-pagination-goldfish-review.md`), and `docs/.link-check-allow`
  (`tests/fixtures/diagrams/cuts.json` is allow-listed until this change creates it).
- Out of scope: source-level splitting and off-page connectors (Change B), sequence-diagram paging (D8), HTML
  diagram pagination (Q2), any new PDF dependency (the pixel audit stays a harness, not a shipped gate).
