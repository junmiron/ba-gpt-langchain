"""Self-contained HTML deliverable: rendered Markdown, a linked Contents block, isolated diagram viewports.

The sibling project shipped HTML that relied on client-side ``marked.js`` and had no navigable outline.
This renders server-side so the file is readable without JavaScript, printable, and has real anchor links.

Each diagram gets its own sandboxed iframe (Decision 2A). Sharing one page scope is what let diagram 2's
``#my-svg`` ``<style>`` rules override diagram 1's colours and markers, and a ``max-height: 70vh`` on the
``<svg>`` itself crushed a 648 x 2583 flowchart down to ~175 px. The frame gives each diagram its own
viewport, id scope and origin; a print rule swaps in the standalone ``process_diagram_N.svg`` sitting next to
the page, which is the same file the PDF and the deliverable folder use.
"""

from __future__ import annotations

import json
import re
import unicodedata
from html import escape

from ..i18n import RENDERER_STRINGS, Language
from ..svg_checks import EXECUTABLE_SVG_RE as _EXECUTABLE_SVG_RE

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_SEP_ROW_RE = re.compile(r"^\s*\|[\s:|-]*-[\s:|-]*\|\s*$")
_LIST_RE = re.compile(r"^(\s*)([-*+]\s+)(.*)$")
_ORDERED_RE = re.compile(r"^(\s*)(\d+\.\s+)(.*)$")
_FENCE_RE = re.compile(r"^\s*```(.*)$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")

