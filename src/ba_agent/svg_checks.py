"""Shared SVG acceptance predicates and producer-independent normalisation.

Both final-deliverable QA (:mod:`ba_agent.artifacts.qa`, :mod:`ba_agent.artifacts.html`) and the
renderer chain (:mod:`ba_agent.diagram_renderers`) import from here so acceptance can never be weaker
than QA and there is a single definition of each predicate.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

#: Model-authored diagrams can smuggle scripts, event handlers, or ``javascript:`` URIs.
EXECUTABLE_SVG_RE = re.compile(r"<\s*script|on[a-z]+\s*=|javascript\s*:", re.I)

#: A Mermaid source node that carries a label (``A[text]``, ``A{decision?}``, ``A("actor")``).
LABELLED_MERMAID_RE = re.compile(r"""[A-Za-z_][\w-]*\s*[\[{(]""")

_FOREIGN_OBJECT_RE = re.compile(r"<\s*foreignObject\b", re.I)
_TEXT_TAG_RE = re.compile(r"<\s*text\b", re.I)
_HREF_RE = re.compile(r"""\b(?:xlink:)?href\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_URL_FUNC_RE = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]+))\s*\)""", re.I)
_CSS_IMPORT_RE = re.compile(r"""@import\b""", re.I)
_LENGTH_RE = re.compile(r"^\s*([+-]?(?:\d+\.?\d*|\.\d+))\s*(px|pt)?\s*$", re.I)
_ROOT_SVG_RE = re.compile(r"<svg\b[^>]*>", re.I)
_STYLE_BLOCK_RE = re.compile(r"(<style\b[^>]*>)(.*?)(</style>)", re.I | re.S)


@dataclass(frozen=True)
class AcceptanceVerdict:
    """Result of running the shared acceptance checks on a rendered SVG."""

    ok: bool
    reasons: tuple[str, ...] = ()


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def check_well_formed_xml(svg_text: str) -> str | None:
    """Verify *svg_text* is non-empty, DTD-entity-free, well-formed XML with a root ``<svg>``."""
    text = (svg_text or "").strip()
    if not text:
        return "malformed_xml: SVG payload is empty"
    if re.search(r"<!ENTITY\b|<!DOCTYPE[^>]*\[", text, re.I):
        return "malformed_xml: DTD internal subsets and ENTITY declarations are disallowed"
    cleaned = re.sub(r"^<\?xml[^>]*\?>\s*", "", text, flags=re.I)
    cleaned = re.sub(r"<!DOCTYPE\s+[^[>]+>\s*", "", cleaned, flags=re.I)
    try:
        root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        return f"malformed_xml: {exc}"
    if _local_tag(root.tag) != "svg":
        return f"malformed_xml: root element is <{_local_tag(root.tag)}>, expected <svg>"
    return None


def _svg_viewbox_root(svg_text: str) -> tuple[float, float, float, float] | None:
    """The root ``<svg>``'s viewBox as ``(origin_x, origin_y, width, height)``, negative origins allowed."""
    start = svg_text.find("<svg")
    end = svg_text.find(">", start)
    if start < 0 or end < 0:
        return None
    match = re.search(
        r'\bviewBox\s*=\s*(?:"([^"]*)"|\'([^\']*)\')',
        svg_text[start:end],
        re.I,
    )
    if not match:
        return None
    raw = (match.group(1) if match.group(1) is not None else match.group(2)) or ""
    parts = re.split(r"[\s,]+", raw.strip())
    if len(parts) != 4:
        return None
    try:
        origin_x, origin_y, width, height = (float(value) for value in parts)
    except ValueError:
        return None
    if not all(math.isfinite(v) for v in (origin_x, origin_y, width, height)):
        return None
    return (origin_x, origin_y, width, height) if width > 0 and height > 0 else None


def _parse_dimension(raw: str) -> float | None:
    match = _LENGTH_RE.match(raw or "")
    if not match:
        return None
    val = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if unit == "pt":
        val *= 96.0 / 72.0
    return val if math.isfinite(val) and val > 0 else None


def svg_root_geometry(svg_text: str) -> tuple[float, float, float, float] | None:
    """Resolve usable non-degenerate root geometry from ``viewBox`` or explicit ``width``/``height``."""
    box = _svg_viewbox_root(svg_text)
    if box is not None:
        return box
    match = _ROOT_SVG_RE.search(svg_text or "")
    if not match:
        return None
    root = match.group(0)
    # If an explicit viewBox attribute existed on <svg> and failed validation above, do not silently accept it.
    if re.search(r"\bviewBox\s*=", root, re.I):
        return None
    w_match = re.search(r'\bwidth\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', root, re.I)
    h_match = re.search(r'\bheight\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', root, re.I)
    if not w_match or not h_match:
        return None
    w = _parse_dimension((w_match.group(1) if w_match.group(1) is not None else w_match.group(2)) or "")
    h = _parse_dimension((h_match.group(1) if h_match.group(1) is not None else h_match.group(2)) or "")
    if w is None or h is None:
        return None
    return (0.0, 0.0, w, h)


