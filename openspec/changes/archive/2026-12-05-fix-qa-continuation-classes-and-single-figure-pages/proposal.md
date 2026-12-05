# fix-qa-continuation-classes-and-single-figure-pages

## Why

Two booked follow-ups:

- **4.4** (`fix-deliverable-table-integrity`): after the full-text register change the geometry
  lane's `table_unverified_continuations` rose 5 -> 7 while `split_tails`/`row_overflow` stayed 0.
  Vision sweeps (#36 and the clean-leg pass) pixel-verified **every** flagged pair as a complete
  row-boundary split. Two message classes are misbucketed suspects:
  (a) "floor band + repeated header, source text does not continue" — flow-absent is precisely
  the evidence that no cell was cut; the table continued at a row boundary;
  (b) pairs whose two header bands are *known source headers but different* stay suspects —
  measured on the re-render, pages 10/42 resolve to different known headers, so they honestly
  remain unverified. The headerless (separator-first, R1) case is a third class the lane could
  previously only misbucket: neither band resolves to any source header, so header identity
  decides nothing — those pairs now go to `splits` too (unit-proven; no such pair spans a page
  in the current exhibit documents).
- **#37-F1** (`fix-qa-diagram-records-and-wrapped-leaks`): single-mode figures print no
  `page k of m` caption and emit zero `diagram_pages`/`diagram_cuts` records, so their physical
  PDF page stays unrecorded.

## What changes

- The geometry lane gains a third report-only class, `table_row_boundary_splits`: a pair with
  floor-clip + flush-top shape whose source text does **not** continue across the break, and a
  pair whose header bands neither match nor resolve to any known source header (headerless
  tables). Mid-cell cuts still require proven text flow (`table_split_row_tails`); genuinely
  unprovable cases (word lane failed, no source markdown supplied, known-but-different headers)
  stay in `table_unverified_continuations`. Nothing is promoted to a finding.
- Single-mode figures get one `diagram_pages` entry (`page: 1`, `pdf_page` resolved from the
  plain `Figure N — <title>` caption line; `0` when the title span doesn't resolve).

## Impact

- Affected spec: `deliverable-qa` (two MODIFIED requirements).
- Affected code: `src/ba_agent/artifacts/qa.py` geometry lane + diagram band loop; new unit
  tests for `_pagination_findings` (first direct tests of that function).
- Report-only lane: `ok` never sees these keys. `scripts/e2e_lmstudio.py` and
  `scripts/table_pagination_control.py` print the counts; both keep working (keys are additive).