_CSS = """
:root { --fg:#16191d; --muted:#5b6672; --line:#e3e8ee; --accent:#0b6b5e; --band:#f6f8fa; --sidebar-w:22rem; }
* { box-sizing: border-box }
body { margin:0; background:#f6f7f9; color:var(--fg); font:16px/1.6 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }
.layout { display:grid; grid-template-columns:var(--sidebar-w) minmax(0,1fr); align-items:start; min-height:100vh }
/* The reading column is whatever is left of the sidebar, not a fixed 820px card. A specification is mostly
   tables; a capped column forced long cell text to wrap while the page margin sat empty. min-width:0 on main
   lets the grid actually shrink instead of pushing a horizontal scrollbar. */
main { min-height:100vh; min-width:0 }
article { padding:2.5rem 3rem 5rem; background:#fff; box-shadow:0 1px 3px rgba(0,0,0,.08); min-height:100vh; min-width:0; overflow-wrap:break-word }
h1,h2,h3,h4 { line-height:1.25; margin:1.5em 0 .5em }
h1 { font-size:2rem; border-bottom:3px solid var(--accent); padding-bottom:.3em }
h2 { font-size:1.4rem; border-bottom:1px solid var(--line); padding-bottom:.25em }
h3 { font-size:1.08rem; color:#2c3640 }
h4 { font-size:.98rem; color:#3b454f }
p, ul, ol, table, blockquote, figure { max-width:none }
/* Lists and numbered items start at the same left edge as the text and run to the same right edge. */
ul, ol { margin:1em 0; padding-left:1.4rem }
li { margin:.25em 0 }
li > ul, li > ol { margin:.25em 0 }
.table-scroll { overflow-x:auto; -webkit-overflow-scrolling:touch }
table { border-collapse:collapse; width:100%; margin:1em 0; font-size:.94em }
th,td { border:1px solid var(--line); padding:7px 10px; text-align:left; vertical-align:top }
th { background:#111827; color:#fff }
/* A register table can run past the fold; its header stays put so a row is never read without its columns. */
thead th { position:sticky; top:0; z-index:1 }
tbody tr:nth-child(even) { background:var(--band) }
code { background:#f2f4f7; padding:.1em .35em; border-radius:4px; font-size:.9em }
pre { background:#0f1115; color:#dfe4ea; padding:14px; border-radius:8px; overflow:auto; font-size:.8em }
blockquote { margin:1em 0; padding:.6em 1em; border-left:4px solid var(--accent); background:#f4faf8; color:#2c3a37 }
.meta { color:var(--muted); font-size:.85rem; margin-bottom:1.5rem }
aside.toc { position:sticky; top:0; height:100vh; overflow-y:auto; border-right:1px solid var(--line); background:var(--band); padding:24px 18px }
aside.toc .cover { border-bottom:1px solid var(--line); padding-bottom:14px; margin-bottom:14px }
aside.toc .cover-title { font-weight:700; font-size:1.05rem; line-height:1.3; margin-bottom:.2em }
aside.toc .cover-kind { color:var(--muted); font-size:.72rem; text-transform:uppercase; letter-spacing:.05em; margin:0 0 .7em }
aside.toc .cover-row { display:flex; justify-content:space-between; gap:.6rem; font-size:.8rem; padding:1px 6px }
aside.toc .cover-label { color:var(--muted); flex:0 0 auto }
aside.toc .cover-value { text-align:right; font-weight:600 }
aside.toc .toc-title { font-weight:700; font-size:1.1rem; margin:0 0 .6em; color:var(--fg) }
aside.toc ul { list-style:none; margin:0; padding:0 }
aside.toc li { margin:.15em 0 }
aside.toc li.lvl0 { padding-left:0 }
aside.toc li.lvl1 { padding-left:1rem }
aside.toc li.lvl2 { padding-left:2rem }
aside.toc a { color:var(--accent); text-decoration:none; display:block; padding:2px 6px; border-radius:4px }
aside.toc a:hover { text-decoration:underline }
aside.toc a.active { background:var(--accent); color:#fff }
figure { margin:1.5em 0 }
figcaption { color:var(--muted); font-size:.85rem; margin-top:.4em }
/* One viewport per diagram. The FRAME is sized by the page and the SVG inside it is fitted by its own script,
   so nothing needs a max-height on the <svg> — that rule is what turned tall flowcharts into thumbnails. */
figure.diagram { margin:1.6em 0 }
figure.diagram .diagram-frame { height:min(78vh,900px); border:1px solid var(--line); border-radius:6px; background:#fff; overflow:hidden }
figure.diagram iframe { width:100%; height:100%; border:0; display:block; background:#fff }
figure.diagram .diagram-print { display:none }
details.mermaid-src { margin:.6em 0 }
details.mermaid-src summary { color:var(--muted); font-size:.85rem; cursor:pointer }
details.mermaid-src pre { margin:.4em 0 0 }
footer { margin-top:3rem; padding-top:1rem; border-top:1px solid var(--line); color:var(--muted); font-size:.8rem }
@media print { body { background:#fff } .layout { display:block } aside.toc { display:none } article { box-shadow:none; max-width:none; padding:0 } .table-scroll { overflow:visible } thead th { position:static } footer { display:none }
  /* A sandboxed iframe does not print reliably; the standalone SVG file next to this page prints instead. */
  figure.diagram iframe, figure.diagram .diagram-frame { display:none }
  figure.diagram .diagram-print { display:block; max-height:240mm; width:auto }
}
@media (max-width:1280px) { :root { --sidebar-w:19rem } article { padding:2rem 2.25rem 4rem } }
@media (max-width:900px) { .layout { grid-template-columns:1fr } aside.toc { position:static; height:auto; border-right:none; border-bottom:1px solid var(--line) } article { padding:1.5rem 1.1rem 3rem } figure.diagram .diagram-frame { height:70vh } }
"""

