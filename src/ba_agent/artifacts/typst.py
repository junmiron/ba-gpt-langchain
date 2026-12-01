"""Deliverable rendering: Markdown → Typst → PDF (Phase 2 of the redesign).

Typst is chosen over pandoc/ReportLab because it produces a *vector* PDF with a real linked outline,
repeating table headers across page breaks, and Mermaid SVG diagrams whose labels stay selectable text.
Pandoc is not in the path at all: the `.typ` source is generated here, so there is no
"convert Markdown then patch the output" step to break.

Binary discovery (:func:`find_typst`), in order:
  1. ``BA_TYPST_BIN``
  2. ``typst`` on PATH
  3. ``vendor/typst/**/typst.exe`` (the vendored, gitignored portable build)

If none is found the caller falls back to ReportLab + svglib (:mod:`ba_agent.artifacts.reportlab_pdf`),
which is pure Python and needs no binary. Rendering never fails a run: both paths return ``None`` on
error and the HTML/Markdown deliverables still exist.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..mermaid_utils import normalize_svg_root
from ..sanitize import ensure_table_separators, strip_title_block

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# A4 content box with the template margins below (2.2cm sides, 2.4cm top/bottom).
CONTENT_WIDTH_PT = 469.0
CONTENT_HEIGHT_PT = 706.0
DIAGRAM_CAP_PT = 42.0  # room for the figure caption
MAX_DIAGRAM_HEIGHT_PT = CONTENT_HEIGHT_PT - DIAGRAM_CAP_PT
GLYPH_ADVANCE_PT = 6.5
CELL_PAD_PT = 10.0

#: The font families the template asks for, and where they live. Typst silently substitutes a fallback face
#: when a family is missing, so a deliverable can end up typeset in Libertinus Serif while looking intentional
#: (CR-10). QA reads the font list back out of the produced PDF against this.
BUNDLED_FONT_FAMILIES = ("Inter",)


def bundled_font_dir() -> Path | None:
    """The vendored font directory Typst is pointed at, or None when the fonts are not present."""
    font_dir = PROJECT_ROOT / "vendor" / "fonts"
    return font_dir if font_dir.is_dir() else None


_TEMPLATE = r"""#set document(title: "__TITLE__")
#let doc-title = "__TITLE__"
#let doc-version = "__VERSION__"
#let doc-date = "__DATE__"
#let doc-status = "__STATUS__"
#let accent = rgb("#2563eb")
#let ink = rgb("#111827")
#let faint = rgb("#6b7280")

#set page(
  paper: "a4",
  margin: (top: 2.4cm, bottom: 2.4cm, left: 2.2cm, right: 2.2cm),
  header: context {
  if counter(page).get().first() > 1 {
  text(doc-title, size: 8.5pt, fill: faint)
  }
  },
  footer: context {
    if counter(page).get().first() > 1 {
      align(right, text(doc-version + "  ·  " + doc-date + "   ·   page " + counter(page).display() + " of " + str(counter(page).final().first()), size: 8.5pt, fill: faint))
    }
  },
)
#set text(size: 10pt, lang: "en", font: ("Inter", "Segoe UI"))
#set par(justify: true, leading: 0.85em)
#set heading(numbering: none)
#show heading.where(level: 1): set text(size: 17pt, weight: "bold", fill: ink)
#show heading.where(level: 2): set text(size: 14pt, weight: "bold", fill: ink)
#show heading.where(level: 3): set text(size: 12pt, weight: "bold", fill: rgb("#1f2937"))
#show heading.where(level: 4): set text(size: 10.5pt, weight: "bold", fill: rgb("#374151"))
// A 6-8 column register table set in justified prose style breaks words mid-syllable (`ment to confirm`)
// and runs them to the cell edges (CR-10). Tables get their own paragraph and hyphenation settings.
#show table: set text(size: 8.5pt, hyphenate: false)
#show table: set par(justify: false)

#let info-row(label, value) = table(
  columns: (26%, 74%),
  column-gutter: 10pt,
  stroke: none,
  inset: (x: 0pt, y: 3pt),
  text(label, size: 9.5pt, weight: "bold", fill: faint),
  text(value, size: 10.5pt),
)

// ---------- cover ----------
#align(top + left, {
  v(4.5cm)
  text("BUSINESS ANALYSIS", size: 12pt, weight: "semibold", fill: accent)
  v(0.6cm)
  set text(hyphenate: false)
  text(doc-title, size: 24pt, weight: "bold")
  v(0.8cm)
  block(width: 6cm, height: 2.5pt, fill: accent)
  v(1.4cm)
  info-row("Version", doc-version)
  info-row("Date", doc-date)
  info-row("Status", doc-status)
__COVER_ROWS__
})

#pagebreak()

// ---------- linked contents ----------
#outline(title: [Contents], depth: 3, indent: 0.6em)
#pagebreak()

