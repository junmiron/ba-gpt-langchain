"""ReportLab + svglib fallback PDF, used when the Typst binary is not available.

Deliberately a *fallback*, not the primary engine: its outline comes from a two-pass TOC rather than a native
bookmark tree, so the Typst path stays the default. It exists so a machine with no Typst binary still gets a
real PDF deliverable rather than nothing.
"""

from __future__ import annotations

import html
import math
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..i18n import COVER_HEADER_LABELS, RENDERER_STRINGS, Language
from ..sanitize import strip_title_block
from .typst import CONTENT_HEIGHT_PT, CONTENT_WIDTH_PT, _split_cell, bundled_font_dir, prepare_diagrams

_INTER_FONT_LOCK = threading.Lock()
_INTER_FONTS_READY = False

#: The 'normal' frame SimpleDocTemplate builds carries reportlab's default 6pt
#: padding on every side (frames.py `Frame.__init__`), so the box a flowable
#: really gets is the margin-derived content size minus 12pt per axis — the
#: leg's LayoutError printed exactly this usable box (458.55 x 693.83 for A4
#: with 22/24mm margins). fix-reportlab-tall-row-reflow budgets against it.
_FRAME_PADDING_PT = 6.0
#: TableStyle cell padding defaults (tables.py: left/right 6, top/bottom 3).
_TABLE_PAD_X_PT = 12.0
_TABLE_PAD_Y_PT = 6.0
#: Slack kept under the usable frame height when budgeting a reflowed row: the
#: repeated header band, grid lines and rounding must never push a piece over
#: the edge (D1 step 3 of fix-reportlab-tall-row-reflow).
_ROW_BUDGET_SLACK_PT = 16.0


def _register_inter_fonts() -> bool:
    """Register the vendored Inter TTFs with ReportLab once; False when the fonts are absent.

    Thread-safe: the registration flag is only flipped under the module lock, and re-registering the
    same face is harmless, so concurrent deliverables on one process cannot half-initialise the font
    (design add-spanish-support §6: the fallback must render Spanish accents with the same face as
    the Typst lane).
    """
    global _INTER_FONTS_READY
    with _INTER_FONT_LOCK:
        if _INTER_FONTS_READY:
            return True
        font_dir = bundled_font_dir()
        if font_dir is None:
            return False
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            for name, filename in (("Inter", "Inter-Regular.ttf"), ("Inter-Bold", "Inter-Bold.ttf")):
                path = font_dir / filename
                if path.is_file():
                    pdfmetrics.registerFont(TTFont(name, str(path)))
        except Exception:  # noqa: BLE001 - a font problem must not fail the deliverable
            return False
        _INTER_FONTS_READY = True
        return True


def _available() -> bool:
    try:
        import reportlab  # noqa: F401
        from reportlab.lib.pagesizes import A4  # noqa: F401

        return True
    except Exception:  # noqa: BLE001 - the fallback is optional; Typst covers it when present
        return False


