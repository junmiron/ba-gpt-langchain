# Fix proposal — the orphaned table-continuation row in the PDF lane (2026-12-02)

**Found by:** vision QA of the re-arm leg's shipped PDF (`scratch_e2e/rearm2_20261202/vision.out`, review 24
items ir-F6/dc-F14). **Lane:** PDF only. The owner's lane ruling of 2026-12-01 stands untouched: HTML is
reading, PDF is sharing/printing/signing, diagrams are not to change — this is a *table* layout fix in the PDF
lane, which is exactly what that ruling licenses ("the new way diagrams are split looks great" was the same
lane's pagination work).

**Status:** Implemented — `fix-pdf-table-orphan-rows`, archived 2026-12-03; see the Implementation status note at the end.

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

## Review-25 rulings (v2, 2026-12-02 — `scratch/goldfish/25-orphan-row-review.md`)

The design-critic measured the proposal read-only and blocked both parts as written. Dispositions, all adopted:

1. **Note placement reversed (Blocker F1):** a post-grid note cannot fit — measured 15.1 pt free under
   §7.3's last rule on p40 vs ~25 pt the line needs, and Typst has no keep-with-next. v2 puts the disclosure
   **above the grid**: the emitter renders the md sentence verbatim as the table's caption slot (paragraph
   bound to the table start, which Typst keeps with the table), never below it.
2. **QA check re-based on geometry (Blocker F2):** text-extraction row counting is unimplementable (the audit's
   attempt recovered 44/71 rows and invented phantom pages). v2 counts horizontal **stroke rules** in the page
   content stream (measured present: 90 on p40; Typst strokes paths, no `re` ops) with CTM tracking, on the
   existing pure-stdlib path — no PyMuPDF/pdfplumber. No rules found → the check reports `not measured`,
   never guesses.
3. **Orphan class defined, mid-row splits scoped out (F3):** a continuation page's table fragment with exactly
   one data row is `table_orphan_rows`. A row split mid-cell across pages (measured: p27/p28, requirement [70])
   is recorded as informational `table_rows_split_across_pages` and is an explicit non-goal for this change.
4. **Positive control (F4):** the check MUST flag the known p41 fragment on the **pre-fix** PDF and stay silent
   on the seven legitimate one-row tables; acceptance `table_orphan_rows: []` is scoped to §7.3's pages with a
   recorded expectation for the other long tables (65 continuation pages exist). Named tests, not phrases:
   `tests/test_pdf_export.py` (asserts zero warnings at :270 — re-run mandatory), re-render harness precedent
   = `machine-review-loop-and-swimlane-attribution` tasks 1.3/1.4 on the frozen store, zero model calls.
5. **Recognition = shared template, not a loose pattern (F5):** the disclosure row is matched only against the
   exact four-cell template exported as a constant from `spec.py` (`render_swimlane_summary`'s own truncation
   row); a recognised row is additionally refused if any cell matches the QA requirement-id regex, so the drop
   can never eat a register id (the QA hard-fails those).
6. **Widths keep the dropped row (F6):** the disclosure row still feeds `_column_widths` (it is among the
   longest col-4 cells) while being excluded from emitted rows; acceptance re-measures §7.3's page breaks
   rather than assuming the current 9/16 split. The md/HTML sentence stays byte-identical and is reused
   verbatim in the PDF caption (F7).
9. **Spec home (F9):** the QA addition gets a `deliverable-qa` delta requirement (finding record + coverage
   disclosure); filed as change `fix-pdf-table-orphan-rows`.

## Implementation status

Implemented and archived 2026-12-03 as OpenSpec change `fix-pdf-table-orphan-rows` (archive: `openspec/changes/archive/2026-12-03-fix-pdf-table-orphan-rows/`). Both parts shipped per the v2 rulings: the disclosure row is recognised by exact template (`SWIMLANE_DISCLOSURE_ROW` exported from `spec.py`; the id guard F5 contemplated was removed as unreachable after goldfish #26) and rendered verbatim in the table's caption slot above the grid (F1, F7); the QA check counts horizontal stroke rules with CTM tracking (F2-F3), producing `table_orphan_rows` (report-only) plus informational `table_rows_split_across_pages`, wired into `pdf_qa.json` and the export metadata; the dropped row stays in `_column_widths` (F6). The QA addition filed its `deliverable-qa` delta requirement (F9). Acceptance: post-fix offline re-render of the frozen store (read-only, zero model calls) — §7.3's one-row fragment absent, caption with the table start, `requirements_expected` 295/295, `pdf_qa.ok` true with zero warnings; before/after recorded in `docs/baseline/11-table-pagination.md`. Nothing left open in this proposal's scope.