__BODY__
"""


def find_typst() -> str | None:
    """Resolve the Typst executable, or None if no renderer is available."""
    env = os.environ.get("BA_TYPST_BIN")
    if env and Path(env).is_file():
        return env
    on_path = shutil.which("typst")
    if on_path:
        return on_path
    for candidate in sorted((PROJECT_ROOT / "vendor" / "typst").rglob("typst*.exe")):
        if candidate.is_file():
            return str(candidate)
    for candidate in sorted((PROJECT_ROOT / "vendor" / "typst").rglob("typst")):
        if candidate.is_file():
            return str(candidate)
    return None


def typst_version(binary: str) -> str:
    try:
        out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=15)
        return (out.stdout or "").strip()
    except Exception:  # noqa: BLE001 - version probing is informational only
        return ""


#: Characters Typst's *markup* parser gives a special meaning. Anything a model can type into prose has to
#: survive as literal text, or the document silently loses content: `https://x` and any `//` opens a line comment
#: and truncates the rest of the line, `@author` triggers a citation lookup, `<role>` parses as a label, and a
#: stray `[` / `]` / `*` is a hard syntax error (CR-08).
_TYPST_MARKUP_META = "#$_*@<>[]~`"


def _escape(value: str) -> str:
    """Make plain text safe inside Typst markup."""
    if not value:
        return ""
    text = (value or "").replace("\\", "\\\\")
    # `/` is only dangerous as a comment opener, so escape both slashes of `//` and the opener of `/*`;
    # escaping only the first leaves a bare `/` next to an escaped one, and escaping every `/` would litter
    # the source. The `*` in `/*` is escaped again by the meta loop below, so `/*` reaches Typst as `\/\*`.
    text = text.replace("//", "\\/\\/").replace("/*", "\\/\\*")
    for char in _TYPST_MARKUP_META:
        text = text.replace(char, "\\" + char)
    return text


def _typst_string(value: str) -> str:
    """Escape a Typst *code-mode string literal*.

    Inside a double-quoted Typst string only `\\`, `\"` and control-character escapes are legal, and a raw
    newline is not allowed at all. The old version ran the markup `_escape()` here, so a title, header or
    code span containing `#`, `$` or `_` produced `\\#` / `\\$` / `\\_` — a compile error that threw the whole
    document onto the ReportLab fallback (CR-07), and a fenced code block with a body was equally fatal
    because its newlines were emitted raw.
    """
    if not value:
        return ""
    text = value.replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\t", "\\t").replace("\n", "\\n")
    return text.replace(chr(13), "")


# ---------------------------------------------------------------- markdown → typst

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^\s*```")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_SEP_ROW_RE = re.compile(r"^\s*\|[\s|:-]+\|\s*$")
_LIST_RE = re.compile(r"^(\s*)([-*+]\s+)(.*)$")
_ORDERED_RE = re.compile(r"^(\s*)(\d+\.\s+)(.*)$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")

#: Inline Markdown split into typed runs, so escaping and emphasis are decided per run instead of by chained
#: regex substitutions. `**bold**` matches before `*italic*`, and the word-boundary lookbehinds are what let
#: `snake_case` stay literal while a real `_ital_` becomes emphasis — the old escape-then-substitute order
#: escaped `_` first, so no emphasis ever survived (CR-06).
_INLINE_TOKEN_RE = re.compile(
    r"\*\*(?P<strong>.+?)\*\*"
    r"|(?<!\w)_(?P<italic>[^_\s][^_]*?)_(?!\w)"
    r"|(?<!\w)\*(?P<italic_star>[^*\s][^*]*?)\*(?!\w)"
    r"|`(?P<code>[^`]+)`"
    r"|\[(?P<link_text>[^\]]+)\]\((?P<href>[^)]+)\)"
)


def _inline_runs(text: str) -> list[tuple[str, str, str]]:
    """One line of Markdown -> `[(kind, payload, extra)]`, with `plain` runs for everything unmatched.

    For a link the payload is the visible text and `extra` the target, so each renderer can put the two where
    its own syntax needs them.
    """
    runs: list[tuple[str, str, str]] = []
    text = text or ""
    position = 0
    for match in _INLINE_TOKEN_RE.finditer(text):
        if match.start() > position:
            runs.append(("plain", text[position : match.start()], ""))
        groups = match.groupdict()
        if groups["strong"] is not None:
            runs.append(("strong", groups["strong"], ""))
        elif groups["italic"] is not None:
            runs.append(("emph", groups["italic"], ""))
        elif groups["italic_star"] is not None:
            runs.append(("emph", groups["italic_star"], ""))
        elif groups["code"] is not None:
            runs.append(("code", groups["code"], ""))
        else:
            runs.append(("link", groups["link_text"], groups["href"]))
        position = match.end()
    if position < len(text):
        runs.append(("plain", text[position:], ""))
    return runs


def inline_markdown(text: str) -> str:
    """One line of Markdown -> Typst *markup*.

    `raw(...)` and `link(...)` are functions, and a bare function call is not a Typst markup element: the
    previous output printed the literal source `raw(x)` / `link("url", body)` into the PDF (CR-07). A markup
    call needs `#`, and `link` takes its target first with the label as a content block.
    """
    parts: list[str] = []
    for kind, payload, extra in _inline_runs(text):
        if kind == "plain":
            parts.append(_escape(payload))
        elif kind == "strong":
            parts.append(f"*{_escape(payload)}*")
        elif kind == "emph":
            parts.append(f"_{_escape(payload)}_")
        elif kind == "code":
            parts.append(f'#raw("{_typst_string(payload)}")')
        else:
            parts.append(f'#link("{_typst_string(extra)}")[{_escape(payload)}]')
    return "".join(parts)


def _cells(line: str) -> list[str]:
    """Split a Markdown table row on real column separators only (CR-13).

    `spec.py` escapes a literal pipe inside a cell as `\\|`; a naive `split("|")` turned one cell into two and
    shifted every later cell one column left. Split on unescaped pipes, then unescape.
    """
    stripped = (line or "").strip().strip("|")
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", stripped)]


def _column_widths(rows: list[list[str]]) -> list[int]:
    """Proportional column widths so an ID column stays narrow and prose columns get the room."""
    if not rows:
        return []
    columns = list(zip(*rows, strict=False))
    minimums, weights = [], []
    for column in columns:
        words = [len(word) for cell in column for word in cell.split()]
        longest = max(words) if words else 4
        minimums.append((longest + 1) * GLYPH_ADVANCE_PT + CELL_PAD_PT)
        weights.append(sum(len(cell) for cell in column) or 1)

    total_min = sum(minimums)
    if total_min >= CONTENT_WIDTH_PT:
        fractions = [minimum / total_min * 100 for minimum in minimums]
    else:
        spare = CONTENT_WIDTH_PT - total_min
        total_weight = sum(weights) or 1
        fractions = [
            (minimum + spare * weight / total_weight) / CONTENT_WIDTH_PT * 100
            for minimum, weight in zip(minimums, weights, strict=False)
        ]
    widths = [max(6, min(70, round(fraction))) for fraction in fractions]
    widest = widths.index(max(widths))
    widths[widest] += 100 - sum(widths)
    return widths


def _header_expr(cell: str) -> str:
    """Header cells are already bold by table styling, so Markdown emphasis is stripped, not doubled."""
    plain = re.sub(r"\*\*(.+?)\*\*", r"\1", cell or "")
    plain = re.sub(r"(?<!\w)\*([^*\s][^*]*?)\*(?!\w)", r"\1", plain)
    plain = re.sub(r"(?<!\w)_([^_\s][^_]*?)_(?!\w)", r"\1", plain)
    return f'text("{_typst_string(plain)}", fill: white, weight: "bold")'


def _inline_code(text: str) -> str:
    """Inline Markdown in one line -> a Typst *code-mode* expression.

    Table cells are parsed as code, where `*x*` is a syntax error: emphasis has to be spelled as the
    `strong`/`emph`/`raw`/`link` functions instead, and adjacent runs joined with `+` — a comma builds an
    array, which `table` rejects.
    """
    parts: list[str] = []
    for kind, payload, extra in _inline_runs(text):
        if kind == "plain":
            parts.append(f'"{_typst_string(payload)}"')
        elif kind == "strong":
            parts.append(f'strong("{_typst_string(payload)}")')
        elif kind == "emph":
            parts.append(f'emph("{_typst_string(payload)}")')
        elif kind == "code":
            parts.append(f'raw("{_typst_string(payload)}")')
        else:
            parts.append(f'link("{_typst_string(extra)}", "{_typst_string(payload)}")')
    if not parts:
        return '"\u2014"'
    return parts[0] if len(parts) == 1 else " + ".join(parts)


def _content_expr(cell: str) -> str:
    """One table cell -> a Typst expression, keeping real markup and multi-line cells."""
    lines = [line.strip() for line in (cell or "").split("\n") if line.strip()]
    if not lines:
        return '"\u2014"'
    if len(lines) == 1:
        return _inline_code(lines[0])
    items: list[str] = []
    for index, line in enumerate(lines):
        if index:
            items.append("linebreak()")
        items.append(_inline_code(line))
    return " + ".join(items)


def _table_to_typst(lines: list[str]) -> list[str]:
    header = _cells(lines[0])
    rows = [_cells(line) for line in lines[2:]]
    # A ragged row shifts every later cell into the wrong column, and `zip(*rows)` silently drops the
    # overflow instead of widening the table (CR-10).
    rows = [row[: len(header)] + [""] * max(0, len(header) - len(row)) for row in rows]
    widths = _column_widths([header, *rows])
    # `render_title()` emits a headerless `| | |` metadata table, and an all-blank header drew a solid black
    # bar across the page in both deliverables (CR-09).
    has_header = any(cell for cell in header)
    out = ["#table(", f"  columns: ({', '.join(f'{w}%' for w in widths)}),", '  stroke: 0.4pt + rgb("#d0d5dd"),']
    # Typst's `/` is floating-point division, so `y / 2 * 2 == y` was true for every row `y` and painted
    # every body row grey (CR-05).
    if has_header:
        out.append('  fill: (x, y) => if y == 0 { rgb("#111827") } else if calc.even(y) { rgb("#f6f8fa") },')
    else:
        out.append('  fill: (x, y) => if calc.odd(y) { rgb("#f6f8fa") },')
    out.append("  inset: (x: 6pt, y: 5pt),")
    if has_header:
        out.append("  table.header(" + ", ".join(_header_expr(cell) for cell in header) + "),")
    for row in rows:
        out.append("  " + ", ".join(_content_expr(cell) for cell in row) + ",")
    out.append(")")
    return out


def markdown_to_typst(markdown: str) -> str:
    """Hand-generated Typst body — no pandoc, no post-processing patch-ups."""
    # The Typst template already draws a cover from `cover_fields`, so the Markdown title page `assemble_spec`
    # prepends would duplicate it and add an empty-header table to the outline (CR-09).
    lines = ensure_table_separators(strip_title_block(markdown or "")).split("\n")
    out: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]

        if _FENCE_RE.match(line):
            language = line.strip().lstrip("`").strip().lower()
            block: list[str] = []
            index += 1
            while index < len(lines) and not _FENCE_RE.match(lines[index]):
                block.append(lines[index])
                index += 1
            index += 1
            if language == "mermaid":
                continue  # diagrams are rendered as figures elsewhere
            body = "\n".join(block)
            if body.strip():
                # A Typst string literal cannot contain a raw newline, and a bare `raw(...)` is not valid markup:
                # the old form printed the source text into the PDF, and a multi-line block failed compilation
                # outright, dropping the whole document onto the ReportLab fallback (CR-07/CR-14).
                out.append(f'#raw("{_typst_string(body)}", block: true)')
                out.append("")
            continue

        if _TABLE_ROW_RE.match(line):
            table: list[str] = [line]
            index += 1
            while index < len(lines) and _TABLE_ROW_RE.match(lines[index]):
                table.append(lines[index])
                index += 1
            if len(table) >= 2 and _SEP_ROW_RE.match(table[1]):
                out.extend(_table_to_typst(table))
            else:
                out.extend(inline_markdown(row) for row in table)
            out.append("")
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            out.append(f"{'=' * level} {inline_markdown(heading.group(2))}")
            out.append("")
            index += 1
            continue

        quote = _QUOTE_RE.match(line)
        if quote:
            out.append(f"#quote([{inline_markdown(quote.group(1))}])")
            out.append("")
            index += 1
            continue

        match = _LIST_RE.match(line) or _ORDERED_RE.match(line)
        if match:
            indent = len(match.group(1)) // 2
            marker = match.group(2)
            content = inline_markdown(match.group(3))
            out.append("  " * indent + f"{marker}{content}")
            index += 1
            continue

        if not line.strip():
            out.append("")
        else:
            out.append(inline_markdown(line.strip()))
        index += 1

    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


# ---------------------------------------------------------------- diagrams


def svg_native_size(svg_text: str) -> tuple[float, float] | None:
    """The SVG's intrinsic (width, height), read from its viewBox.

    A `sequenceDiagram` SVG opens `viewBox="-50 -10 1254.5 1055"`; the old `[0-9.]+` pattern matched nothing
    on such a box, so scaling and banding were skipped entirely and the figure ran off the page (CR-02).
    """
    box = _svg_viewbox(svg_text)
    return (box[2], box[3]) if box else None


def _svg_viewbox(svg_text: str) -> tuple[float, float, float, float] | None:
    """The SVG's user-space box: (origin_x, origin_y, width, height)."""
    return _root_viewbox(svg_text)


