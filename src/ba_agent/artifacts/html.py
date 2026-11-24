"""Self-contained HTML deliverable: rendered Markdown, a linked Contents block, inline SVG diagrams.

The sibling project shipped HTML that relied on client-side ``marked.js`` and had no navigable outline.
This renders server-side so the file is readable without JavaScript, printable, and has real anchor links.
"""

from __future__ import annotations

import re
from html import escape

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_SEP_ROW_RE = re.compile(r"^\s*\|[\s|:-]+\|\s*$")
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
figure { margin:1.5em 0; }
figure svg, figure img { width:100%; height:auto; max-height:70vh; border:1px solid var(--line); border-radius:6px }
figcaption { color:var(--muted); font-size:.85rem; margin-top:.4em }
footer { margin-top:3rem; padding-top:1rem; border-top:1px solid var(--line); color:var(--muted); font-size:.8rem }
@media print { body { background:#fff } .layout { display:block } aside.toc { display:none } article { box-shadow:none; max-width:none; padding:0 } .table-scroll { overflow:visible } thead th { position:static } footer { display:none } }
@media (max-width:1280px) { :root { --sidebar-w:19rem } article { padding:2rem 2.25rem 4rem } }
@media (max-width:900px) { .layout { grid-template-columns:1fr } aside.toc { position:static; height:auto; border-right:none; border-bottom:1px solid var(--line) } article { padding:1.5rem 1.1rem 3rem } }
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


def _slug(text: str, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "section"
    slug, n = base, 2
    while slug in used:
        slug = f"{base}-{n}"
        n += 1
    used.add(slug)
    return slug


def _inline(text: str) -> str:
    out = escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w])\*([^*\s][^*]*?)\*(?![\w])", r"<em>\1</em>", out)
    out = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', out)
    return out


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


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

    Rendering each item as its own list (the previous behaviour) made every item restart at
    "1." in the browser, so a 1.-5. block showed up as five "1."s. Indentation nests a child
    list inside its parent ``<li>``; a kind change at the same level closes and reopens the list.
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
        if stack and stack[-1][0] == rank:
            if stack[-1][1] != tag:
                out.append(f"</li></{stack.pop()[1]}>")
                out.append(f"<{tag}><li>{_inline(content)}")
                stack.append((rank, tag))
            else:
                out.append(f"<li>{_inline(content)}")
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
                body = "\n".join(block)
                # The rendered SVG sits above this as a <figure>; the source belongs folded away underneath
                # so the section is not two tall blocks of the same picture.
                out.append(
                    f'<details class="mermaid-src"><summary>Diagram source (Mermaid)</summary>'
                    f"<pre>{escape(body)}</pre></details>"
                )
            else:
                body = "\n".join(block)
                out.append(f"<pre>{escape(body)}</pre>")
            continue

        if _TABLE_ROW_RE.match(line):
            table: list[str] = [line]
            index += 1
            while index < len(lines) and _TABLE_ROW_RE.match(lines[index]):
                table.append(lines[index])
                index += 1
            if len(table) >= 2 and _SEP_ROW_RE.match(table[1]):
                head = "".join(f"<th>{_inline(cell)}</th>" for cell in _cells(table[0]))
                body = "".join(
                    "<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in _cells(row)) + "</tr>" for row in table[2:]
                )
                wrapped = f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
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
            out.append(f"<blockquote>{_inline(quote.group(1))}</blockquote>")
            index += 1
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


_FIGURE_HEADING_RE = re.compile(r"process diagram", re.I)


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


def build_html(
    state_title: str,
    spec_markdown: str,
    diagrams: list[dict],
    *,
    meta: str = "",
    cover: list[tuple[str, str]] | dict[str, str] | None = None,
) -> str:
    """Render the spec as a standalone HTML document with a sidebar Contents and inline SVG figures.

    ``cover`` is the title-page metadata (label/value pairs from ``spec.cover_fields``); the HTML cover block
    and the Markdown title table come from the same source, so the two deliverables cannot drift.
    """
    used: set[str] = set()
    headings: list[tuple[int, str, str]] = []
    for line in (spec_markdown or "").split("\n"):
        match = _HEADING_RE.match(line)
        if match:
            headings.append((len(match.group(1)), _slug(match.group(2), used), match.group(2).strip()))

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
            f'<p class="cover-kind">Functional Specification Document</p>\n{items}</div>\n'
        )

    def _toc_title(title: str) -> bool:
        return title.lower().strip() not in {
            "contents",
            "table of contents",
            "functional specification document",
        }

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
        title = diagram.get("title") or f"Process diagram {position}"
        figures.append(f"<figure>{svg}<figcaption>{escape(title)}</figcaption></figure>")
    body_html = _place_figures(markdown_to_html(spec_markdown, headings), chr(10).join(figures), headings)

    return (
        f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(state_title)} — Functional Specification</title>\n<style>{_CSS}</style>\n</head>\n"
        f'<body>\n<div class="layout">\n'
        f'<aside class="toc" aria-label="Document contents">'
        f"{cover_html}"
        f'<p class="toc-title">Contents</p><ul>{toc_items}</ul></aside>\n'
        f"<main><article>\n"
        f'<div class="meta">{meta or escape(state_title)}</div>\n'
        f"{body_html}\n"
        f"<footer>Generated by the BA agent (LangChain implementation). Items marked TBD still need "
        f"stakeholder input.</footer>\n</article></main>\n</div>\n"
        f"{_JS}\n</body>\n</html>\n"
    )
