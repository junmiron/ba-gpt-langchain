# Design

## Context

The source of record for this change is `docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md`
(draft v3): its Terms section names every mechanism this design cites, its D0-D8 carry the reasoning, and its
"Detailed Implementation Plan" is the step list that `tasks.md` mirrors. The measurements behind it are in
`docs/baseline/15-diagram-pagination-evidence.md`, produced by two probes in this working tree
(`scratch_e2e/diagram_split/shape_fix_repro.py` for every cut table, `scratch_e2e/diagram_split/corpus_definition.py`
for the corpus counts), and the review that hardened the plan is consolidated at
`docs/baseline/16-diagram-pagination-goldfish-review.md` (ten completed reviewer passes, five blockers, all
closed). Diagram rendering today is deterministic and offline: `prepare_diagrams` in
`src/ba_agent/artifacts/typst.py:734-834` measures the shipped SVG, chooses cut rows from a geometry scan
(`_ink_profile:734-757`, `_shape_bboxes:583-657`), crops copies of the SVG (`_crop_svg:682-707`) and emits one
`#figure` per band (`:837-845`). No new renderer, binary or Python dependency enters this change.

## Goals

- A band cut never lands inside a node or message label, and the QA gate can say which cut did.
- Bands use the space they contain: no dead width, no dead height above the last band, no clipped borders.
- A banded diagram is legible as one figure: one number, "page k of n", working page references.
- Page-equality and cut findings are assertable from the shipped audit, not from screenshots.

## Non-Goals

- Splitting diagrams from their Mermaid source (`add-source-level-diagram-splitting`, Change B — D0, D8): its
  cost lands in the QA audit and the ReportLab fallback, which both re-run the bander
  (`src/ba_agent/artifacts/qa.py:287-292`, `src/ba_agent/artifacts/reportlab_pdf.py:251`), and its measured
  payoff today is one saved page on one of three diagrams.
- Sequence-diagram paging rules (D8). Banding geometry fixes do apply to sequence figures, because banding is
  mechanism, not diagram type.
- HTML diagram pagination (Q2): the HTML deliverable embeds the un-banded SVG
  (`src/ba_agent/artifacts/html.py:479-483`).
- A shipped pixel/QA oracle: the raster-and-vision audit stays a verification harness; `pypdfium2` stays out of
  the dependency set.
- Replacing the bander with a layout engine, and any change to page measure constants
  (`CONTENT_WIDTH_PT`, `MAX_DIAGRAM_HEIGHT_PT`).

## Decisions

- **D0 — one change, two named halves.** Change A (this) ships the scan, geometry, assembly and audit fixes.
  Change B is named and deferred; `src/ba_agent/artifacts/diagram_split.py` is already allow-listed in
  `docs/.link-check-allow` for it.
- **D1 — repair the shipped scan rather than add a second validator.** One scan feeds the picker, the
  `cut_ink` test helper and QA's `band_cut_weight`; a parallel checker would disagree with the code it audits.
  Length units resolve against the effective font size, and the text branch is **replaced**, not extended:
  measured, the shipped scan emits 165 label boxes about 1.1 units tall on the oracle diagram where the
  repaired one emits 80 at the painted rows (266 boxes vs 181 total).
- **D1b — rank cuts near the nominal break within a cleanliness tolerance of one.** The shipped key optimises
  the window score absolutely, which pins a 600-row diagram and a 900-row diagram at the same absolute row.
  Measured cost is nil (worst cut 1 on the oracle, 6 on 11-27-D, unchanged), and both picker fixtures pick the
  same rows (`scratch_e2e/diagram_split/picker_rule_probe.py`).
- **D1c — a wrapped label is one object.** The block box exists because a real cut (11-27-D, row 1094) sits
  between two rows of one decision label, scores zero straddlers under any row-or-shape model, and halves the
  label in the rendered page. It applies only to labels with two or more rows, so single-row labels cost nothing.
