"""PDF QA gate — Phase 2.

The sibling project's renderer had no assertions on its own output: a bad table conversion or a diagram cut
through a node produced a plausible-looking PDF nobody caught. This module checks the produced PDF against the
spec it came from, and fails loudly enough to show up in the timeline and the deliverable folder.

Checks (all evidence-based, read from the actual file):
  1. file opens and has > 0 pages
  2. no raw Markdown, emphasis or Typst/Mermaid source leaked into the text (``|---|``, ``` ``` ``, ``**``, pipe
     rows, ``_emphasis_``, ``raw(``, ``link(``, a bare ``flowchart TD``)
  3. every requirement ID in the spec appears in the PDF text
  4. the linked contents outline exists, covers the top-level headings, and is clickable
  5. diagrams are present, their SVG carries native ``<text>`` labels rather than ``<foreignObject>``, the SVG
     was rendered from the code that ships (hash match), and any banded figure's cut rows contain no dark ink
  6. the page reports the fonts and objects it embedded, so "the diagram is missing" and "the labels are blank"
     are distinguishable from each other
  7. table pagination geometry, read from the content stream's stroked rules and corroborated by the
     repeated-header text at each fragment's top (report-only): a proven one-row strand
     (`table_orphan_rows`), a mid-cell row cut - an unruled band ending at the page-floor clip
     border (`table_split_row_tails`), a row drawn past the content box (`table_row_overflow`),
     and shape-only pairs whose header text disagrees (`table_unverified_continuations`) are
     recorded per page (`table_geometry_pages`, incl. `text_error`) so a strand can never again
     read as a clean sheet

Items in 5 and 6 are hard failures where the old gate stayed silent: a deliverable that ships a blank diagram
or an SVG of a superseded revision is worse than one that admits it could not render, because the reader
cannot tell the difference from the page (CR-12).
"""

from __future__ import annotations

import contextlib
import hashlib
import html
import itertools
import re
import tempfile
from pathlib import Path
from typing import Any, cast

from ..c4_ir import C4Diagram, c4_sha256
from ..i18n import QA_NEEDLES, Language
from ..process_ir import ProcessDiagram, ir_sha256
from ..sanitize import strip_title_block
from ..svg_checks import (
    check_native_text_labels,
    check_no_external_refs,
    check_no_foreign_object,
)
from .typst import (
    BUNDLED_FONT_FAMILIES,
    CONTENT_WIDTH_PT,
    PAGE_HEIGHT_PT,
    TOP_MARGIN_PT,
    element_boxes,
    prepare_diagrams,
    straddling_weight,
)

MARKDOWN_LEAKS = ("|---|", "```", "**")

#: A pipe-delimited row that the PDF printed as text instead of typesetting as a table. The live run
#: ba-20261124-034407-e66bfd leaked exactly `| ID | Requirement |` for a drafted table whose `|---|` row was
#: missing, so the check looks for the shape, not for that one string. Two or more cells are required, so a
#: pair of pipes inside a sentence stays legal. NOT line-anchored (task 4.3, goldfish #34 F34-7): the leg-13
#: PDF text layer carried 44 pipe characters while the anchored scan reported zero leaks, because the
#: typeset cells wrap into longer extracted lines.
_PIPE_ROW_RE = re.compile(r"\|[^|\n]+\|(?:[^|\n]+\|)+")

#: QA text-layer needles are language pairs in :mod:`ba_agent.i18n` (``(en, es)`` tuples); the figure
#: patterns are built per language so an `es` PDF is audited with Spanish words and an `en` PDF with
#: English ones (design add-spanish-support §6).
_QA_LANG_INDEX: dict[Language, int] = {"en": 0, "es": 1}


def _qa_regexes(language: Language) -> tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str]]:
    """(figure-page caption, banded figure caption, continuation citation) patterns for one language.

    A band page's own caption reads "Figure 3 — tall flowchart — page 2 of 5" / "Figura 3 — … — página 2
    de 5": the figure number and the figure's own pagination, never a document page number - that is what
    the continuation lines cite. The same caption with its title captured lets a band audit record be
    cross-referenced to the physical PDF page that carries it (task 4.5). The continuation lines are what
    Typst resolves from the band anchors; a citation that disagrees with the page it was printed on means
    the anchor->page mapping broke, which is exactly the failure the mechanism exists to make visible
    (WP3 step 23).
    """
    i = _QA_LANG_INDEX[language]
    figure_word = QA_NEEDLES["figure_word"][i]
    page_word = QA_NEEDLES["page_word"][i]
    of_word = QA_NEEDLES["of_word"][i]
    figure_page = re.compile(rf"{figure_word}\s+(\d+)[^\n]*?{page_word}\s+(\d+)\s+{of_word}\s+(\d+)")
    figure_caption = re.compile(
        rf"{figure_word}\s+(\d+)\s*[\u2014\u2013-]\s*(.*?)\s*[\u2014\u2013-]\s*"
        rf"{page_word}\s+(\d+)\s+{of_word}\s+(\d+)"
    )
    page_cite = re.compile(rf"({QA_NEEDLES['from_page'][i]}|{QA_NEEDLES['continue_on_page'][i]})\s+(\d+)")
    return figure_page, figure_caption, page_cite


#: Labels pulled in by reference. The scan sees no coordinates for them, so a diagram that labels with
#: `<use>` has ink the profile cannot price — recorded rather than hidden (Q3).
_USE_RE = re.compile(r"<use\b")

#: Diagram line-break markup that reached the reader instead of staying inside the figure. The tolerant
#: pattern is not paranoia: the PDF text layer breaks the tag itself. A live deliverable prints 96 of them
#: and a literal `<br/>` scan finds 57, because 39 come out as `<br/` plus a line break plus `>` — so the
#: count comes from the tag as written, not from one spelling
#: (docs/baseline/17-live-oracle-leg-findings.md §4, openspec/changes/fix-diagram-label-markup-in-reader-text).
LINE_BREAK_LEAK_RE = re.compile(r"<br\s*/?\s*>", re.I)

#: Diagram source the deliverable shows on purpose. It has to leave the page *before* the leak scan: the
#: HTML audit strips tags and then unescapes what is left, so the escaped source inside a disclosure block
#: would come back as exactly the markup this rule hunts, and every wrapped-label deliverable would fail on
#: its own source listing. The Typst/PDF lane needs no carve-out — fenced Mermaid is dropped from the body
#: before it renders (tests/test_artifact_rendering.py).
SHOWN_SOURCE_RE = re.compile(
    r'<details[^>]*class="[^"]*(?:mermaid-src|diagram-src|ir-src|dot-src)[^"]*".*?</details>'
    r"|<pre\b.*?</pre>|<code\b.*?</code>",
    re.I | re.S,
)

#: Emphasis markers that reached the reader. Bounded by word boundaries so `snake_case` and `FR_001` — one
#: underscore each — do not read as a leak, while `_TBD: needs sponsor input_` does (CR-06).
_UNRENDERED_EMPHASIS_RE = re.compile(r"(?<!\w)_[^_\n]{2,80}_(?![\w_])")
#: Typst, Mermaid, DOT, or ProcessDiagram IR source printed verbatim instead of rendered.
_SOURCE_LEAK_RES = (
    re.compile(r"(?<![.\w])raw\("),
    re.compile(r"(?<![.\w])link\("),
    re.compile(r"^\s*(?:graph|flowchart)\s+(TD|TB|BT|LR|RL)\b", re.M),
    re.compile(r"^\s*(sequenceDiagram|stateDiagram(?:-v\d)?|classDiagram|erDiagram|gantt)\b", re.M),
    re.compile(r'^\s*(?:strict\s+)?(?:di)?graph\s+(?:[A-Za-z_]\w*|"[^"]+")?\s*\{', re.M),
    re.compile(r'"kind"\s*:\s*"process"(?=[,\s\}])[\s\S]*?"(?:nodes|edges|lanes)"\s*:'),
    re.compile(r'"kind"\s*:\s*"c4_(?:context|container|component)"(?=[,\s\}])[\s\S]*?"(?:elements|relationships)"\s*:'),
)


def _extract_pages(pdf_path: Path) -> list[str]:
    """The PDF text, one entry per page, in page order.

    QA needs page identity for anything that cites a page: a band continuation line is only checkable against
    the page it was printed on, and a joined string cannot answer that (WP3 step 23).
    """
    try:
        from pypdf import PdfReader

        return [(page.extract_text() or "") for page in PdfReader(str(pdf_path)).pages]
    except Exception:  # noqa: BLE001 - QA must not crash the deliverable
        return []


def _extract_text(pdf_path: Path) -> str:
    return "\n".join(_extract_pages(pdf_path))