def _root_viewbox(svg_text: str) -> tuple[float, float, float, float] | None:
    """Only the *root* `<svg>`'s viewBox, so a nested group's own viewBox cannot be read as the page box."""
    start = svg_text.find("<svg")
    if start < 0:
        return None
    end = svg_text.find(">", start)
    if end < 0:
        return None
    match = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)"', svg_text[start:end])
    if not match:
        return None
    origin_x, origin_y, width, height = (float(value) for value in match.groups())
    return (origin_x, origin_y, width, height) if width > 0 and height > 0 else None


#: Affine transform as (a, b, c, d, e, f): x' = a*x + c*y + e, y' = b*x + d*y + f.
IDENTITY_TRANSFORM = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_NUMBER_RE = re.compile(r"[-+]?(?:\d+\.\d+|\d+\.?|\.\d+)(?:[eE][-+]?\d+)?")
_ATTR_RE = re.compile(r'([A-Za-z][\w-]*)\s*=\s*"([^"]*)"')
_TAG_RE = re.compile(r"<(/?)([A-Za-z][\w-]*)([^>]*)>")
_PATH_COMMAND_RE = re.compile(r"([A-Za-z])([^A-Za-z]*)")


def _compose(first: tuple[float, ...], second: tuple[float, ...]) -> tuple[float, ...]:
    """Affine matrix product ``first then second`` in SVG's (a,b,c,d,e,f) form."""
    a1, b1, c1, d1, e1, f1 = first
    a2, b2, c2, d2, e2, f2 = second
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _transform_y(transform: tuple[float, ...], x: float, y: float) -> float:
    _a, b, _c, d, _e, f = transform
    return b * x + d * y + f


