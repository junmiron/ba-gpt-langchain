"""HTML rendering and the PDF engine-selection report.

The HTML deliverable is read by people who will not run JavaScript, so every Markdown shape the
spec generator can emit has to survive the server-side renderer. These cases cover the shapes that
the current tests never exercised: fenced code, tables without a separator row, duplicate headings.
"""

from __future__ import annotations

import re
from pathlib import Path

from ba_agent.artifacts import pdf_engine, render_spec_pdf
from ba_agent.artifacts.html import build_html, markdown_to_html
from ba_agent.artifacts.typst import build_typst_source, markdown_to_typst


def test_fenced_code_blocks_render_as_code_and_mermaid_is_dropped_from_the_body():
    markdown = "```mermaid\ngraph TD; A-->B;\n```\n\n```python\nx = 1 < 2\n```"
    html = markdown_to_html(markdown, [])
    # The figure block owns the Mermaid source next to its own viewport, so the body must not print a second,
    # detached copy of the same code.
    assert "graph TD" not in html, "the Mermaid fence belongs to the figure, not to the prose flow"
    assert "<pre>x = 1 &lt; 2</pre>" in html, "a plain code block must be escaped, not interpreted"


def test_diagram_source_is_folded_and_the_figure_stays_primary():
    html = build_html(
        "Claims",
        "### 7.2 Process Diagram\n\n```mermaid\nflowchart TD\n  A-->B\n```\n",
        [{"title": "Claim flow", "code": "flowchart TD\n  A-->B", "svg": '<svg viewBox="0 0 10 10"></svg>'}],
    )
    body = html.split("<main>", 1)[1]
    assert '<figure class="diagram"' in body, html
    assert "<iframe" in body, "the diagram renders in its own frame, so its style block cannot collide"
    assert body.index("<iframe") < body.index("<details"), "the picture comes first, the source folds after it"
    assert "flowchart TD" in body, "the Mermaid source rides with its own figure"


def test_a_table_without_a_separator_row_stays_plain_text():
    # A single pipe-delimited line is not a table; turning it into <thead><tbody> with no rows would
    # produce a header-only table that reads as a broken document.
    html = markdown_to_html("| one | two |\n", [])
    assert "<table>" not in html
    assert "<p>| one | two |</p>" in html


def test_duplicate_heading_titles_get_distinct_anchors():
    html = build_html("Portal", "## Setup\n\nbody\n\n## Setup\n\nmore\n", [])
    assert 'id="setup"' in html and 'id="setup-2"' in html, html
    assert '<a href="#setup-2">Setup</a>' in html, "the Contents nav must link to every occurrence"


def test_a_subsection_carries_one_number_in_markdown_html_and_typst():
    """The number is written once, into the heading text, and no renderer may invent its own.

    `assemble_spec` puts `4.2` in the heading (`number_subsections`), so the formats agree only because each one
    is prevented from numbering on its own. Typst is the format that numbers by default: leave it on and a reader
    sees `4.2 4.2 Performance and Capacity` in the PDF while the HTML shows one number, and a citation to "4.2"
    stops naming one thing.
    """
    markdown = "## 4 Quality Attributes\n\n### 4.2 Performance and Capacity\n\nRows matter.\n"

    html = build_html("Claims", markdown, [])
    assert '<h3 id="4-2-performance-and-capacity">4.2 Performance and Capacity</h3>' in html, html
    assert '<a href="#4-2-performance-and-capacity">4.2 Performance and Capacity</a>' in html, (
        "the contents entry must link to the numbered heading, not to a renumbered one"
    )
    assert html.count("4.2 Performance and Capacity") == 2, "heading plus contents entry, nothing else"

    typst = build_typst_source("Claims", "Draft v0.1", "2026-11-23", "Draft", markdown_to_typst(markdown))
    assert "=== 4.2 Performance and Capacity" in typst, typst
    assert "set heading(numbering: none)" in typst, "Typst numbers headings itself unless told not to"


