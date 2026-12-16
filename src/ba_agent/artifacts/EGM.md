# ba_agent.artifacts

## Overview

Deterministic deliverable rendering and QA — no model calls anywhere. `html.py` renders
Markdown into standalone HTML documents, the package entry point (`__init__.py`) orchestrates
PDF typesetting (Typst preferred, ReportLab fallback), and `qa.py` audits both deliverables.
`typst.py` is the single source of truth for page geometry and figure banding;
`reportlab_pdf.py` and `qa.py` import their dimensions and constants from it rather than
restating them.

## Interface

### `__init__.py` — the package API

- `pdf_engine() -> str` — which engine this machine will actually use: `"typst"`,
  `"reportlab"` or `"none"` (for logging and UI display).
- `render_spec_pdf(spec_markdown, pdf_path, *, title, version, date, status, diagrams,
  working_dir, cover, language="en") -> dict` — Typst first, ReportLab fallback. Never raises:
  a failed PDF must not fail the run. `language` is a `ba_agent.i18n.Language` (`"en"` or
  `"es"`) selecting the deliverable's language; it defaults to `"en"`.

### html.py — Markdown → HTML

- `markdown_to_html(markdown, headings) -> str` — renders Markdown to an HTML fragment.
- `build_html(state_title, spec_markdown, diagrams, *, meta="", cover=None, language="en") -> str` —
  renders the spec as a standalone HTML document with a sidebar Contents and diagram viewports.
  `language` localizes the chrome — `<html lang>`, cover kind, title suffix, sidebar TOC title
  and aria label, footer, and the diagram toolbar/disclosure/caption strings — from
  `ba_agent.i18n.RENDERER_STRINGS[language]`.

### qa.py — deliverable QA audit

- `audit_html(html_path) -> dict` — QA gate for the HTML deliverable: TOC anchors must
  resolve, and diagrams must be real and isolated.
- `audit_pdf(pdf_path, spec_markdown, diagrams, *, engine=None, language="en") -> dict` —
  returns a QA report; `ok` is `False` for structural failures, including a missing, blank or
  stale diagram. `language` picks the audit's text-layer needles: `_qa_regexes(language)`
  builds the figure-caption and continuation-citation patterns per language from the
  `ba_agent.i18n.QA_NEEDLES` (en, es) pairs, and the undrawn-band count reads
  `QA_NEEDLES["undrawn_notice"]`.
- Leak markers: `MARKDOWN_LEAKS` (`"|---|"`, ``"```"``, `"**"`), `LINE_BREAK_LEAK_RE` and
  `SHOWN_SOURCE_RE` — flag Markdown that reached the deliverable unrendered.

### reportlab_pdf.py — the pure-Python PDF fallback

- `render_pdf(...) -> dict` — writes a PDF with ReportLab; returns
  `{"ok": bool, "engine": "reportlab", "error": str | None}`. Accepts `language="en"`: the
  cover line, part captions and undrawn notice come from `RENDERER_STRINGS[language]`, and
  extra cover rows are filtered through `COVER_HEADER_LABELS` (both languages' Version/Date/
  Status spellings).
- Table reflow (added by `fix-reportlab-tall-row-reflow`, 2026-12-16): `render_pdf`'s table
  branch normalizes ragged rows to the header's length, allocates explicit `colWidths` via
  `_column_widths_pt` (the `typst.py` `_column_widths` analogue, measured with reportlab's
  `stringWidth`), budgets each row against the usable frame (`_FRAME_PADDING_PT`,
  `_TABLE_PAD_X_PT`, `_TABLE_PAD_Y_PT`, `_ROW_BUDGET_SLACK_PT` — ReportLab-layout constants,
  not shared page geometry) and reflows over-frame rows into consecutive pieces with
  `_reflow_tall_rows` / `_reflow_pieces` / `_reflow_split_once`: word-boundary splits via
  `typst.py`'s `_split_cell`, the leading id column repeated on every piece.