# Progressive enhancement only: the sidebar and its links work without this, and print/mobile rules
# live in CSS. The observer just marks the section currently in view, mirroring the AutoGen deliverable.
_JS = """<script>
(function(){
  var links = [].slice.call(document.querySelectorAll('aside.toc a[href^="#"]'));
  var byId = {};
  links.forEach(function(a){ byId[a.getAttribute("href").slice(1)] = a; });
  if (!("IntersectionObserver" in window)) return;
  var current = null;
  var obs = new IntersectionObserver(function(entries){
    entries.forEach(function(e){
      if (!e.isIntersecting) return;
      var a = byId[e.target.id];
      if (!a) return;
      if (current && current !== a) current.classList.remove("active");
      current = a; a.classList.add("active");
    });
  }, { rootMargin: "0px 0px -70% 0px" });
  document.querySelectorAll("h1[id],h2[id],h3[id]").forEach(function(h){ obs.observe(h); });
})();
</script>"""

#: The document inside one diagram's iframe. Its own scope is the point: Mermaid writes a `<style>` block keyed
#: on the SVG's root id, so two diagrams on one page were overriding each other (CR-04). The size comes from
#: the SVG's own viewBox, because mmdc writes `width="100%"`, a stale `max-width` style and no `height`.
_DIAGRAM_DOC = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><title>{title}</title><style>
html,body {{ margin:0; height:100%; overflow:hidden; background:#fff }}
.wrap {{ position:absolute; top:0; left:0; transform-origin:0 0 }}
svg {{ display:block }}
.bar {{ position:absolute; right:8px; top:8px; display:flex; gap:4px; font-size:12px }}
.bar button {{ border:1px solid #cbd3da; background:#fff; color:#16191d; border-radius:4px; padding:3px 7px; cursor:pointer }}
.bar span {{ color:#5b6672; padding:3px 5px; background:#fff; border:1px solid #cbd3da; border-radius:4px }}
@media print {{ svg {{ width:100%; height:auto }} .bar {{ display:none }} }}
</style></head><body>
<div class="wrap" id="wrap">{svg}</div>
<div class="bar" role="toolbar" aria-label="{toolbar_aria}">
<button id="fit" title="{fit_title}">{readout_fit}</button>
<button id="zin" title="{zoom_in_title}">+</button>
<button id="zout" title="{zoom_out_title}">&#8211;</button>
<span id="readout">{readout_fit}</span>
</div>
<script>
(function(){{
  var svg = document.querySelector('svg');
  if (!svg) return;
  var wrap = document.getElementById('wrap');
  var box = svg.getAttribute('viewBox');
  var parts = box ? box.split(/[\\s,]+/).map(Number) : [];
  var w = parts.length === 4 ? parts[2] : (parseFloat(svg.getAttribute('width')) || 800);
  var h = parts.length === 4 ? parts[3] : (parseFloat(svg.getAttribute('height')) || 600);
  svg.setAttribute('width', w);
  svg.setAttribute('height', h);
  svg.removeAttribute('style');
  var scale = 1, x = 0, y = 0;
  function apply() {{
    wrap.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
    document.getElementById('readout').textContent = Math.round(scale * 100) + '%';
  }}
  function fit() {{
    var vw = window.innerWidth, vh = window.innerHeight;
    scale = Math.min(vw / w, vh / h) * 0.98;
    if (!isFinite(scale) || scale <= 0) scale = 1;
    x = (vw - w * scale) / 2;
    y = (vh - h * scale) / 2;
    apply();
  }}
  function zoom(factor) {{
    // Keep the viewport centre fixed while the scale changes.
    var vw = window.innerWidth, vh = window.innerHeight;
    x = vw / 2 - (vw / 2 - x) * factor;
    y = vh / 2 - (vh / 2 - y) * factor;
    scale *= factor;
    apply();
  }}
  document.getElementById('fit').onclick = fit;
  document.getElementById('zin').onclick = function(){{ zoom(1.3); }};
  document.getElementById('zout').onclick = function(){{ zoom(1 / 1.3); }};
  var dragging = null;
  wrap.addEventListener('mousedown', function(e){{ dragging = [e.clientX, e.clientY]; }});
  window.addEventListener('mousemove', function(e){{
    if (!dragging) return;
    x += e.clientX - dragging[0];
    y += e.clientY - dragging[1];
    dragging = [e.clientX, e.clientY];
    apply();
  }});
  window.addEventListener('mouseup', function(){{ dragging = null; }});
  window.addEventListener('resize', fit);
  fit();
}})();
</script></body></html>"""


def _slug(text: str, used: set[str]) -> str:
    # Accents are folded out first (NFD + strip combining marks): a Spanish heading "Integración"
    # slugs to "integracion", not "integraci-n" (task 6.1).
    folded = unicodedata.normalize("NFD", text or "").lower()
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    base = re.sub(r"[^a-z0-9]+", "-", folded).strip("-") or "section"
    slug, n = base, 2
    while slug in used:
        slug = f"{base}-{n}"
        n += 1
    used.add(slug)
    return slug


def _inline(text: str) -> str:
    """Inline Markdown -> HTML, escaping first so a model cannot inject markup.

    Underscore emphasis is matched on word boundaries: `_priority_` becomes `<em>` while `snake_case` and
    register ids stay literal. Only `*italic*` was handled before, so the deliverable printed raw underscores
    wherever the assembler wrote `_TBD: …_` (CR-06).
    """
    out = escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\w)\*([^*\s][^*]*?)\*(?!\w)", r"<em>\1</em>", out)
    out = re.sub(r"(?<!\w)_([^_\s][^_]*?)_(?!\w)", r"<em>\1</em>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', out)
    return out


def _cells(line: str) -> list[str]:
    """Split a table row on unescaped pipes only, then unescape `\\|` back to a literal pipe (CR-13)."""
    stripped = (line or "").strip().strip("|")
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", stripped)]


def _list_match(line: str) -> tuple[int, str, str] | None:
    """Return (indent, tag, content) for a bullet/ordered-list line, else ``None``."""
    match = _LIST_RE.match(line) or _ORDERED_RE.match(line)
    if not match:
        return None
    indent = len(match.group(1))
    tag = "ol" if match.group(2)[0].isdigit() else "ul"
    return indent, tag, match.group(3)


def _render_list_block(lines: list[str], index: int) -> tuple[str, int]:
    """Group the run of list lines starting at ``index`` into nested ``<ul>``/``<ol>`` lists.

    Rendering each item as its own list (the previous behaviour) made every item restart at "1." in the browser,
    so a 1.-5. block showed up as five "1."s. Indentation nests a child list inside its parent ``<li>``; a kind
    change at the same level closes and reopens the list. Every ``<li>`` is now closed explicitly — leaving
    siblings unclosed made the browser's error recovery re-parent later items (a nit).
    """
    items: list[tuple[int, str, str]] = []
    while index < len(lines):
        parsed = _list_match(lines[index])
        if parsed is None:
            break
        items.append(parsed)
        index += 1

    ranks = sorted({indent for indent, _, _ in items})
    rank_of = {indent: rank for rank, indent in enumerate(ranks)}
    out: list[str] = []
    stack: list[tuple[int, str]] = []  # (rank, tag) of currently open lists
    for indent, tag, content in items:
        rank = rank_of[indent]
        while stack and stack[-1][0] > rank:
            out.append(f"</li></{stack.pop()[1]}>")
        at_same_rank = stack and stack[-1][0] == rank
        if at_same_rank and stack[-1][1] == tag:
            out.append(f"</li><li>{_inline(content)}")
        elif at_same_rank:
            out.append(f"</li></{stack.pop()[1]}>")
            out.append(f"<{tag}><li>{_inline(content)}")
            stack.append((rank, tag))
        else:
            out.append(f"<{tag}><li>{_inline(content)}")
            stack.append((rank, tag))
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out), index


def markdown_to_html(markdown: str, headings: list[tuple[int, str, str]]) -> str:
    lines = (markdown or "").replace("\r\n", "\n").split("\n")
    out: list[str] = []
    index = 0
    heading_index = 0
    while index < len(lines):
        line = lines[index]

        if _FENCE_RE.match(line):
            language = line.strip().lstrip("`").strip()
            block: list[str] = []
            index += 1
            while index < len(lines) and not _FENCE_RE.match(lines[index]):
                block.append(lines[index])
                index += 1
            index += 1
            if language.lower() == "mermaid":
                # The figure block carries the source next to its own viewport, so the fence is dropped
                # rather than printing a second, detached copy of the same code.
                continue
            body = "\n".join(block)
            if body.strip():
                out.append(f"<pre>{escape(body)}</pre>")
            continue

        if _TABLE_ROW_RE.match(line):
            table: list[str] = [line]
            index += 1
            while index < len(lines) and _TABLE_ROW_RE.match(lines[index]):
                table.append(lines[index])
                index += 1
            if len(table) >= 2 and _SEP_ROW_RE.match(table[0]):
                # The block OPENS with the separator row: the writer emitted no header at all
                # (ba-20261204-181552-1ee5a4 sections 4.2-4.5 - 11 raw `<p>| ... |` paragraphs in
                # the deliverable). Render it as a headerless table: content preserved, nothing
                # invented; the lint `table_without_header` names the writer's omission.
                head_cells: list[str] = []
                body_cells = [_cells(row) for row in table[1:]]
                head = ""
                body = "".join(
                    "<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in row) + "</tr>" for row in body_cells
                )
                wrapped = f"<table>{head}<tbody>{body}</tbody></table>"
                out.append(f'<div class="table-scroll">{wrapped}</div>')
            elif len(table) >= 2 and _SEP_ROW_RE.match(table[1]):
                head_cells = _cells(table[0])
                body_cells = [_cells(row) for row in table[2:]]
                # A headerless table (`| | |`) gets no <thead>: an all-blank header row drew a solid black bar
                # across the page in the deliverable (CR-09).
                head = ""
                if any(head_cells):
                    head = "<thead><tr>" + "".join(f"<th>{_inline(cell)}</th>" for cell in head_cells) + "</tr></thead>"
                body = "".join(
                    "<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in row) + "</tr>" for row in body_cells
                )
                wrapped = f"<table>{head}<tbody>{body}</tbody></table>"
                # A wide register table scrolls inside its own wrapper instead of widening the page.
                out.append(f'<div class="table-scroll">{wrapped}</div>')
            else:
                out.extend(f"<p>{_inline(row)}</p>" for row in table)
            continue

        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            anchor = headings[heading_index][1] if heading_index < len(headings) else _slug(title, set())
            heading_index += 1
            out.append(f'<h{level} id="{anchor}">{_inline(title)}</h{level}>')
            index += 1
            continue

        quote = _QUOTE_RE.match(line)
        if quote:
            # Consecutive `>` lines are one quotation: emitting a <blockquote> per line split a single quoted
            # objective into a stack of separate boxes (a nit).
            quoted = [quote.group(1)]
            index += 1
            while index < len(lines):
                following = _QUOTE_RE.match(lines[index])
                if not following:
                    break
                quoted.append(following.group(1))
                index += 1
            out.append(f"<blockquote>{'<br/>'.join(_inline(part) for part in quoted)}</blockquote>")
            continue

        match = _LIST_RE.match(line) or _ORDERED_RE.match(line)
        if match:
            block_html, index = _render_list_block(lines, index)
            out.append(block_html)
            continue

        if line.strip():
            out.append(f"<p>{_inline(line.strip())}</p>")
        index += 1

    return "\n".join(out)


_FIGURE_HEADING_RE = re.compile(r"process diagrams?|diagramas? de proceso", re.I)


def _diagram_figure(
    position: int,
    title: str,
    svg: str,
    code: str,
    *,
    ir_json: str = "",
    dot: str = "",
    kind_label: str = "",
    language: Language = "en",
) -> str:
    """One diagram: its own sandboxed viewport, its caption, and disclosed source folded underneath."""
    strings = RENDERER_STRINGS[language]
    safe_title = escape(title)
    if _EXECUTABLE_SVG_RE.search(svg):
        return (
            f'<figure class="diagram" id="diagram-{position}">'
            f'<img src="process_diagram_{position}.svg" alt="{safe_title}" loading="lazy">'
            f"<figcaption>{safe_title} {escape(strings['renderer_suppressed'])}</figcaption>"
            "</figure>"
        )
    inner = _DIAGRAM_DOC.format(
        title=safe_title,
        svg=svg,
        lang=language,
        toolbar_aria=strings["toolbar_aria"],
        fit_title=strings["fit_title"],
        zoom_in_title=strings["zoom_in_title"],
        zoom_out_title=strings["zoom_out_title"],
        readout_fit=strings["readout_fit"],
    )
    disclosures = (
        f'<details class="mermaid-src"><summary>{escape(strings["disclosure_mermaid"])}</summary>'
        f"<pre>{escape(code)}</pre></details>"
    )
    if ir_json:
        disclosures += (
            f'<details class="diagram-src ir-src"><summary>{escape(strings["disclosure_ir"])}</summary>'
            f"<pre>{escape(ir_json)}</pre></details>"
        )
    if dot:
        disclosures += (
            f'<details class="diagram-src dot-src"><summary>{escape(strings["disclosure_dot"])}</summary>'
            f"<pre>{escape(dot)}</pre></details>"
        )
    caption_kind = f"{escape(kind_label)} — " if kind_label else ""
    return (
        f'<figure class="diagram" id="diagram-{position}">'
        f'<div class="diagram-frame">'
        f'<iframe title="{safe_title}" sandbox="allow-scripts" srcdoc="{escape(inner, quote=True)}"></iframe>'
        f"</div>"
        f'<img class="diagram-print" src="process_diagram_{position}.svg" alt="{safe_title}">'
        f"<figcaption>{safe_title} — {caption_kind}{escape(strings['fitted_caption'])}</figcaption>"
        f"{disclosures}"
        "</figure>"
    )


def _place_figures(body_html: str, figures_html: str, headings: list[tuple[int, str, str]]) -> str:
    """Put the diagrams inside their own subsection instead of trailing the document (item 13).

    The Markdown carries a `### Process Diagram` heading; the figures are spliced straight after it so the
    HTML has the same shape as the PDF and the printed page.
    """
    if not figures_html:
        return body_html
    for level, anchor, title in reversed(headings):
        if level > 4 or not _FIGURE_HEADING_RE.search(title or ""):
            continue
        pattern = re.compile(rf'(<h{level} id="{re.escape(anchor)}">.*?</h{level}>)', re.S)
        if pattern.search(body_html):
            return pattern.sub(lambda match: f"{match.group(1)}\n{figures_html}", body_html, count=1)
    return f"{body_html}\n{figures_html}"


def _scan_headings(markdown: str) -> list[tuple[int, str, str]]:
    """(level, anchor, title) for every heading, skipping fenced blocks.

    A `#` inside a fenced block (a shell comment in an example) was counted as a heading, which shifted every
    later anchor and left Contents links pointing at the wrong section (a nit).
    """
    used: set[str] = set()
    found: list[tuple[int, str, str]] = []
    fence: str | None = None
    for line in (markdown or "").replace("\r\n", "\n").split("\n"):
        fence_match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence_match:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            continue
        if fence is not None:
            continue
        match = _HEADING_RE.match(line)
        if match:
            found.append((len(match.group(1)), _slug(match.group(2), used), match.group(2).strip()))
    return found


def build_html(
    state_title: str,
    spec_markdown: str,
    diagrams: list[dict],
    *,
    meta: str = "",
    cover: list[tuple[str, str]] | dict[str, str] | None = None,
    language: Language = "en",
) -> str:
    """Render the spec as a standalone HTML document with a sidebar Contents and diagram viewports.

    ``cover`` is the title-page metadata (label/value pairs from ``spec.cover_fields``); the HTML cover block
    and the Markdown title table come from the same source, so the two deliverables cannot drift. The Markdown
    title block itself is stripped from the body — the cover already renders it, and the duplicate added a
    second title plus an empty-header table (CR-09).
    """
    from ..sanitize import strip_title_block

    body_markdown = strip_title_block(spec_markdown or "")
    headings = _scan_headings(body_markdown)

    cover_html = ""
    if cover:
        rows = dict(cover)
        items = "".join(
            f'<div class="cover-row"><span class="cover-label">{escape(label)}</span>'
            f'<span class="cover-value">{escape(value)}</span></div>'
            for label, value in rows.items()
        )
        cover_html = (
            f'<div class="cover"><div class="cover-title">{escape(state_title)}</div>\n'
            f'<p class="cover-kind">{escape(RENDERER_STRINGS[language]["cover_kind"])}</p>\n{items}</div>\n'
        )

    def _toc_title(title: str) -> bool:
        excluded = {
            "contents",
            "table of contents",
            "functional specification document",
            str(RENDERER_STRINGS["es"]["toc_title"]).lower(),
            str(RENDERER_STRINGS["es"]["cover_kind"]).lower(),
        }
        return title.lower().strip() not in excluded

    # The document title is the cover block, not a section: the sidebar lists h2 sections and their h3
    # subsections (AutoGen's Contents does the same).
    toc_items = "".join(
        f'<li class="lvl{min(level - 2, 2)}"><a href="#{anchor}">{escape(title)}</a></li>'
        for level, anchor, title in headings
        if 2 <= level <= 3 and _toc_title(title)
    )
    figures = []
    for position, diagram in enumerate(diagrams or [], start=1):
        svg = diagram.get("svg") if isinstance(diagram, dict) else None
        if not svg:
            continue
        title = (
            diagram.get("title") or RENDERER_STRINGS[language]["process_diagram_fallback"].format(position=position)
        ).strip()
        ir_payload = diagram.get("ir")
        ir_json = json.dumps(ir_payload, indent=2, ensure_ascii=False) if isinstance(ir_payload, dict) else ""
        dot_src = str(diagram.get("dot") or "")
        kind_label = str(diagram.get("kind_label") or "")
        if not kind_label and str(diagram.get("diagram_type") or "") == "process":
            kind_label = RENDERER_STRINGS[language]["kind_label_process"]
        figures.append(
            _diagram_figure(
                position,
                title,
                str(svg),
                str(diagram.get("code") or ""),
                ir_json=ir_json,
                dot=dot_src,
                kind_label=kind_label,
                language=language,
            )
        )
    body_html = _place_figures(markdown_to_html(body_markdown, headings), chr(10).join(figures), headings)

    return (
        f'<!doctype html>\n<html lang="{language}">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(state_title)} — {escape(str(RENDERER_STRINGS[language]['title_suffix']))}</title>\n"
        f"<style>{_CSS}</style>\n</head>\n"
        f'<body>\n<div class="layout">\n'
        f'<aside class="toc" aria-label="{escape(str(RENDERER_STRINGS[language]["toc_aria"]))}">'
        f"{cover_html}"
        f'<p class="toc-title">{escape(str(RENDERER_STRINGS[language]["toc_title"]))}</p><ul>{toc_items}</ul></aside>\n'
        f"<main><article>\n"
        f'<div class="meta">{meta or escape(state_title)}</div>\n'
        f"{body_html}\n"
        f"<footer>{escape(str(RENDERER_STRINGS[language]['footer']))}</footer>\n</article></main>\n</div>\n"
        f"{_JS}\n</body>\n</html>\n"
    )