def _outline_titles(pdf_path: Path) -> list[str]:
    try:
        from pypdf import PdfReader

        def walk(items) -> list[str]:
            titles: list[str] = []
            for item in items or []:
                if isinstance(item, (list, tuple)):
                    titles.extend(walk(item))
                    continue
                if isinstance(item, dict):
                    title = item.get("/Title") or item.get("title")
                    if title:
                        titles.append(str(title))
                    nested = item.get("/Kids") or item.get("children")
                    if nested:
                        titles.extend(walk(nested))
                else:
                    title = getattr(item, "title", None)
                    if title:
                        titles.append(str(title))
                    children = getattr(item, "children", None)
                    if callable(children):
                        children = children()
                    if children:
                        titles.extend(walk(children))
            return titles

        return walk(PdfReader(str(pdf_path)).outline)
    except Exception:  # noqa: BLE001 - QA must not crash the deliverable
        return []


def _link_annotations(pdf_path: Path) -> int:
    """Count internal link annotations — a Contents block that is not clickable is not a Contents block.

    Typst emits the outline entries as `/Link` annotations whose `/Dest` is an indirect reference, so the
    check cannot rely on `/Dest` being an array.
    """
    try:
        from pypdf import PdfReader

        count = 0
        for page in PdfReader(str(pdf_path)).pages:
            for annot in page.get("/Annots") or []:
                obj = annot.get_object()
                if obj.get("/Subtype") != "/Link":
                    continue
                # Typst writes /Dest, ReportLab writes an /A GoTo action — both are clickable.
                if obj.get("/Dest") is not None or obj.get("/A") is not None:
                    count += 1
        return count
    except Exception:  # noqa: BLE001 - QA must not crash the deliverable
        return 0


def _page_resources(pdf_path: Path) -> dict[str, Any]:
    """Fonts and embedded objects the PDF actually carries, read from its resource dictionaries.

    A missing bundled font is otherwise invisible to the reader: Typst substitutes a fallback face and the
    document looks fine at a glance (CR-10). Note what Typst does *not* do: it inlines an SVG's vector content
    into the page's content stream instead of attaching an XObject, so an XObject count says nothing about Typst
    diagrams — the diagram checks live on the SVG side (labels, hash) and ReportLab's raster path is what
    `images` reflects. pymupdf would do the same font job for the price of a second PDF stack, so pypdf is asked
    directly.
    """
    fonts: set[str] = set()
    forms = images = 0
    try:
        from pypdf import PdfReader

        for page in PdfReader(str(pdf_path)).pages:
            # pypdf types `/Resources` as an indirect object: a dict, or None. `cast(Any, ...)` says "stop
            # checking this" once, which is what the resolution of an indirect object needs; a variable
            # annotation on the left-hand side does not, because the union is formed by the expression.
            resources = cast(Any, page.get("/Resources") or {}).get_object()
            for entry in (resources.get("/Font") or {}).values():
                base = entry.get_object().get("/BaseFont")
                if base:
                    fonts.add(str(base).split("+")[-1])
            for entry in (resources.get("/XObject") or {}).values():
                obj = entry.get_object()
                subtype = obj.get("/Subtype")
                if subtype == "/Image":
                    images += 1
                elif subtype == "/Form":
                    forms += 1
    except Exception:  # noqa: BLE001 - QA must not crash the deliverable
        pass
    return {"fonts": sorted(fonts), "form_objects": forms, "images": images}


def _text_leaks(text: str) -> list[str]:
    """Markdown, emphasis or renderer source that reached the reader instead of being typeset."""
    leaks = [marker for marker in MARKDOWN_LEAKS if marker in text]
    breaks = LINE_BREAK_LEAK_RE.findall(text)
    if breaks:
        # One entry per document, carrying the count: the warning line is what a human reads, and "96" is the
        # finding — a list of ten identical tags is noise.
        leaks.append(breaks[0] if len(breaks) == 1 else f"<br/> x{len(breaks)}")
    leaks += [m.group(0).strip()[:80] for m in _PIPE_ROW_RE.finditer(text)][:10]
    leaks += [m.group(0)[:80] for m in _UNRENDERED_EMPHASIS_RE.finditer(text)][:10]
    for pattern in _SOURCE_LEAK_RES:
        found = pattern.search(text)
        if found:
            leaks.append(found.group(0).strip()[:80])
    return leaks


def audit_html(html_path: Path) -> dict:
    """QA gate for the HTML deliverable: TOC anchors must resolve, and diagrams must be real and isolated.

    A TOC whose anchors do not resolve is worse than no TOC, so this checks anchor coverage rather than a raw
    link count. It also checks what the previous version missed (CR-04/CR-12): two inline SVGs sharing one
    ``id="my-svg"`` (their internal ``<style>`` rules then fight), a diagram with code but no rendered frame,
    and Typst/Mermaid source or raw emphasis printed as text.
    """
    try:
        text = html_path.read_text(encoding="utf-8")
    except OSError:
        return {"ok": False, "checks": {}, "warnings": ["HTML deliverable is unreadable"]}

    toc = re.search(r'<(?:nav|aside) class="toc"[^>]*>(.*?)</(?:nav|aside)>', text, re.S)
    links = re.findall(r'<a href="#([^"]+)"', toc.group(1)) if toc else []
    ids = set(re.findall(r'<h[1234] id="([^"]+)"', text))
    unresolved = [link for link in links if link not in ids]

    # Root ids of every SVG in the page, including inside an iframe `srcdoc`, where the markup is escaped.
    svg_ids = re.findall(r'<svg[^>]*\sid="([^"]+)"', text) + re.findall(r'&lt;svg[^"]*?id=\\&quot;([^&]+)', text)
    duplicated = sorted({svg_id for svg_id in svg_ids if svg_ids.count(svg_id) > 1})
    # Tags are stripped before the leak scan so `<em>` does not read as emphasis and `raw(` in an attribute
    # (a filename, say) is judged on the text the reader actually sees. Shown diagram source leaves the region
    # first, and before the unescape, or its escaped `<br/>` would unescape into the leak this rule reports.
    body = re.search(r"<main><article>(.*)</article></main>", text, re.S)
    region = SHOWN_SOURCE_RE.sub(" ", body.group(1) if body else text)
    visible = re.sub(r"<[^>]+>", " ", region)
    leaks = _text_leaks(html.unescape(visible))

    checks: dict[str, Any] = {
        "toc_present": bool(toc),
        "toc_links": len(links),
        "headings": len(ids),
        "unresolved_links": unresolved[:10],
        "diagram_frames": text.count("<iframe"),
        "inline_svg": text.count("<svg"),
        "duplicate_svg_ids": duplicated[:6],
        "mermaid_source_blocks": text.count('class="mermaid-src"'),
        "text_leaks": leaks[:10],
        # R7 regression alarm (report-only): a table cell ending in the truncation ellipsis means a
        # register cell was cut again. Register tables render full text since fix-register-cell-truncation;
        # grid/summary cells rarely end mid-cell in '...', so any hit deserves a look.
        "ellipsis_cells": len(re.findall(r"<td[^>]*>[^<]*\u2026\s*</td>", text)),
    }
    warnings = []
    if not toc:
        warnings.append("no Contents navigation block")
    elif not links:
        warnings.append("Contents block is empty")
    elif unresolved:
        warnings.append(f"{len(unresolved)} Contents links point at anchors that do not exist")
    if duplicated:
        warnings.append(f"duplicated SVG id(s) {duplicated} — their style blocks collide")
    if leaks:
        warnings.append(f"{len(leaks)} unrendered markup snippet(s) in the HTML text: {leaks[:4]}")
    ok = bool(toc) and bool(links) and not unresolved and not duplicated and not leaks
    return {"ok": ok, "checks": checks, "warnings": warnings}