def _paragraph(text: str) -> str:
    escaped = (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<![\w])\*([^*\s][^*]*?)\*(?![\w])", r"<i>\1</i>", escaped)
    # `_emphasis_` on word boundaries, mirroring html.py's _inline and typst.py's inline_markdown (CR-06):
    # spec.py prints `_TBD: ..._` in dozens of places and the fallback printed the markers verbatim, so
    # the QA gate scored every fallback deliverable as an unrendered-emphasis leak. The guards keep
    # `FR_001` / `snake_case` (one underscore each) literal — the same boundaries qa.py's
    # _UNRENDERED_EMPHASIS_RE scans with.
    escaped = re.sub(r"(?<!\w)_([^_\s][^_]*?)_(?!\w)", r"<i>\1</i>", escaped)
    return escaped.replace("\\#", "#")


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _column_widths_pt(rows: list[list[str]], total_w: float, word_width: Callable[[str], float]) -> list[float]:
    """Proportional column widths in points — the typst.py `_column_widths` analogue.

    D1 step 1 of fix-reportlab-tall-row-reflow: ReportLab cannot measure auto
    widths before layout, so a table needs explicit colWidths to be reflowed at
    all. The allocation mirrors the Typst lane — a column never gets less than
    its longest word plus the cell padding, spare width goes to the columns
    carrying the most content, percentages clamp to 6-70% and the widest column
    absorbs the rounding. `word_width` measures a word with ReportLab's own
    metrics (D2: measure, don't estimate, where the engine allows it).
    """
    if not rows:
        return []
    columns = list(zip(*rows, strict=False))
    minimums: list[float] = []
    weights: list[int] = []
    for column in columns:
        words = [word for cell in column for word in cell.split()]
        longest = max((word_width(word) for word in words), default=0.0)
        minimums.append(longest + _TABLE_PAD_X_PT)
        weights.append(sum(len(cell) for cell in column) or 1)
    total_min = sum(minimums)
    if total_min >= total_w:
        fractions = [minimum / total_min * 100 for minimum in minimums]
    else:
        spare = total_w - total_min
        total_weight = sum(weights) or 1
        fractions = [
            (minimum + spare * weight / total_weight) / total_w * 100
            for minimum, weight in zip(minimums, weights, strict=False)
        ]
    # The 6% floor cannot exceed what the column count allows, or the widest
    # column's rounding correction would drive a width negative.
    floor_pct = min(6.0, 98.0 / max(1, len(fractions)))
    widths = [max(floor_pct, min(70.0, fraction)) for fraction in fractions]
    widest = widths.index(max(widths))
    widths[widest] += 100 - sum(widths)
    return [width / 100 * total_w for width in widths]


def _reflow_tall_rows(
    rows: list[list[str]],
    widths: list[float],
    budget: float,
    row_height: Callable[[list[str], list[float]], float],
) -> list[list[str]]:
    """Rows taller than the frame become consecutive pieces that each fit (D1 step 2).

    Port of typst.py `_reflow_tall_rows` measured with ReportLab's own wrap (D2):
    the leading id column repeats on every piece, short cells pad to the piece
    count, splits are word-boundary and span-safe (`_split_cell`), and a piece
    that still overflows doubles k and re-splits (D1 step 3). A row with no
    clean boundary left ships as-is — the layout then raises and `render_pdf`
    keeps its honest {"ok": False} path rather than corrupting text.
    """
    out: list[list[str]] = []
    for row in rows:
        if row_height(row, widths) <= budget:
            out.append(row)
            continue
        out.extend(_reflow_pieces(row, widths, budget, row_height))
    return out


def _reflow_pieces(
    row: list[str],
    widths: list[float],
    budget: float,
    row_height: Callable[[list[str], list[float]], float],
) -> list[list[str]]:
    """Split one over-tall row, re-measuring the pieces until they fit (D1 step 3)."""
    height = row_height(row, widths)
    k = max(2, math.ceil(height / max(budget, 1.0)))
    previous = -1
    pieces: list[list[str]] = []
    for _ in range(6):
        pieces = _reflow_split_once(row, widths, k, budget, row_height)
        if max(row_height(piece, widths) for piece in pieces) <= budget:
            return pieces
        if len(pieces) == previous:
            # No clean word boundary left to cut at: the next doubling cannot
            # help either, so ship what we have and let the honest failure path
            # (LayoutError -> {"ok": False}) speak.
            return pieces
        previous = len(pieces)
        k *= 2
    return pieces


def _reflow_split_once(
    row: list[str],
    widths: list[float],
    k: int,
    budget: float,
    row_height: Callable[[list[str], list[float]], float],
) -> list[list[str]]:
    """One reflow attempt: k consecutive pieces, the id column repeated on each."""
    if row_height([row[0]], widths[:1]) > budget:
        # F7 (typst.py:477-484): the id column is itself over-tall — repeating
        # it would duplicate the overflow on every piece; split every column
        # instead (no id repetition).
        parts = [_split_cell(cell, k) for cell in row]
        longest = max(len(part) for part in parts)
        parts = [part + [""] * (longest - len(part)) for part in parts]
        return [list(part) for part in zip(*parts, strict=True)]
    pieces: list[list[str]] = []
    for index, cell in enumerate(row):
        if index == 0:
            pieces.append([cell] * k)  # the id column travels with every piece
        elif row_height([cell], widths[index : index + 1]) > budget:
            pieces.append(_split_cell(cell, k))
        else:
            pieces.append([cell] + [""] * (k - 1))
    longest = max(len(part) for part in pieces)
    pieces = [part + [""] * (longest - len(part)) for part in pieces]
    return [[part[piece] for part in pieces] for piece in range(longest)]


