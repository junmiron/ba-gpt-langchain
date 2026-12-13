"""Sanitising of model-generated SVG before it is embedded in an HTML page.

A model can be coaxed into emitting SVG that runs script (``<script>``, ``<foreignObject>`` with HTML, event
handler attributes, ``javascript:`` links). Embedded inline in a same-origin page that is a stored-XSS vector, so
the deliverable never embeds raw model SVG: :func:`sanitize_svg` removes everything executable and returns the
markup that is safe to put in the page.
"""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from .i18n import RENDERER_STRINGS, SUMMARY_HEADINGS

SVG_NS = "http://www.w3.org/2000/svg"

#: Elements that are removed together with their content.
_DROP_ELEMENTS = {
    "script",
    "style",
    "foreignobject",
    "iframe",
    "object",
    "embed",
    "audio",
    "video",
    "image",
    "use",
    "handler",
    "listener",
    "set",
    "animate",
    "animatemotion",
    "animatetransform",
    "link",
    "meta",
    "base",
    "form",
    "input",
    "textarea",
    "button",
    "select",
}

#: Attributes that may hold a URL; a ``javascript:``/``data:`` value makes them unsafe.
_URL_ATTRIBUTES = {
    "href",
    "src",
    "xlink:href",
    "action",
    "formaction",
    "data",
    "background",
    "poster",
    "to",
    "from",
    "values",
    "by",
}

