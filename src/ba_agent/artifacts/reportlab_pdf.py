"""ReportLab + svglib fallback PDF, used when the Typst binary is not available.

Deliberately a *fallback*, not the primary engine: its outline comes from a two-pass TOC rather than a native
bookmark tree, so the Typst path stays the default. It exists so a machine with no Typst binary still gets a
real PDF deliverable rather than nothing.
"""

from __future__ import annotations

import html
import re
import threading
from pathlib import Path
from typing import Any

from ..i18n import COVER_HEADER_LABELS, RENDERER_STRINGS, Language
from ..sanitize import strip_title_block
from .typst import CONTENT_HEIGHT_PT, CONTENT_WIDTH_PT, bundled_font_dir, prepare_diagrams

_INTER_FONT_LOCK = threading.Lock()
_INTER_FONTS_READY = False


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
                data = [
                    [Paragraph(_paragraph(cell), body) for cell in _split_row(row)]
                    for row in [table_lines[0], *table_lines[2:]]
                ]
                table = Table(data, repeatRows=1, hAlign="LEFT")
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