def _continuation_mismatches(pages: list[str], *, language: Language = "en") -> list[str]:
    """Where a band page's continuation line disagrees with the sheet it was printed on.

    The citation arithmetic is checkable only against a rendered PDF: Typst resolves the anchors, and the
    result is wrong exactly when a figure page moves or doubles up. A page that carries two figure pages
    breaks the naive "own number plus one" reading for the second of them, which is the failure mode this
    records rather than hides (WP3 step 23).
    """
    mismatches: list[str] = []
    figure_page_re, _, page_cite_re = _qa_regexes(language)
    from_page_word = QA_NEEDLES["from_page"][_QA_LANG_INDEX[language]]
    for physical_page, page_text in enumerate(pages, start=1):
        captions = figure_page_re.findall(page_text)
        if not captions:
            continue
        if len(captions) > 1:
            # The caption says "page k of n" and the renderer puts one figure page on each sheet, so two on
            # one sheet means that promise broke — and the cites on the sheet can no longer be read as
            # "own page plus or minus one" for either of them. Report it as the layout fault it is.
            listed = ", ".join(f"Figure {figure} page {band} of {total}" for figure, band, total in captions)
            mismatches.append(
                f"PDF page {physical_page} carries {len(captions)} figure pages ({listed}): "
                "a figure page must own its sheet"
            )
            continue
        figure, band, total = captions[0]
        where = f"Figure {figure} page {band} of {total} (PDF page {physical_page})"
        for word, cited in page_cite_re.findall(page_text):
            expected = physical_page - 1 if word == from_page_word else physical_page + 1
            if int(cited) != expected:
                mismatches.append(
                    f'{where} (PDF page {physical_page}): "{word} {cited}" should read "{word} {expected}"'
                )
    return mismatches


# -----------------------------------------------------------------------------------------------
# Table pagination geometry (report-only). Every check above reads extracted text, which is blind to
# where a line falls on a page: when a long table broke across a page boundary it could strand a
# one-row orphan fragment — a repeated header plus a single continuation row — on the next page, and
# the text lane called it clean (review 25 found exactly that at §7.3, page 41 of a 105-page leg).
# This reads the geometry Typst actually emitted instead: cell rules are *stroked* segments in the
# content stream (Typst draws zero `re` rectangles), so the CTM stack is tracked and the stroked path
# points are transformed into page coordinates. Two fragments with the same x-extent, one reaching
# the bottom of page P and one starting at the top of page P+1, are the same table continuing; a
# continuation fragment holding at most one data row besides the repeated header is an orphan, and a
# table that continues while the previous fragment stops well short of the page bottom had a row cut
# mid-cell (its closing rule never printed). If the streams yield no rules at all, every number
# reports `not measured` rather than a silent zero — an absence of evidence is not evidence of
# pagination health.
# -----------------------------------------------------------------------------------------------

_PAGE_TOP_PT = TOP_MARGIN_PT  # the template's 2.4cm top margin, imported not restated
_PAGE_BOTTOM_PT = round(PAGE_HEIGHT_PT - TOP_MARGIN_PT, 1)  # measured top-down; frozen saw 758.8
_EDGE_TOL_PT = 2.5  # x-extent match between a fragment and its continuation
_AT_PAGE_TOP_PT = 30.0  # a continuation fragment starts within this of the content top
_NEAR_BOTTOM_PT = 60.0  # a break at a row boundary leaves little slack (measured 0-42pt)
# Cut evidence at the page floor (goldfish #27 re-derivation): Typst draws a clipped row's bottom
# border AT the content floor; the unruled band directly above it makes a CANDIDATE. Band size
# alone cannot prove a cut (goldfish #28: complete tall rows fabricate 150pt floor bands, real
# cuts leave 64.4/80.3pt bands), so the candidate must also pass the text-flow proof below.
_FLOOR_CLIP_TOL_PT = 3.0
_CUT_BAND_SANITY_PT = 20.0  # only reject degenerate bands
# Fragments split where stacked rules stop for this long. Calibrated on the PRE-reflow corpus
# (widest intra-table rule gap 88.5pt over 2140 gaps, narrowest inter-table gap 92.0pt over 86
# gaps - a 3.5pt window). The reflow emitter deliberately stacks rows taller than 90pt
# (measured 110-137pt bands, max gap 217pt on the new corpus), so fragments shatter there by
# design: fragment geometry only ever drives the orphan test (the x-cluster's floor rule backs
# it up), and cut evidence is measured on whole clusters (_page_clusters), never fragments.
_FRAGMENT_GAP_PT = 90.0
_MIN_RULE_PT = 25.0  # shorter strokes are marks and hyphens, not cell rules


def _mat_mul(m1: tuple[float, ...], m2: tuple[float, ...]) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def _stroke_segments(
    data: bytes, box_height: float, box_width: float = 595.28
) -> list[tuple[float, float, float, float]]:
    """Stroked straight segments ``(x1, y1_top_down, x2, y2_top_down)`` from one content stream.

    A small hand-written interpreter: graphics-state save/restore, ``cm`` CTM composition,
    path construction (``m``/``l``/``h``/curves) and the painting operators. Fills are ignored
    deliberately — a zebra stripe is a fill, a cell rule is a stroke, and only the rules
    describe the grid.
    """
    token_re = re.compile(rb"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?|[A-Za-z*'\"n]+")
    ctm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack: list[tuple[float, float, float, float, float, float]] = []
    nums: list[float] = []
    subs: list[tuple[list[tuple[float, float, bool]], bool]] = []
    segs: list[tuple[float, float, float, float]] = []

    def device(pair: tuple[float, float, bool]) -> tuple[float, float]:
        x, y, _curve = pair
        a, b, c, d, e, f = ctm
        return (a * x + c * y + e, b * x + d * y + f)

    def emit(sub: list[tuple[float, float, bool]], closed: bool) -> None:
        pairs = list(itertools.pairwise(sub))
        if closed and len(sub) > 2:
            pairs.append((sub[-1], sub[0]))
        for p1, p2 in pairs:
            if p2[2]:  # a curve endpoint is not a straight rule
                continue
            d1, d2 = device(p1), device(p2)
            # Strokes outside the media box are clipped away (big diagram canvases in scaled CMs) —
            # counting them as rules made `table_rules` and the geometry lane lie on figure pages.
            if not (-1.0 <= d1[0] <= box_width + 1.0 and -1.0 <= d1[1] <= box_height + 1.0):
                continue
            if not (-1.0 <= d2[0] <= box_width + 1.0 and -1.0 <= d2[1] <= box_height + 1.0):
                continue
            segs.append((d1[0], box_height - d1[1], d2[0], box_height - d2[1]))

    in_text = False
    for match in token_re.finditer(data):
        token = match.group(0)
        if in_text:
            # Text operands live between BT and ET; their string bytes can spell m/l/S/q and would
            # inject phantom rules (goldfish #28 design-critic finding 8).
            if token == b"ET":
                in_text = False
            continue
        if token[:1].isdigit() or token[:1] in b"+-.":
            with contextlib.suppress(ValueError):
                nums.append(float(token))
            continue
        op = token.decode()
        if op == "BT":
            in_text = True
            nums = []
        elif op == "q":
            stack.append(ctm)
        elif op == "Q":
            if stack:
                ctm = stack.pop()
        elif op == "cm" and len(nums) >= 6:
            ctm = _mat_mul(nums[-6:], ctm)  # type: ignore[arg-type]
        elif op == "m" and len(nums) >= 2:
            # PDF path semantics: `m` ADDS a subpath; one trailing `S` strokes the whole path.
            # (Resetting here kept only the last line of a multi-subpath stroke — ReportLab's
            # fallback batches entire grids into one path.)
            subs.append(([(nums[-2], nums[-1], False)], False))
        elif op == "l" and len(nums) >= 2 and subs:
            subs[-1][0].append((nums[-2], nums[-1], False))
        elif op in ("c", "v", "y") and subs:
            if len(nums) >= 2:
                subs[-1][0].append((nums[-2], nums[-1], True))
        elif op == "h" and subs:
            subs[-1][0].append(subs[-1][0][0])
        elif op == "re" and len(nums) >= 4:
            x, y, w, h = nums[-4:]
            subs.append(([(x, y, False), (x + w, y, False), (x + w, y + h, False), (x, y + h, False)], True))
        elif op in ("S", "s", "B", "B*"):
            for sub, closed_subpath in subs:
                emit(sub, closed=closed_subpath or op in ("s", "B", "B*"))
            subs = []
        elif op in ("f", "F", "f*", "n"):
            subs = []
        nums = []
    return segs


def _stroke_hlines(segs: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float]]:
    """The horizontal members of a segment list: ``(x1, y, x2)``, cell rules only."""
    out: list[tuple[float, float, float]] = []
    for x1, y1, x2, y2 in segs:
        if abs(y1 - y2) > 0.5:
            continue
        lo, hi = sorted((x1, x2))
        if hi - lo < _MIN_RULE_PT:
            continue
        out.append((lo, (y1 + y2) / 2.0, hi))
    return out


