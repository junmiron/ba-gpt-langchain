# Tasks: fix-reportlab-tall-row-reflow

Class: MEDIUM (§13 — renderer behavior; offline-coverable). Sequencing (owner decision
2026-12-15): implementation after the es bundle (`fix-es-spec-coverage-gaps` tasks 2.x);
the task-1 test lands with the implementation (a committed RED test would break the
offline suite gate meanwhile).

## 1. Implementation (after the es bundle)

- [ ] 1.1 Task 1 (owner): offline over-frame-row test in `tests/test_reportlab_fallback.py`
  — a spec whose table carries a row taller than the page frame (e.g., an 8-col table
  with a 400+ char cell in a narrow column); RED first (currently `LayoutError` ->
  `ok=False`); after the fix: `ok=True`, the PDF exists, the extracted text contains
  every cell's full content, and the id column repeats across the pieces.
- [ ] 1.2 Port the `_reflow_tall_rows` semantics to `src/ba_agent/artifacts/reportlab_pdf.py`
  per design.md D1/D2: explicit column widths, `Paragraph.wrap`-measured row heights,
  word-boundary splitting with id-column repetition, piece re-check, honest-failure guard.
- [ ] 1.3 es/en neutrality: the reflow is language-neutral (no chrome strings); verify
  with an es fixture (diacritics + long cell) — no i18n keys added.
- [ ] 1.4 Regression: full fallback test group + es census suite + full offline suite +
  statics (ruff, ruff format --check, mypy src); append the §13 ledger row for the
  implementation commit.

## 2. Verification

- [ ] 2.1 Re-render the leg's shipped spec (`.scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429/functional_specification.md`)
  through the fixed fallback: `ok=True`, sane page count, the KPI-010 row's full text
  present in the PDF text layer.
- [ ] 2.2 Offline cheap-tier re-render of the stored session (no model calls).