def check_usable_geometry(svg_text: str) -> str | None:
    """Verify the root ``<svg>`` has a positive, finite ``viewBox`` or ``width``/``height``."""
    if svg_root_geometry(svg_text) is None:
        return "unusable_geometry: root <svg> lacks positive viewBox or numeric width/height"
    return None


def check_no_foreign_object(svg_text: str) -> str | None:
    """Reject SVGs carrying ``<foreignObject>`` HTML labels (Typst drops them)."""
    if _FOREIGN_OBJECT_RE.search(svg_text or ""):
        return "foreign_object: SVG contains <foreignObject> labels"
    return None


def check_native_text_labels(svg_text: str, *, expect_labels: bool = True) -> str | None:
    """Require at least one native ``<text>`` element when the diagram source carries labels."""
    if expect_labels and not _TEXT_TAG_RE.search(svg_text or ""):
        return "missing_text_labels: SVG contains no native <text> elements"
    return None


def check_no_external_refs(svg_text: str) -> str | None:
    """Reject scripts, event handlers, ``@import``, and non-fragment ``href`` / ``url()`` targets."""
    text = svg_text or ""
    if EXECUTABLE_SVG_RE.search(text):
        return "external_ref_or_script: executable script or event handler found in SVG"
    if _CSS_IMPORT_RE.search(text):
        return "external_ref_or_script: CSS @import is disallowed in SVG"
    for match in _HREF_RE.finditer(text):
        target = (match.group(1) if match.group(1) is not None else match.group(2) or "").strip()
        if target and not target.startswith("#"):
            return f"external_ref_or_script: non-fragment href target {target[:60]!r}"
    for match in _URL_FUNC_RE.finditer(text):
        target = next((g for g in match.groups() if g is not None), "").strip()
        if target and not target.startswith("#"):
            return f"external_ref_or_script: non-fragment url() target {target[:60]!r}"
    return None


def expects_text_labels(kind: str, source: str) -> bool:
    """Whether *source* of *kind* is expected to render visible ``<text>`` labels."""
    if kind == "mermaid":
        return bool(LABELLED_MERMAID_RE.search(source or ""))
    if kind == "process":
        return '"label"' in (source or "") or '"name"' in (source or "")
    return bool((source or "").strip())


def effective_min_font_pt(
    svg_text: str,
    *,
    content_width_pt: float = 469.0,
    default_font_pt: float = 11.0,
) -> float | None:
    """Estimate the smallest rendered label font size in pt when *svg_text* scales to *content_width_pt*."""
    geom = svg_root_geometry(svg_text)
    if geom is None or geom[2] <= 0:
        return None
    raw_fonts: list[float] = []
    for raw_val, unit in re.findall(r'font-size\s*[:=]\s*["\']?([\d.]+)\s*(px|pt|em)?', svg_text or "", re.I):
        val = float(raw_val)
        if (unit or "").lower() == "em":
            val *= 16.0
        if val > 0:
            raw_fonts.append(val)
    min_raw = min(raw_fonts) if raw_fonts else default_font_pt
    scale = min(1.0, content_width_pt / geom[2])
    return round(min_raw * scale, 2)


def use_blind_spot_expected(kind: str) -> bool:
    """Whether ``<use>`` icon symbols (opaque to ``element_boxes``) may appear for *kind*."""
    return kind in {"flowchart", "sequenceDiagram", "stateDiagram", "classDiagram", "mermaid"}


def accept_svg(
    svg_text: str,
    *,
    kind: str = "mermaid",
    source: str = "",
    expect_labels: bool | None = None,
) -> AcceptanceVerdict:
    """Run all five acceptance predicates on a producer's SVG output."""
    should_expect = expects_text_labels(kind, source) if expect_labels is None else expect_labels
    checks = (
        check_well_formed_xml(svg_text),
        check_usable_geometry(svg_text),
        check_no_foreign_object(svg_text),
        check_native_text_labels(svg_text, expect_labels=should_expect),
        check_no_external_refs(svg_text),
    )
    reasons = tuple(reason for reason in checks if reason)
    return AcceptanceVerdict(ok=not reasons, reasons=reasons)