def render_pdf(
    spec_markdown: str,
    pdf_path: Path,
    *,
    title: str,
    version: str = "0.1",
    date: str = "",
    status: str = "Draft",
    diagrams: list[dict[str, Any]] | None = None,
    working_dir: Path | None = None,
    cover: list[tuple[str, str]] | None = None,
    language: Language = "en",
) -> dict[str, Any]:
    """Write a PDF with ReportLab. Returns ``{"ok": bool, "engine": "reportlab", "error": str | None}``."""
    if not _available():
        return {"ok": False, "engine": "reportlab", "error": "reportlab not installed"}

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.platypus.tableofcontents import TableOfContents

    styles = getSampleStyleSheet()
    inter = _register_inter_fonts()
    body_font = "Inter" if inter else "Helvetica"
    bold_font = "Inter-Bold" if inter else "Helvetica-Bold"
    body = ParagraphStyle(
        "spec-body", parent=styles["BodyText"], fontName=body_font, fontSize=9.5, leading=12.5, spaceAfter=6
    )
    h1 = ParagraphStyle(
        "spec-h1",
        parent=styles["Heading1"],
        fontName=bold_font,
        fontSize=15,
        spaceAfter=10,
        textColor=colors.HexColor("#111827"),
    )
    h2 = ParagraphStyle(
        "spec-h2",
        parent=styles["Heading2"],
        fontName=bold_font,
        fontSize=12,
        spaceAfter=8,
        textColor=colors.HexColor("#1f2937"),
    )
    h3 = ParagraphStyle("spec-h3", parent=styles["Heading3"], fontName=bold_font, fontSize=10.5, spaceAfter=6)
    # The cover title is not a section, so it gets its own style name and never enters the Contents.
    cover_title = ParagraphStyle("spec-title", parent=h1, fontSize=19)
    meta = ParagraphStyle("spec-meta", parent=body, fontSize=9, textColor=colors.HexColor("#6b7280"))

    class SpecDoc(SimpleDocTemplate):
        """ReportLab needs an explicit hook to turn headings into bookmarks + TOC entries.

        Without this the fallback PDF has no outline at all, and the QA gate would report a Contents
        that is not clickable. ReportLab also rejects an outline that jumps a level (H1 straight to
        H3), so the level is clamped to one deeper than the last emitted entry.
        """

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._last_outline_level = -1

        def handle_documentBegin(self) -> None:
            # multiBuild re-runs the document with a fresh canvas; the outline stack restarts each pass.
            self._last_outline_level = -1
            super().handle_documentBegin()

        def afterFlowable(self, flowable: Any) -> None:
            if not isinstance(flowable, Paragraph):
                return
            name = flowable.style.name
            level = {"spec-h1": 0, "spec-h2": 1, "spec-h3": 2}.get(name)
            if level is None:
                return
            level = min(level, self._last_outline_level + 1)
            self._last_outline_level = level
            key = f"h-{self.seq.nextf('heading')}"
            # flowable.text is ReportLab markup: tags must be stripped *and* entities decoded, or a
            # heading like "User Roles & Personas" shows up in the bookmark tree as "User Roles &amp; Personas".
            plain = html.unescape(re.sub(r"<[^>]+>", "", flowable.text)).strip()
            # bookmarkPage alone only makes a named destination; addOutlineEntry builds the visible tree,
            # and the TOC only links entries it received through the 'TOCEntry' notification.
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(plain, key, level=level, closed=0)
            self.notify("TOCEntry", (level, plain, self.page, key))

    document = SpecDoc(
        str(pdf_path),
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=24 * mm,
        bottomMargin=24 * mm,
        title=title,
        author="BA agent",
    )

    # The 'normal' frame carries reportlab's default 6pt padding per side, so the
    # box a flowable really gets is 12pt smaller per axis than the margin-derived
    # content size — the leg's LayoutError printed exactly this usable box.
    frame_w = document.width - 2 * _FRAME_PADDING_PT
    frame_h = document.height - 2 * _FRAME_PADDING_PT

    def word_width(word: str) -> float:
        return stringWidth(word, body_font, body.fontSize)

    def cell_height(cell: str, col_w: float) -> float:
        """One cell's laid-out height at its column width — reportlab's own wrap
        (D2: measure, don't estimate), plus the row padding the table adds."""
        _, height = Paragraph(_paragraph(cell), body).wrap(max(col_w - _TABLE_PAD_X_PT, 1.0), 1e6)
        return height + _TABLE_PAD_Y_PT

    def row_height(row: list[str], widths: list[float]) -> float:
        return max((cell_height(cell, w) for cell, w in zip(row, widths, strict=False)), default=0.0)

    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("toc-1", fontName=bold_font, fontSize=10, leading=13, spaceAfter=3),
        ParagraphStyle("toc-2", fontName=body_font, fontSize=9, leading=12, leftIndent=14, spaceAfter=2),
    ]

    strings = RENDERER_STRINGS[language]
    story: list[Any] = [
        # The title is user content: escape it like every other Paragraph input so an "&" or "<" in a
        # project name cannot break ReportLab's mini-XML (design add-spanish-support §6).
        Paragraph(_paragraph(title), cover_title),
        Spacer(1, 8),
        Paragraph(_paragraph(strings["cover_line"].format(version=version, date=date, status=status)), meta),
    ]
    # Sponsor / Related Area / Author come from the same cover list the Markdown title page uses;
    # Version, Date and Status are already in the line above (both languages' spellings are filtered).
    extra_rows = [(label, value) for label, value in (cover or []) if label not in COVER_HEADER_LABELS]
    if extra_rows:
        story.append(Spacer(1, 14))
        story.append(
            Table(
                [
                    [Paragraph(f"<b>{_paragraph(label)}</b>", meta), Paragraph(_paragraph(value), meta)]
                    for label, value in extra_rows
                ],
                colWidths=[38 * mm, 110 * mm],
            )
        )
    story += [PageBreak(), toc, PageBreak()]

    # The cover above is drawn from `cover_fields`, so the Markdown title page `assemble_spec` prepends
    # would duplicate it (the Typst lane strips it for the same reason — CR-09).
    lines = strip_title_block((spec_markdown or "").replace("\r\n", "\n")).split("\n")
    index = 0
    in_code = False
    code: list[str] = []
    fence_lang = ""
    while index < len(lines):
        line = lines[index]
        if line.strip().startswith("```"):
            if in_code:
                # Drop fenced Mermaid exactly like the Typst lane (typst.py markdown_to_typst:574):
                # the figure travels as a rendered diagram via `diagrams=`, and printing the source
                # here leaks the fence markers and the `flowchart TD` line into reader text — the QA
                # gate's leak scan assumes fences are gone before rendering (qa.py SHOWN_SOURCE_RE
                # comment); the fallback was the one lane that did not honour it.
                if fence_lang != "mermaid":
                    story.append(Paragraph("<br/>".join(_diagram_svg_text(c) for c in code) or "", body))
                code = []
                in_code = False
            else:
                in_code = True
                fence_lang = line.strip().lstrip("`").strip().lower()
            index += 1
            continue
        if in_code:
            code.append(line)
            index += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            story.append(Paragraph(_paragraph(heading.group(2)), {1: h1, 2: h2}.get(level, h3)))
            index += 1
            continue

        if re.match(r"^\s*\|.*\|\s*$", line):
            table_lines = []
            while index < len(lines) and re.match(r"^\s*\|.*\|\s*$", lines[index]):
                table_lines.append(lines[index])
                index += 1
            if len(table_lines) >= 2 and re.match(r"^\s*\|[\s|:-]+\|\s*$", table_lines[1]):
                header = _split_row(table_lines[0])
                data_rows = [_split_row(row) for row in table_lines[2:]]
                # Ragged rows shift every later cell into the wrong column and the
                # reflow's zip semantics need a uniform width (CR-10, the Typst
                # lane's `_table_to_typst`): normalize to the header's length.
                data_rows = [row[: len(header)] + [""] * max(0, len(header) - len(row)) for row in data_rows]
                # Explicit column widths + measured reflow (fix-reportlab-tall-row-
                # reflow D1/D2): a row taller than the frame used to raise
                # LayoutError and take the whole deliverable down with it ("no PDF
                # engine produced a file"). The 1pt keeps the width sum off the
                # frame's exact available width.
                col_widths = _column_widths_pt([header, *data_rows], frame_w - 1.0, word_width)
                budget = frame_h - row_height(header, col_widths) - _ROW_BUDGET_SLACK_PT
                data_rows = _reflow_tall_rows(data_rows, col_widths, budget, row_height)
                data = [[Paragraph(_paragraph(cell), body) for cell in row] for row in [header, *data_rows]]
                table = Table(data, repeatRows=1, colWidths=col_widths, hAlign="LEFT")
                table.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d5dd")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ]
                    )
                )
                story.append(table)
            continue

        if re.match(r"^\s*>", line):
            story.append(Paragraph(_paragraph(line.strip().lstrip("> ")), body))
            index += 1
            continue

        if re.match(r"^\s*[-*+]\s+", line) or re.match(r"^\s*\d+\.\s+", line):
            story.append(Paragraph(_paragraph(line.strip()), body))
            index += 1
            continue

        if line.strip():
            story.append(Paragraph(_paragraph(line.strip()), body))
        index += 1

    figure = _diagram_block(diagrams or [], styles, body, h2, working_dir, language=language)
    if figure:
        story.append(PageBreak())
        story.extend(figure)

    try:
        # two passes: the first collects the TOC entries, the second lays them out with page numbers
        document.multiBuild(story)
    except Exception as exc:  # noqa: BLE001 - a PDF-render failure must not fail the deliverable
        return {"ok": False, "engine": "reportlab", "error": f"{type(exc).__name__}: {exc}"}

    from .typst import pdf_pages

    return {"ok": pdf_path.exists(), "engine": "reportlab", "error": None, "pages": pdf_pages(pdf_path)}