def _apply_transform(raw: str, parent: tuple[float, ...]) -> tuple[float, ...]:
    current = parent
    for name, arguments in re.findall(r"([A-Za-z]+)\s*\(([^)]*)\)", raw or ""):
        numbers = [float(value) for value in _NUMBER_RE.findall(arguments)]
        if name == "translate":
            dx = numbers[0] if numbers else 0.0
            dy = numbers[1] if len(numbers) > 1 else 0.0
            current = _compose(current, (1.0, 0.0, 0.0, 1.0, dx, dy))
        elif name == "scale":
            sx = numbers[0] if numbers else 1.0
            sy = numbers[1] if len(numbers) > 1 else sx
            current = _compose(current, (sx, 0.0, 0.0, sy, 0.0, 0.0))
        elif name == "rotate" and numbers:
            radians = math.radians(numbers[0])
            cosine, sine = math.cos(radians), math.sin(radians)
            current = _compose(current, (cosine, sine, -sine, cosine, 0.0, 0.0))
        elif name == "matrix" and len(numbers) == 6:
            current = _compose(current, tuple(numbers))
    return current


def _path_points(d: str) -> list[tuple[float, float]]:
    """Absolute (x, y) waypoints of a path, control points included — enough for a y-extent."""
    points: list[tuple[float, float]] = []
    x = y = 0.0
    start_x = start_y = 0.0
    for command, arguments in _PATH_COMMAND_RE.findall(d or ""):
        numbers = [float(value) for value in _NUMBER_RE.findall(arguments)]
        letter = command.upper()
        relative = command.islower()
        index = 0
        while index < len(numbers):
            offset_x, offset_y = (x, y) if relative else (0.0, 0.0)
            if letter in ("M", "L") and index + 1 < len(numbers):
                x, y = numbers[index] + offset_x, numbers[index + 1] + offset_y
                if letter == "M":
                    start_x, start_y = x, y
                points.append((x, y))
                index += 2
            elif letter == "H" and index < len(numbers):
                x = numbers[index] + offset_x
                points.append((x, y))
                index += 1
            elif letter == "V" and index < len(numbers):
                y = numbers[index] + offset_y
                points.append((x, y))
                index += 1
            elif letter in ("C", "S", "Q") and index + 3 < len(numbers):
                count = 6 if letter == "C" else 4
                if index + count > len(numbers):
                    break
                for step in range(0, count - 2, 2):
                    points.append((numbers[index + step] + offset_x, numbers[index + step + 1] + offset_y))
                x, y = numbers[index + count - 2] + offset_x, numbers[index + count - 1] + offset_y
                points.append((x, y))
                index += count
            elif letter == "T" and index + 1 < len(numbers):
                x, y = numbers[index] + offset_x, numbers[index + 1] + offset_y
                points.append((x, y))
                index += 2
            elif letter == "A" and index + 6 < len(numbers):
                x, y = numbers[index + 5] + offset_x, numbers[index + 6] + offset_y
                points.append((x, y))
                index += 7
            elif letter == "Z":
                x, y = start_x, start_y
                break
            else:
                break
    return points