def _page_fragments(pages: list[list[tuple[float, float, float, float]]]) -> list[list[dict[str, Any]]]:
    """Per page, the table fragments implied by stacked rules: same x-extent, contiguous rule rows.

    Two tables that share a width (both full-column, which is most of them) land in one x-cluster,
    so a cluster is split into fragments wherever the rules stop stacking for more than
    ``_FRAGMENT_GAP_PT`` — the gap between the end of one table and the start of the next.
    """
    result: list[list[dict[str, Any]]] = []
    for segs in pages:
        clusters: list[dict[str, Any]] = []
        for x1, y, x2 in sorted(_stroke_hlines(segs), key=lambda s: (s[0], s[2], s[1])):
            for cluster in clusters:
                if abs(cluster["x1"] - x1) <= _EDGE_TOL_PT and abs(cluster["x2"] - x2) <= _EDGE_TOL_PT:
                    cluster["ys"].append(y)
                    break
            else:
                clusters.append({"x1": x1, "x2": x2, "ys": [y]})
        fragments = []
        for cluster in clusters:
            ys: list[float] = []
            for y in sorted(cluster["ys"]):
                if not ys or y - ys[-1] > 1.2:
                    ys.append(y)
            group = [ys[0]] if ys else []
            for y in ys[1:]:
                if y - group[-1] > _FRAGMENT_GAP_PT:
                    if len(group) >= 2:
                        fragments.append({"x1": cluster["x1"], "x2": cluster["x2"], "ys": group})
                    group = [y]
                else:
                    group.append(y)
            if len(group) >= 2:
                # A single-rule group is a lone stroke — not a table band. Figure frames never reach
                # here: their bands exceed _FRAGMENT_GAP_PT, so they split into single-rule groups.
                # (The old _MAX_ROW_BAND_PT guard was unreachable: intra-group gaps are <= 90 by
                # construction — design-critic finding 7.)
                fragments.append({"x1": cluster["x1"], "x2": cluster["x2"], "ys": group})
        result.append(fragments)
    return result


def _page_clusters(
    pages: list[list[tuple[float, float, float, float]]],
) -> list[dict[tuple[float, float], dict[str, Any]]]:
    """Per page, whole rule stacks keyed by ``(x1, x2)`` — NOT split by y gaps.

    ``_page_fragments`` splits at ``_FRAGMENT_GAP_PT``; the reflow emitter legitimately stacks rows
    taller than that, which shatters a real ruled body into fragments and hid row cuts from the
    first version of the tail rule (goldfish #27 F1). Cut evidence needs the whole stack: Typst
    draws a clipped row's bottom border AT the content floor, so a cut page is a cluster whose
    last rule is the floor with an unruled band of that row's text above it.
    """
    result: list[dict[tuple[float, float], dict[str, Any]]] = []
    for segs in pages:
        clusters: dict[tuple[float, float], dict[str, Any]] = {}
        for x1, y, x2 in sorted(_stroke_hlines(segs), key=lambda s: (s[0], s[2], s[1])):
            for _key, cluster in clusters.items():
                if abs(cluster["x1"] - x1) <= _EDGE_TOL_PT and abs(cluster["x2"] - x2) <= _EDGE_TOL_PT:
                    cluster["ys"].append(y)
                    break
            else:
                clusters[(x1, x2)] = {"x1": x1, "x2": x2, "ys": [y]}
        for cluster in clusters.values():
            ys: list[float] = []
            for y in sorted(cluster["ys"]):
                if not ys or y - ys[-1] > 1.2:
                    ys.append(y)
            cluster["ys"] = ys
        result.append(clusters)
    return result


def _cell_token_streams(markdown: str | None) -> list[str]:
    """Space-joined token string of every source-markdown table cell, for the text-flow proof."""
    if not markdown:
        return []
    return [
        " ".join(_FLOW_TOKEN_RE.findall(cell.lower()))
        for line in markdown.splitlines()
        if line.strip().startswith("|")
        for cell in line.strip().strip("|").split("|")
    ]


def _flow_proves_cut(tail: list[str], head: list[str], streams: list[str]) -> bool:
    """A mid-cell cut is PROVEN only when the band's last words and the child page's first words
    below its header are adjacent inside one source cell (goldfish #28: band size alone fabricates
    cuts on complete 150pt rows and misses real 64-80pt ones). Pre-reflow renders split words
    mid-syllable (the fixture notes it: 'ment to confirm'), so the junction may join inside one
    token — the joined band-tail + child-head string is tested both with and without a space."""
    for k in (6, 4, 3, 2):
        if len(tail) < k:
            continue
        a = " ".join(tail[-k:])
        for kp in (6, 4, 3, 2):
            if len(head) < kp:
                continue
            b = " ".join(head[:kp])
            if any(a + b in s or a + " " + b in s for s in streams):
                return True
    return False


_FLOW_TOKEN_RE = re.compile(r"[0-9a-z\u00c0-\u024f\u4e00-\u9fff]+")


def _md_table_headers(markdown: str | None) -> set[str]:
    """Normalized header text of every real table in the source markdown.

    Used to resolve IR-F6 (#27): after a tall-row split the parent's TOPMOST band can be a data
    row while the child's topmost band is the real repeated header — comparing the two bands alone
    demotes a true continuation to `unverified`. A band that matches a known source header is a
    real header regardless of which band the fragment happened to start at.
    """
    if not markdown:
        return set()
    headers: set[str] = set()
    lines = markdown.splitlines()
    for i, line in enumerate(lines[:-1]):
        if not line.strip().startswith("|"):
            continue
        sep = lines[i + 1].strip()
        if not re.match(r"^\|[\s:|\-]+\|\s*$", sep):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        norm = " ".join(" ".join(cells).split()[:24]).lower()
        if norm:
            headers.add(norm)
    return headers


def _heads_match(left: dict[str, Any], right: dict[str, Any], md_headers: set[str]) -> bool:
    """Header identity for a continuation pair, IR-F6 aware.

    Equal band text is the fast path. Otherwise accept when the child's topmost band is a known
    source table header (so the parent's topmost band was a data row above a split, not a different
    table's header). If neither band resolves to a known header, fall back to strict equality so
    we never silently merge genuinely different unknown-header tables.
    """
    lh, rh = left.get("head", ""), right.get("head", "")
    if not lh or not rh:
        return False
    if lh == rh:
        return True
    if not md_headers:
        return False
    # Child is a real header, parent band is not: F6 (data-row topmost band on the parent).
    # Both known source headers but different text: genuinely different table kinds.
    return rh in md_headers and lh not in md_headers


def _headers_unresolvable(left_head: str, right_head: str, known: set[str]) -> bool:
    """Task 4.4: neither band resolves to a known source table header, so the pair belongs to a
    headerless (separator-first, R1) table and header identity decides nothing about it. With no
    source markdown at all nothing resolves either - that stays the old no-evidence path."""
    return bool(known) and left_head not in known and right_head not in known