- **D1d — acceptance is a committed manifest, reviewed against pixels once.** Two honest prototypes of the same
  ranking rule disagree by one scan row (1150 vs 1160), so the tests cannot grade themselves against the scan
  they changed: `tests/fixtures/diagrams/cuts.json` carries the reviewed truth, and the assertions compare the
  scan's output to it.
- **D2 — band boxes are rewritten from drawn extents, trimmed and grown.** The trim reclaims measured dead
  space (13–28% width, 14–21% height); the grow is needed because the same measurement found **negative** dead
  width (−6% to −12%) and a sequence footer box missing its bottom border on a figure that was never banded
  (`src/ba_agent/artifacts/typst.py:779-782`, `:787-789`). The last band's bottom is never Y-trimmed: the extent
  pass under-reads it because `look=neo` shadows hang past the box.
- **D3 — absolute page numbers via Typst labels.** Each figure page gets `<diagram-i-page-k>` and the From/Continue
  lines resolve with `counter(page).at(<label>)` across Typst's two passes. Figure-relative numbers would
  misdirect a reader who is navigating the document.
- **D4 — one figure number per diagram.** The template's only `#figure` call site is
  `src/ba_agent/artifacts/typst.py:843` (grep over `src/`), so `#set figure(numbering: none)` plus a caption-borne
  number cannot collide with anything else in the document.
- **D5 — QA's threshold ships with the scan fix.** The repaired scan scores 11-27-D's worst cut at 6 and the
  shipped `> 6` gate (`src/ba_agent/artifacts/qa.py:352`) stays silent; four of five stored diagrams with a
  worst cut ≥3 produced no warning. A scan fix that ships without the threshold ships a silent defect.
- **D6 — page equality is checked by citation arithmetic, not by counting a phrase.** The shipped footer prints
  "page N of M" on every page from the second (`src/ba_agent/artifacts/typst.py:71-75`) and `_extract_text`
  joins all pages into one string (`src/ba_agent/artifacts/qa.py:55-61`), so a caption-marker count both
  double-counts and proves only self-consistency. From/Continue references resolve to adjacent pages or the
  check fails.
- **D7 — `mode` is `band` | `single`**, set at all three `DiagramFigure` construction sites, so the per-page QA
  record carries information the moment it ships instead of a constant that only Change B would vary.
- **D8 — the ReportLab fallback keeps its own caption.** It zips band files to captions with `strict=True`
  (`src/ba_agent/artifacts/reportlab_pdf.py:253-254`) and places no page anchors, so "page k of n" would be a
  lie there; it keeps "part k of n".

## Risks / Trade-offs

- **Near-nominal ranking could choose a label-straddling row on a crowded diagram.** Mitigated by the
  cleanliness tolerance (one above the window minimum) plus the block box, and bounded by the committed
  manifest: the acceptance is "no chosen cut clears a manifest row or block", not a score target.
- **The grow is bounded by the scan's blindness.** Shadows and `<use>` references are invisible to it, so a
  grown box can still clip invisible ink. Stated as a limit; no audit check claims otherwise (Q3).
- **The threshold move adds warnings.** The corpus has 5 stored files at ≥3 and 16 non-zero; the warning is not
  a hard failure (`src/ba_agent/artifacts/qa.py:371-379`), and three fixtures' cut rows move. Untested volume is
  the main open risk in this change.
- **Corpus numbers are properties of this working tree.** `outputs/`, `scratch/` and `scratch_e2e/` are
  gitignored; the fixtures and manifest committed by this change are what make the behaviour testable at all.

## Open Questions

- **Q1 — shrink floor.** 0.65 ships as `MIN_PAGE_SHRINK`. Should it become a legibility rule (effective label
  font size in points after shrink)? Belongs as much to Change B's fit rule.
- **Q2 — HTML parity.** Does a three-page banded figure stay one scrolling figure in HTML, or must page
  annotations appear there too?
- **Q3 — coverage line semantics.** Rows form ships. Neither form covers `<use>`, which the scan has no branch
  for at all.
- **Q4 — Change B's render timing.** Deliverable-time (needs memoization by `code_sha256` + renderer version)
  or diagram-time (re-runs on revision). Either way it must not re-run inside `audit_pdf` or the fallback.