def _attribute_number(attributes: dict[str, str], name: str, default: float = 0.0) -> float:
    match = _NUMBER_RE.search(attributes.get(name, ""))
    return float(match.group(0)) if match else default


def _transform_x(transform: tuple[float, ...], x: float, y: float) -> float:
    a, _b, c, _d, e, _f = transform
    return a * x + c * y + e


#: A `font-size: 16` declaration inside a `style` attribute. The scan used to take the *first number in the
#: style*, which is often something else entirely (`dy`, `stroke-width`), and that is how a 16 px label ended
#: up priced as a 1.1-unit box.
_STYLE_FONT_RE = re.compile(r"font-size\s*:\s*([-+]?(?:\d+\.\d+|\d+\.?|\.\d+))")
#: The text drawn under an opening `<text>`/`<tspan>` tag, used only to estimate how far a label reaches in x.
_TEXT_BODY_RE = re.compile(r"[^<]*")
#: Rough glyph advance as a fraction of the font size — enough to stop an X-trim clipping a long edge label.
_GLYPH_WIDTH_RATIO = 0.6


def _resolve_length(raw: str, font_size: float) -> float | None:
    """An SVG length in user units: `em`/`ex` are multiples of the font size they apply to.

    The shipped reader took the leading number of any length string, so `dy="1.1em"` on a 16 px label read as
    1.1 user units — a label row about one pixel tall, invisible to a band cut landing inside it.
    """
    value = (raw or "").strip()
    if not value:
        return None
    match = _NUMBER_RE.search(value)
    if not match:
        return None
    number = float(match.group(0))
    unit = value[match.end() :].strip().lower()
    if unit in ("", "px", "userunit", "userunits"):
        return number
    if unit == "em":
        return number * font_size
    if unit == "ex":
        # No font metric here; CSS x-height is roughly half the em.
        return number * font_size * 0.5
    if unit == "pt":
        return number * 96.0 / 72.0
    # `%` needs the axis' viewport, which the caller knows and this helper does not; treating it as user
    # units matches the shipped behaviour, and measurement found 0 of 38 stored and 12 re-rendered SVGs
    # putting a `%` on any shape dimension, so nothing in the corpus depends on it.
    return number


def _effective_font_size(attributes: dict[str, str], parent: float | None) -> float:
    """Effective font size: own attribute, own `style`, the enclosing `<text>`, else the shipped default."""
    size = _resolve_length(attributes.get("font-size", ""), 14.0)
    if size is not None:
        return size
    match = _STYLE_FONT_RE.search(attributes.get("style", ""))
    if match:
        return float(match.group(1))
    if parent:
        return parent
    return 14.0


@dataclass(frozen=True)
class ElementBox:
    """One drawn element as the banding scan sees it.

    `kind` is `"shape"` for nodes and strokes, `"label"` for one drawn row of text, and `"label-block"` for
    the whole of a wrapped label. A band cut that lands between two `"label"` rows of the same block crosses
    no row box but still splits the label in half on the page — the block box is what makes that cost
    something (D1c). `ident` is what QA quotes back to a reviewer.
    """

    y_min: float
    y_max: float
    x_min: float
    x_max: float
    weight: int
    ident: str
    kind: str = "shape"


