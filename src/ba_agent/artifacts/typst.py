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
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..i18n import COVER_HEADER_LABELS, COVER_LABELS, RENDERER_STRINGS, Language
from ..sanitize import ensure_table_separators, strip_title_block
from ..spec import is_swimlane_disclosure_row
from ..svg_checks import effective_min_font_pt, normalize_svg_root

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# A4 content box with the template margins below (2.2cm sides, 2.4cm top/bottom).
CONTENT_WIDTH_PT = 469.0
CONTENT_HEIGHT_PT = 706.0
#: A4 height and the template's top/bottom margin (the 2.4cm line in _TEMPLATE) in pt. The QA
#: geometry lane derives its content box from these — one test pins the constants to the template.
PAGE_HEIGHT_PT = 841.89
TOP_MARGIN_PT = 68.0  # 2.4cm; reportlab_pdf.py mirrors the same 24/22mm margins
DIAGRAM_CAP_PT = 42.0  # room for the figure caption
MAX_DIAGRAM_HEIGHT_PT = CONTENT_HEIGHT_PT - DIAGRAM_CAP_PT

#: A banded figure pays for its page-continuation lines out of the drawing budget, not out of the page: the
#: "From Page" / "Continues on Page" lines are set in the text flow above and below the image, so the band
#: itself must fit the smaller box (D6). Measured: 28 pt covers both lines at the shipped body size.
ANNOTATION_PT = 28.0
SPLIT_FIGURE_CAP_PT = MAX_DIAGRAM_HEIGHT_PT - ANNOTATION_PT
GLYPH_ADVANCE_PT = 6.5
CELL_PAD_PT = 10.0

#: SVG user units of breathing space between a band's drawn extent and its crop box. A
#: breathing-space constant, not a measurement: 8 units on a ~1000-unit diagram is under a
#: point of printed page width, enough that a stroke or a node border is not the edge.
BAND_PAD_USER = 8.0

#: How many bands the packer may add to the page-box minimum to buy a cut that crosses no
#: node or label. Measured: one extra band clears every crossing on the tall fixture.
MAX_EXTRA_BANDS = 2

#: A band may be no shorter than this fraction of the nominal band height. Without it, a
#: picker optimising cleanliness can buy a clean cut with a sliver band.
MIN_BAND_FRACTION = 0.6

#: Multiplier on the cut-cost term for ink. It dwarfs the band-height deviation term (at most
#: `rows/bands` units) on purpose: a cut through a node is a defect, an uneven band is only untidy.
CUT_CLEANNESS_WEIGHT = 100_000

#: A band is never drawn smaller than this fraction of the size its untrimmed span would
#: have been drawn at: shrinking past it turns a 14 px label into an 9 px one. Q1 of
#: docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md asks whether this
#: should become a font-size rule instead; it does not gate the fit arithmetic here.
MIN_PAGE_SHRINK = 0.65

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
      align(right, text(doc-version + "  ·  " + doc-date + "   ·   __PAGE_WORD__ " + counter(page).display() + " __OF_WORD__ " + str(counter(page).final().first()), size: 8.5pt, fill: faint))
    }
  },
)
#set text(size: 10pt, lang: "__LANG__", font: ("Inter", "Segoe UI"))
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
  text("__KICKER__", size: 12pt, weight: "semibold", fill: accent)
  v(0.6cm)
  set text(hyphenate: false)
  text(doc-title, size: 24pt, weight: "bold")
  v(0.8cm)
  block(width: 6cm, height: 2.5pt, fill: accent)
  v(1.4cm)
  info-row("__VERSION_LABEL__", doc-version)
  info-row("__DATE_LABEL__", doc-date)
  info-row("__STATUS_LABEL__", doc-status)
__COVER_ROWS__
})

#pagebreak()

// ---------- linked contents ----------
#outline(title: [__OUTLINE_TITLE__], depth: 3, indent: 0.6em)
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
_SEP_ROW_RE = re.compile(r"^\s*\|[\s:|-]*-[\s:|-]*\|\s*$")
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


#: One text line inside a cell, at the template's 10pt/0.85em leading, with slack. Measured on
#: shipped PDFs: multi-line cells run at a 13.4pt pitch; 14.0 over-estimates by design.
_CELL_LINE_PT = 14.0
#: A table row taller than one page cannot be kept whole by breakable cells — Typst must split it —
#: so the emitter reflows it into consecutive rows instead (harden-table-pagination 2.1). The
#: budget is the content box MINUS the row a continued table repeats on every page (a header band
#: measured up to ~56pt) minus cell padding: 45 lines x 13.4 = 603pt inside the 630pt left over
#: (706 - 56 - 20), i.e. 27pt of headroom.
#: (49 - the plain box height - put rows back over the floor on the control stores.)
_MAX_HEADER_BAND_PT = 56.0
_MAX_ROW_LINES = int((CONTENT_HEIGHT_PT - 2 * CELL_PAD_PT - _MAX_HEADER_BAND_PT) / _CELL_LINE_PT)  # 45


#: Characters that occupy one em of width but count as one char in `len` (CJK, fullwidth marks).
_WIDE_CHARS = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
#: Markup the emitter strips before typesetting: the VISIBLE length is what wraps, not the source.
_MARKUP_CHARS = re.compile(r"\*\*|\*|`|\[|\]\((?:[^)]*)\)")
#: Goldfish #27 F2: the plain advance-width estimate under-counts wrapped lines by up to 1.3x on
#: real cells (word-wrap raggedness); the budget must over-estimate so no row escapes reflow.
_WRAP_SLACK = 1.3