- `_register_inter_fonts() -> bool` — registers the vendored `vendor/fonts` Inter faces
  (`Inter-Regular.ttf`, `Inter-Bold.ttf`) with ReportLab once under `_INTER_FONT_LOCK`;
  `False` when the fonts are absent, and the styles then fall back to Helvetica.

### typst.py — the primary PDF engine and the geometry source

- Discovery / binary: `find_typst() -> str | None`, `typst_version(binary) -> str`,
  `bundled_font_dir() -> Path | None`.
- Markdown → Typst: `inline_markdown(text) -> str`, `markdown_to_typst(markdown) -> str`,
  `build_typst_source(title, version, date, status, body, cover=None, *, language="en")` —
  substitutes the template's locale placeholders (`__LANG__`, `__KICKER__`, `__VERSION_LABEL__`,
  `__DATE_LABEL__`, `__STATUS_LABEL__`, `__OUTLINE_TITLE__`, `__PAGE_WORD__`, `__OF_WORD__`)
  before any user content.
- SVG geometry and banding: `svg_native_size(svg_text)`, `element_boxes(svg_text)` (the one
  scan), the `ElementBox` and `DiagramFigure` data classes, `cut_ink(svg, cut_rows, rows)`,
  `straddling_weight(svg, cut_rows)`, `IDENTITY_TRANSFORM`.
- Figures: `prepare_diagrams(diagrams, directory, *, language="en")` — localized captions via
  `RENDERER_STRINGS`, titleless figures via `_FIGURE_TITLE_FALLBACK`; `figures_to_typst(figures,
  *, with_heading=True, language="en")` — localized diagrams heading and From/Continue citation
  words; `place_figures(...)`; `cover_rows_typst(cover, *, language="en")` — filters through
  `COVER_HEADER_LABELS` and localizes the default "Generated by" row.
- Render: `render_pdf(...) -> dict` (returns `{"ok", "engine", "error"}`, accepts
  `language="en"`), `pdf_pages(pdf_path)`.
- Page-geometry constants — the box the QA lane reads: `PAGE_HEIGHT_PT`, `TOP_MARGIN_PT`,
  `CONTENT_WIDTH_PT`, `CONTENT_HEIGHT_PT`, `MAX_DIAGRAM_HEIGHT_PT`, `SPLIT_FIGURE_CAP_PT`,
  `DIAGRAM_CAP_PT`, `CELL_PAD_PT`, `GLYPH_ADVANCE_PT`, `MAX_EXTRA_BANDS`,
  `BUNDLED_FONT_FAMILIES`, and the related band/cut weights.

## Invariants

- `render_spec_pdf` tries Typst first and falls back to ReportLab, and never raises into the
  run: a failed PDF leaves the Markdown/HTML intact. `pdf_engine()` reports which engine is
  available.
- `find_typst` resolves in order: `BA_TYPST_BIN`, then `typst` on `PATH`, then a binary under
  `vendor/typst/`. Otherwise the ReportLab + svglib path is used.
- `typst.py` owns page geometry and figure banding; `reportlab_pdf.py` (content dimensions,
  `prepare_diagrams`) and `qa.py` (page/margin constants, `element_boxes`,
  `straddling_weight`) import from it, so the row the picker calls clean is the row QA scores.
- A band may not slice a node box or a label: when no clean row exists inside the band-height
  bounds, the bander adds a band (up to `MAX_EXTRA_BANDS`) rather than cutting through a shape.
- The QA audits return report dicts rather than writing files; `ba_agent.export` (outside
  this package) persists the report as `pdf_qa.json`.
- The HTML renderer suppresses inline SVG embedding when a diagram carries executable
  content (scripts, event handlers, `javascript:` URIs) and falls back to a plain `<img>`;
  safe diagrams sit in a sandboxed iframe viewport.
- Renderers use `ba_agent.sanitize` to drop the Markdown title block (the cover already
  carries it) — QA compares headings against that stripped output — and Typst enforces table
  separators.
- Leak detection uses `MARKDOWN_LEAKS`, `LINE_BREAK_LEAK_RE` and `SHOWN_SOURCE_RE` to flag
  Markdown that reached the deliverable unrendered.