def element_boxes(svg_text: str) -> list[ElementBox]:
    """Every drawn element's box in viewBox coordinates, with the text branch reading lengths as lengths.

    Weight 3 for filled node boxes and text labels — the things a band cut must not slice — and 1 for
    connector strokes, which are acceptable to cross. The tag stream is scanned with a regex and a
    transform stack rather than an XML DOM: Mermaid output is well-formed enough for this, and it keeps
    untrusted model output out of a full parser.
    """
    boxes: list[ElementBox] = []
    stack: list[tuple[float, ...]] = [IDENTITY_TRANSFORM]
    # Per open `<text>`: the rows drawn so far (y top/bottom pairs) and the current baseline cursor, which a
    # wrapped label advances with `dy` rather than an absolute `y`.
    text_rows: list[list[tuple[float, float, float, float]]] = []
    text_cursor: list[float] = []
    text_size: list[float] = []
    text_ident: list[str] = []
    ordinals: dict[str, int] = {}

    for match in _TAG_RE.finditer(svg_text):
        closing, tag, raw_attributes = match.group(1), match.group(2), match.group(3)
        attributes = dict(_ATTR_RE.findall(raw_attributes))

        if tag == "g":
            if closing:
                if len(stack) > 1:
                    stack.pop()
            elif not raw_attributes.rstrip().endswith("/"):
                stack.append(_apply_transform(attributes.get("transform", ""), stack[-1]))
            continue

        if closing:
            if tag == "text" and text_rows:
                if len(text_rows[-1]) >= 2:
                    top = min(row[0] for row in text_rows[-1])
                    bottom = max(row[1] for row in text_rows[-1])
                    boxes.append(
                        ElementBox(
                            y_min=top,
                            y_max=bottom,
                            x_min=min(row[2] for row in text_rows[-1] if len(row) > 2),
                            x_max=max(row[3] for row in text_rows[-1] if len(row) > 2),
                            weight=3,
                            ident=f"{text_ident[-1]}#block",
                            kind="label-block",
                        )
                    )
                text_rows.pop()
                text_cursor.pop()
                text_size.pop()
                text_ident.pop()
            continue

        transform = stack[-1]
        ident = attributes.get("id") or ""
        if not ident:
            key = attributes.get("class") or tag
            ordinals[key] = ordinals.get(key, 0) + 1
            ident = f"{key}#{ordinals[key]}"

        if tag == "text" or tag == "tspan":
            size = _effective_font_size(attributes, text_size[-1] if text_size else None)
            absolute = _resolve_length(attributes.get("y", ""), size)
            delta = _resolve_length(attributes.get("dy", ""), size) or 0.0
            if tag == "text":
                # `dy` on a `<text>` offsets its first line; Mermaid sequence labels carry `dy="1em"` with
                # `dominant-baseline="middle"`, so ignoring it parks the box a whole em above the ink.
                absolute_base = absolute if absolute is not None else 0.0
                baseline = absolute_base + delta
                text_rows.append([])
                text_cursor.append(baseline)
                text_size.append(size)
                text_ident.append(ident)
            else:
                if not text_rows:
                    continue
                baseline = absolute if absolute is not None else text_cursor[-1] + delta
                if absolute is not None or delta:
                    text_cursor[-1] = baseline
                else:
                    # A `<tspan>` with no vertical move continues the row already open.
                    if text_rows[-1]:
                        baseline = text_cursor[-1]
            size = size or 14.0
            origin_x = _resolve_length(attributes.get("x", ""), size) or 0.0
            body = _TEXT_BODY_RE.match(svg_text, match.end())
            reach = len(body.group(0)) if body else 0
            left = _transform_x(transform, origin_x, text_cursor[-1])
            right = _transform_x(transform, origin_x + _GLYPH_WIDTH_RATIO * size * reach, text_cursor[-1])
            top = _transform_y(transform, 0.0, text_cursor[-1] - size)
            bottom = _transform_y(transform, 0.0, text_cursor[-1])
            if text_rows and (tag == "text" or absolute is not None or delta):
                text_rows[-1].append((min(top, bottom), max(top, bottom), min(left, right), max(left, right)))
                boxes.append(
                    ElementBox(
                        y_min=min(top, bottom),
                        y_max=max(top, bottom),
                        x_min=min(left, right),
                        x_max=max(left, right),
                        weight=3,
                        ident=ident,
                        kind="label",
                    )
                )
            continue

        ys: list[float] = []
        xs: list[float] = []
        weight = 1

        if tag == "rect":
            left, top = _attribute_number(attributes, "x"), _attribute_number(attributes, "y")
            right = left + _attribute_number(attributes, "width")
            bottom_edge = top + _attribute_number(attributes, "height")
            xs = [_transform_x(transform, left, top), _transform_x(transform, right, bottom_edge)]
            ys = [_transform_y(transform, left, top), _transform_y(transform, right, bottom_edge)]
            weight = 3
        elif tag in ("circle", "ellipse"):
            centre_x, centre_y = _attribute_number(attributes, "cx"), _attribute_number(attributes, "cy")
            radius = (
                _attribute_number(attributes, "r")
                or _attribute_number(attributes, "ry")
                or _attribute_number(attributes, "rx")
            )
            xs = [
                _transform_x(transform, centre_x - radius, centre_y),
                _transform_x(transform, centre_x + radius, centre_y),
            ]
            ys = [
                _transform_y(transform, centre_x, centre_y - radius),
                _transform_y(transform, centre_x, centre_y + radius),
            ]
            weight = 3
        elif tag == "line":
            x1, y1 = _attribute_number(attributes, "x1"), _attribute_number(attributes, "y1")
            x2, y2 = _attribute_number(attributes, "x2"), _attribute_number(attributes, "y2")
            xs = [_transform_x(transform, x1, y1), _transform_x(transform, x2, y2)]
            ys = [_transform_y(transform, x1, y1), _transform_y(transform, x2, y2)]
        elif tag in ("polygon", "polyline"):
            numbers = [float(value) for value in _NUMBER_RE.findall(attributes.get("points", ""))]
            xs = [_transform_x(transform, numbers[i], numbers[i + 1]) for i in range(0, len(numbers) - 1, 2)]
            ys = [_transform_y(transform, numbers[i], numbers[i + 1]) for i in range(0, len(numbers) - 1, 2)]
            weight = 3 if tag == "polygon" else 1
        elif tag == "path":
            raw = attributes.get("d", "")
            points = _path_points(raw)
            xs = [_transform_x(transform, px, py) for px, py in points]
            ys = [_transform_y(transform, px, py) for px, py in points]
            weight = 3 if "z" in raw.lower() else 1

        if ys and xs:
            boxes.append(
                ElementBox(
                    y_min=min(ys),
                    y_max=max(ys),
                    x_min=min(xs),
                    x_max=max(xs),
                    weight=weight,
                    ident=ident,
                )
            )
    return boxes


def _shape_bboxes(svg_text: str) -> list[tuple[float, float, int]]:
    """The scan's (y_min, y_max, weight) projection — kept because the profile and the tests speak it."""
    return [(box.y_min, box.y_max, box.weight) for box in element_boxes(svg_text)]


def _ink_profile(svg_text: str, rows: int) -> list[int]:
    """Ink weight per scan row, straight from the SVG geometry.

    The earlier version rasterised through ``renderPM``, which needs ``rlPyCairo`` — not a dependency
    here — so in practice it returned an empty list and every cut landed on its nominal row, defeating
    the point of snapping. Geometry has no dependencies and is exact for the shapes Mermaid emits.
    """
    box = _svg_viewbox(svg_text)
    if not box or rows <= 0:
        return []
    _origin_x, origin_y, _width, height = box
    profile = [0] * rows

    def row_of(value: float) -> int:
        return max(0, min(rows - 1, int((value - origin_y) / height * rows)))

    for y_min, y_max, weight in _shape_bboxes(svg_text):
        for row in range(row_of(min(y_min, y_max)), row_of(max(y_min, y_max)) + 1):
            profile[row] += weight
    return profile