_UNSAFE_URL_RE = re.compile(r"^\s*(javascript|vbscript|data)\s*:", re.IGNORECASE)
_CSS_EXPR_RE = re.compile(r"(expression\s*\(|javascript\s*:|url\s*\(\s*['\"]?\s*(javascript|data)\s*:)", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _strip_element(parent: ET.Element) -> None:
    for child in list(parent):
        if _local(child.tag) in _DROP_ELEMENTS:
            parent.remove(child)
            continue
        _sanitize_attrs(child)
        _strip_element(child)


def _sanitize_attrs(element: ET.Element) -> None:
    for name in list(element.attrib):
        lname = name.rsplit("}", 1)[-1].lower()
        value = element.attrib[name]
        if (
            lname.startswith("on")
            or (lname in _URL_ATTRIBUTES and _UNSAFE_URL_RE.match(value))
            or (lname == "style" and _CSS_EXPR_RE.search(value))
        ):  # onload, onclick, onmouseover, …
            del element.attrib[name]
        elif lname in ("href", "xlink:href") and not value.lstrip().startswith("#"):
            # Only in-document fragments are legitimate inside an inline diagram.
            del element.attrib[name]


#: A fenced block opener/closer: pipe rows inside a fence (a Mermaid label, a code sample) are not tables.
_MD_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
_MD_SEP_CELL_RE = re.compile(r":?-{1,}:?")


def split_pipe_row(line: str) -> list[str]:
    """Cells of a ``| a | b |`` row, excluding the empty strings the leading and trailing pipes create.

    A pipe escaped as ``\\|`` is content, not a column separator: ``spec.py`` writes literal pipes into cells
    that way, and a naive ``split("|")`` cut one cell in two and shifted every later cell one column left.
    """
    stripped = line.strip().strip("|")
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", stripped)]


def is_table_separator_row(line: str) -> bool:
    """True for the ``|---|:--:|`` line a markdown table needs under its header row."""
    stripped = line.strip()
    if not stripped.startswith("|"):
        return False
    cells = split_pipe_row(stripped)
    return bool(cells) and all(_MD_SEP_CELL_RE.fullmatch(cell) for cell in cells)


def _header_rows_missing_separator(markdown: str) -> list[tuple[int, list[str]]]:
    """``(line index, cells)`` for every table header that is followed by data rows but has no separator row.

    A model asked for a markdown table writes the header and the data rows and stops. Every renderer in
    this project — Typst (:mod:`ba_agent.artifacts.typst`) above all — decides "this is a table" by looking
    for a ``|---|---|`` line under the header, and falls back to printing the row as literal text when it is
    missing. That is how the live session ``ba-20261124-034407-e66bfd`` shipped a PDF whose QA report listed
    ``| ID | Requirement |`` under ``markdown_leaks``: section 4's requirement table had no separator, so its
    header reached the page as a paragraph.

    A row only counts as a header when it has at least two cells, the next row is pipe-delimited with the
    same number of cells, and the row before it was not a pipe row — so pipe characters in prose, a single
    pipe line and a row in the middle of a table stay untouched. Fenced blocks are skipped.
    """
    lines = (markdown or "").replace("\r\n", "\n").split("\n")
    found: list[tuple[int, list[str]]] = []
    fence: str | None = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        fence_match = _MD_FENCE_RE.match(stripped)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            continue
        if fence is not None or not stripped.startswith("|"):
            continue
        if is_table_separator_row(stripped) or (index and lines[index - 1].strip().startswith("|")):
            continue  # a separator row, or a row inside a table that already has one
        cells = split_pipe_row(stripped)
        if len(cells) < 2:
            continue
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if not following.startswith("|") or is_table_separator_row(following):
            continue
        if len(split_pipe_row(following)) != len(cells):
            continue
        found.append((index, cells))
    return found


def ensure_table_separators(markdown: str) -> str:
    """Return *markdown* with a ``|---|---|`` row inserted under every header row that is missing one."""
    normalized = (markdown or "").replace("\r\n", "\n")
    headers = _header_rows_missing_separator(normalized)
    if not headers:
        return normalized
    lines = normalized.split("\n")
    for index, cells in reversed(headers):
        lines.insert(index + 1, "| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(lines)


def table_headers_without_separator(markdown: str) -> list[str]:
    """The header rows in *markdown* that a markdown parser will read as text, for a lint to report."""
    return ["| " + " | ".join(cells) + " |" for _, cells in _header_rows_missing_separator(markdown)]


_PIPE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_SEP_ONLY_RE = re.compile(r"^\s*\|[\s:|-]*-[\s:|-]*\|\s*$")
#: A cell that is a register id (`NFR-039`, `FR-004`, `KPI-001`...). A table HEADER starting with one
#: means the model wrote a data row where the header belongs and consumed it (ba-20261204-181552-1ee5a4
#: section 4.1: `| NFR-020 | Target | Traces to |` - NFR-020's own text vanished from the table).
_REGISTER_ID_CELL_RE = re.compile(r"^[A-Z]{2,5}-\d{1,4}$")


def _table_blocks(markdown: str) -> list[tuple[int, list[str]]]:
    """Maximal runs of pipe rows (fence-aware), as ``(start line index, rows)``."""
    lines = (markdown or "").replace("\r\n", "\n").split("\n")
    blocks: list[tuple[int, list[str]]] = []
    fence: str | None = None
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        fence_match = _MD_FENCE_RE.match(stripped)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            index += 1
            continue
        if fence is not None or not _PIPE_ROW_RE.match(stripped):
            index += 1
            continue
        start = index
        rows: list[str] = []
        while index < len(lines) and _PIPE_ROW_RE.match(lines[index].strip()):
            rows.append(lines[index].strip())
            index += 1
        blocks.append((start, rows))
    return blocks


def separator_first_tables(markdown: str) -> list[str]:
    """Blocks that open with the ``|---|---|`` separator row and therefore have NO header row.

    The mirror defect of `table_headers_without_separator`: the writer emits the separator and the
    data rows but never a header (ba-20261204-181552-1ee5a4 shipped four of these in section 4,
    where the HTML export refused the table and printed 11 raw ``<p>| … |`` paragraphs). The
    renderers now draw them headerless; the lint names them so the loop and the gate see the
    writer's omission (openspec: fix-deliverable-table-integrity).
    """
    found: list[str] = []
    for _start, rows in _table_blocks(markdown):
        if len(rows) >= 2 and _SEP_ONLY_RE.match(rows[0]):
            found.append(rows[1] if len(rows) > 1 else rows[0])
    return found


def register_id_header_rows(markdown: str) -> list[str]:
    """Header rows whose FIRST cell is a register id - a data row eaten as the table header."""
    found: list[str] = []
    for _start, rows in _table_blocks(markdown):
        if len(rows) >= 3 and _SEP_ONLY_RE.match(rows[1]) and not _SEP_ONLY_RE.match(rows[0]):
            cells = split_pipe_row(rows[0])
            if cells and _REGISTER_ID_CELL_RE.fullmatch(cells[0]):
                found.append(rows[0])
    return found


#: The ``## <document kind>`` heading `render_title` writes under the document title — English and
#: Spanish alike, derived from the catalog so the matcher cannot drift from the renderer (design D7).
_TITLE_KINDS = "|".join(re.escape(strings["cover_kind"]) for strings in RENDERER_STRINGS.values())
_TITLE_SECTION_RE = re.compile(rf"^##\s+(?:{_TITLE_KINDS})\s*$", re.I)
#: The objective quote line (`> **Objective.** …` / `> **Objetivo.** …`). The old pattern spelled the
#: optional dot as ``\.\?`` — a literal dot AND a literal question mark — so it matched neither; the
#: label comes from the summary catalog, the dot is optional (``\.?``).
_OBJECTIVE_LABELS = "|".join(
    re.escape(headings["objective_label"].rstrip(".")) for headings in SUMMARY_HEADINGS.values()
)
_OBJECTIVE_QUOTE_RE = re.compile(rf"^>\s*\*\*(?:{_OBJECTIVE_LABELS})\.?\*\*", re.I)


def strip_title_block(markdown: str) -> str:
    """Drop the Markdown title page that :func:`spec.render_title` prepends.

    ``assemble_spec`` keeps it so ``functional_specification.md`` has a proper first page, but both
    :func:`artifacts.html.build_html` and the Typst template draw their own cover from
    :func:`spec.cover_fields`. Rendering the block a second time gave a duplicated title straight under the
    cover, polluted the PDF outline, and its headerless ``| | |`` metadata table drew an all-black
    ``<thead>`` bar across the page (CR-09).

    Gated on the block's signature — the ``## Functional Specification Document`` heading, which only
    ``render_title`` writes — rather than on "any leading level-1 heading", so a document that starts with a
    real section heading is returned untouched.
    """
    text = (markdown or "").replace("\r\n", "\n")
    lines = text.split("\n")
    marker = next(
        (i for i, line in enumerate(lines[:12]) if _TITLE_SECTION_RE.match(line.strip())),
        None,
    )
    if marker is None:
        return text

    index = marker + 1  # everything up to and including the marker heading is the title block

    def _skip_blank() -> None:
        nonlocal index
        while index < len(lines) and not lines[index].strip():
            index += 1

    _skip_blank()
    # The metadata table: only when its header row is blank — the signature of `render_title`'s `| | |`.
    if index < len(lines) and lines[index].strip().startswith("|") and not any(split_pipe_row(lines[index])):
        while index < len(lines) and lines[index].strip().startswith("|"):
            index += 1
        index += 1
    _skip_blank()
    while index < len(lines) and _OBJECTIVE_QUOTE_RE.match(lines[index].strip()):
        index += 1
        while index < len(lines) and lines[index].strip().startswith(">"):
            index += 1
    return "\n".join(lines[index:]).lstrip("\n")


def sanitize_svg(svg: str | None) -> str:
    """Return a script-free copy of *svg*, or ``""`` when the input is not a well-formed SVG document.

    * ``<script>``, ``<style>``, ``<foreignObject>``, ``<use>``, ``<image>``, animation and form elements are removed;
    * every ``on*`` attribute is removed;
    * URL-bearing attributes survive only when they are in-document fragments (``#id``) or non-executable schemes.
    * ``style`` attributes holding ``expression()`` or ``javascript:`` are removed.

    Unparseable input yields an empty string instead of raw markup, so a broken block can never leak through.
    """
    if not svg or not svg.strip():
        return ""
    text = svg.strip()
    # Drop the XML declaration / doctype: ElementTree rejects DOCTYPE (XXE/billion-laughs surface) outright.
    # Rejecting DOCTYPE before parsing is what makes the stdlib parser safe here: with no DTD there are no
    # external entities to resolve and no entity-expansion bombs, so defusedxml is not needed for this input.
    if re.search(r"<!DOCTYPE", text, re.IGNORECASE):
        return ""
    text = re.sub(r"^<\?xml[^>]*\?>", "", text).strip()
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return ""
    if _local(root.tag) != "svg":
        return ""
    _sanitize_attrs(root)
    _strip_element(root)
    ET.register_namespace("", SVG_NS)
    rendered = ET.tostring(root, encoding="unicode")
    # Defence in depth: nothing executable may survive serialisation.
    if re.search(r"<\s*script|on[a-z]+\s*=|javascript\s*:", rendered, re.IGNORECASE):
        return ""
    return rendered