def _pagination_findings(
    fragments: list[list[dict[str, Any]]],
    clusters: list[dict[tuple[float, float], dict[str, Any]]],
    text_error_pages: list[int],
    cell_streams: list[str] | None = None,
    md_headers: set[str] | None = None,
) -> dict[str, Any]:
    """Orphan continuation fragments, mid-cell row cuts, and footer overflow per page pair.

    Continuation pairs are gated on repeated-header-band TEXT first (goldfish #26 design-critic
    finding 3): shape without matching header words is booked as `unverified`, never promoted.
    Orphans (a row-boundary strand): the right fragment is flush to the content top with at most
    two bands, and the bottom-most x-matching left fragment reaches near the page bottom (measured
    slack 0-42pt) or the page's x-cluster shows its last rule at the floor while the fragment was
    shattered by tall rows (reflow physics, goldfish #27 F1).
    Cuts (`table_split_row_tails`) are measured on the WHOLE x-cluster, not fragments: Typst draws
    a clipped row's bottom border AT the content floor (measured: cut pages p27/p51/p52/p15 all
    carry a rule within the floor tolerance — 773.9pt on p27/p51/p52, 771.3pt on p15), which makes a CANDIDATE: floor rule + a non-degenerate unruled band
    above it + a matching repeated header on the next page. The candidate is only a FINDING once
    the text flow proves it (goldfish #28 calibration): the band's last words and the child page's
    first words under its header sit ADJACENT inside one source-markdown cell — a complete tall
    row (fabricated 150pt floor bands) fails that proof and a real cut with a 64pt band passes it.
    Unproven candidates are booked in `unverified` with the reason (word lane failed, no source
    markdown, or known-but-different real headers), never promoted. Two shapes are NOT suspects
    (task 4.4): a floor-band pair whose source text does not continue across the break is a
    row-boundary continuation - the whole-page pixel sweeps (2026-12-04/05, #36) showed every
    flow-absent flag sits on complete rows - and a pair whose header bands neither match nor
    resolve to any known source header is a headerless table, where header identity proves
    nothing. Both are booked in the report-only `splits` class instead. Nothing is promoted.
    A page whose cluster's last rule floats above the floor is
    the breakable emitter's normal moved-row slack, not a candidate at all (reflow pages do carry
    floor rules on other clusters: measured 5 pages frozen, 3 rearm). Bands under
    ``_CUT_BAND_SANITY_PT`` (20pt) are skipped without a note: no measured cut sits in that range
    (a sub-20pt scan over every old and reflow store render, 2026-12-04, finds zero candidates
    there; review #29's harness reported one 16.2pt candidate that does not reproduce against this
    committed cluster code), so booking them would bury real signals in ordinary-row noise.
    Known limits, honestly booked (goldfish #27/#28): header TEXT identity is not TABLE identity —
    tables with identical headers one page apart merge wherever the parent also shows the floor-band
    pattern (disclosed candidate mode; the review's two-tables fixture reports nothing); a cell cut
    with fewer than two provable tokens on either side of the break, and any cut when no source
    markdown is supplied, stay `unverified`; the identity band is the parent cluster's TOPMOST band —
    after a tall-row split that band can be a data row; when source markdown is supplied the audit
    resolves F6 by accepting a child band that matches a known source table header; a rule-free-flow cut has no floor border and is
    unclassifiable — the reflow emitter plus the footer overflow class cover it instead; and the
    cut class depends on the word lane: pages whose text failed to extract are reported in
    `unverified`, never silently passed. Reflow continuation pieces mark untouched columns with
    an em-dash — a deliberate continuation marker, not source text.
    """
    orphans: list[str] = []
    tails: list[str] = []
    unverified: list[str] = []
    splits: list[str] = []
    seen_unverified: set[tuple[Any, ...]] = set()
    seen_splits: set[tuple[Any, ...]] = set()
    seen_orphan: set[tuple[int, float, float, tuple[int, ...]]] = set()
    seen_cut: set[tuple[int, tuple[int, ...]]] = set()
    cut_pairs: set[int] = set()  # left-page index of every pair already reported as a cut
    for index in range(len(fragments) - 1):
        # --- cuts: whole-x-cluster evidence, immune to fragment shattering (goldfish #27 F1) ---
        for right in clusters[index + 1].values():
            rys = right["ys"]
            if len(rys) < 2 or rys[0] - _PAGE_TOP_PT > _AT_PAGE_TOP_PT:
                continue  # next page does not open flush under a header: not a continuation
            left = None
            for cand in clusters[index].values():
                if abs(cand["x1"] - right["x1"]) <= _EDGE_TOL_PT and abs(cand["x2"] - right["x2"]) <= _EDGE_TOL_PT:
                    left = cand
                    break
            if left is None or len(left["ys"]) < 3:
                continue
            lys = left["ys"]
            band = lys[-1] - lys[-2]
            if abs(lys[-1] - _PAGE_BOTTOM_PT) > _FLOOR_CLIP_TOL_PT or band < _CUT_BAND_SANITY_PT:
                continue  # moved-row slack or ordinary rows: no clip border at the floor
            span = f"x {left['x1']:.0f}-{left['x2']:.0f}pt"
            if (index + 1) in text_error_pages or (index + 2) in text_error_pages:
                wlkey = (index + 2, "wordlane", tuple(round(y) for y in rys[:3]))
                if wlkey not in seen_unverified:
                    seen_unverified.add(wlkey)
                    unverified.append(
                        f"page {index + 2}: floor-clipped band suggests a cut but the text lane failed (cannot prove) ({span})"
                    )
                continue
            headers_clash = "head" in left and "head" in right and not _heads_match(left, right, md_headers or set())
            if headers_clash and not _headers_unresolvable(left["head"], right["head"], md_headers or set()):
                ukey = (index + 2, tuple(round(y) for y in rys))
                if ukey not in seen_unverified:
                    seen_unverified.add(ukey)
                    unverified.append(
                        f"page {index + 2}: floor-clipped band suggests a cut, the header text does not match ({span})"
                    )
                continue
            # a headerless clash falls through: the text-flow test decides, not band identity
            tail_tokens = [
                tok
                for wx, wy, t in left.get("words", [])
                if lys[-2] + 2.0 < wy < lys[-1] - 2.0
                for tok in _FLOW_TOKEN_RE.findall(t.lower())
            ]
            head_tokens = [
                tok
                for wx, wy, t in right.get("words", [])
                if wy > rys[1] + 2.0
                for tok in _FLOW_TOKEN_RE.findall(t.lower())
            ][:12]
            if not cell_streams:
                fkey = (index + 2, "flow-unknown", tuple(round(y) for y in rys[:3]))
                if fkey not in seen_unverified:
                    seen_unverified.add(fkey)
                    unverified.append(
                        f"page {index + 2}: floor band + repeated header suggest a cut, no source "
                        f"markdown supplied to prove text flow ({span})"
                    )
            elif not tail_tokens or not head_tokens:
                fkey = (index + 2, "flow-wordless", tuple(round(y) for y in rys[:3]))
                if fkey not in seen_unverified:
                    seen_unverified.add(fkey)
                    unverified.append(
                        f"page {index + 2}: floor band + repeated header suggest a cut, the text lane "
                        f"yielded no words in the band or under the child header to prove flow ({span})"
                    )
            elif not _flow_proves_cut(tail_tokens, head_tokens, cell_streams):
                fkey = (index + 2, "flow-absent", tuple(round(y) for y in rys[:3]))
                if fkey not in seen_splits:
                    seen_splits.add(fkey)
                    splits.append(
                        f"page {index + 2}: shape pair proven NOT a mid-cell cut (source text ends at "
                        f"the break): row-boundary continuation ({span})"
                    )
            else:
                cut_key = (index, tuple(round(y) for y in lys[-2:]))
                if cut_key not in seen_cut:
                    seen_cut.add(cut_key)
                    cut_pairs.add(index)
                    tails.append(
                        f"page {index + 1} to {index + 2}: row cut mid-cell across the break "
                        f"({band:.0f}pt unruled band ending at the page-floor rule, {span})"
                    )
        if not fragments[index] or not fragments[index + 1]:
            continue
        for right in fragments[index + 1]:
            if right["ys"][0] - _PAGE_TOP_PT > _AT_PAGE_TOP_PT:
                continue  # not flush to the top of the page: a new table, not a continuation
            left_candidates = [
                cand
                for cand in fragments[index]
                if abs(cand["x1"] - right["x1"]) <= _EDGE_TOL_PT
                and abs(cand["x2"] - right["x2"]) <= _EDGE_TOL_PT
                and len(cand["ys"]) >= 2
            ]
            if not left_candidates:
                continue
            # The BOTTOM-MOST x-matching fragment is the parent: a page can carry more than one
            # same-x fragment (a table ending mid-page, then a second table at the bottom), and
            # taking the first-listed candidate mislabelled a real orphan as a row cut on the
            # frozen store's p31 (fragment [445,461] then [708,774]; continuation on p32).
            left = max(left_candidates, key=lambda cand: max(cand["ys"]))
            gap_below = _PAGE_BOTTOM_PT - max(left["ys"])
            # A shattered parent fragment can end far above the floor while the page's x-cluster
            # still runs to it: the cluster floor rule restores the reaches-the-floor test (F1).
            cluster_floor = any(
                abs(c["ys"][-1] - _PAGE_BOTTOM_PT) <= _FLOOR_CLIP_TOL_PT
                for c in clusters[index].values()
                if abs(c["x1"] - right["x1"]) <= _EDGE_TOL_PT and abs(c["x2"] - right["x2"]) <= _EDGE_TOL_PT
            )
            rows = len(right["ys"]) - 1  # bands incl. the header: 2 == header + exactly one data row
            signature = tuple(round(y) for y in right["ys"])
            span = f"x {left['x1']:.0f}-{left['x2']:.0f}pt"
            # Header identity (design-critic finding 3): when the audit supplied band text, a pair
            # is only a continuation if the repeated header text matches. Shape alone is booked as
            # `unverified`, never promoted into a finding.
            if "head" in left and "head" in right and not _heads_match(left, right, md_headers or set()):
                if _headers_unresolvable(left["head"], right["head"], md_headers or set()):
                    skey = (index + 2, "headerless", signature)
                    if skey not in seen_splits:
                        seen_splits.add(skey)
                        splits.append(
                            f"page {index + 2}: shape suggests a continuation, neither band resolves "
                            f"to a source table header: headerless table ({span})"
                        )
                elif (index + 2, signature) not in seen_unverified:
                    seen_unverified.add((index + 2, signature))
                    unverified.append(
                        f"page {index + 2}: shape suggests a continuation, the header text does not match ({span})"
                    )
                continue
            if index in cut_pairs:
                continue  # this pair is already reported as a cut: never report it twice
            if (gap_below <= _NEAR_BOTTOM_PT or cluster_floor) and rows <= 2:
                orphan_key = (index + 2, left["x1"], left["x2"], signature)
                if orphan_key not in seen_orphan:
                    seen_orphan.add(orphan_key)
                    orphans.append(f"page {index + 2}: continuation fragment with {rows} row(s) ({span})")
    return {"orphans": orphans, "tails": tails, "unverified": unverified, "splits": splits}


