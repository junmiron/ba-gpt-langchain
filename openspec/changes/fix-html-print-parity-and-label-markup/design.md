# Design

## Context

The source of record is `docs/designs/2026-12-01-print-parity-and-label-markup.md` — **v2**, which is what this change
implements. v1 of that document was reviewed by four Goldfish lenses (`codebase_details`, `implementation_readiness`,
`design_critic`, `zoom_out`; reports in `scratch/goldfish/18-print-parity-stage_*.md`) and **three of its decisions
contradicted the code**: the parent-SVG write ownership, the reach of the `_cell` sanitizer, and how `audit_html`'s
leak scan sees escaped text. v2's decision section was therefore rewritten after the review, so the plan implemented
here is author-reviewed against the review, not the text the reviewers saw. Its resolution log (v2 section 12) records
each finding and what closed it.

The measurements come from one live, no-fixtures oracle leg recorded in
`docs/baseline/17-live-oracle-leg-findings.md` (session `ba-20261201-170611-f4d40c`): 102 Typst sheets against 67
Chromium print sheets of the same content; band-file references `.typ` 3, `.html` 0; a 146 x 452.7 pt printed drawing
(29 % of the printed column); a figure printed 481.3 pt wide and cut 0.8 pt past the column; 96 reader-visible `<br/>`
occurrences in each printed lane (a literal-string count of the Typst text layer understates this as 57); none in the
63 stored deliverables under `e2e_outputs/`, and 9 in one stored deliverable from 2026-11-24; and an `audit_html`
verdict of `ok: true` over all of it.

## Goals

- One figure plan, produced once in export, rendered by every lane — so HTML print stops emitting an un-banded parent.
- The HTML print lane bounded on both axes, at a declared size, one band per printed block.
- A shipped audit that fails the as-shipped pattern, and a named browser lane for the geometry text checks cannot see.
- Diagram label markup unwrapped at the point where labels leave the diagram, not patched per surface.
- No acceptance bar that depends on gitignored scratch or a machine-local TEMP bundle.

## Non-Goals

- **Rung-hang cost and provider timeouts.** 24-26 of the leg's 140 minutes went to 120 s hangs and
  `_learned_rung` (`src/ba_agent/models.py:191-194`) is not penalised by a hang. Provider-failure policy, not a
  deliverable surface; its own change.
- **Phase budgets and the 120 s constant calibrated to measured latency.** Makes interview depth machine-dependent, so
  deliverables stop being comparable.
- **Per-band re-layout to fill the column.** A 389 x 1000.8 aspect meeting the 636 pt cap leaves band 1 at 52.7 % of the
  column; re-laying out a band changes what QA matches cut rows against. Belongs with the source-level splitting change.
- **A printed-label legibility floor.** No product constant names a minimum printed label size
  (`MIN_PAGE_SHRINK = 0.65`, `typst.py:69`, is a shrink floor); the 8 pt number in the findings doc is a probe's choice.
  Shipping a threshold with no owner is worse than none.
- **Sequence-diagram paging** (D8 of the predecessor design) and **the reader-facing open-issues appendix**
  (findings §5) — the latter is the next change, not a dropped item.
- **HTML page numbering.** Giving HTML real page counters would let it cite absolute pages; this change deliberately
  prints figure-local wording instead.

## Decisions

- **D1 — one plan, computed in export.** `prepare_diagrams`'s `list[DiagramFigure]` (`typst.py:1158-1178`) is computed
  once in `write_deliverables` and passed through `build_html`, the `render_spec_pdf`/`_render_spec_pdf` dispatcher,
  `typst.render_pdf`, `reportlab_pdf._diagram_block` and `audit_pdf`. Renderers keep a compute-it-own fallback; the
  one-plan claim is scoped to the export path. Rejected: an on-disk `band_plan.json` (a schema and a sync point with no
  second reader); guessing band names in HTML (the band count comes from the packer).
- **D2 — figure files have one writer.** `prepare_diagrams` gains a parent-SVG write in its band path, because today it
  writes the parent only on the two non-banded paths (`typst.py:1269`, `typst.py:1289`) and `export.py:91` is the sole
  parent writer for banded bundles. `export.py:91` goes in the same commit, and export registers the plan's files in the
  manifest. Caught by all four review lenses; v1 would have deleted a shipped artifact.