def _visible_len(segment: str) -> int:
    """Rendered character count of a source segment (markup stripped, CJK counted as 2 columns)."""
    stripped = _MARKUP_CHARS.sub("", segment)
    return len(stripped) + len(_WIDE_CHARS.findall(stripped))


def _cell_lines(cell: str, width_pct: float) -> int:
    """Estimated rendered lines for one cell in a column this wide (over-estimates on purpose)."""
    inner = max(40.0, CONTENT_WIDTH_PT * width_pct / 100.0 - 2 * 6.0)  # inset x: 6pt each side
    total = 0
    for segment in (cell or "").split("\n"):
        if not segment.strip():
            continue
        needed = -(-int(_visible_len(segment) * GLYPH_ADVANCE_PT * _WRAP_SLACK) // int(inner))
        total += max(1, needed)
    return total


def _split_cell(cell: str, k: int) -> list[str]:
    """Cut one cell into k pieces at word boundaries, never inside emphasis or code spans.

    A split inside `**...**` or a backtick span would print literal markup in the PDF
    (goldfish #27 F6); boundaries are moved to the next word outside any span. If too few clean
    boundaries exist, fewer pieces are returned - a slightly over-tall row beats corrupt text,
    and the QA footer-overflow tripwire reports whatever still escapes.
    """
    words = (cell or "").split()
    if not words:
        return [""] * k
    inside = False
    safe: list[int] = []  # word indices at which a boundary is allowed (span-closed, not CJK-joined)
    for index, word in enumerate(words):
        if not inside and index > 0:
            safe.append(index)
        inside = inside ^ (word.count("**") % 2 == 1)
        inside = inside ^ (word.count("`") % 2 == 1)
        # single-* italics and _underline_ (goldfish #28 residual): an opening marker blocks the
        # boundary before the span closes; a closing marker re-opens safe boundaries after it.
        for unit in ("*", "_"):
            bare = word.replace("**", "")
            if len(bare) > 1:
                if bare.startswith(unit):
                    inside = True
                if bare.endswith(unit):
                    inside = False
    if not safe:
        return [cell]
    per = max(1, len(words) // k)
    cuts: list[int] = []
    target = per
    for boundary in safe:
        if len(cuts) >= k - 1:
            break
        if boundary >= target:
            cuts.append(boundary)
            target += per
    pieces = [" ".join(words[start:end]).strip() for start, end in zip([0, *cuts], [*cuts, len(words)], strict=True)]
    return [piece for piece in pieces if piece]


def _reflow_tall_rows(rows: list[list[str]], widths: Sequence[float]) -> list[list[str]]:
    """Rows taller than one page become consecutive rows that each fit (2.1).

    A register row whose cell text runs past a page is what cuts mid-cell across a break today;
    split at word boundaries and repeat the leading (id-bearing) cell, the row stays readable on
    each page and Typst can keep every piece whole.
    """
    out: list[list[str]] = []
    for row in rows:
        lines = [_cell_lines(cell, w) for cell, w in zip(row, widths, strict=True)]
        if not lines or max(lines) <= _MAX_ROW_LINES:
            out.append(row)
            continue
        k = -(-max(lines) // _MAX_ROW_LINES)
        if _cell_lines(row[0], widths[0]) > _MAX_ROW_LINES:
            # F7: when the id column is itself the over-tall cell, repeating it would duplicate
            # the overflow onto every piece; split every column instead (no id repetition).
            parts = [_split_cell(cell, k) for cell in row]
            longest = max(len(part) for part in parts)
            parts = [part + [""] * (longest - len(part)) for part in parts]
            out.extend(list(part) for part in zip(*parts, strict=True))
            continue
        pieces = []
        for index, cell in enumerate(row):
            if index == 0:
                pieces.append([cell] * k)  # the id column travels with every piece
            elif _cell_lines(cell, widths[index]) > _MAX_ROW_LINES:
                pieces.append(_split_cell(cell, k))
            else:
                pieces.append([cell] + [""] * (k - 1))
        longest = max(len(part) for part in pieces)
        pieces = [part + [""] * (longest - len(part)) for part in pieces]
        for piece in range(longest):
            out.append([part[piece] for part in pieces])
    return out


def _table_to_typst(lines: list[str]) -> list[str]:
    header = _cells(lines[0])
    rows = [_cells(line) for line in lines[2:]]
    # A ragged row shifts every later cell into the wrong column, and `zip(*rows)` silently drops the
    # overflow instead of widening the table (CR-10).
    rows = [row[: len(header)] + [""] * max(0, len(header) - len(row)) for row in rows]
    widths = _column_widths([header, *rows])
    # The swimlane truncation disclosure is prose about the table, not a data row: left in the grid, a
    # table long enough to split across pages strands it as an orphaned one-row fragment on the
    # continuation page (review 25). The PDF lane renders its sentence verbatim in the caption slot
    # above the grid — never a floating row, and only here: the Markdown and HTML lanes keep the row
    # byte-for-byte. The widths above were computed with the row present on purpose: its note cell is
    # one of the widest fourth-column strings, and dropping it before the width pass would narrow the
    # grid and move every page break in the document.
    caption = ""
    kept: list[list[str]] = []
    for row in rows:
        if not caption and is_swimlane_disclosure_row(row):
            caption = row[3].strip()
        else:
            kept.append(row)
    rows = _reflow_tall_rows(kept, widths)
    # `render_title()` emits a headerless `| | |` metadata table, and an all-blank header drew a solid black
    # bar across the page in both deliverables (CR-09).
    has_header = any(cell for cell in header)
    # `_…_` is Typst's own emphasis, so the sentence renders verbatim and italic. It is wrapped in a
    # STICKY block: a bare paragraph in the flow has no keep-with-next with the table that follows
    # (goldfish #26 blocker — the sentence only survived on p38 because the heading above it is
    # sticky by default; shorten the preamble once and the caption itself strands). `block(sticky:
    # true)` is Typst's only keep-with-next primitive, so the disclosure can never separate from the
    # grid's first page.
    out: list[str] = []
    if caption:
        out.append(f"#block(sticky: true)[{caption}]")
        out.append("")
    out.append("#table(")
    out.append(f"  columns: ({', '.join(f'{w}%' for w in widths)}),")
    out.append('  stroke: 0.4pt + rgb("#d0d5dd"),')
    # Typst's `/` is floating-point division, so `y / 2 * 2 == y` was true for every row `y` and painted
    # every body row grey (CR-05).
    if has_header:
        out.append('  fill: (x, y) => if y == 0 { rgb("#111827") } else if calc.even(y) { rgb("#f6f8fa") },')
    else:
        out.append('  fill: (x, y) => if calc.odd(y) { rgb("#f6f8fa") },')
    out.append("  inset: (x: 6pt, y: 5pt),")
    if has_header:
        out.append("  table.header(" + ", ".join(_header_expr(cell) for cell in header) + "),")
    # breakable: false on body cells: a row that fits on a page moves whole to the next one
    # instead of splitting mid-cell across the break (harden-table-pagination 2.1; the §10-§11
    # cut census was this exact mechanism missing). Reflow above guarantees no cell exceeds a
    # page, so Typst is never forced to break one.
    for row in rows:
        out.append("  " + ", ".join(f"table.cell({_content_expr(cell)}, breakable: false)" for cell in row) + ",")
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
            fence_lang = line.strip().lstrip("`").strip().lower()
            block: list[str] = []
            index += 1
            while index < len(lines) and not _FENCE_RE.match(lines[index]):
                block.append(lines[index])
                index += 1
            index += 1
            if fence_lang == "mermaid":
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
            if len(table) >= 2 and _SEP_ROW_RE.match(table[0]):
                # Separator-first block: the writer emitted no header (HTML lane: same fix, openspec
                # fix-deliverable-table-integrity). Prepend an EMPTY header with the separator's column
                # count so `_table_to_typst`'s CR-09 blank-header path draws a headerless grid - never
                # the raw pipes the QA lane used to see only in HTML.
                ncols = len(_cells(table[0]))
                blank = "| " + " | ".join([""] * ncols) + " |"
                out.extend(_table_to_typst([blank, *table]))
            elif len(table) >= 2 and _SEP_ROW_RE.match(table[1]):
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

#: Subtrees that are never painted at their own coordinates: arrowhead markers, styles, clips. Scanning
#: them as ink is how the old profile got phantom weight in the middle of nowhere.
_NON_RENDERING_TAGS = ("defs", "marker", "style", "clippath", "symbol", "pattern", "filter", "title", "lineargradient")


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
    # Depth inside a `<defs>`-like subtree. A marker path in `<defs>` is not painted at its own y, and
    # Mermaid puts every arrowhead there: counting them added phantom ink all over the profile.
    in_defs = 0

    for match in _TAG_RE.finditer(svg_text):
        closing, tag, raw_attributes = match.group(1), match.group(2), match.group(3)
        attributes = dict(_ATTR_RE.findall(raw_attributes))

        if tag in _NON_RENDERING_TAGS:
            if closing:
                in_defs = max(0, in_defs - 1)
            elif not raw_attributes.rstrip().endswith("/"):
                in_defs += 1
            continue
        if in_defs:
            continue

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
        # An element's own `transform` counts too: Mermaid draws every decision node as
        # `<polygon points="122,0 244,-122 …" transform="translate(-121.5, 122)">`, and reading only the group
        # transform parked the diamond 122 units above where it is painted - which is how a band cut went
        # through a node the scan believed was elsewhere.
        own_transform = attributes.get("transform", "")
        if own_transform:
            transform = _apply_transform(own_transform, transform)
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
            if right == left or bottom_edge == top:
                # A `<rect/>` with no size is a placeholder Mermaid emits inside label groups; it paints
                # nothing, and treating it as ink put weight 3 on every node origin row.
                continue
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
    """The scan's `(y_min, y_max, weight)` projection, derived from `element_boxes`.

    One scan, two views: the picker, `cut_ink` and QA's `band_cut_weight` all read this, so the row the
    picker calls clean is the row QA scores. An earlier version kept a separate legacy loop here, and the
    two disagreed about node boxes — which is how a "clean" cut sliced a decision node at
    `docs/baseline/assets/16-diagram-band-cuts/`.
    """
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
        first_row, last_row = row_of(min(y_min, y_max)), row_of(max(y_min, y_max))
        if first_row == last_row:
            # A box thinner than one scan row still covers it: the old `max(top, bottom)` scored a
            # zero-height box as if it covered every row between its own two edges.
            profile[first_row] += weight
            continue
        for row in range(first_row, last_row + 1):
            profile[row] += weight
    return profile


def _pack_band_cuts(profile: list[int], bands: int, max_band_rows: int, min_band_rows: int) -> list[int]:
    """Rows to slice at, so every band fits the page box and the worst cut is as clean as available.

    The cost per boundary is `weight*weight + weight + |band_height - nominal|`. Squaring the cleanliness
    term is what makes one cut through a node (weight 3+) cost more than two cuts through connector strokes,
    which is the ordering a reader sees. The band-height bounds stop a clean row being bought with a sliver
    band or with a band taller than the page box: the shipped picker searched only ±half a nominal band, and
    on a busy diagram that window has no clean row at all, which is how a decision diamond lost its top
    vertex at two cuts in `docs/baseline/assets/16-diagram-band-cuts/`.
    """
    rows = len(profile)
    if rows <= 0 or bands < 2 or max_band_rows < min_band_rows:
        return []
    nominal = rows / bands
    weights = [_window_weight(profile, row) for row in range(rows + 1)]
    previous: dict[int, float] = {0: 0.0}
    parents: list[dict[int, int]] = []
    for band in range(1, bands + 1):
        current: dict[int, float] = {}
        parent: dict[int, int] = {}
        last_row = rows if band == bands else band * max_band_rows
        for row in range(band * min_band_rows, min(rows, last_row) + 1):
            best_cost = float("inf")
            best_previous = -1
            for previous_row in range(max(0, row - max_band_rows), row - min_band_rows + 1):
                base = previous.get(previous_row)
                if base is None:
                    continue
                value = (
                    base
                    + CUT_CLEANNESS_WEIGHT * (weights[row] * weights[row] + weights[row])
                    + abs(row - previous_row - nominal)
                )
                if value < best_cost:
                    best_cost = value
                    best_previous = previous_row
            if best_previous >= 0:
                current[row] = best_cost
                parent[row] = best_previous
        if not current or (band == bands and rows not in current):
            return []
        previous = current
        parents.append(parent)
    row = rows
    cuts: list[int] = []
    for band in range(bands, 0, -1):
        row = parents[band - 1][row]
        if row:
            cuts.append(row)
    return sorted(cuts)


def _box_straddles(boxes: list[ElementBox], y: float) -> int:
    """How many node boxes or labels the slice at user-space `y` passes through."""
    return sum(1 for box in boxes if box.weight >= 3 and box.y_min < y < box.y_max)


def _snap_off_boxes(
    cut_rows: list[int],
    boxes: list[ElementBox],
    profile: list[int],
    rows: int,
    height: float,
    min_band_rows: int,
    max_band_rows: int,
) -> list[int]:
    """Move each slice off a node box, staying inside the band-height bounds.

    The profile quantises y to scan rows, so a row can be clean in the profile and still sit a fraction of
    a unit inside a box: measured on the `tall_flowchart` fixture, the slice at row 417 scored window 2
    while the box `basic label-container#3` ran to y=744.8, four tenths past the cut — a node border
    drawn in both bands. The snap is bounded so it cannot buy cleanliness with a sliver band.
    """
    if not rows or not cut_rows:
        return list(cut_rows)
    reach = max(4, int(rows * 0.05))
    snapped: list[int] = []
    previous = 0
    for index, row in enumerate(cut_rows):
        following = cut_rows[index + 1] if index + 1 < len(cut_rows) else rows
        # Both neighbours keep their bounds: the snap may not turn a band into a sliver or push one past the
        # page box, which is the constraint the picker just satisfied.
        low = max(previous + min_band_rows, following - max_band_rows)
        high = min(following - min_band_rows, previous + max_band_rows)
        y = row * height / rows
        if not _box_straddles(boxes, y):
            snapped.append(row)
            previous = row
            continue
        best_row: int | None = None
        best_key: tuple[int, int, int] | None = None
        for offset in range(reach + 1):
            for candidate in (row - offset, row + offset) if offset else (row,):
                if not low <= candidate <= high:
                    continue
                candidate_y = candidate * height / rows
                key = (
                    _box_straddles(boxes, candidate_y),
                    _window_weight(profile, candidate),
                    abs(candidate - row),
                )
                if best_key is None or key < best_key:
                    best_row, best_key = candidate, key
            if best_key is not None and best_key[0] == 0 and best_key[1] == 0:
                break
        chosen = best_row if best_row is not None else row
        snapped.append(chosen)
        previous = chosen
    return snapped


def _pack_bands(
    profile: list[int],
    boxes: list[ElementBox],
    base_bands: int,
    max_band_rows: int,
    profile_rows: int,
    height: float,
) -> tuple[int, list[float]]:
    """Band count and cut rows together: a cut through a node is a defect, an extra page is not.

    Measured on the committed `tall_flowchart` fixture: at its nominal 5 bands the cleanest packing still
    slices one decision node, while at 6 bands no node or label is crossed at all
    (`scratch_e2e/diagram_split/band_count_sweep.py`). So the nominal count is tried first, then up to
    `MAX_EXTRA_BANDS` more, and the first packing that leaves every weight-3 element whole wins. If none
    does, the fewest crossings wins, at the smaller band count.
    """
    best: tuple[int, int, list[int]] | None = None
    for extra in range(MAX_EXTRA_BANDS + 1):
        bands = base_bands + extra
        min_band_rows = max(1, int(MIN_BAND_FRACTION * profile_rows / bands))
        chosen = _pack_band_cuts(profile, bands, max_band_rows, min_band_rows)
        if not chosen:
            continue
        chosen = _snap_off_boxes(chosen, boxes, profile, profile_rows, height, min_band_rows, max_band_rows)
        cut_values = [row * height / profile_rows for row in chosen]
        straddlers = sum(
            1 for box in boxes if box.weight >= 3 and any(box.y_min < cut < box.y_max for cut in cut_values)
        )
        if best is None or straddlers < best[0] or (straddlers == best[0] and bands < best[1]):
            best = (straddlers, bands, chosen)
        if straddlers == 0:
            break
    if best is None:
        return base_bands, [step * height / base_bands for step in range(base_bands + 1)]
    _straddlers, bands, chosen = best
    cut_rows: list[float] = [0.0]
    for row in chosen:
        cut_rows.append(max(cut_rows[-1] + 1.0, min(float(height), row * height / profile_rows)))
    cut_rows.append(float(height))
    return bands, cut_rows


def _band_box(
    boxes: list[ElementBox],
    y0: float,
    y1: float,
    viewbox: tuple[float, float, float, float],
    *,
    first: bool,
    last: bool,
) -> tuple[float, float, float, float]:
    """The absolute (x0, top, x1, bottom) a band should be drawn from, in viewBox coordinates.

    The band is trimmed to the ink it contains and grown when the ink lies outside the declared box — the
    measured dead width was 13-28% on banded flowcharts and *negative* (-6 to -12%) on figures whose drawn
    extent exceeds their own viewBox. The last band's bottom is never trimmed: the extent pass under-reads
    the lowest box because Mermaid's `look=neo` drop shadows hang past the shape, so trimming there clips a
    border that is on the page.
    """
    origin_x, origin_y, width, _height = viewbox
    span_top, span_bottom = origin_y + y0, origin_y + y1
    inside = [box for box in boxes if box.y_max > span_top and box.y_min < span_bottom]
    if not inside:
        return origin_x, span_top, origin_x + width, span_bottom

    # Trim to the ink, and grow past the declared box when the ink sits outside it: one expression does
    # both, because an extent beyond the canvas drags its edge with it.
    x0 = min(box.x_min for box in inside) - BAND_PAD_USER
    x1 = max(box.x_max for box in inside) + BAND_PAD_USER
    extent_top = min(box.y_min for box in inside) - BAND_PAD_USER
    extent_bottom = max(box.y_max for box in inside) + BAND_PAD_USER
    top = extent_top if first else max(extent_top, span_top)
    bottom = max(extent_bottom, span_bottom) if last else min(extent_bottom, span_bottom)
    return x0, min(top, bottom - 1.0), x1, max(bottom, top + 1.0)


def _grow_to_drawn_extent(svg_text: str, boxes: list[ElementBox]) -> str:
    """Rewrite a figure's own viewBox outward when its ink sits outside it.

    Measured on a *single-page* sequence diagram: a participant box at the foot of the figure lost its
    bottom border, because the declared box was 6-12% narrower and shorter than the drawing inside it. A
    figure that fits the page box never enters the band path, so this is the only place that fix can live.
    """
    box = _root_viewbox(svg_text)
    if not box or not boxes:
        return svg_text
    origin_x, origin_y, width, height = box
    x0 = min(origin_x, min(b.x_min for b in boxes) - BAND_PAD_USER)
    y0 = min(origin_y, min(b.y_min for b in boxes) - BAND_PAD_USER)
    x1 = max(origin_x + width, max(b.x_max for b in boxes) + BAND_PAD_USER)
    y1 = max(origin_y + height, max(b.y_max for b in boxes) + BAND_PAD_USER)
    if (x0, y0, x1, y1) == (origin_x, origin_y, origin_x + width, origin_y + height):
        return svg_text
    replaced = re.sub(
        r'viewBox="[-\d.]+ [-\d.]+ [-\d.]+ [-\d.]+"',
        lambda _match: f'viewBox="{x0} {y0} {x1 - x0} {y1 - y0}"',
        svg_text,
        count=1,
    )
    return normalize_svg_root(replaced)


def _crop_svg(svg_text: str, y0: float, y1: float, x0: float, x1: float) -> str:
    """A rectangular crop of an SVG, still vector (labels stay selectable text in the PDF).

    All four edges are absolute viewBox coordinates — `_band_box` computes them from the drawn extent of the
    elements in the band's span. The root element's viewBox *and* its width/height are both rewritten: Typst
    derives the aspect ratio from the viewBox, but a stale height attribute would make the band render at the
    whole diagram's proportions. Keeping the parent's width was the old behaviour and it is what shipped
    13-28% of the column as blank space beside every band.
    """
    box = _root_viewbox(svg_text)
    if not box:
        return svg_text
    band_height = y1 - y0
    band_width = x1 - x0
    if band_height <= 0 or band_width <= 0:
        return svg_text
    replaced = re.sub(
        r'viewBox="[-\d.]+ [-\d.]+ [-\d.]+ [-\d.]+"',
        lambda _match: f'viewBox="{x0} {y0} {band_width} {band_height}"',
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
    # How the figure reached the page: sliced into bands, or drawn whole. Change B will add its own value;
    # renderers branch on this rather than on `len(files) > 1`, which a source-level split also satisfies.
    mode: str = "single"
    # 1-based position in the deliverable, so the caption and the From/Continue anchors carry a figure
    # number that survives a re-band (the same figure keeps its number across its pages).
    diagram_index: int = 0
    # The box each band was drawn from, in SVG user units (y0, y1, x0, x1). QA turns it into the box on the
    # page, which is the only way a reader can see how much of the column a band actually fills.
    band_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)
    #: Landscape figure page is allowed ONLY for wide C4 diagrams when portrait scales below 7 pt.
    landscape: bool = False


#: Half-width, in profile rows, of the slice QA inspects at a band cut. The picker optimises this same
#: window, so what it chooses and what QA reports are the same number.
CUT_WINDOW_SPAN = 2


def _window_weight(profile: list[int], row: int, span: int = CUT_WINDOW_SPAN) -> int:
    """Worst ink weight in the `span` rows straddling `row` — exactly what QA measures at a cut."""
    return max(profile[max(0, row - span) : min(len(profile), row + span + 1)] or [0])


def straddling_weight(svg: str, cut_rows: list[float]) -> int:
    """Worst weight among the elements a slice actually passes through — what the reader sees.

    Distinct from `cut_ink`, which scores the ink *near* a cut: that is the right number for ranking candidate
    rows (proximity discriminates when no row is empty) and the wrong number for a gate, because a clean cut
    that merely passes two scan rows from a wrapped label scores 3 on it and warned on bands the pixel review
    shows whole. QA gates on this one.
    """
    if not cut_rows:
        return 0
    return max(
        (box.weight for box in element_boxes(svg) for cut in cut_rows if box.y_min < cut < box.y_max),
        default=0,
    )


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
        # round(), not int(): the same cut measured 6 and 1 on either side of a row boundary, because the
        # window is only +/- 2 rows and truncation moved the centre by a whole row.
        centre = round(cut * scale)
        window = profile[max(0, centre - rows // 2) : centre + rows // 2 + 1]
        if window:
            worst = max(worst, max(window))
    return worst


def _single_caption(index: int, title: str, *, language: Language = "en") -> str:
    """`Figure 2 — Renewal handling` for a diagram that fits one page."""
    return RENDERER_STRINGS[language]["caption"].format(index=index, title=title)


def _band_caption(index: int, title: str, band: int, total: int, *, language: Language = "en") -> str:
    """The same figure number on every page of a banded diagram, with the figure's own page count.

    "page k of n" is the figure's pagination, never the document's: the document page numbers come from the
    From/Continue lines, which Typst resolves from labels (`D3`), so a caption cannot go stale when a figure
    page is pushed to another sheet.
    """
    return RENDERER_STRINGS[language]["caption_banded"].format(index=index, title=title, band=band, total=total)


#: Defensive fallback when a caller did not set a diagram title. Localised titles are the caller's
#: job (roles/diagram.py); this only keeps a titleless figure from reading English in a Spanish
#: document (design add-spanish-support §6).
_FIGURE_TITLE_FALLBACK: dict[Language, str] = {"en": "Process diagram {n}", "es": "Diagrama de proceso {n}"}


def prepare_diagrams(
    diagrams: list[dict[str, Any]], directory: Path, *, language: Language = "en"
) -> list[DiagramFigure]:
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
        title = diagram.get("title") or _FIGURE_TITLE_FALLBACK[language].format(n=position)
        # A previous run may have banded this diagram into several files. Typst only compiles the paths this
        # pass returns, but the deliverable folder is not cleaned between runs, and QA/README point a reviewer
        # at whatever SVGs are sitting there — so stale bands are removed here, not left behind (a nit).
        for stale in directory.glob(f"process_diagram_{position}_band_*.svg"):
            stale.unlink(missing_ok=True)
        if not size:
            path.write_text(svg, encoding="utf-8")
            figures.append(
                DiagramFigure(
                    title=title,
                    files=[path],
                    widths=[100.0],
                    captions=[_single_caption(position, title, language=language)],
                    source_svg=svg,
                    diagram_index=position,
                )
            )
            continue
        width, height = size
        diagram_type = str(diagram.get("diagram_type") or "")
        is_c4 = diagram_type.startswith("c4_") or (
            isinstance(diagram.get("ir"), dict) and str(diagram["ir"].get("kind") or "").startswith("c4_")
        )
        # Figures are laid out at full content width; a diagram taller than the page box gets banded so that
        # each band fits on one page, instead of being shrunk until its labels are unreadable.
        scale = CONTENT_WIDTH_PT / width
        landscape = False
        fitted_width_pct = 100.0
        if is_c4 and width > 0 and height > 0:
            eff_pt = effective_min_font_pt(svg, content_width_pt=CONTENT_WIDTH_PT, default_font_pt=12.0)
            landscape_h_cap = CONTENT_WIDTH_PT - DIAGRAM_CAP_PT
            landscape_scale = min(CONTENT_HEIGHT_PT / width, landscape_h_cap / height)
            if (eff_pt is not None and eff_pt < 7.0) and landscape_scale > scale:
                landscape = True
                fitted_width_pct = min(100.0, (width * landscape_scale) / CONTENT_HEIGHT_PT * 100.0)
        declared = _root_viewbox(svg) or (0.0, 0.0, width, height)
        if landscape or height * scale <= MAX_DIAGRAM_HEIGHT_PT:
            # A figure that fits the page box never enters the band path, so this is the only place its own
            # viewBox can be corrected when the drawing hangs outside it.
            path.write_text(_grow_to_drawn_extent(svg, element_boxes(svg)), encoding="utf-8")
            figures.append(
                DiagramFigure(
                    title=title,
                    files=[path],
                    widths=[fitted_width_pct],
                    captions=[_single_caption(position, title, language=language)],
                    source_svg=svg,
                    diagram_index=position,
                    landscape=landscape,
                )
            )
            continue

        # The band *count* is set by the page box, the annotation lines are paid for by the *fit*: a band a
        # few points too tall shrinks rather than buying another sheet (WP3 step 13, measured: charging the
        # 28 pt to the count pushed `tall_flowchart` from 5 bands to 6 and the §-fixture page from 3 to 4).
        bands = max(2, math.ceil((height * scale) / MAX_DIAGRAM_HEIGHT_PT))
        profile = _ink_profile(svg, rows=min(1200, int(height)))
        profile_rows = len(profile)
        # One scan per banded SVG: the profile chooses the cuts and this list rewrites each band's box and
        # feeds QA's per-cut record. Threading it is a decision, not an accident (D1).
        boxes = element_boxes(svg)
        if profile_rows:
            max_band_rows = max(1, int((MAX_DIAGRAM_HEIGHT_PT / scale) / height * profile_rows))
            bands, cut_rows = _pack_bands(profile, boxes, bands, max_band_rows, profile_rows, height)
        else:
            cut_rows = [band * height / bands for band in range(bands + 1)]

        files: list[Path] = []
        widths: list[float] = []
        band_boxes: list[tuple[float, float, float, float]] = []
        band_count = len(cut_rows) - 1
        for band_index in range(band_count):
            span_top, span_bottom = cut_rows[band_index], cut_rows[band_index + 1]
            x0, top, x1, bottom = _band_box(
                boxes, span_top, span_bottom, declared, first=band_index == 0, last=band_index == band_count - 1
            )
            band_path = directory / f"process_diagram_{position}_band_{band_index + 1}.svg"
            band_path.write_text(_crop_svg(svg, top, bottom, x0, x1), encoding="utf-8")
            files.append(band_path)
            band_boxes.append((top, bottom, x0, x1))
            # Drawn from the rewritten box, not the nominal span: a trimmed band is a shorter image and may
            # use more of the column, but never more than MIN_PAGE_SHRINK allows it to be upscaled to.
            drawn_at_full = (bottom - top) * CONTENT_WIDTH_PT / (x1 - x0) if x1 > x0 else 0.0
            span_at_full = (span_bottom - span_top) * CONTENT_WIDTH_PT / width if width else 0.0
            fitted_pct = min(100.0, SPLIT_FIGURE_CAP_PT / drawn_at_full * 100.0) if drawn_at_full else 100.0
            untrimmed_pct = min(100.0, SPLIT_FIGURE_CAP_PT / span_at_full * 100.0) if span_at_full else 100.0
            widths.append(max(20.0, min(fitted_pct, untrimmed_pct / MIN_PAGE_SHRINK)))
        figures.append(
            DiagramFigure(
                title=title,
                files=files,
                widths=widths,
                captions=[
                    _band_caption(position, title, band_index + 1, len(files), language=language)
                    for band_index in range(len(files))
                ],
                cuts=cut_rows[1:-1],
                source_svg=svg,
                mode="band",
                diagram_index=position,
                band_boxes=band_boxes,
            )
        )
    return figures


def figures_to_typst(figures: list[DiagramFigure], *, with_heading: bool = True, language: Language = "en") -> str:
    """Emit the figures, with page-continuation semantics for a banded diagram (WP3).

    The figure number is not Typst's: `#set figure(numbering: none)` plus "Figure *i*" in the caption, because
    all pages of one banded diagram must read as one figure and Typst would count each band as its own.
    Each band page carries an anchor and the neighbouring page cites it with `counter(page).at(...)`, so the
    cited number is the document page Typst actually put that band on — correct even when a page shifts.
    """
    if not figures:
        return ""
    blocks: list[str] = ["#pagebreak()", RENDERER_STRINGS[language]["diagrams_heading"], ""] if with_heading else [""]
    blocks.append("#set figure(numbering: none)")
    blocks.append("")
    for figure in figures:
        total = len(figure.files)
        for band_index, (band_file, caption, width) in enumerate(
            zip(figure.files, figure.captions, figure.widths, strict=True), start=1
        ):
            if figure.mode != "band":
                fig_block = f'#figure(image("{band_file.name}", width: {width:.1f}%), caption: [{_escape(caption)}])'
                if figure.landscape:
                    blocks.append(f"#page(flipped: true)[{fig_block}]")
                else:
                    blocks.append(fig_block)
                continue
            # One block per figure page, and one figure page per sheet: the caption promises "page k of n",
            # and QA checks the cites against the sheet the page actually landed on, so two figure pages
            # sharing a sheet would make both claims false. `breakable: false` keeps a line from being left
            # behind on the previous sheet; the cap on the band box is what makes the block fit at all
            # (measured: 636 pt drawing + 42 pt caption + 28 pt of cites = the 706 pt content height).
            lines: list[str] = []
            if band_index > 1:
                lines.append(
                    _continuation_line(RENDERER_STRINGS[language]["from_page"], figure.diagram_index, band_index - 1)
                )
            lines.append(
                f'#figure(image("{band_file.name}", width: {width:.1f}%), caption: [{_escape(caption)}])'
                f" <diagram-{figure.diagram_index}-page-{band_index}>"
            )
            if band_index < total:
                lines.append(
                    _continuation_line(
                        RENDERER_STRINGS[language]["continue_on_page"], figure.diagram_index, band_index + 1
                    )
                )
            # `breakable: false` is the point: without it a page break can fall between a "From Page" line
            # and its figure, leaving the note stranded on the previous sheet — which is what QA's citation
            # arithmetic then reports (measured on the §-fixture band 2 before this was set).
            if band_index > 1:
                blocks.append("#pagebreak()")
            blocks.append("#block(breakable: false)[" + " ".join(lines) + "]")
        blocks.append("")
    return "\n".join(blocks)


def _continuation_line(word: str, diagram_index: int, cited_band: int) -> str:
    """A line citing the document page Typst put another band page on.

    `context` is required: the page counter is not known until layout has run, and Typst rejects a `counter`
    read outside a context expression ("can only be used when context is known"). `.first()` because the page
    counter's state is a per-level array — printing it raw gives "(2,)" instead of "2".
    """
    return f"{word} #context counter(page).at(<diagram-{diagram_index}-page-{cited_band}>).first()"


#: The document's own diagram subsection (§ "Process Diagram" / § "Diagrama de Proceso"), used to anchor
#: the figures in place. The Spanish heading is what `spec.render_process_flow` emits for `es` sessions.
_PROCESS_DIAGRAM_HEADING_RE = re.compile(r"^={1,4}\s+.*(process diagrams?|diagramas? de proceso)", re.I)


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


def cover_rows_typst(cover: list[tuple[str, str]] | None, *, language: Language = "en") -> str:
    """Extra cover rows (Author, Sponsor, Related Area, …) as Typst `info-row` calls.

    Rows the cover template already prints from its own #let bindings are filtered through
    ``COVER_HEADER_LABELS`` (every supported language's Version/Date/Status spellings), so a cover
    list must not repeat them (design add-spanish-support §6).
    """
    if not cover:
        strings = RENDERER_STRINGS[language]
        return (
            f'  info-row("{_typst_string(strings["generated_by_label"])}", '
            f'"{_typst_string(strings["generated_by_value"])}")'
        )
    return "\n".join(
        f'  info-row("{_typst_string(label)}", "{_typst_string(value)}")'
        for label, value in cover
        if label not in COVER_HEADER_LABELS
    )


def build_typst_source(
    title: str,
    version: str,
    date: str,
    status: str,
    body: str,
    cover: list[tuple[str, str]] | None = None,
    *,
    language: Language = "en",
) -> str:
    """Assemble the Typst source.

    Static locale placeholders are substituted *before* any user content, so a title, cover value or
    body that itself contains something like ``__LANG__`` is never rewritten (design
    add-spanish-support §6). ``language`` is keyword-only and lands after ``cover`` so the existing
    six-positional-argument call shape keeps working.
    """
    strings = RENDERER_STRINGS[language]
    labels = COVER_LABELS[language]
    # The footer words come from the pinned `page {current} of {total}` footer template.
    footer_template = strings["page_footer"]
    _before_current, _after_current = footer_template.split("{current}")
    page_word = _before_current.strip()
    of_word = _after_current.split("{total}")[0].strip()
    return (
        _TEMPLATE.replace("__LANG__", _typst_string(language))
        .replace("__KICKER__", _typst_string(strings["kicker"]))
        .replace("__VERSION_LABEL__", _typst_string(labels["version"]))
        .replace("__DATE_LABEL__", _typst_string(labels["date"]))
        .replace("__STATUS_LABEL__", _typst_string(labels["status"]))
        .replace("__OUTLINE_TITLE__", _typst_string(strings["outline_title"]))
        .replace("__PAGE_WORD__", _typst_string(page_word))
        .replace("__OF_WORD__", _typst_string(of_word))
        .replace("__TITLE__", _typst_string(title))
        .replace("__VERSION__", _typst_string(version))
        .replace("__DATE__", _typst_string(date))
        .replace("__STATUS__", _typst_string(status))
        .replace("__COVER_ROWS__", cover_rows_typst(cover, language=language))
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
    language: Language = "en",
) -> dict[str, Any]:
    """Typeset the spec with Typst. Returns ``{"ok": bool, "engine": str, "error": str | None}``."""
    binary = find_typst()
    if not binary:
        return {"ok": False, "engine": "typst", "error": "typst binary not found"}

    if working_dir is None:
        raise ValueError("render_pdf requires a working_dir; band SVGs must not be written to the caller's cwd")
    directory = working_dir
    directory.mkdir(parents=True, exist_ok=True)
    figures = prepare_diagrams(diagrams or [], directory, language=language)

    from datetime import date as _date

    body = markdown_to_typst(spec_markdown)
    if figures:
        anchored = place_figures(body, figures_to_typst(figures, with_heading=False, language=language))
        body = (
            anchored if anchored is not None else body.rstrip() + "\n\n" + figures_to_typst(figures, language=language)
        )
    source = build_typst_source(
        title, version, date or _date.today().isoformat(), status, body, cover, language=language
    )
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