- Every public entry point takes `language: ba_agent.i18n.Language` (`"en"` | `"es"`) and
  defaults to `"en"`: `render_spec_pdf`, both engines' `render_pdf`, `build_html`, `audit_pdf`.
  All Spanish strings and needles live in `ba_agent.i18n` (`RENDERER_STRINGS`, `COVER_LABELS`,
  `QA_NEEDLES`) rather than inline in a renderer, so renderer and QA cannot drift.
- `build_typst_source` substitutes the template's static locale placeholders *before* any user
  content, so a title, cover value or body that itself contains something like `__LANG__` is
  never rewritten.
- Cover rows are filtered through `COVER_HEADER_LABELS` — one frozenset holding both languages'
  Version/Date/Status spellings — so neither engine repeats a row the cover already prints
  (`cover_rows_typst` in typst.py, `extra_rows` in reportlab_pdf.py).
- The ReportLab fallback registers the vendored Inter faces once per process under
  `_INTER_FONT_LOCK` (thread-safe and idempotent) so Spanish accents render in the same face as
  the Typst lane; a font problem degrades to Helvetica instead of failing the deliverable.
- A table row taller than the ReportLab frame no longer takes the whole deliverable down
  (added by `fix-reportlab-tall-row-reflow`, 2026-12-16): `_reflow_tall_rows` splits it into
  consecutive word-boundary pieces that each fit the measured budget, the id column repeats on
  every piece, and a row with no clean boundary left ships as-is so `render_pdf` keeps its
  honest `{"ok": False}` path instead of corrupting text.
- HTML heading slugs fold accents first (NFD + strip combining marks, `_slug` in html.py), so a
  Spanish heading "Integración" slugs to `integracion`, not `integraci-n`; the diagram-heading
  regexes (`_FIGURE_HEADING_RE` in html.py, `_PROCESS_DIAGRAM_HEADING_RE` in typst.py) match both
  "process diagram(s)" and "diagrama(s) de proceso".

## Side Effects

- Filesystem writes for the PDF/SVG outputs (the renderers).
- Spawns one external binary: `typst`. Mermaid diagrams arrive pre-rendered — the SVG/PNG
  rendering and the `mmdc` spawn live in `mermaid_utils`, driven by `roles`, outside this
  package. PDF text extraction uses the `pypdf` library (no external tool).
- Banding a tall diagram writes intermediate SVGs into `working_dir`, or — when the caller
  names none — into a temporary directory removed on exit (never the repo root).
- QA reads existing PDFs (read-only).
- The ReportLab fallback reads the vendored `vendor/fonts` Inter TTFs and registers them in
  ReportLab's global font registry once per process (`_register_inter_fonts`); with the fonts
  absent it writes nothing and renders in Helvetica.

## Verification

- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).
- Artifacts coverage: `tests/test_artifact_rendering.py`, `tests/test_pdf_export.py`,
  `tests/test_qa_continuation_classes.py`, `tests/test_qa_page_and_leak_truth.py`,
  `tests/test_reportlab_fallback.py`, `tests/test_svg_geometry.py`,
  `tests/test_typst_markup.py`.
- Spanish rendering coverage (added by `add-spanish-support`): `tests/test_spanish_support.py`
  — pins `build_typst_source`/`cover_rows_typst` locale substitution, `_register_inter_fonts`
  idempotence, a real Spanish ReportLab PDF, `build_html` Spanish chrome, and the
  `_qa_regexes`/`_continuation_mismatches`/`audit_html` needles for both languages.
- ReportLab tall-row reflow coverage (added by `fix-reportlab-tall-row-reflow`, 2026-12-16):
  `tests/test_reportlab_fallback.py` — `test_a_tall_table_row_reflows_into_pieces_instead_of_failing_the_pdf`
  and `test_the_reflow_is_language_neutral_with_an_es_fixture` pin that an over-frame row
  reflows into pieces with the id column repeated instead of failing the PDF, and that the
  reflow is language-neutral (es fixture, diacritic markers survive).