def _page_words(pdf_path: Path, failed_pages: list[int] | None = None) -> list[list[tuple[float, float, str]]]:
    """Per page, ``(x, y_top_down, text)`` for every extracted word at its device position.

    pypdf's text visitor hands us the text matrix and the CTM; the composed translation is where
    the word sits on the page (converted top-down to match the stroke rules).
    """
    from pypdf import PdfReader

    result: list[list[tuple[float, float, str]]] = []
    reader = PdfReader(str(pdf_path))
    for page_number, page in enumerate(reader.pages, start=1):
        box_h = float(page.mediabox[3]) - float(page.mediabox[1])
        items: list[tuple[float, float, str]] = []

        def visit(
            text: str, cm: list[float], tm: list[float], _f: object, _s: object, items=items, box_h=box_h
        ) -> None:
            if not text.strip():
                return
            a, b, c, d, e, fq = cm
            _ta, _tb, _tc, _td, te, tf = tm
            x = a * te + c * tf + e
            y = b * te + d * tf + fq
            items.append((x, box_h - y, text))

        try:
            page.extract_text(visitor_text=visit)
        except Exception:  # noqa: BLE001 - text is corroboration; its loss must not sink the audit
            items = []
            if failed_pages is not None:
                failed_pages.append(page_number)
        result.append(items)
    return result


def _table_pagination_audit(pdf_path: Path, spec_markdown: str | None = None) -> dict[str, Any]:
    """Geometry pass over one PDF: measured segments, proven strands, split tails, per-page honesty.

    Continuation pairs are classified only when the header-band TEXT of both fragments matches
    (goldfish #26 design-critic finding 3: x-extent is a constant in this document family). Shape
    pairs whose known header text differs or is unreadable land in `unverified`, never silently
    promoted; pairs proven to be row-boundary continuations (and headerless pairs, where no
    header text exists to match) land in the report-only `splits` class (task 4.4).
    """
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    pages: list[list[tuple[float, float, float, float]]] = []
    error_pages: list[int] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            contents = page.get_contents()
            data = contents.get_data() if contents is not None else b""
        except Exception:  # noqa: BLE001 - a page we cannot read must not sink the audit
            data = b""
            error_pages.append(number)
        box = page.mediabox
        pages.append(_stroke_segments(data, float(box[3]) - float(box[1]), float(box[2]) - float(box[0])))
    total_segments = sum(len(segs) for segs in pages)
    rule_counts = [len(_stroke_hlines(segs)) for segs in pages]
    fragments = _page_fragments(pages)
    clusters = _page_clusters(pages)
    text_errors: list[int] = []
    words = _page_words(pdf_path, text_errors)
    for page_index, page_fragments in enumerate(fragments):
        page_words = words[page_index] if page_index < len(words) else []
        for fragment in page_fragments:
            y0, y1 = fragment["ys"][0], fragment["ys"][1]
            band = [
                text
                for x, y, text in page_words
                if y0 - 1.0 <= y <= y1 + 1.0 and fragment["x1"] - 2.0 <= x <= fragment["x2"] + 2.0
            ]
            fragment["head"] = " ".join(" ".join(band).split()[:24]).lower()
            # Word positions inside the fragment's x-range: a mid-cell split paints its cell text
            # into the band below the last rule; a moved row (breakable emitter) leaves it empty.
            fragment["words"] = [
                (x, y, t) for x, y, t in page_words if fragment["x1"] - 2.0 <= x <= fragment["x2"] + 2.0
            ]
        for cluster in clusters[page_index].values():
            if len(cluster["ys"]) < 2:
                cluster["head"] = ""
                cluster["words"] = [
                    (x, y) for x, y, _t in page_words if cluster["x1"] - 2.0 <= x <= cluster["x2"] + 2.0
                ]
                continue
            y0, y1 = cluster["ys"][0], cluster["ys"][1]
            band = [
                text
                for x, y, text in page_words
                if y0 - 1.0 <= y <= y1 + 1.0 and cluster["x1"] - 2.0 <= x <= cluster["x2"] + 2.0
            ]
            cluster["head"] = " ".join(" ".join(band).split()[:24]).lower()
            cluster["words"] = sorted(
                ((x, y, t) for x, y, t in page_words if cluster["x1"] - 2.0 <= x <= cluster["x2"] + 2.0),
                key=lambda w: (round(w[1], 1), w[0]),
            )
    md_headers = _md_table_headers(spec_markdown)
    findings = _pagination_findings(fragments, clusters, text_errors, _cell_token_streams(spec_markdown), md_headers)
    # Footer overflow (goldfish #27 F2): an unbreakable row that escaped the reflow estimate is
    # drawn past the content box into the footer band. The cut class cannot see that mode (no
    # clip border at the floor) - this tripwire is what keeps "travel whole OR stay reported"
    # true. Report-only, like every pagination finding.
    row_overflow: list[str] = []
    for page_number, page_word_list in enumerate(words, start=1):
        if not page_word_list or not clusters[page_number - 1]:
            continue
        for cluster in clusters[page_number - 1].values():
            if len(cluster["ys"]) < 2:
                continue
            below = sum(
                1
                for x, y, _t in page_word_list
                if _PAGE_BOTTOM_PT + 2.0 < y <= _PAGE_BOTTOM_PT + 22.0
                and cluster["x1"] - 6.0 <= x <= cluster["x2"] + 6.0
            )
            if below:
                row_overflow.append(
                    f"page {page_number}: {below} word(s) drawn below the content box under a table "
                    f"(x {cluster['x1']:.0f}-{cluster['x2']:.0f}pt)"
                )
                break
    return {
        # `measured` means table RULES were readable, not any stroke at all: vertical lines and
        # figure frames used to make an empty lane look honest (design-critic finding 5).
        "measured": bool(sum(rule_counts)),
        "stroke_segments": total_segments,
        "table_rules": sum(rule_counts),
        "rule_free_pages": sum(1 for count in rule_counts if not count),
        "geometry_pages": {
            "measured": [i for i, count in enumerate(rule_counts, start=1) if count],
            "no_rules": [i for i, count in enumerate(rule_counts, start=1) if not count],
            "lane_error": error_pages,
        },
        "orphans": findings["orphans"],
        "tails": findings["tails"],
        "unverified": findings["unverified"],
        "splits": findings["splits"],
        "row_overflow": row_overflow,
        "text_error_pages": text_errors,
    }


