# ba_agent.artifacts

## Overview
Deterministic deliverable rendering helpers: HTML/Markdown rendering, PDF typesetting (Typst preferred, ReportLab fallback), SVG sanitization-adjacent rendering, and QA audits. No model calls.

## Interface
- `artifacts/__init__.py`: `pdf_engine()`, `_reportlab_ready()`, `render_spec_pdf(..., language="en")`, `_render_spec_pdf(...)`
- `artifacts/html.py`: `_slug(text, used)`, `_inline(text)`, `_cells(line)`, `markdown_to_html(markdown, headings)`, `build_html(state_title, spec_markdown, diagrams, *, meta="", cover=None, language="en")`
- `artifacts/qa.py`: `_extract_text(pdf_path)`, `_extract_pages(pdf_path)`, `_continuation_mismatches(pages, *, language="en")`, `_outline_titles(pdf_path)`, `_link_annotations(pdf_path)`, `_stroke_segments(data, box_height, box_width=595.28)` and `_stroke_hlines(segs)` (the content-stream geometry interpreter), `_page_fragments(pages)`, `_page_clusters(pages)`, `_pagination_findings(fragments, clusters, text_error_pages, cell_streams=None, md_headers=None)`, `_table_pagination_audit(pdf_path, spec_markdown=None)` (report-only orphan/cut/footer-overflow census), `_qa_regexes(language)` (builds the figure-caption and continuation-citation needles per language from `ba_agent.i18n.QA_NEEDLES`), `audit_html(html_path)`, `audit_pdf(pdf_path, spec_markdown, diagrams, *, engine=None, language="en")` (using `ba_agent.svg_checks` predicates and recording `diagram_provenance`), `MARKDOWN_LEAKS`
- `artifacts/reportlab_pdf.py`: `_available()`, `_register_inter_fonts()` (vendored Inter faces, once per process), `_paragraph(text)`, `_split_row(line)`, `render_pdf(..., language="en")`, `SpecDoc`, `_diagram_svg_text(chunk)`, `_diagram_block(...)`, `_fallback_note(figure, *, language="en")`
- `artifacts/typst.py`: `find_typst()`, `typst_version(binary)`, `_escape(value)`, `_typst_string(value)`, `inline_markdown(text)`, `_cells(line)`, `_column_widths(rows)`, `_header_expr(cell)`, `_inline_code(text)`, `_content_expr(cell)`, `_table_to_typst(lines)`, `markdown_to_typst(markdown)`, `svg_native_size(svg_text)`, `_svg_viewbox(svg_text)`, `_compose(first, second)`, `_transform_y(...)`, `_apply_transform(raw, parent)`, `_path_points(d)`, `_attribute_number(...)`, `_resolve_length(raw, font_size)`, `ElementBox`, `element_boxes(svg_text)` (the one scan), `_shape_bboxes(svg_text)` (its profile projection), `_ink_profile(svg_text, rows)`, `_pack_band_cuts(profile, bands, max_band_rows, min_band_rows)`, `_snap_off_boxes(...)`, `_pack_bands(...)`, `_band_box(...)`, `_grow_to_drawn_extent(svg_text, boxes)`, `_crop_svg(svg_text, y0, y1, x0, x1)`, `DiagramFigure`, `_window_weight(profile, row, span)`, `cut_ink(svg, cut_rows, rows)` (nearby ink, for ranking), `straddling_weight(svg, cut_rows)` (what a cut passes through, for the gate), `prepare_diagrams(diagrams, directory, *, language="en")`, `figures_to_typst(figures, *, with_heading=True, language="en")`, `place_figures(body, figure_blocks)`, `cover_rows_typst(cover, *, language="en")`, `build_typst_source(title, version, date, status, body, cover=None, *, language="en")`, `render_pdf(..., language="en")`, `pdf_pages(pdf_path)`, `CELL_PAD_PT`, `CONTENT_HEIGHT_PT`, `CONTENT_WIDTH_PT`, `PAGE_HEIGHT_PT`, `TOP_MARGIN_PT` (the box the QA geometry lane reads), `CUT_WINDOW_SPAN`, `DIAGRAM_CAP_PT`, `GLYPH_ADVANCE_PT`, `IDENTITY_TRANSFORM`, `MAX_DIAGRAM_HEIGHT_PT`, `PROJECT_ROOT`
- Subpackages: none.

## Invariants
- PDF rendering never raises into the run; missing engine or render failure leaves Markdown/HTML intact (`export.write_pdf`).
- QA audits in this package return report dicts and write nothing; the export layer (`export.write_pdf`, outside this package) persists the report as `pdf_qa.json`, even when no PDF is produced.
- Typst is preferred when discoverable (`BA_TYPST_BIN`, PATH, `vendor/typst/`); otherwise ReportLab + svglib.
- One geometry scan per diagram: the picker, `cut_ink` and QA all read `element_boxes`, so the row the picker
  calls clean is the row QA scores. A band may not slice a node box or a label; when no clean row exists inside
  the band-height bounds the bander adds a band (up to `MAX_EXTRA_BANDS`) rather than cutting through a shape.
- A banded figure is one figure across its pages: the caption carries "Figure i — title — page k of n", the
  drawing box is capped at `SPLIT_FIGURE_CAP_PT` to leave room for the From/Continue cites, and the ReportLab
  fallback prints "title — part k of n" with no page citations because it has no page anchors to resolve.
- SVG text is sanitized before embedding (see `ba_agent.sanitize`).

## Side Effects
- Filesystem writes for PDF/SVG outputs (the renderers). No PNG is produced here (the renderPM raster route is deliberately avoided), and nothing here writes `pdf_qa.json`: QA audits return report dicts, and the export layer persists the report outside this package.
- Spawns external binaries: `typst`, optional `mmdc` (mermaid-cli, driven via `ba_agent.diagram_renderers` and `ba_agent.mermaid_utils` with `ba_agent.svg_checks` acceptance). PDF text extraction uses the `pypdf` library (no external tool).
- Reads existing PDFs for QA checks.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