def test_lists_and_quotes_survive_inline_markup():
    html = markdown_to_html(
        "- **bold** item\n  1. nested\n> quoted *text*\n[link](https://example.com)",
        [],
    )
    assert "<strong>bold</strong>" in html
    assert "<em>text</em>" in html
    assert '<a href="https://example.com">link</a>' in html
    assert "<blockquote>" in html


def test_consecutive_list_items_group_into_one_list():
    # One <ol> with N <li>s — not N separate lists each restarting at "1." (the regression that
    # made every In Scope / Open Questions item display as "1.").
    html = markdown_to_html("1. one\n2. two\n3. three\n", [])
    assert html.count("<ol>") == 1, html
    assert html.count("</ol>") == 1, html
    assert html.count("<li>") == 3, html
    assert not re.search(r"</ol>\s*<ol>", html), "consecutive items must not split into sibling lists"


def test_nested_list_item_stays_inside_its_parent():
    html = markdown_to_html("- parent\n  - child\n- next\n", [])
    parent_at = html.index("<li>parent")
    child_at = html.index("<li>child")
    next_at = html.index("<li>next")
    assert parent_at < child_at < next_at, html
    assert "<ul>" in html[parent_at:child_at], "the child list must open inside the parent item"
    assert html.count("<ul>") == 2 and html.count("</ul>") == 2, html  # outer list + nested child list


def test_a_ordered_run_followed_by_a_blank_line_then_ordered_run_is_two_lists():
    html = markdown_to_html("1. a\n2. b\n\n1. c\n", [])
    assert html.count("<ol>") == 2, html


def test_deliverable_uses_a_two_column_sticky_sidebar_layout():
    html = build_html("Portal", "## Scope\n\nbody\n\n### In Scope\n\nbody\n", [])
    assert '<div class="layout">' in html, "document must use the two-column layout wrapper"
    assert '<aside class="toc"' in html, "contents must be a sidebar, not an in-flow block"
    assert "<main><article>" in html, "body must sit in the second column"
    assert "position:sticky" in html and "grid-template-columns" in html, "CSS must make the sidebar sticky"
    assert 'li class="lvl1"' in html, "a ### subsection TOC entry must be indented one level"
    assert "@media print" in html and "aside.toc { display:none }" in html, "sidebar hidden when printing"
    assert "IntersectionObserver" in html, "scroll-spy marks the active section"


def test_the_reading_column_fills_the_page_and_lists_indent_inside_the_measure():
    #: The live run's reader asked for the AutoGen look: content and tables use the whole column.
    html = build_html("Portal", "## Scope\n\nbody\n", [])
    assert "max-width:820px" not in html, "the reading column must not be capped inside a wide page"
    assert "main { min-height:100vh; min-width:0 }" in html, "the grid column must be able to fill and shrink"
    assert "p, ul, ol, table, blockquote, figure { max-width:none }" in html
    assert "ul, ol { margin:1em 0; padding-left:1.4rem }" in html, "bullets and numbering sit inside the measure"
    assert "table { border-collapse:collapse; width:100%" in html, "a table spans the reading column"
    assert "thead th { position:sticky; top:0; z-index:1 }" in html, "a scrolled register table keeps its header"
    assert ".table-scroll { overflow-x:auto" in html, "a wide table scrolls inside its own wrapper"


def test_a_wide_register_table_gets_its_own_scroll_wrapper():
    header = "| " + " | ".join(f"Column {index}" for index in range(9)) + " |"
    separator = "|" + "---|" * 9
    row = "| " + " | ".join(str(index) for index in range(9)) + " |"
    html = markdown_to_html("\n".join([header, separator, row, row]), [])
    assert html.count('<div class="table-scroll">') == html.count("<table") == 1, html
    assert html.index('<div class="table-scroll">') < html.index("<table"), "the wrapper holds the table"
    assert html.index("</div>") > html.index("</table>"), "the wrapper closes after the table"