- **D3 — banding failure degrades.** The moved call is wrapped: `figure_plan_error` in `metadata.json`, HTML still
  written, lanes fall back. Moving the call above the HTML write otherwise breaks the standing promise that a PDF-side
  failure never costs the run.
- **D4 — QA keeps its independence.** `audit_pdf` re-derives banding when it has no plan; with a plan it compares and
  warns `figure_plan_mismatch`. v1's "exactly one call per export" would have let the plan audit itself, and the count
  was wrong anyway (twice on the healthy path, `typst.py:1487` + `qa.py:366`).
- **D5 — one printed block per band.** `html.py`'s figure builder emits `.diagram-band` blocks (image + plan caption +
  `part k of n`), matched to the plan by `diagram_index`, never by title (`typst.py:1166-1168` says titles collide). The
  page break goes on the block, not the image: `break-after` on images alone puts every caption on the next sheet.
- **D6 — no absolute page cites in HTML.** Following the ReportLab precedent (`reportlab_pdf.py:253-258`: a "Page 7"
  line pointing at nothing is a worse lie), HTML prints figure-local wording; the audit's continuation check stays
  Typst-only.
- **D7 — print CSS pins the box and both axes.** `@page` (A4, 14 mm / 16 mm) plus `max-width: 100%` beside the existing
  `max-height: 240mm`. Without `@page` the printed column is browser-margins-dependent — which is why 469 pt (Typst),
  505.2 pt (the probes) and a Chromium default are three different numbers. The three height values coexist on purpose:
  240 mm CSS bound, 636 pt banded fit (`SPLIT_FIGURE_CAP_PT`, `typst.py:44`), 664 pt single fit
  (`MAX_DIAGRAM_HEIGHT_PT`, `typst.py:38`); the declared `data-plan-w-pt` is what pins printed size to the plan.
- **D8 — the audit's print rules are text + plan arithmetic only.** Seven rules (count, targets, cap values, size parity,
  caption parity, continuation parity, screen furniture), keyed on classes rather than on hint wording so a reworded
  hint cannot vacate a rule. v1's plan-band-arithmetic rule is dropped: `typst.py:1332-1336` computes the fit to stay
  inside those numbers, so checking them grades the plan against itself.
- **D9 — the leak marker matches what a reader sees.** `audit_html` strips tag syntax and *then* unescapes
  (`qa.py:217-219`), so the scan needs one raw marker and must drop `details.mermaid-src`, `<pre>` and `<code>` contents
  first; the deliberate Mermaid source keeps its markup.
- **D10 — labels are unwrapped where they are read, not where they are printed.** `_mermaid_graph`
  (`spec.py:1041-1070`) extracts labels (1056) and edge text (1062) from already-wrapped code and has exactly three
  callers, all prose builders, so unwrapping there covers the swimlane table, the narrative, the status rows **and** the
  excluded-flags paragraph at `spec.py:1370-1376` — which never passes through `_cell`. `_cell` keeps a defence-in-depth
  unwrap. `unwrap_label` mirrors `_wrap_label`'s pattern (`<br\s*/?>`, `mermaid_utils.py:152`), not the literal tag.

## Risks / Trade-offs

- **The blank trailing sheet's cause is unproven.** The as-shipped HTML had no page-break rule, so the break choice is a
  hedge; the zero-ink assertion in the print lane is the guarantee. If the blank sheet survives, that is a new finding.
- **Caption versus sheet drift in HTML.** Captions come from the plan, sheets from the browser. Pinned `@page`, one block
  per sheet, and the lane's per-figure sheet count are what catch a caption that lies.
- **More plumbing, more ways to half-land it.** The parity warning (`figure_plan_mismatch`) and the file-set assertion
  are the two checks that notice a lane left unwired.
- **New optional dependency.** `playwright` + `pypdfium2` under a `print-lane` extra, with an `importorskip` guard, so
  CI (`pytest -q`, `python scripts/e2e_offline.py`) is unaffected either way.

## Open Questions

- Does the trailing blank sheet have a cause beyond the missing page-break rule, and does it survive this fix? Answer
  from the first fixed-bundle print run, not before.
- Should HTML print gain real page numbering so its citations match the PDF's? Decided no for this change; the answer
  changes only if HTML gains a page counter.
