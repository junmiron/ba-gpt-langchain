# Tasks: fix-reportlab-tall-row-reflow

Class: MEDIUM (§13 — renderer behavior; offline-coverable). Sequencing (owner decision
2026-12-15): implementation after the es bundle (`fix-es-spec-coverage-gaps` tasks 2.x);
the task-1 test lands with the implementation (a committed RED test would break the
offline suite gate meanwhile).

## 1. Implementation (after the es bundle)

- [x] 1.1 Task 1 (owner): offline over-frame-row test in `tests/test_reportlab_fallback.py`
  — a spec whose table carries a row taller than the page frame (e.g., an 8-col table
  with a 400+ char cell in a narrow column); RED first (currently `LayoutError` ->
  `ok=False`); after the fix: `ok=True`, the PDF exists, the extracted text contains
  every cell's full content, and the id column repeats across the pieces.
  Landed with the implementation per the sequencing rule. RED recorded: LayoutError
  (3131.0pt en / 4806.0pt es rows vs the 693.83pt frame) -> `{"ok": False}`. Fixture
  redesigned from the width probe (`evidence/reflow_width_probe.py`): token-style
  diacritic fixtures are physically impossible ('tok3_120áéíóúñ' = 70pt; eight columns
  cannot share the 458.6pt usable frame), so en uses 120 short tokens per cell and es
  uses prose-like words + unique ñ/á/ó markers at known positions. GREEN: fallback
  group 9/9 (2026-12-16).
- [x] 1.2 Port the `_reflow_tall_rows` semantics to `src/ba_agent/artifacts/reportlab_pdf.py`
  per design.md D1/D2: explicit column widths, `Paragraph.wrap`-measured row heights,
  word-boundary splitting with id-column repetition, piece re-check, honest-failure guard.
  `_column_widths_pt` (proportional allocation, 6-70% clamps, floor guard for wide
  tables), `_reflow_tall_rows` / `_reflow_pieces` / `_reflow_split_once` (id column
  repeats, `_split_cell` reused from the Typst lane, k-doubling re-check, F7
  over-tall-id branch, honest-failure guard preserved). Budgets measure reportlab's
  real geometry: 'normal' frame = document size minus 2x6pt padding (458.55 x 693.83
  usable — the exact box the leg's LayoutError printed); row height = max cell wrap +
  top/bottom padding (tables.py:683). 1pt keeps the width sum off the frame edge.
- [x] 1.3 es/en neutrality: the reflow is language-neutral (no chrome strings); verify
  with an es fixture (diacritics + long cell) — no i18n keys added.
  es fixture renders + extracts identically (ñ/á/ó markers survive in every column);
  no i18n keys added; `language="es"` path unchanged.
- [x] 1.4 Regression: full fallback test group + es census suite + full offline suite +
  statics (ruff, ruff format --check, mypy src); append the §13 ledger row for the
  implementation commit.
  Fallback group 9/9, es census 6/6, ruff/format/mypy clean (57 files); full offline
  suite 1450 passed / 1 deselected / 2 warnings, exit 0, 367.85s at 186f638 (= 1448 at
  0bd748c + 2 new reflow tests; the deselection is the single live-marked test, addopts
  `-m 'not live'`). §13 ledger row appended for 186f638 (MEDIUM).

## 2. Verification

- [x] 2.1 Re-render the leg's shipped spec (`.scratch/reports/e2e/leg_es_confirm_20261215/outputs/ba-20261215-220833-cc1429/functional_specification.md`)
  through the fixed fallback: `ok=True`, sane page count, the KPI-010 row's full text
  present in the PDF text layer.
  `evidence/rerender_legs.py` (outputs in `.scratch/reports/test/reportlab_rerender/`):
  ok=True, 193 pages. Defect row (md L1228, 847 chars, longest cell 448): all 34
  distinct long words survive contiguously, missing=0. KPI-010 id repeats across
  pieces (pdf 34 vs md 36 mentions — the 2 delta are hyphen/line-break splits of the
  token itself, 'KPI-'/'010' fragments present; reportlab's standard wrap behaviour).
  Semicolon census identical (550=550): no content loss; the residual per-word misses
  are pypdf reading-order interleaving in narrow table cells, not dropped glyphs.
- [x] 2.2 Offline cheap-tier re-render of the stored session (no model calls).
  New leg's stored spec (`leg_es_reconfirm_20261216`, session ba-20261215-230231-ab9737):
  ok=True, 166 pages; no tall row (KPI-010 count=1 — clean single render); the one
  force-split token ('FR-014/FR-016/NFR-006', 95pt in a 46pt column — physically
  unavoidable at 8 columns) has all segments present in the text layer.