def normalize_svg_root(svg_text: str, *, svg_id: str | None = None) -> str:
    """Give an SVG an explicit ``width``/``height`` and drop its ``max-width`` style.

    Preserves byte-identical behaviour for ``mmdc`` SVGs that carry ``viewBox``. When an SVG has
    positive ``width``/``height`` without a ``viewBox``, synthesises ``viewBox="0 0 w h"``.
    """
    if "<svg" not in svg_text:
        return svg_text
    box = _svg_viewbox_root(svg_text)
    synthesised_viewbox = False
    if not box:
        box = svg_root_geometry(svg_text)
        synthesised_viewbox = box is not None
    if not box:
        return svg_text
    _origin_x, _origin_y, width, height = box
    start, end = svg_text.find("<svg"), svg_text.find(">", svg_text.find("<svg"))
    if end < 0 or end < start:
        return svg_text
    root = svg_text[start:end]
    root = re.sub(r'\s+style="[^"]*max-width[^"]*"', "", root)
    root = re.sub(r'\bwidth="[^"]*"', f'width="{width}"', root)
    root = re.sub(r'\bheight="[^"]*"', f'height="{height}"', root)
    if 'width="' not in root:
        root = root.replace("<svg", f'<svg width="{width}" height="{height}"', 1)
    if synthesised_viewbox and "viewbox=" not in root.lower():
        root = root.replace("<svg", f'<svg viewBox="0 0 {width} {height}"', 1)
    if svg_id:
        if re.search(r'\bid="[^"]*"', root):
            root = re.sub(r'\bid="[^"]*"', f'id="{svg_id}"', root, count=1)
        else:
            root = root.replace("<svg", f'<svg id="{svg_id}"', 1)
    return svg_text[:start] + root + svg_text[end:]


def normalise_svg(svg_text: str, *, diagram_id: str | None = None) -> str:
    """Producer-independent SVG normalisation: root geometry + per-diagram id prefixing.

    Idempotent: an SVG that already carries root ``id="{diagram_id}"`` and normalised root geometry
    is returned byte-identical. When the root ``<svg>`` lacks ``diagram_id`` (for example output from
    a producer that cannot take ``-I``), the root id is set to ``diagram_id`` and inner element ids
    and their fragment references (``url(#...)``, ``href="#..."``, and ``#id`` selectors in
    ``<style>``) are prefixed with ``{diagram_id}-``.
    """
    svg = normalize_svg_root(svg_text, svg_id=None)
    if not diagram_id or "<svg" not in svg:
        return svg

    start = svg.find("<svg")
    end = svg.find(">", start)
    if end < 0:
        return svg
    root = svg[start:end]
    root_id_match = re.search(r'\bid\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', root)
    old_root_id = (
        (root_id_match.group(1) if root_id_match.group(1) is not None else root_id_match.group(2))
        if root_id_match
        else None
    )
    if old_root_id == diagram_id:
        return svg

    if root_id_match:
        root = root[: root_id_match.start()] + f'id="{diagram_id}"' + root[root_id_match.end() :]
    else:
        root = root.replace("<svg", f'<svg id="{diagram_id}"', 1)
    if not re.search(r"\bheight\s*=", root, re.I):
        geom = svg_root_geometry(svg)
        if geom is not None:
            root = re.sub(r'(\bwidth="[^"]*")', rf'\1 height="{geom[3]}"', root, count=1)
    body = svg[end:]

    id_map: dict[str, str] = {}
    if old_root_id:
        id_map[old_root_id] = diagram_id

    for match in re.finditer(r'\bid\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', body):
        ident = match.group(1) if match.group(1) is not None else match.group(2)
        if not ident or ident == diagram_id or ident.startswith(f"{diagram_id}-"):
            continue
        id_map[ident] = f"{diagram_id}-{ident}"

    if not id_map:
        return svg[:start] + root + body

    def _rewrite_id_attr(match: re.Match[str]) -> str:
        ident = match.group(1) if match.group(1) is not None else match.group(2)
        mapped = id_map.get(ident or "")
        return f'id="{mapped}"' if mapped else match.group(0)

    def _rewrite_href(match: re.Match[str]) -> str:
        prefix, ident, suffix = match.group(1), match.group(2), match.group(3)
        mapped = id_map.get(ident)
        return f"{prefix}{mapped}{suffix}" if mapped else match.group(0)

    def _rewrite_url(match: re.Match[str]) -> str:
        prefix, ident, suffix = match.group(1), match.group(2), match.group(3)
        mapped = id_map.get(ident)
        return f"{prefix}{mapped}{suffix}" if mapped else match.group(0)

    body = re.sub(r'\bid\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', _rewrite_id_attr, body)
    body = re.sub(r'(\b(?:xlink:)?href\s*=\s*["\']#)([^"\']+)(["\'])', _rewrite_href, body, flags=re.I)
    body = re.sub(r'(url\(\s*["\']?#)([^)\'"\s]+)(["\']?\s*\))', _rewrite_url, body, flags=re.I)

    # Rewrite CSS id selectors inside <style> blocks, longest keys first so shorter prefixes do not collide.
    ordered = sorted(id_map.items(), key=lambda item: len(item[0]), reverse=True)
    selector_re = re.compile(r"#(" + "|".join(re.escape(old) for old, _ in ordered) + r")(?![A-Za-z0-9_-])")

    def _rewrite_style(match: re.Match[str]) -> str:
        css = selector_re.sub(lambda m: f"#{id_map[m.group(1)]}", match.group(2))
        return match.group(1) + css + match.group(3)

    body = _STYLE_BLOCK_RE.sub(_rewrite_style, body)
    return svg[:start] + root + body