def _crop_svg(svg_text: str, y0: float, y1: float) -> str:
    """A horizontal band of an SVG, still vector (labels stay selectable text in the PDF).

    The root element's viewBox *and* its width/height are both rewritten: Typst derives the aspect ratio from
    the viewBox, but a stale height attribute would make the band render at the whole diagram's proportions.
    `y0`/`y1` are rows measured from the top of the box, so they are offset by the viewBox origin here — a
    sequenceDiagram's `-10` origin was dropped, which shifted the band and skipped it entirely for the old
    `[0-9.]+` patterns (CR-02).
    """
    box = _root_viewbox(svg_text)
    if not box:
        return svg_text
    origin_x, origin_y, width, _height = box
    band_height = y1 - y0
    if band_height <= 0:
        return svg_text
    top = origin_y + y0
    replaced = re.sub(
        r'viewBox="[-\d.]+ [-\d.]+ [-\d.]+ [-\d.]+"',
        lambda _m: f'viewBox="{origin_x} {top} {width} {band_height}"',
        svg_text,
        count=1,
    )
    # Explicit `width`/`height` on the root, and no `max-width` style: mmdc writes `width="100%"`, a stale
    # `max-width` and no height at all, which is what squashed a 648 x 2583 flowchart to ~175 px in HTML.
    return normalize_svg_root(replaced)


@dataclass
class DiagramFigure:
    title: str
    files: list[Path]
    widths: list[float]
    captions: list[str]
    # SVG y-coordinates where a banded diagram was sliced. QA uses these to prove the cut landed in
    # whitespace rather than through a node box.
    cuts: list[float] = field(default_factory=list)
    # The exact SVG these cuts were computed from. Matching a figure back to its source by title is
    # unsafe — two diagrams can share a title — so the figure carries its own source.
    source_svg: str = ""


#: Half-width, in profile rows, of the slice QA inspects at a band cut. The picker optimises this same
#: window, so what it chooses and what QA reports are the same number.
CUT_WINDOW_SPAN = 2


def _window_weight(profile: list[int], row: int, span: int = CUT_WINDOW_SPAN) -> int:
    """Worst ink weight in the `span` rows straddling `row` — exactly what QA measures at a cut."""
    return max(profile[max(0, row - span) : min(len(profile), row + span + 1)] or [0])


