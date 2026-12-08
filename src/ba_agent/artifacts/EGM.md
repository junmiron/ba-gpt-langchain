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
  working_dir, cover) -> dict` — Typst first, ReportLab fallback. Never raises: a failed PDF
  must not fail the run.

### html.py — Markdown → HTML

- `markdown_to_html(markdown, headings) -> str` — renders Markdown to an HTML fragment.
- `build_html(state_title, spec_markdown, diagrams, *, meta="", cover=None) -> str` — renders
  the spec as a standalone HTML document with a sidebar Contents and diagram viewports.

### qa.py — deliverable QA audit

- `audit_html(html_path) -> dict` — QA gate for the HTML deliverable: TOC anchors must
  resolve, and diagrams must be real and isolated.
- `audit_pdf(pdf_path, spec_markdown, diagrams, *, engine=None) -> dict` — returns a QA
  report; `ok` is `False` for structural failures, including a missing, blank or stale
  diagram.
- Leak markers: `MARKDOWN_LEAKS` (`"|---|"`, ``"```"``, `"**"`), `LINE_BREAK_LEAK_RE` and
  `SHOWN_SOURCE_RE` — flag Markdown that reached the deliverable unrendered.

### reportlab_pdf.py — the pure-Python PDF fallback

- `render_pdf(...) -> dict` — writes a PDF with ReportLab; returns
  `{"ok": bool, "engine": "reportlab", "error": str | None}`.

### typst.py — the primary PDF engine and the geometry source

- Discovery / binary: `find_typst() -> str | None`, `typst_version(binary) -> str`,
  `bundled_font_dir() -> Path | None`.
- Markdown → Typst: `inline_markdown(text) -> str`, `markdown_to_typst(markdown) -> str`,
  `build_typst_source(title, version, date, status, body)`.
- SVG geometry and banding: `svg_native_size(svg_text)`, `element_boxes(svg_text)` (the one
  scan), the `ElementBox` and `DiagramFigure` data classes, `cut_ink(svg, cut_rows, rows)`,
  `straddling_weight(svg, cut_rows)`, `IDENTITY_TRANSFORM`.
- Figures: `prepare_diagrams(diagrams, directory)`, `figures_to_typst(figures, *,
  with_heading=True)`, `place_figures(...)`, `cover_rows_typst(...)`.
- Render: `render_pdf(...) -> dict` (returns `{"ok", "engine", "error"}`), `pdf_pages(pdf_path)`.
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

## Side Effects

- Filesystem writes for the PDF/SVG outputs (the renderers).
- Spawns one external binary: `typst`. Mermaid diagrams arrive pre-rendered — the SVG/PNG
  rendering and the `mmdc` spawn live in `mermaid_utils`, driven by `roles`, outside this
  package. PDF text extraction uses the `pypdf` library (no external tool).
- Banding a tall diagram writes intermediate SVGs into `working_dir`, or — when the caller
  names none — into a temporary directory removed on exit (never the repo root).
- QA reads existing PDFs (read-only).

## Verification

- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).
- Artifacts coverage: `tests/test_artifact_rendering.py`, `tests/test_pdf_export.py`,
  `tests/test_qa_continuation_classes.py`, `tests/test_qa_page_and_leak_truth.py`,
  `tests/test_reportlab_fallback.py`, `tests/test_svg_geometry.py`,
  `tests/test_typst_markup.py`.