def _diagram_svg_text(chunk: str) -> str:
    return _paragraph(chunk.replace("<", "&lt;"))


def _diagram_block(
    diagrams: list[dict[str, Any]],
    styles: Any,
    body: Any,
    h2: Any,
    working_dir: Path | None,
    *,
    language: Language = "en",
) -> list[Any]:
    """Embed diagrams as vector paths, banded to the page box.

    The Drawing svglib returns is itself a Flowable, so no rasterising is needed — which matters
    because `renderPM` (the PNG route) requires rlPyCairo, and without it every diagram would have
    silently degraded into a block of Mermaid source. If svglib cannot parse the SVG at all we print
    the source as code rather than dropping the figure.
    """
    from reportlab.platypus import Paragraph, Spacer
    from svglib.svglib import svg2rlg

    story: list[Any] = []
    if working_dir is None:
        raise ValueError("render_pdf requires a working_dir; band SVGs must not be written to the caller's cwd")
    figures = prepare_diagrams(diagrams or [], working_dir, language=language)
    for figure in figures:
        # The fallback has no page anchors to cite, so it prints its own part-of caption rather than the
        # Typst form's document page numbers (WP3 step 19): a "Page 7" line that pointed at nothing would be
        # a worse lie than a pagination that is only relative to the figure.
        total = len(figure.files)
        for band_index, band_file in enumerate(figure.files, start=1):
            caption = (
                RENDERER_STRINGS[language]["part_caption"].format(title=figure.title, band=band_index, total=total)
                if total > 1
                else figure.title
            )
            story.append(Paragraph(_paragraph(caption), h2))
            drawing = None
            try:
                drawing = svg2rlg(band_file)
            except Exception:  # noqa: BLE001 - a malformed SVG should not fail the deliverable
                drawing = None
            if drawing is not None and drawing.width and drawing.height:
                # Each band is already sized to fit the content box; clamp anyway so a band whose
                # intrinsic size disagrees with its viewBox cannot overflow the page.
                scale = min(CONTENT_WIDTH_PT / drawing.width, (CONTENT_HEIGHT_PT - 60.0) / drawing.height, 1.0)
                drawing.width, drawing.height = drawing.width * scale, drawing.height * scale
                story.append(drawing)
            else:
                story.append(Paragraph(_paragraph(_fallback_note(figure, language=language)), body))
            story.append(Spacer(1, 10))
    return story


def _fallback_note(figure: Any, *, language: Language = "en") -> str:
    """What a reader sees when the fallback engine cannot draw a band."""
    return RENDERER_STRINGS[language]["undrawn_notice"].format(title=figure.title)
