# Fix proposal — the orphaned table-continuation row in the PDF lane (2026-12-02)

**Found by:** vision QA of the re-arm leg's shipped PDF (`scratch_e2e/rearm2_20261202/vision.out`, review 24
items ir-F6/dc-F14). **Lane:** PDF only. The owner's lane ruling of 2026-12-01 stands untouched: HTML is
reading, PDF is sharing/printing/signing, diagrams are not to change — this is a *table* layout fix in the PDF
lane, which is exactly what that ruling licenses ("the new way diagrams are split looks great" was the same
lane's pagination work).

## The defect

The §7.3 swimlane table (28 derived rows, capped at 25 + one disclosure row whose cell text is `…`) breaks
across pages; the repeated header carries over, and the **single disclosure row lands alone** at the top of the
continuation page (p41 of 125), above the §7.4 heading. A reader sees a table header, one `…` row, and no
caption. `pdf_qa.json` rated the leg clean (`ok: true`, 298/298 requirements, 0 markdown leaks) because nothing
*rendered* wrong — the QA just cannot see a pagination wart.

## Root cause

`src/ba_agent/artifacts/typst.py` renders the spec markdown tables as Typst `table(header: …, …)` blocks.
Typst repeats the header on continuation pages (visible in the vision read) but has no widow/orphan control
for the *last* row: one row can land alone. The disclosure row is also semantically not data — it is the
table's own truncation note, which is exactly what Typst's `caption`/post-table flow content is for.

## Proposed fix (two parts, both PDF-lane only)

1. **Carry the disclosure out of the data grid.** When `render_swimlane_summary`'s row set is truncated, the
   markdown keeps its `…` row (the md deliverable and HTML stay byte-identical — no lane change there); the
   typst table emitter recognises the disclosure row as the final all-`…`-in-first-cell row, drops it from
   the grid, and emits one italic line directly below the table:
   `25 of 28 steps shown.` (the numbers already computed in `spec.py`). Net effect: one row fewer orphaning,
   and the truncation note sits where a caption belongs.
2. **Make `pdf_qa` see it.** Add an orphan check to the PDF QA script: for every table continuation page, a
   page whose table fragment has exactly one data row is recorded as `table_orphan_rows` (warning-class in
   `pdf_qa.json`, non-blocking), so any future long table that orphans a row surfaces in the gate instead of
   only in a human vision pass.

## Non-goals / guards

- No change to the markdown/HTML deliverables, the mermaid source, diagram banding, or the swimlane content
  rule (the `…` disclosure stays mandated by `test_units` — this moves where it *renders in the PDF only*).
- No Typst version bump; uses constructs already in the emitter (`set table(...)` + a paragraph node).
- Acceptance bar: re-render the frozen store read-only → the §7.3 table pages contain no one-row continuation
  fragment, the disclosure line renders below the table on the page where the table ends, `pdf_qa` reports
  `table_orphan_rows: []`, and the existing `requirements_expected` / footer-counters assertions stay green.
