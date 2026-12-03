# Proposal — fix-pdf-table-orphan-rows

## Why

The review-24 vision pass photographed a real PDF defect on a shipped deliverable: the §7.3 swimlane table's
truncation-disclosure row (`…`) lands **alone** at the top of the continuation page (page 40 of 125 in the frozen store; page 41 in the re-arm legs the review-25 vision QA photographed) under a
repeated header with no caption — and `pdf_qa` reported `ok: true` because it has no
concept of a table fragment. The design doc `docs/designs/2026-12-02-pdf-table-orphan-row.md` carries the
measurement; Goldfish review 25 (`scratch/goldfish/25-orphan-row-review.md`) blocked the first-cut mechanism
(a post-grid note does not fit: 15.1 pt free vs ~25 pt needed; text-extraction row counting is unimplementable)
and its rulings define the v2 design adopted here.

## What Changes

- The PDF table emitter recognises the swimlane truncation-disclosure row **by exact template match** against a
  constant exported from `spec.py` (never a loose `…` pattern), excludes it from emitted rows while keeping it in
  column-width computation, and renders its markdown sentence verbatim **above the grid** in the table's caption
  slot — Typst keeps a caption with the table start, so it can never strand.
- `pdf_qa` gains two content-stream geometry findings: `table_orphan_rows` (a continuation-page table fragment
  with exactly one data row, counted from horizontal stroke rules with CTM tracking; `not measured` when no
  rules are present) and informational `table_rows_split_across_pages`. Report-only finding; `ok` and `warnings` unchanged.
- The check is validated by positive control: it flags the known §7.3 fragment on the **pre-fix** PDFs (page 40
  frozen, page 41 on all four re-arm legs); tables that complete within one page form no continuation pair and
  are never flagged; and §7.3's fragment is absent from the post-fix render's orphan list.
  the **post-fix** re-render of the frozen store (zero model calls).

## Impact

- Affected specs: `deliverable-qa` (new QA finding records + disclosure placement).
- Affected code: `src/ba_agent/artifacts/typst.py` (table emitter), `src/ba_agent/artifacts/qa.py`
  (geometry check), `src/ba_agent/spec.py` (shared disclosure-template constant).
- Unaffected by ruling: HTML and markdown deliverables (byte-identical), diagram model and banding, the swimlane
  content rule (the `…` disclosure stays mandated in markdown by `tests/test_units.py:1249-1252`), mid-row page
  splits (explicit non-goal; one measured instance at pp. 27-28 recorded for the owner).