def cut_ink(svg: str, cut_rows: list[float], rows: int = 4) -> int:
    """Worst ink weight crossing each cut, summed over `rows` scan rows straddling it.

    Units are the geometry profile's weights: 1 for a connector stroke, 3 for a node box or a text label.
    A good cut lands in a gap, so the number should be low; 6 or more means the slice went through a box
    or a label.
    """
    if not cut_rows:
        return 0
    size = svg_native_size(svg)
    if not size:
        return 0
    height = size[1]
    profile = _ink_profile(svg, rows=min(1200, int(height)))
    if not profile:
        return 0
    scale = len(profile) / height
    worst = 0
    for cut in cut_rows:
        centre = int(cut * scale)
        window = profile[max(0, centre - rows // 2) : centre + rows // 2 + 1]
        if window:
            worst = max(worst, max(window))
    return worst


def prepare_diagrams(diagrams: list[dict[str, Any]], directory: Path) -> list[DiagramFigure]:
    """Write each Mermaid diagram to disk, banding anything taller than one page.

    Band cuts are snapped to the quietest row inside a search window above the cut, so a band boundary
    lands in whitespace rather than slicing a node box in half.
    """
    figures: list[DiagramFigure] = []
    for position, diagram in enumerate(diagrams, start=1):
        svg = (diagram.get("svg") or "").strip()
        if not svg:
            continue
        size = svg_native_size(svg)
        path = directory / f"process_diagram_{position}.svg"
        title = diagram.get("title") or f"Process diagram {position}"
        # A previous run may have banded this diagram into several files. Typst only compiles the paths this
        # pass returns, but the deliverable folder is not cleaned between runs, and QA/README point a reviewer
        # at whatever SVGs are sitting there — so stale bands are removed here, not left behind (a nit).
        for stale in directory.glob(f"process_diagram_{position}_band_*.svg"):
            stale.unlink(missing_ok=True)
        if not size:
            path.write_text(svg, encoding="utf-8")
            figures.append(DiagramFigure(title=title, files=[path], widths=[100.0], captions=[title], source_svg=svg))
            continue
        width, height = size
        # Figures are laid out at full content width; a diagram taller than the page box gets banded so that
        # each band fits on one page, instead of being shrunk until its labels are unreadable.
        scale = CONTENT_WIDTH_PT / width
        if height * scale <= MAX_DIAGRAM_HEIGHT_PT:
            path.write_text(svg, encoding="utf-8")
            figures.append(DiagramFigure(title=title, files=[path], widths=[100.0], captions=[title], source_svg=svg))
            continue

        bands = max(2, math.ceil((height * scale) / MAX_DIAGRAM_HEIGHT_PT))
        band_height = height / bands
        profile = _ink_profile(svg, rows=min(1200, int(height)))
        profile_rows = len(profile)
        cut_rows: list[float] = [0.0]
        for band in range(1, bands):
            nominal = band * band_height
            # Snap the cut to the quietest row inside a half-band window on either side of the nominal
            # break, so it lands in a gap between node boxes rather than slicing one in half.
            if profile:
                window = max(1, int(band_height / 2 * profile_rows / height))
                centre = max(0, min(profile_rows - 1, int(nominal / height * profile_rows)))
                lower = max(int(cut_rows[-1] / height * profile_rows) + 1, centre - window)
                upper = min(int((band + 1) * band_height / height * profile_rows) - 1, centre + window)
                if lower <= upper:
                    # Minimise the window QA will actually score, not the single row: a cut one row away
                    # from a node box is still a cut through that box.
                    best = min(
                        range(lower, upper + 1), key=lambda row: (_window_weight(profile, row), abs(row - centre))
                    )
                    nominal = best * height / profile_rows
            cut_rows.append(max(cut_rows[-1] + 1.0, min(float(height), nominal)))
        cut_rows.append(float(height))

        files: list[Path] = []
        widths: list[float] = []
        for band_index in range(len(cut_rows) - 1):
            band_path = directory / f"process_diagram_{position}_band_{band_index + 1}.svg"
            band_path.write_text(_crop_svg(svg, cut_rows[band_index], cut_rows[band_index + 1]), encoding="utf-8")
            files.append(band_path)
            rendered_height = (cut_rows[band_index + 1] - cut_rows[band_index]) * scale
            widths.append(min(100.0, MAX_DIAGRAM_HEIGHT_PT / rendered_height * 100.0 if rendered_height else 100.0))
        figures.append(
            DiagramFigure(
                title=title,
                files=files,
                widths=widths,
                captions=[f"{title} (part {band_index + 1} of {len(files)})" for band_index in range(len(files))],
                cuts=cut_rows[1:-1],
                source_svg=svg,
            )
        )
    return figures


def figures_to_typst(figures: list[DiagramFigure], *, with_heading: bool = True) -> str:
    if not figures:
        return ""
    blocks: list[str] = ["#pagebreak()", "== Process Diagrams", ""] if with_heading else [""]
    for figure in figures:
        for band_file, caption, width in zip(figure.files, figure.captions, figure.widths, strict=True):
            blocks.append(f'#figure(image("{band_file.name}", width: {width:.1f}%), caption: [{_escape(caption)}])')
        blocks.append("")
    return "\n".join(blocks)


#: The document's own diagram subsection (§ "Process Diagram"), used to anchor the figures in place.
_PROCESS_DIAGRAM_HEADING_RE = re.compile(r"^={1,4}\s+.*process diagram", re.I)


def place_figures(body: str, figure_blocks: str) -> str | None:
    """Insert the figures after the Process Diagram heading, or return None if the document has none.

    The *last* matching heading wins: the section (§ "…Process Flow and Process Diagram") comes before its
    own subsection (§ "…Process Diagram"), and the figures belong under the subsection.
    """
    if not figure_blocks.strip():
        return body
    lines = body.split("\n")
    for index in range(len(lines) - 1, -1, -1):
        if _PROCESS_DIAGRAM_HEADING_RE.match(lines[index]):
            lines.insert(index + 1, "\n" + figure_blocks)
            return "\n".join(lines)
    return None


# ---------------------------------------------------------------- render


#: Rows the cover template already prints from its own #let bindings; a cover list must not repeat them.
_TEMPLATE_COVER_LABELS = {"Version", "Date", "Status"}


def cover_rows_typst(cover: list[tuple[str, str]] | None) -> str:
    """Extra cover rows (Author, Sponsor, Related Area, …) as Typst `info-row` calls."""
    if not cover:
        return '  info-row("Generated by", "BA agent — LangChain implementation")'
    return "\n".join(
        f'  info-row("{_typst_string(label)}", "{_typst_string(value)}")'
        for label, value in cover
        if label not in _TEMPLATE_COVER_LABELS
    )


def build_typst_source(
    title: str,
    version: str,
    date: str,
    status: str,
    body: str,
    cover: list[tuple[str, str]] | None = None,
) -> str:
    return (
        _TEMPLATE.replace("__TITLE__", _typst_string(title))
        .replace("__VERSION__", _typst_string(version))
        .replace("__DATE__", _typst_string(date))
        .replace("__STATUS__", _typst_string(status))
        .replace("__COVER_ROWS__", cover_rows_typst(cover))
        .replace("__BODY__", body)
    )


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
) -> dict[str, Any]:
    """Typeset the spec with Typst. Returns ``{"ok": bool, "engine": str, "error": str | None}``."""
    binary = find_typst()
    if not binary:
        return {"ok": False, "engine": "typst", "error": "typst binary not found"}

    if working_dir is None:
        raise ValueError("render_pdf requires a working_dir; band SVGs must not be written to the caller's cwd")
    directory = working_dir
    directory.mkdir(parents=True, exist_ok=True)
    figures = prepare_diagrams(diagrams or [], directory)

    from datetime import date as _date

    body = markdown_to_typst(spec_markdown)
    if figures:
        anchored = place_figures(body, figures_to_typst(figures, with_heading=False))
        body = anchored if anchored is not None else body.rstrip() + "\n\n" + figures_to_typst(figures)
    source = build_typst_source(title, version, date or _date.today().isoformat(), status, body, cover)
    typst_path = directory / "functional_specification.typ"
    typst_path.write_text(source, encoding="utf-8")

    command = [binary, "compile", str(typst_path), str(pdf_path)]
    font_dir = bundled_font_dir()
    if font_dir:
        # `--font-path` belongs to the `compile` subcommand, not to the `typst` root: inserting it at index 1
        # made Typst 0.15 reject the whole call ("unexpected argument '--font-path'"), which is why the bundled
        # Inter fonts never took effect and the PDF fell back to Libertinus Serif (CR-10).
        command.insert(2, f"--font-path={font_dir}")
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
    except Exception as exc:  # noqa: BLE001 - a render failure must not fail the deliverable
        return {"ok": False, "engine": "typst", "error": f"{type(exc).__name__}: {exc}"}
    if result.returncode != 0 or not pdf_path.exists():
        return {
            "ok": False,
            "engine": "typst",
            "error": (result.stderr or result.stdout or "typst failed").strip()[:400],
        }
    return {
        "ok": True,
        "engine": "typst",
        "error": None,
        "pages": pdf_pages(pdf_path),
        "bytes": pdf_path.stat().st_size,
    }


def pdf_pages(pdf_path: Path) -> int:
    try:
        from pypdf import PdfReader

        return len(PdfReader(str(pdf_path)).pages)
    except Exception:  # noqa: BLE001 - QA is optional
        return 0