def test_toc_skips_a_literal_contents_heading():
    html = build_html("Portal", "## Contents\n\nintro\n\n## Scope\n\nbody\n", [])
    assert '<a href="#contents"' not in html, "the sidebar links to sections, not to itself"
    assert '<a href="#scope">Scope</a>' in html


def test_render_spec_pdf_reports_why_it_used_the_fallback(tmp_path: Path, monkeypatch):
    import ba_agent.artifacts as artifacts

    monkeypatch.setattr(artifacts, "find_typst", lambda: None)

    result = render_spec_pdf("## Section\n\nSome body text.", tmp_path / "spec.pdf", title="Spec")
    assert result["engine"] == "reportlab", result
    assert result.get("fallback_reason") == "typst binary not found", result
    assert (tmp_path / "spec.pdf").exists()


def test_pdf_engine_names_the_engine_the_machine_has():
    name = pdf_engine()
    assert name in {"typst", "reportlab", "none"}, name


def test_html_qa_flags_a_contents_block_that_links_nowhere(tmp_path: Path):
    from ba_agent.artifacts.qa import audit_html

    good = build_html("Portal", "## Scope\n\nbody\n\n## Risks\n\nbody\n", [])
    (tmp_path / "good.html").write_text(good, encoding="utf-8")
    verdict = audit_html(tmp_path / "good.html")
    assert verdict["ok"], verdict["warnings"]
    assert verdict["checks"]["toc_links"] == 2

    broken = good.replace('href="#risks"', 'href="#nonexistent"')
    (tmp_path / "broken.html").write_text(broken, encoding="utf-8")
    verdict = audit_html(tmp_path / "broken.html")
    assert not verdict["ok"]
    assert "nonexistent" in verdict["checks"]["unresolved_links"], verdict["checks"]
    assert any("anchors that do not exist" in warning for warning in verdict["warnings"])

    (tmp_path / "empty.html").write_text("<main><h1>Spec</h1></main>", encoding="utf-8")
    verdict = audit_html(tmp_path / "empty.html")
    assert not verdict["ok"]
    assert "no Contents navigation block" in verdict["warnings"]


def test_html_qa_flags_diagram_line_break_markup_in_reader_text():
    """The audit has to be able to say what the live leg proved it could not see.

    `docs/baseline/17-live-oracle-leg-findings.md` §4: `audit_html` returned `text_leaks: []` over a deliverable
    printing 96 of them. The committed control below is the same shape, four occurrences, and it must fail.
    """

    from ba_agent.artifacts.qa import audit_html

    verdict = audit_html(Path(__file__).parent / "fixtures" / "deliverables" / "label_markup_leaky.html")
    assert not verdict["ok"], verdict["warnings"]
    assert any(leak.endswith("x4") for leak in verdict["checks"]["text_leaks"]), verdict["checks"]
    assert any("unrendered markup" in warning for warning in verdict["warnings"]), verdict["warnings"]


def test_html_qa_does_not_flag_markup_in_diagram_source_the_deliverable_shows():
    """Shown diagram source is correct text, so the new rule must not turn every figure into a failure.

    `audit_html` strips tags and *then* unescapes, so the exemption has to happen first: the disclosure holds the
    Mermaid source escaped, and unescaped it is exactly the markup the rule hunts.
    """

    from ba_agent.artifacts.qa import audit_html

    verdict = audit_html(Path(__file__).parent / "fixtures" / "deliverables" / "label_markup_source_only.html")
    assert verdict["ok"], verdict["warnings"]
    assert verdict["checks"]["mermaid_source_blocks"] == 1
    assert verdict["checks"]["text_leaks"] == []


def test_html_qa_reports_an_unreadable_deliverable_instead_of_raising(tmp_path: Path):
    from ba_agent.artifacts.qa import audit_html

    verdict = audit_html(tmp_path / "does-not-exist.html")
    assert verdict["ok"] is False
    assert verdict["warnings"] == ["HTML deliverable is unreadable"]
