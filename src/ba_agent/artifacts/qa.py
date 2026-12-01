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

Items in 5 and 6 are hard failures where the old gate stayed silent: a deliverable that ships a blank diagram
or an SVG of a superseded revision is worse than one that admits it could not render, because the reader
cannot tell the difference from the page (CR-12).
"""

from __future__ import annotations

import hashlib
import html
import re
import tempfile
from pathlib import Path
from typing import Any, cast

from ..sanitize import strip_title_block
from .typst import (
    BUNDLED_FONT_FAMILIES,
    CONTENT_WIDTH_PT,
    element_boxes,
    prepare_diagrams,
    straddling_weight,
)

MARKDOWN_LEAKS = ("|---|", "```", "**")

#: A pipe-delimited row that the PDF printed as text instead of typesetting as a table. The live run
#: ba-20261124-034407-e66bfd leaked exactly `| ID | Requirement |` for a drafted table whose `|---|` row was
#: missing, so the check looks for the shape, not for that one string. Two or more cells are required, so a
#: pair of pipes inside a sentence stays legal.
_PIPE_ROW_RE = re.compile(r"^\s*\|[^|\n]+\|(?:[^|\n]+\|)+\s*$", re.M)

#: A band page's own caption: "Figure 3 — tall flowchart — page 2 of 5". The figure number and the
#: figure's own pagination, never a document page number - that is what the continuation lines cite.
_FIGURE_PAGE_RE = re.compile(r"Figure\s+(\d+)[^\n]*?page\s+(\d+)\s+of\s+(\d+)")
#: The continuation lines Typst resolves from the band anchors. A citation that disagrees with the page it
#: was printed on means the anchor->page mapping broke, which is exactly the failure the mechanism exists
#: to make visible (WP3 step 23).
_PAGE_CITE_RE = re.compile(r"(From Page|Continue on Page)\s+(\d+)")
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
    r'<details[^>]*class="[^"]*mermaid-src[^"]*".*?</details>|<pre\b.*?</pre>|<code\b.*?</code>',
    re.I | re.S,
)

#: Emphasis markers that reached the reader. Bounded by word boundaries so `snake_case` and `FR_001` — one
#: underscore each — do not read as a leak, while `_TBD: needs sponsor input_` does (CR-06).
_UNRENDERED_EMPHASIS_RE = re.compile(r"(?<!\w)_[^_\n]{2,80}_(?![\w_])")
#: Typst or Mermaid source printed verbatim instead of being typeset or rendered (CR-07, CR-14 evidence).
_SOURCE_LEAK_RES = (
    re.compile(r"(?<![.\w])raw\("),
    re.compile(r"(?<![.\w])link\("),
    re.compile(r"^\s*(?:graph|flowchart)\s+(TD|TB|BT|LR|RL)\b", re.M),
    re.compile(r"^\s*(sequenceDiagram|stateDiagram(?:-v\d)?|classDiagram|erDiagram|gantt)\b", re.M),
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


def _continuation_mismatches(pages: list[str]) -> list[str]:
    """Where a band page's continuation line disagrees with the sheet it was printed on.

    The citation arithmetic is checkable only against a rendered PDF: Typst resolves the anchors, and the
    result is wrong exactly when a figure page moves or doubles up. A page that carries two figure pages
    breaks the naive "own number plus one" reading for the second of them, which is the failure mode this
    records rather than hides (WP3 step 23).
    """
    mismatches: list[str] = []
    for physical_page, page_text in enumerate(pages, start=1):
        captions = _FIGURE_PAGE_RE.findall(page_text)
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
        for word, cited in _PAGE_CITE_RE.findall(page_text):
            expected = physical_page - 1 if word == "From Page" else physical_page + 1
            if int(cited) != expected:
                mismatches.append(
                    f'{where} (PDF page {physical_page}): "{word} {cited}" should read "{word} {expected}"'
                )
    return mismatches


def audit_pdf(pdf_path: Path, spec_markdown: str, diagrams: list[dict], *, engine: str | None = None) -> dict:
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
        # What the label scan actually saw versus what the diagram claims to draw: the gap is the blind spot,
        # and `<use>` is the one mechanism the scan cannot price (a referenced label has no coordinates here).
        "label_rows_scanned": 0,
        "label_groups_present": 0,
        "use_elements": 0,
        "foreign_object_svgs": [],
        "stale_svgs": [],
        "label_free_svgs": [],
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
    checks["continuation_errors"] = _continuation_mismatches(_extract_pages(pdf_path))

    resources = _page_resources(pdf_path)
    checks["fonts"] = resources["fonts"]
    checks["form_objects"] = resources["form_objects"]
    checks["images"] = resources["images"]

    # Re-run the banding the renderer used, so QA measures the exact rows the PDF will slice at.
    with tempfile.TemporaryDirectory(prefix="ba_qa_") as working:
        for figure in prepare_diagrams(diagrams or [], Path(working)):
            checks["diagram_bands"] += len(figure.files)
            checks["diagram_figures"].append({"figure": figure.title, "bands": len(figure.files), "mode": figure.mode})
            # One scan per figure here too: the coverage line, the per-cut straddlers and the gate all read it.
            boxes = element_boxes(figure.source_svg)
            checks["label_rows_scanned"] += sum(1 for box in boxes if box.kind == "label")
            checks["label_groups_present"] += figure.source_svg.count('class="label"')
            checks["use_elements"] += len(_USE_RE.findall(figure.source_svg))
            if not figure.cuts:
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
            actual = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if actual != recorded:
                checks["stale_svgs"].append(f"{title}: SVG rendered from a different Mermaid source")
        if "<foreignobject" in svg.lower():
            # `htmlLabels: false` is what makes labels selectable PDF text; Typst drops foreignObject labels.
            checks["foreign_object_svgs"].append(title)
        elif "<text" not in svg and re.search(r"\b(graph|flowchart)\b", code):
            # The shape of what arrived is what makes this diagnosable: a 30 KB SVG with `<tspan>`s is a
            # different defect from a 200-byte stub, and one with no boxes at all is not the same failure
            # as boxes drawn and words dropped (the blank-page PDF class this gate exists for).
            checks["label_free_svgs"].append(
                f"{title} (svg {len(svg)} bytes, <tspan>={svg.count('<tspan')}, "
                f"<rect>={svg.count('<rect')}, viewBox={'viewBox' in svg})"
            )

    warnings: list[str] = []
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
    if diagrams and engine and engine != "typst" and not resources["form_objects"] and not resources["images"]:
        # Typst inlines an SVG's vector content into the page, so an empty object list says nothing about it;
        # the fallback renderers attach a figure as an object, and none means no figure in the document.
        warnings.append("the PDF embeds no image or vector object — the diagrams are not in the document")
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
    )
    ok = checks["pages"] > 0 and not hard_failures
    return {"ok": ok, "engine_pdf": str(pdf_path), "checks": checks, "warnings": warnings}