def audit_pdf(
    pdf_path: Path,
    spec_markdown: str,
    diagrams: list[dict],
    *,
    engine: str | None = None,
    language: Language = "en",
) -> dict:
    """Return a QA report. ``ok`` is False for structural failures — including a missing, blank or stale diagram.

    The heading comparison runs against :func:`~ba_agent.sanitize.strip_title_block` output: the renderers drop
    the Markdown title page because the cover already carries it, so measuring against the raw file would report
    the document title as a missing bookmark that was never meant to be one (CR-09/CR-12).
    """
    text = _extract_text(pdf_path)
    # The pattern must cover every identifier the ledger mints, not only the requirement registers. It used to
    # read `ASM|DEC|RISK|Q`, while the capture path writes FACT-, CONSTRAINT-, ASSUMPTION-, DECISION- and OPEN-
    # (padded) — so an entire register could be missing from the PDF and the checker would report nothing.
    requirement_ids = sorted(
        {
            m.group(0)
            for m in re.finditer(
                r"\b(?:FR|NFR|INT|DAT|KPI|REQ|FACT|RISK|CONSTRAINT|ASSUMPTION|DECISION|OPEN|ASM|DEC|REP|Q)-\d{1,3}\b",
                spec_markdown or "",
            )
        }
    )
    missing_ids = [rid for rid in requirement_ids if rid not in text]
    leaks = _text_leaks(text)
    body_markdown = strip_title_block(spec_markdown or "")
    headings = [line.lstrip("#").strip() for line in body_markdown.split("\n") if re.match(r"^#{1,4}\s", line)]
    outline = _outline_titles(pdf_path)

    # Compare on a normalised form: engines may emit "Risks &amp; Dependencies" where the source said
    # "Risks & Dependencies", and a whitespace-only difference must not read as a missing bookmark.
    def _normalise(value: str) -> str:
        return html.unescape(value).replace("\u00a0", " ").strip().lower()

    outline_blob = " ".join(_normalise(title) for title in outline)
    missing_outline = [heading for heading in headings if heading and _normalise(heading) not in outline_blob]

    checks: dict[str, Any] = {
        "pages": 0,
        "text_chars": len(text),
        "requirements_expected": len(requirement_ids),
        "requirements_missing": missing_ids,
        "markdown_leaks": leaks,
        "outline_entries": len(outline),
        "headings_without_outline": missing_outline[:10],
        "contents_links": _link_annotations(pdf_path),
        "diagram_bands": 0,
        "diagram_render_failures": [],
        "band_cut_weight": None,
        # Per-cut and per-figure-page records: what a cut went near, and how much of the column each band
        # fills. `page` here is the band page *within the figure*, never the document page - the document
        # numbers live in the rendered PDF and are checked in `continuation_errors` below.
        "diagram_cuts": [],
        "diagram_pages": [],
        # Per figure: how many figure pages it emitted. Compared against the document page count, this is
        # what stops the audit treating "bands" as "pages" - in every stored record the two differ.
        "diagram_figures": [],
        "continuation_errors": [],
        # Table pagination geometry, read from the content stream (report-only): see
        # _table_pagination_audit. `not measured` until the streams are actually parsed.
        "table_geometry": "not measured",
        "table_rules": 0,
        "table_rule_free_pages": 0,
        "table_geometry_pages": {"measured": [], "no_rules": [], "lane_error": [], "text_error": []},
        "table_orphan_rows": [],
        "table_split_row_tails": [],
        "table_unverified_continuations": [],
        "table_row_boundary_splits": [],
        "table_row_overflow": [],
        # What the label scan actually saw versus what the diagram claims to draw: the gap is the blind spot,
        # and `<use>` is the one mechanism the scan cannot price (a referenced label has no coordinates here).
        "label_rows_scanned": 0,
        "label_groups_present": 0,
        "use_elements": 0,
        "foreign_object_svgs": [],
        "stale_svgs": [],
        "label_free_svgs": [],
        "external_ref_svgs": [],
        "diagram_provenance": [],
        "fonts": [],
        "form_objects": 0,
        "images": 0,
    }
    try:
        from pypdf import PdfReader

        checks["pages"] = len(PdfReader(str(pdf_path)).pages)
    except Exception:  # noqa: BLE001 - page count is informational
        pass

    # The continuation lines must cite the page they are on, plus or minus one. Read from the rendered text,
    # so it checks Typst's resolved numbers rather than the source it was handed.
    page_texts = _extract_pages(pdf_path)
    checks["continuation_errors"] = _continuation_mismatches(page_texts, language=language)

    # The geometry lane (see the block comment above): report-only findings on where table rules
    # actually fall, so an orphaned continuation fragment can never again be a clean sheet.
    try:
        pagination = _table_pagination_audit(pdf_path, spec_markdown)
        checks["table_geometry"] = "measured" if pagination["measured"] else "not measured"
        checks["table_stroke_segments"] = pagination["stroke_segments"]
        checks["table_rules"] = pagination["table_rules"]
        checks["table_rule_free_pages"] = pagination["rule_free_pages"]
        checks["table_geometry_pages"] = pagination["geometry_pages"]
        checks["table_orphan_rows"] = pagination["orphans"]
        checks["table_split_row_tails"] = pagination["tails"]
        checks["table_unverified_continuations"] = pagination["unverified"]
        checks["table_row_boundary_splits"] = pagination["splits"]
        checks["table_row_overflow"] = pagination["row_overflow"]
        checks["table_geometry_pages"]["text_error"] = pagination["text_error_pages"]
    except Exception as exc:  # noqa: BLE001 - QA must not crash the deliverable
        checks["table_geometry"] = "not measured (lane error)"
        checks["table_geometry_error"] = f"{type(exc).__name__}: {exc}"

    resources = _page_resources(pdf_path)
    checks["fonts"] = resources["fonts"]
    checks["form_objects"] = resources["form_objects"]
    checks["images"] = resources["images"]

    # Re-run the banding the renderer used, so QA measures the exact rows the PDF will slice at.
    # Task 4.5: map every printed band caption (title + figure-local page) to the physical PDF page,
    # so the audit JSON is triageable without hunting for the figure.
    _, figure_caption_re, _ = _qa_regexes(language)
    band_pdf_pages: dict[tuple[str, int], int] = {}
    for page_index, page_text in enumerate(page_texts, start=1):
        for match in figure_caption_re.finditer(page_text):
            band_pdf_pages.setdefault((match.group(2).strip(), int(match.group(3))), page_index)
    with tempfile.TemporaryDirectory(prefix="ba_qa_") as working:
        for figure in prepare_diagrams(diagrams or [], Path(working), language=language):
            checks["diagram_bands"] += len(figure.files)
            checks["diagram_figures"].append({"figure": figure.title, "bands": len(figure.files), "mode": figure.mode})
            # One scan per figure here too: the coverage line, the per-cut straddlers and the gate all read it.
            boxes = element_boxes(figure.source_svg)
            checks["label_rows_scanned"] += sum(1 for box in boxes if box.kind == "label")
            checks["label_groups_present"] += figure.source_svg.count('class="label"')
            checks["use_elements"] += len(_USE_RE.findall(figure.source_svg))
            if not figure.cuts:
                # #37-F1: a single-mode figure prints no 'page k of m' caption and has no band
                # cuts, so it used to be invisible in the JSON. Record its physical page from the
                # plain caption line instead ('Figure N - <title>').
                caption = re.compile(
                    rf"{QA_NEEDLES['figure_word'][_QA_LANG_INDEX[language]]}\s+\d+\s*[\u2014\u2013-]\s*"
                    + re.escape(figure.title.strip())
                )
                checks["diagram_pages"].append(
                    {
                        "figure": figure.title,
                        "page": 1,
                        "pdf_page": next((i for i, t in enumerate(page_texts, 1) if caption.search(t)), 0),
                        "mode": figure.mode,
                    }
                )
                continue
            # The gate scores what a reader sees: the worst element a slice actually passes *through*. The
            # picker optimises the nearby-ink window instead, because proximity ranks candidate rows well when
            # choosing; as a gate it misfires — a clean cut that merely passes within two scan rows of a wrapped
            # label scored 3 and warned, on a band the pixel review shows whole
            # (`docs/baseline/assets/16-diagram-band-cuts/`, wrapped fixture band 2).
            checks["band_cut_weight"] = max(
                checks["band_cut_weight"] or 0, straddling_weight(figure.source_svg, figure.cuts)
            )
            for band_number, cut in enumerate(figure.cuts, start=1):
                checks["diagram_cuts"].append(
                    {
                        "figure": figure.title,
                        "page": band_number,
                        "pdf_page": band_pdf_pages.get((figure.title.strip(), band_number), 0),
                        "cut_row": round(cut, 1),
                        "straddlers": [
                            {"id": box.ident, "weight": box.weight} for box in boxes if box.y_min < cut < box.y_max
                        ],
                    }
                )
            for band_number, (band_box, width) in enumerate(zip(figure.band_boxes, figure.widths, strict=True), 1):
                y0, y1, x0, x1 = band_box
                # Points on the fitted page: the box's user-unit size, scaled by the column width and by the
                # width this band is actually drawn at — the box alone would report the pre-shrink size.
                scale = CONTENT_WIDTH_PT * (width / 100.0) / (x1 - x0) if x1 > x0 else 0.0
                checks["diagram_pages"].append(
                    {
                        "figure": figure.title,
                        "page": band_number,
                        "pdf_page": band_pdf_pages.get((figure.title.strip(), band_number), 0),
                        "mode": figure.mode,
                        "shrink_pct": round(100.0 - width, 1),
                        "box_pt": {
                            "x_min": 0.0,
                            "y_min": 0.0,
                            "x_max": round((x1 - x0) * scale, 1),
                            "y_max": round((y1 - y0) * scale, 1),
                        },
                    }
                )

    # A diagram with code but no SVG means the figure is silently missing from the PDF. Name the real reason: a
    # parse error is a code problem, not a missing renderer, and telling the user to install mermaid-cli when it
    # is already installed sends them hunting the wrong thing.
    for diagram in diagrams or []:
        code = (diagram.get("code") or "").strip()
        svg = (diagram.get("svg") or "").strip()
        title = diagram.get("title") or "untitled diagram"
        if not code:
            continue
        raw_prov = diagram.get("provenance")
        if isinstance(raw_prov, dict):
            prov_entry = {
                "figure": title,
                "renderer": raw_prov.get("renderer"),
                "renderer_version": raw_prov.get("renderer_version") or "unknown",
                "attempts": list(raw_prov.get("attempts") or []),
            }
        else:
            prov_entry = {
                "figure": title,
                "renderer": diagram.get("renderer"),
                "renderer_version": diagram.get("renderer_version") or "unknown",
                "attempts": list(diagram.get("render_attempts") or []),
            }
        checks["diagram_provenance"].append(prov_entry)
        if not svg:
            reason = (diagram.get("render_error") or "").strip()
            checks["diagram_render_failures"].append(
                f"{title}: {reason[:160]}" if reason else f"{title}: no rendered SVG (no Mermaid renderer available)"
            )
            continue
        # The SVG Typst typesets must be the one rendered from the code that ships (CR-03): a diagram revised
        # after the SVG was written looks correct on the page and is the wrong picture.
        recorded = (diagram.get("code_sha256") or "").strip()
        if recorded:
            if isinstance(diagram.get("ir"), dict):
                ir_kind = str(diagram["ir"].get("kind") or "")
                try:
                    if ir_kind.startswith("c4_"):
                        actual = c4_sha256(C4Diagram.model_validate(diagram["ir"]))
                    else:
                        actual = ir_sha256(ProcessDiagram.model_validate(diagram["ir"]))
                except Exception:  # noqa: BLE001 - malformed IR must be flagged as hash mismatch
                    actual = ""
                if actual != recorded:
                    label_kind = "C4Diagram" if ir_kind.startswith("c4_") else "ProcessDiagram"
                    checks["stale_svgs"].append(f"{title}: SVG rendered from a different {label_kind} IR")
            else:
                actual = hashlib.sha256(code.encode("utf-8")).hexdigest()
                if actual != recorded:
                    checks["stale_svgs"].append(f"{title}: SVG rendered from a different Mermaid source")
        expect_diagram_labels = bool(
            re.search(r"\b(graph|flowchart|C4Context|C4Container|C4Component)\b", code)
            or isinstance(diagram.get("ir"), dict)
            or str(diagram.get("diagram_type") or "") in {"process", "c4_context", "c4_container", "c4_component"}
        )
        if check_no_foreign_object(svg):
            # `htmlLabels: false` is what makes labels selectable PDF text; Typst drops foreignObject labels.
            checks["foreign_object_svgs"].append(title)
        elif check_native_text_labels(svg, expect_labels=expect_diagram_labels):
            # The shape of what arrived is what makes this diagnosable: a 30 KB SVG with `<tspan>`s is a
            # different defect from a 200-byte stub, and one with no boxes at all is not the same failure
            # as boxes drawn and words dropped (the blank-page PDF class this gate exists for).
            checks["label_free_svgs"].append(
                f"{title} (svg {len(svg)} bytes, <tspan>={svg.count('<tspan')}, "
                f"<rect>={svg.count('<rect')}, viewBox={'viewBox' in svg})"
            )
        ext_reason = check_no_external_refs(svg)
        if ext_reason:
            checks["external_ref_svgs"].append(f"{title}: {ext_reason}")

    warnings: list[str] = []
    # The two silent adjudicators come first: a verdict they decide must never show only unrelated
    # warnings. `markdown_leaks` and `requirements_missing` are hard failures (below) but had no
    # warning lines — the WSL verification run's assertion blamed an object warning while the leak
    # scan was the actual adjudicator (fix-ci-portability D6). Wording mirrors audit_html's leak line.
    if checks["markdown_leaks"]:
        warnings.append(
            f"{len(checks['markdown_leaks'])} unrendered markup snippet(s) in the PDF text: "
            + "; ".join(checks["markdown_leaks"][:4])
        )
    if checks["requirements_missing"]:
        warnings.append(
            f"{len(checks['requirements_missing'])} requirement id(s) from the spec are missing from the "
            f"PDF text: {checks['requirements_missing'][:6]}"
        )
    if checks["diagram_render_failures"]:
        warnings.append(
            f"{len(checks['diagram_render_failures'])} diagram(s) are missing from the PDF — "
            f"{'; '.join(checks['diagram_render_failures'])}"
        )
    if checks["foreign_object_svgs"]:
        warnings.append(
            f"{len(checks['foreign_object_svgs'])} diagram(s) use htmlLabels, whose labels Typst drops "
            f"(boxes render blank): {checks['foreign_object_svgs']}"
        )
    if checks["stale_svgs"]:
        warnings.append(f"{len(checks['stale_svgs'])} diagram(s) ship an SVG that does not match the Mermaid code")
    if checks["label_free_svgs"]:
        warnings.append(
            f"{len(checks['label_free_svgs'])} diagram(s) have no <text> labels at all: "
            + "; ".join(checks["label_free_svgs"])
        )
    if checks["external_ref_svgs"]:
        warnings.append(
            f"{len(checks['external_ref_svgs'])} diagram(s) contain external references or scripts: "
            + "; ".join(checks["external_ref_svgs"])
        )
    if outline and checks["contents_links"] < len(outline):
        warnings.append(
            f"Contents has {len(outline)} outline entries but only {checks['contents_links']} clickable links"
        )
    if missing_outline:
        warnings.append(f"{len(missing_outline)} headings have no bookmark entry")
    # 3, not 6: the repaired scan scores a cut that halves a wrapped decision label at exactly 6, and four of
    # the five stored diagrams whose worst cut reaches 3 produced no warning at all while still reporting
    # "ok": true (docs/baseline/15-diagram-pagination-evidence.md, band_cut_weight census).
    if checks["use_elements"]:
        # The one labelling mechanism the scan cannot price: a `<use>` reference carries no coordinates here,
        # so its ink is invisible to the picker and to the gate. Recorded in the coverage line always; named
        # only when a diagram actually uses it. (HTML labels are not a blind spot — `foreign_object_svgs`
        # already fails the deliverable outright, and 85 of the 103 stored legacy SVGs are that case.)
        warnings.append(
            f"{checks['use_elements']} `<use>` element(s) reference labels the ink scan cannot price "
            f"({checks['label_rows_scanned']} label rows scanned across "
            f"{checks['label_groups_present']} declared label groups)"
        )
    if checks["continuation_errors"]:
        # A band page whose continuation line points at the wrong sheet sends the reader to the wrong place;
        # the caption alone cannot show it, because the caption only counts the figure's own pages.
        warnings.append(
            f"{len(checks['continuation_errors'])} diagram continuation line(s) cite the wrong page: "
            + "; ".join(checks["continuation_errors"][:4])
        )
    if (checks["band_cut_weight"] or 0) >= 3:
        warnings.append(
            f"diagram band cut slices through ink (weight {checks['band_cut_weight']}) — "
            "it should land in the gap between nodes"
        )
    if diagrams and engine and engine != "typst":
        # The object-count premise this replaced was false for the svglib fallback: svg2rlg returns a
        # Drawing the page draws inline (reportlab_pdf._diagram_block — "no rasterising is needed"), so
        # form/image XObject counts are zero whether or not figures were drawn; the old warning fired
        # on every fallback run with diagrams and masked the real verdict cause. The renderer's own
        # failure marker is the honest signal: an undrawn band leaves its named note in the text
        # (reportlab_pdf._fallback_note). `form_objects`/`images` stay in `checks` as reported data.
        undrawn = re.sub(r"\s+", " ", text or "").count(QA_NEEDLES["undrawn_notice"][_QA_LANG_INDEX[language]])
        if undrawn:
            warnings.append(
                f"{undrawn} diagram band(s) could not be drawn by the fallback engine — the figures are "
                "missing from the document (their source ships in process_diagrams.md)"
            )
    if engine == "typst" and not any(
        family.casefold() in name.lower() for name in resources["fonts"] for family in BUNDLED_FONT_FAMILIES
    ):
        # The renderer asked for the bundled Inter faces; a PDF whose fonts list no Inter means Typst silently
        # substituted a fallback and the deliverable is not typeset as shipped (CR-10).
        warnings.append(
            f"the PDF's fonts are {resources['fonts']} — the bundled Inter face is not among them, so a "
            "fallback font was substituted"
        )

    hard_failures = (
        checks["markdown_leaks"]
        or checks["requirements_missing"]
        or checks["diagram_render_failures"]
        or checks["foreign_object_svgs"]
        or checks["stale_svgs"]
        or checks["label_free_svgs"]
        or checks["external_ref_svgs"]
    )
    ok = checks["pages"] > 0 and not hard_failures
    return {"ok": ok, "engine_pdf": str(pdf_path), "checks": checks, "warnings": warnings}
