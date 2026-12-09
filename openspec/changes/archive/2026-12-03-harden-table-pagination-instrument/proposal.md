# Proposal — harden the table-pagination instrument (identity, classes, per-page honesty)

## Why now

`fix-pdf-table-orphan-rows` (archived 2026-12-03) put a report-only geometry lane in
`artifacts/qa.py` and removed the swimlane disclosure orphan. Both goldfish #26 reviews, and the
re-measurement they forced, booked four residual weaknesses of the instrument itself, with the
population measured on shipped PDFs (`docs/baseline/11-table-pagination.md`):

1. **Identity is x-extent, and x-extent is a constant.** 114 of 118 fragments on the frozen leg
   share the full content width 62–533 pt — the cluster test never separates two tables. A
   *different* table legitimately starting at a page top satisfies "continuation" exactly. Every
   hit is a candidate, not a proof (2–5 false candidates per document confirmed by page-text
   inspection: frozen p12/p15/p25, rebuilt p50-52/58-62/70-72).
2. **One bucket, two physics.** A short flush-top fragment is scored the same whether the break was
   at a row boundary (an orphan, the defect class owners see) or the tail of a cell Typst split
   mid-page (the §10–§11 long-cell class, 23–29 cut pairs per document, explicitly out of that
   change's scope). Owners cannot act on a mixed census.
3. **Per-page blindness.** `measured` is document-level; 33 of 125 frozen pages carry no rules and
   report nothing. A page whose stream fails to parse reads as a clean page.
4. **The long-cell class is real and ships.** Vision QA photographed stranded §11 tails on p80/p81
   of the rebuilt frozen PDF; the geometry lane reports them (p81) and the mid-cell cuts upstream.
   The lane can now *see* the class on every shipped document — whether to mitigate rendering or
   only report is this change's decision.

## What changes

- **Repeated-header identity:** a cross-page pair counts as a continuation only if the text of the
  right fragment's top band matches the left parent's top band (the audit already extracts page
  text; `_extract_pages`). Findings become proofs, not candidates.
- **Split the keys:** `table_orphan_rows` (row-boundary break, header + ≤1 data row) and
  `table_split_row_tails` (flush-top tail whose parent left an open band ≥ `_CUT_MIN_GAP_PT`),
  replacing the current orphan/cut pair; consumers are `pdf_qa.json`, `export.py` metadata (copy
  path unchanged) and the e2e driver's non-gating census line.
- **Per-page record:** `table_geometry_pages` with measured/no-rules/lane-error per page, so
  "looked and found nothing" ≠ "could not look".
- **Long-cell decision, evidence-first:** prototype the emitter-side split of over-tall rows
  (rows whose cell text exceeds one page's content box become consecutive rows marked
  `…(continued)`) behind a measured control on the five pre-fix PDFs (23–29 cuts each); adopt it
  only if the cut census drops to zero with md/HTML deliverables unchanged for the *table content*
  (the row reflow is typst-lane only, like the disclosure caption).

## Out of scope / owner rulings honored

- HTML and Markdown lanes stay byte-identical in content (frozen ruling: PDF is for sharing and
  printing; the `…` disclosure row stays in md/html verbatim).
- Diagram bands stay as they are (frozen ruling).
- Findings stay report-only: `ok` and `warnings` are untouched; the e2e gate stays
  `ok:false`-only. Oracle persona untouched (instrument).

## Evidence anchors

`docs/baseline/11-table-pagination.md` (all corpora re-measured 2026-12-03 after the bottom-most
parent fix); `scratch/goldfish/26-design_critic.md` findings 3/4/5 and
`scratch/goldfish/26-implementation_readiness.md` finding 3; vision record
`scratch_e2e/orphan_fix_20261202/vision.out` (p80/p81 strands).
