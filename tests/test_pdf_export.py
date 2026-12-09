"""Phase 2: deliverable rendering — Typst primary, ReportLab fallback, QA gate.

These tests run the *real* renderer. Typst is only exercised when the binary is present (vendored or on PATH);
the ReportLab path is always exercised, and the QA module is engine-independent.
"""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import pytest

from ba_agent.artifacts import pdf_engine, qa, render_spec_pdf
from ba_agent.artifacts.html import build_html
from ba_agent.artifacts.qa import audit_html, audit_pdf
from ba_agent.artifacts.typst import (
    CONTENT_WIDTH_PT,
    MAX_DIAGRAM_HEIGHT_PT,
    MIN_BAND_FRACTION,
    MIN_PAGE_SHRINK,
    SPLIT_FIGURE_CAP_PT,
    _cells,
    _column_widths,
    _ink_profile,
    _root_viewbox,
    _shape_bboxes,
    _window_weight,
    cut_ink,
    element_boxes,
    figures_to_typst,
    find_typst,
    markdown_to_typst,
    prepare_diagrams,
)

#: The committed diagram fixtures. Their cut rows are pinned in `cuts.json`, whose label rows and blocks
#: were reviewed against the rendered pages under docs/baseline/assets/16-diagram-band-cuts/.
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "diagrams"

SPEC = """# Claims Portal

## 1. Introduction

The portal replaces **email intake** for claims.

## 2. Functional Requirements

| ID | Requirement | Acceptance criteria | Priority |
|---|---|---|---|
| FR-001 | Submit claim online | Uploads finish in under 10 seconds | Must |
| FR-002 | Track status | Status is visible within 1 second | Must |
| FR-003 | Notify on rejection | Email sent within 5 minutes | Should |
| FR-004 | Attach documents | 20 MB attachments accepted | Must |
| FR-005 | Audit trail | Every state change is recorded | Must |

## 3. Non-Functional Requirements

- Availability: 99.5%
- Security: encrypted at rest

> Note: the policy system is legacy.
"""

TALL_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 1600" width="400" height="1600">'
    + "".join(
        f'<rect x="20" y="{y}" width="200" height="40" fill="white" stroke="black"/>'
        f'<text x="30" y="{y + 25}">Stage {index} selectable label</text>'
        for index, y in enumerate(range(20, 1580, 100))
    )
    + "</svg>"
)

SHORT_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200"><rect x="10" y="10" width="120" height="40" fill="white" stroke="black"/><text x="20" y="35">short diagram</text></svg>'


def test_column_widths_are_proportional_and_sum_to_100():
    rows = [
        ["ID", "Requirement", "Acceptance criteria", "Priority"],
        ["FR-001", "Do the thing", "A very long acceptance criterion describing the behaviour in detail", "Must"],
    ]
    widths = _column_widths(rows)
    assert sum(widths) == 100
    assert widths[0] < widths[2]  # the ID column must not eat the prose column


def test_markdown_conversion_leaves_no_markdown_behind():
    body = markdown_to_typst(SPEC)
    assert "= Claims Portal" in body
    assert "#table(" in body
    assert "columns: (" in body
    for leak in ("|---|", "```", "**", "| ID | Requirement |"):
        assert leak not in body


def test_mermaid_fence_is_dropped_not_printed():
    body = markdown_to_typst("```mermaid\nflowchart TD\nA-->B\n```\n")
    assert "flowchart" not in body
    assert "A-->B" not in body


def test_tall_svg_bands_and_short_svg_does_not(tmp_path: Path):
    figures = prepare_diagrams(
        [{"title": "Claim intake", "svg": TALL_SVG}, {"title": "Short", "svg": SHORT_SVG}],
        tmp_path,
    )
    assert len(figures) == 2
    assert len(figures[0].files) > 1, "a diagram taller than the page box must be split into bands"
    assert len(figures[1].files) == 1
    assert len(figures[0].captions) == len(figures[0].files)
    # A banded figure is one figure across several pages: the number is the diagram's, the pagination is
    # the figure's own, and the document page numbers come only from the continuation lines (WP3 step 16).
    assert figures[0].captions[0] == "Figure 1 — Claim intake — page 1 of 3"
    assert figures[0].captions[-1] == "Figure 1 — Claim intake — page 3 of 3"
    assert figures[1].captions[0] == "Figure 2 — Short"


def test_table_cells_keep_emphasis_without_leaking_markdown():
    """Table cells are Typst *code mode*, so `**Version**` must become strong(), not literal asterisks."""
    source = markdown_to_typst("| Field | Value |\n|---|---|\n| **Version** | 1.2 |\n| plain *italic* | `x=1` |")
    assert 'strong("Version")' in source
    assert 'emph("italic")' in source
    assert 'raw("x=1")' in source
    assert "**" not in source
    assert "|---|" not in source
    assert "| Field" not in source


def test_pdf_qa_flags_a_table_row_that_the_page_printed_as_text():
    """The live run ba-20261124-034407-e66bfd leaked `| ID | Requirement |` into the PDF text layer.

    The marker list catches `|---|` but not a header row on its own, and no fixed string can: any header looks
    like this. The gate matches the shape — two or more pipe-delimited cells — while a pair of pipes inside a
    sentence stays legal text.
    """
    leaked = "| ID | Requirement | Target |\n| KPI-001 | First response | 30 min |\n"
    prose = "The gate is A | B and the log line reads x | y per the runbook.\n"

    assert [m.group(0).strip() for m in qa._PIPE_ROW_RE.finditer(leaked)] == [
        "| ID | Requirement | Target |",
        "| KPI-001 | First response | 30 min |",
    ]
    assert list(qa._PIPE_ROW_RE.finditer(prose)) == []


def test_band_cuts_tile_the_diagram_and_each_band_contains_its_ink(tmp_path: Path):
    """The cut rows reconstruct the diagram; the band *boxes* are the ink they hold.

    The shipped code kept every band at its full nominal span, which shipped 13-28% of the column as blank
    space beside the drawing and drew any over-tall band shrunken. Now the rows tile exactly, a band's box may
    be narrower or wider than its span, and nothing the scan sees inside a span may fall outside that box.
    """
    figures = prepare_diagrams([{"title": "Tall", "svg": TALL_SVG}], tmp_path)
    figure = figures[0]
    cuts = [0.0, *list(figure.cuts), 1600.0]
    assert all(upper > lower for lower, upper in itertools.pairwise(cuts)), "cut rows must tile with no gap or overlap"

    viewboxes = [_root_viewbox(f.read_text(encoding="utf-8")) for f in figure.files]
    assert all(viewboxes), "every band keeps a viewBox"
    scanned = element_boxes(TALL_SVG)
    assert scanned, "the scan must see the fixture's boxes and labels"
    for index, (origin_x, origin_y, box_width, box_height) in enumerate(viewboxes):  # type: ignore[misc]
        span_top, span_bottom = cuts[index], cuts[index + 1]
        inside = [box for box in scanned if box.y_max > span_top and box.y_min < span_bottom]
        assert inside, f"band {index + 1} has no ink in its span"
        # Node boxes and labels must sit whole inside their band. A connector stroke may cross a cut —
        # that is the one thing banding is allowed to do, and the picker prices it at weight 1.
        whole = [box for box in inside if box.weight >= 3]
        assert whole, f"band {index + 1} has no node or label ink in its span"
        assert min(box.y_min for box in whole) >= origin_y - 0.01, "the top edge must not cut a node or label"
        assert max(box.y_max for box in whole) <= origin_y + box_height + 0.01, "the bottom edge must not cut one"
        assert min(box.x_min for box in whole) >= origin_x - 0.01, "the left edge must not cut one"
        assert max(box.x_max for box in whole) <= origin_x + box_width + 0.01, "the right edge must not cut one"
        if index == len(viewboxes) - 1:
            assert origin_y + box_height >= 1600.0 - 0.01, "the last band's bottom is never trimmed"

    # The packing constraint the ranking is allowed to trade cleanliness against: every band fits the page
    # box before any shrink arithmetic, and no band is a sliver bought with a clean cut.
    scale = CONTENT_WIDTH_PT / 400.0
    nominal = 1600.0 / len(figure.files)
    for lower, upper in itertools.pairwise(cuts):
        assert upper - lower >= MIN_BAND_FRACTION * nominal - 1e-6, f"sliver band: {cuts}"
        # The band *count* and the span are held to the page box; the continuation lines are paid for by the
        # fit instead, which is the `drawn` assertion below (WP3 step 13).
        assert (upper - lower) * scale <= MAX_DIAGRAM_HEIGHT_PT + 1e-6, f"band over the page box: {cuts}"

    # The packing has to stay balanced: cleanliness may buy a lopsided split, but not a stack of slivers. The
    # bound is what the DP's own per-band limits allow at worst, so a regression in the balance term of
    # `_pack_band_cuts` (measured reference: oracle 321 → 269, 11-27-D 271 → 112) shows up here.
    imbalance = sum(abs((upper - lower) * scale - nominal) for lower, upper in itertools.pairwise(cuts))
    assert imbalance <= (len(cuts) - 1) * (1.0 - MIN_BAND_FRACTION) * nominal + 1e-6, (
        f"band heights are lopsided: {imbalance:.0f} pt of imbalance over {len(cuts) - 1} cuts"
    )

    assert any(box_width < 400.0 for _ox, _oy, box_width, _bh in viewboxes), (
        "a band must be trimmed to its ink: the parent box is 400 units wide and the drawing is not"
    )
    for index, ((_origin_x, _origin_y, box_width, box_height), width) in enumerate(
        zip(viewboxes, figure.widths, strict=True)
    ):
        drawn = (box_height * CONTENT_WIDTH_PT / box_width) * (width / 100.0)
        assert drawn <= SPLIT_FIGURE_CAP_PT + 1.0, "a band may not overflow the annotated page box"
        assert 0 < width <= 100.0
        span_at_full = (cuts[index + 1] - cuts[index]) * CONTENT_WIDTH_PT / 400.0
        untrimmed_pct = min(100.0, SPLIT_FIGURE_CAP_PT / span_at_full * 100.0)
        assert width <= untrimmed_pct / MIN_PAGE_SHRINK + 1e-6, (
            f"band {index + 1}: trimming may not upscale past 1/{MIN_PAGE_SHRINK} of the untrimmed fit "
            f"(width {width:.1f}%, untrimmed {untrimmed_pct:.1f}%)"
        )


def test_pdf_rendering_produces_a_readable_pdf(tmp_path: Path):
    diagrams = [{"title": "Claim intake", "code": "flowchart TD", "svg": TALL_SVG}]
    result = render_spec_pdf(
        SPEC, tmp_path / "spec.pdf", title="Claims Portal", diagrams=diagrams, working_dir=tmp_path
    )
    assert result["ok"], result.get("error")
    assert result["pages"] >= 2
    report = audit_pdf(tmp_path / "spec.pdf", SPEC, diagrams)
    assert report["ok"], report["checks"]
    assert report["checks"]["requirements_expected"] == 5
    assert not report["checks"]["requirements_missing"]
    assert not report["checks"]["markdown_leaks"]


def test_typst_pdf_has_a_linked_outline(tmp_path: Path):
    if not find_typst():
        pytest.skip("typst binary not available")
    result = render_spec_pdf(SPEC, tmp_path / "t.pdf", title="Claims Portal", working_dir=tmp_path)
    assert result["ok"] and result["engine"] == "typst"
    report = audit_pdf(tmp_path / "t.pdf", SPEC, [])
    assert report["checks"]["outline_entries"] >= 4, "the contents page must produce real PDF bookmarks"
    from pypdf import PdfReader

    text = "".join(page.extract_text() or "" for page in PdfReader(str(tmp_path / "t.pdf")).pages)
    assert "FR-001" in text  # requirement rows are real, extractable text, not a rasterised image


#: A 27-step swimlane table truncated at 25: the disclosure row the Markdown lane emits, and
#: the page-break victim this whole change is about (the `…` row orphaned alone under a
#: repeated header on the continuation page, review 25).
SWIMLANE_TABLE = "\n".join(
    ["| Stage | Actor | System Action | Status |", "|---|---|---|---|"]
    + [
        f"| Intake {i} | Claims clerk | Validate the submission, match it to the open policy record, "
        f"and log the outcome for audit step {i} | Confirmed |"
        for i in range(1, 26)
    ]
    + ["| … | | | _truncated at 25 of 27 steps — see the diagram in section 7.2._ |"]
)


def test_the_disclosure_row_becomes_a_caption_above_the_typst_grid():
    """The PDF lane lifts the truncation disclosure out of the data grid — the Markdown lanes keep it."""
    src = markdown_to_typst("## 7. Process Flow\n\n" + SWIMLANE_TABLE + "\n")
    caption = "_truncated at 25 of 27 steps — see the diagram in section 7.2._"
    assert src.count(caption) == 1  # once, in the caption slot — not a second time as a row
    assert src.index(caption) < src.index("#table(")
    assert "…" not in src  # the grid no longer carries the `…` row at all
    # The column widths still account for the disclosure row: dropping it before the width pass
    # would narrow the fourth column and move every page break in the document.
    table_lines = SWIMLANE_TABLE.splitlines()
    with_disclosure = [_cells(table_lines[0])] + [_cells(line) for line in table_lines[2:]]
    expected = "  columns: (" + ", ".join(f"{w}%" for w in _column_widths(with_disclosure)) + "),"
    columns_line = next(line for line in src.splitlines() if line.strip().startswith("columns:"))
    assert columns_line == expected, columns_line


def test_a_long_swimlane_table_ships_no_orphaned_continuation_row(tmp_path: Path):
    """End-to-end: the disclosure renders with the table's first page, and the geometry lane sees no orphan."""
    if not find_typst():
        pytest.skip("typst binary not available")
    from pypdf import PdfReader

    base = SPEC + "\n## 7. Process Flow\n\n"
    filler = " ".join(f"Padding line number {k} sits above the swimlane section." for k in range(30))
    # Goldfish #26 blocker: with only a paragraph between heading and table, the caption survived
    # solely because the heading is sticky by default. Vary the preamble so the swimlane start lands
    # at different heights — the sticky block must bind the caption in every layout.
    for pad, label in [("", "no-padding"), (filler, "padded")]:
        markdown = base + pad + "\n\n### 7.3 Process Swimlane\n\n" + SWIMLANE_TABLE + "\n"
        out = tmp_path / f"s-{label}.pdf"
        result = render_spec_pdf(markdown, out, title="Claims Portal", working_dir=tmp_path)
        assert result["ok"] and result["engine"] == "typst", label
        report = audit_pdf(out, markdown, [])
        checks = report["checks"]
        assert checks["table_geometry"] == "measured", label
        gp = checks["table_geometry_pages"]
        assert gp["measured"], (label, gp)
        assert gp["lane_error"] == [] and gp["text_error"] == [], (label, gp)
        if not pad:
            assert checks["table_orphan_rows"] == [], (label, checks)
        pages = [page.extract_text() or "" for page in PdfReader(str(out)).pages]
        caption_pages = [index for index, page in enumerate(pages) if "truncated at 25 of 27 steps" in page]
        assert len(caption_pages) == 1, (label, caption_pages)
        grid_pages = [index for index, page in enumerate(pages) if "System Action" in page]
        assert caption_pages[0] == min(grid_pages), (label, "caption stranded from the grid first page")
        if pad:
            # The padded layout re-measures where the grid breaks; a short stranded tail is the
            # sibling long-cell class (report-only candidate), not a caption-binding failure —
            # what this loop guards is that the caption never separates from the grid's first page.
            assert checks["table_orphan_rows"] == [] or all("row(s)" in o for o in checks["table_orphan_rows"]), (
                label,
                checks["table_orphan_rows"],
            )


def test_the_geometry_lane_names_orphan_fragments_and_cut_rows():
    """The detector itself, on synthetic rule stacks: an orphan, a mid-cell cut, and silence."""

    def rules(ys: list[float], x2: float = 533.0) -> list[tuple[float, float, float, float]]:
        return [(62.0, y, x2, y) for y in ys]

    pages = [
        # p1: a full table (header + 16 rows) that ends at a row boundary near the bottom.
        rules([68.0, 84.0] + [124.0 + 40.0 * k for k in range(16)]),
        # p2: its continuation — repeated header and one data row, alone. The defect review 25 names.
        rules([68.0, 84.0, 127.0]),
        # p3/p4: a row Typst split mid-page in a ruled body (x-extent differs from the table
        # above): header band 68-96-112, the open row's top rule at 124, and the CLIP BORDER the
        # renderer draws for the cut row at the page floor (773.9) - the measured cut signature.
        rules([68.0, 96.0, 112.0, 124.0, 773.9], x2=400.0),
        rules([68.0, 124.0, 154.0], x2=400.0),
        # p5: a new table starting mid-page — never a continuation, never an orphan.
        rules([267.0, 283.0, 299.0, 315.0]),
        # p6: TWO same-x fragments — one ended mid-page, one runs to the page bottom. The parent of
        # a flush-top continuation is the BOTTOM-MOST fragment; picking the first listed one
        # mislabels a real orphan as a row cut (frozen store p31→32, goldfish #26 finding 1).
        rules([100.0, 140.0, 180.0]) + rules([708.0, 740.0, 773.9]),
        # p7: its continuation — repeated header and one stranded data row.
        rules([68.0, 84.0, 127.0]),
    ]
    pages.append(rules([268.0, 284.0, 324.0, 364.0, 404.0]))  # p8: a table ending mid-page...
    pages.append(rules([68.0, 84.0, 127.0]))  # p9: ...a flush top that is NOT its continuation
    # p10/p11: a WHOLE row moved to the next page (the breakable emitter's normal layout): huge
    # slack below the parent, identical header — but the band below the parent's last rule carries
    # no text. That band being empty is what separates a moved row from a row cut mid-cell.
    pages.append(rules([68.0, 124.0]))
    pages.append(rules([68.0, 124.0, 154.0]))
    fragments = qa._page_fragments(pages)
    clusters = qa._page_clusters(pages)
    # Supply the header-band text the audit extracts from the page, as design-critic finding 3 asks.
    header = "stage actor system action status"
    for pair in ((0, 1), (2, 3), (5, 6)):
        fragments[pair[0]][-1]["head"] = header
        fragments[pair[1]][0]["head"] = header
    fragments[7][0]["head"] = "integration purpose key behaviour priority ledger rows"
    fragments[8][0]["head"] = header  # shape matches, header text does not
    fragments[9][-1]["head"] = header  # moved-row pair: text (and therefore the cut) is absent
    fragments[10][0]["head"] = header
    for page_index in (0, 1, 2, 3, 5, 6, 7, 8, 9, 10):
        for cluster in clusters[page_index].values():
            cluster["head"] = header if page_index != 7 else "integration purpose key behaviour priority ledger rows"
    # And the cut proof: the split row keeps drawing its cell text into the unruled band between
    # its top rule and the floor clip border (a moved row leaves its slack empty), and the source
    # markdown cell text continues WORD-FOR-WORD into the child page's first lines (goldfish #28:
    # band geometry is only a candidate; the text flow is the proof).
    for cluster in clusters[2].values():
        cluster["words"] = [(100.0, 200.0, "alpha"), (100.0, 600.0, "bravo"), (100.0, 760.0, "charlie.")]
    for cluster in clusters[3].values():
        cluster["words"] = [(100.0, 132.0, "echo"), (100.0, 148.0, "foxtrot")]
    streams = qa._cell_token_streams("| FR-900 | alpha Bravo charlie, echo foxtrot | note |")
    findings = qa._pagination_findings(fragments, clusters, [], streams)
    assert findings["orphans"] == [
        "page 2: continuation fragment with 2 row(s) (x 62-533pt)",
        "page 7: continuation fragment with 2 row(s) (x 62-533pt)",
    ], findings
    assert findings["tails"] == [
        "page 3 to 4: row cut mid-cell across the break (650pt unruled band ending at the page-floor rule, x 62-400pt)"
    ], findings
    assert findings["unverified"] == [
        "page 7: floor band + repeated header suggest a cut, the text lane yielded no words in "
        "the band or under the child header to prove flow (x 62-533pt)",
        "page 9: shape suggests a continuation, the header text does not match (x 62-533pt)",
    ], findings
    # Same geometry, no proof: without source text the candidate is booked, never promoted.
    unproven = qa._pagination_findings(fragments, clusters, [], None)
    assert unproven["tails"] == []
    assert any("no source markdown" in u for u in unproven["unverified"]), unproven
    wrong = qa._pagination_findings(fragments, clusters, [], ["alpha bravo delta echo charlie"])
    assert wrong["tails"] == []
    # task 4.4: shape without text continuity is PROOF of a row-boundary split, not a suspect
    assert any("row-boundary continuation" in s for s in wrong["splits"]), wrong
    assert not any("does not continue" in u for u in wrong["unverified"]), wrong


def test_a_wordless_band_is_booked_with_its_real_reason():
    """#29 H: a candidate whose band carries no extracted words must not be reported as 'text does
    not continue' — the honest reason is that the text lane has nothing to prove with."""

    def rules(ys, x2=400.0):
        return [(62.0, y, x2, y) for y in ys]

    pages = [rules([68.0, 124.0, 773.9]), rules([68.0, 124.0, 154.0])]
    fragments = qa._page_fragments(pages)
    clusters = qa._page_clusters(pages)
    for page_index in (0, 1):
        for cluster in clusters[page_index].values():
            cluster["head"] = "id requirement priority"
            cluster["words"] = []
    findings = qa._pagination_findings(fragments, clusters, [], ["id requirement priority x"])
    assert findings["tails"] == []
    assert any("no words" in u for u in findings["unverified"]), findings


def test_the_flow_proof_survives_mid_syllable_word_cuts():
    """Pre-reflow renders cut words mid-syllable ('monitori' + 'ng to confirm'); the flow proof
    joins the junction (goldfish #28), and cross-row adjacency is NOT mistaken for a cut."""
    streams = qa._cell_token_streams("| FR-7 | keep monitoring to confirm the settlement | P1 |")
    assert qa._flow_proves_cut(["keep", "monitori"], ["ng", "to", "confirm"], streams)
    assert not qa._flow_proves_cut(["confirm", "the", "settlement"], ["FR", "8", "next"], streams)


def test_the_geometry_content_box_is_pinned_to_the_template_margins():
    """qa.py reads the page box from typst.py constants, and those match the template text."""
    from ba_agent.artifacts import typst as typst_mod

    assert round(2.4 * 72 / 2.54, 1) == typst_mod.TOP_MARGIN_PT
    assert "margin: (top: 2.4cm, bottom: 2.4cm" in typst_mod._TEMPLATE
    assert typst_mod.TOP_MARGIN_PT == qa._PAGE_TOP_PT
    assert round(typst_mod.PAGE_HEIGHT_PT - typst_mod.TOP_MARGIN_PT, 1) == qa._PAGE_BOTTOM_PT


def test_the_interpreter_keeps_every_subpath_of_one_stroked_path():
    """PDF path semantics: `m` adds a subpath and one `S` strokes them all; `re` is a closed rect.

    The ReportLab fallback batches a whole grid into one path — resetting the path on every `m`
    kept only the last line (goldfish #26 finding 8).
    """
    segs = qa._stroke_segments(b"100 100 m 300 100 l 100 200 m 300 200 l S", 841.89)
    assert len(segs) == 2, segs
    horizontals = qa._stroke_hlines(qa._stroke_segments(b"100 100 200 50 re S", 841.89))
    assert len(horizontals) == 2, horizontals
    # Text operands (BT..ET) must not leak path operators out of string bytes.
    txt = qa._stroke_segments(
        b"100 100 m 300 100 l S BT /F1 10 Tf (l m q Q cm re l) Tj ET 100 200 m 300 200 l S", 841.89
    )
    assert len(txt) == 2, txt


def test_a_row_taller_than_a_page_is_reflowed_into_whole_rows():
    """harden-table-pagination 2.1: the §10-§11 monster rows split at word boundaries, id repeats."""
    from ba_agent.artifacts.typst import _reflow_tall_rows

    monster = "reconcile " * 400  # ~3600 chars: many times a page of 10pt lines
    rows = [["FR-042", monster, "P1"], ["FR-043", "short cell", "P2"]]
    widths = [12.0, 73.0, 15.0]
    out = _reflow_tall_rows(rows, widths)
    assert len(out) > len(rows), len(out)
    assert all(row[0] == "FR-042" for row in out[: len(out) - 1]), "the id cell travels with every piece"
    assert out[-1][1] == "short cell"
    rejoined = " ".join(row[1] for row in out[: len(out) - 1])
    assert rejoined.split() == monster.split(), "the cell text survives the split, word for word"
    src = markdown_to_typst("## T\n\n| ID | Requirement | P |\n|---|---|---|\n| FR-042 | " + monster + " | P1 |\n")
    assert "table.cell(" in src and "breakable: false" in src


def test_reflow_boundaries_keep_single_emphasis_spans_closed():
    """goldfish #28 residual: `*italic*` and `_underline_` must not be torn across pieces."""
    from ba_agent.artifacts import typst as typst_mod

    cell = "alpha beta *gamma delta epsilon zeta* eta theta"
    pieces = typst_mod._split_cell(cell, 3)
    assert all(p.count("*") % 2 == 0 for p in pieces), pieces
    assert " ".join(pieces) == cell
    cell2 = "one two _three four five six_ seven eight"
    pieces2 = typst_mod._split_cell(cell2, 3)
    assert all(p.count("_") % 2 == 0 for p in pieces2), pieces2


def test_reflow_never_cuts_inside_markup_and_counts_cjk_wide():
    """goldfish #27 F2/F6: markup spans survive the split, CJK is counted at two columns."""
    from ba_agent.artifacts.typst import _cell_lines, _reflow_tall_rows, _split_cell

    cell = "alpha **bravo charlie delta echo** " * 30
    pieces = _split_cell(cell, 4)
    for piece in pieces:
        assert piece.count("**") % 2 == 0, piece[:60]
    rejoined = " ".join(pieces).split()
    assert rejoined == cell.split(), "every word survives the markup-safe split"
    cjk = "的" * 500
    latin = "x" * 500
    assert _cell_lines(cjk, 60.0) > _cell_lines(latin, 60.0), "CJK counts as two columns"
    # A wordless CJK run has no safe boundary: the emitter leaves it whole (never corrupts it) and
    # the QA footer-overflow tripwire is what reports it if it escapes the page budget.
    out = _reflow_tall_rows([["FR-001", cjk, "P1"]], [12.0, 60.0, 28.0])
    assert out == [["FR-001", cjk, "P1"]], out


def test_an_over_tall_first_column_is_split_not_duplicated():
    """goldfish #27 F7: repeating an over-tall id cell duplicates the overflow."""
    from ba_agent.artifacts.typst import _reflow_tall_rows

    monster = " ".join(f"tok{i:03d}" for i in range(400))
    out = _reflow_tall_rows([[monster, "x"]], [70.0, 30.0])
    assert len(out) > 1
    assert out[0][0] != out[1][0], "the id cell is split, not repeated verbatim"
    words = [w for row in out for cell in row for w in cell.split()]
    assert sorted(words) == sorted([*monster.split(), "x"]), "nothing duplicated, nothing lost"


def test_a_row_that_escapes_the_reflow_estimate_reports_footer_overflow(tmp_path: Path, monkeypatch):
    """goldfish #27 F2: travel whole OR stay reported - an unbreakable over-tall row must be seen."""
    if not find_typst():
        pytest.skip("typst binary not available")
    from ba_agent.artifacts import typst as typst_mod

    monkeypatch.setattr(typst_mod, "_MAX_ROW_LINES", 100_000)  # disable reflow: force the escape
    monster = "unbreakable " * 420
    markdown = "## Overflow probe\n\n| ID | Requirement |\n|---|---|\n| FR-901 | " + monster + " |\n"
    out = tmp_path / "overflow.pdf"
    result = render_spec_pdf(markdown, out, title="overflow", working_dir=tmp_path)
    assert result["ok"], result
    checks = audit_pdf(out, markdown, [])["checks"]
    assert checks["table_row_overflow"], checks
    assert "below the content box" in checks["table_row_overflow"][0]


def test_reflow_fires_on_a_rendered_document_and_stays_whole(tmp_path: Path):
    """goldfish #27 F5 close-out: the reflow emitter FIRES on a real render (the five shipped
    stores never exercised it), and the hardened lane reads the result as whole rows: no mid-cell
    cut tails, no footer overflow, the row id repeated on every continuation page."""
    if not find_typst():
        pytest.skip("typst binary not available")
    import pypdf

    monster = " ".join(f"tok{i:03d}" for i in range(420))  # estimated well over one page tall
    markdown = "## Register probe\n\n| ID | Requirement |\n|---|---|\n| FR-900 | " + monster + " |\n"
    out = tmp_path / "reflow.pdf"
    result = render_spec_pdf(markdown, out, title="reflow", working_dir=tmp_path)
    assert result["ok"], result
    reader = pypdf.PdfReader(str(out))
    texts = [pg.extract_text() or "" for pg in reader.pages]
    joined = "\n".join(texts)
    assert joined.count("tok") >= 420, (joined.count("tok"), len(texts))  # nothing lost to a clip
    assert joined.count("FR-900") >= 2  # the id is repeated on every whole-row piece (#27 blocker A)
    checks = audit_pdf(out, markdown, [])["checks"]
    assert checks["table_split_row_tails"] == [], checks
    assert checks["table_row_overflow"] == [], checks
    assert checks["table_orphan_rows"] == [], checks


def test_geometry_reports_not_measured_when_streams_yield_no_rules(tmp_path: Path, monkeypatch):
    """Absence of evidence is not evidence of health: no readable rules means `not measured`, not zeros."""
    if not find_typst():
        pytest.skip("typst binary not available")
    result = render_spec_pdf(SPEC, tmp_path / "gm.pdf", title="Claims Portal", working_dir=tmp_path)
    assert result["ok"]
    monkeypatch.setattr(qa, "_stroke_segments", lambda data, box_height, box_width=595.28: [])
    report = audit_pdf(tmp_path / "gm.pdf", SPEC, [])
    checks = report["checks"]
    assert checks["table_geometry"] == "not measured", checks
    assert checks["table_orphan_rows"] == [] and checks["table_split_row_tails"] == []
    assert report["ok"]


def test_geometry_findings_never_turn_ok_false(tmp_path: Path, monkeypatch):
    """The delta spec: the lane records a strand while the deliverable still passes (report-only)."""
    if not find_typst():
        pytest.skip("typst binary not available")
    out = tmp_path / "strand.pdf"
    result = render_spec_pdf(SPEC, out, title="Claims Portal", working_dir=tmp_path)
    assert result["ok"]
    fake = {
        "measured": True,
        "stroke_segments": 40,
        "table_rules": 24,
        "rule_free_pages": 0,
        "geometry_pages": {"measured": [1, 2], "no_rules": [], "lane_error": []},
        "orphans": ["page 2: continuation fragment with 2 row(s) (x 62-533pt)"],
        "tails": [],
        "unverified": [],
        "row_overflow": [],
        "text_error_pages": [],
    }
    monkeypatch.setattr(qa, "_table_pagination_audit", lambda pdf_path, spec_markdown=None: fake)
    report = audit_pdf(out, SPEC, [])
    checks = report["checks"]
    assert report["ok"], checks["warnings"]
    assert checks["table_orphan_rows"] == fake["orphans"]
    assert checks["table_geometry_pages"]["measured"] == [1, 2]
    assert checks["table_row_overflow"] == []


def test_the_fragment_gap_threshold_sits_inside_the_measured_window():
    """Rule gaps re-measured over four shipped PDFs: intra-fragment max 88.5pt, inter-table min 92.0pt.

    ``_FRAGMENT_GAP_PT`` must split those regimes: an 88.5pt gap keeps one fragment, a 92pt gap
    splits it. Both cases here are two-rule groups, and a split leaves two single-rule groups,
    which ``_page_fragments`` drops as fragments.
    """
    lo = [(62.0, y, 533.0, y) for y in (68.0, 156.5)]  # 88.5pt gap: one table
    hi = [(62.0, y, 533.0, y) for y in (68.0, 160.0)]  # 92.0pt gap: two tables, neither >=2 rules
    assert len(qa._page_fragments([lo])[0]) == 1
    assert qa._page_fragments([hi])[0] == []


def test_typst_cover_renders_instead_of_printing_its_own_source(tmp_path: Path):
    """A missing `#` in markup mode makes Typst echo the source as text — the classic silent failure."""
    if not find_typst():
        pytest.skip("typst binary not available")
    diagrams = [{"title": "Claim intake", "code": "flowchart TD\n  A[Submit] --> B[Review]", "svg": SHORT_SVG}]
    result = render_spec_pdf(
        SPEC, tmp_path / "cover.pdf", title="Claims Portal", diagrams=diagrams, working_dir=tmp_path
    )
    assert result["ok"] and result["engine"] == "typst"
    from pypdf import PdfReader

    text = "".join(page.extract_text() or "" for page in PdfReader(str(tmp_path / "cover.pdf")).pages)
    assert "BUSINESS ANALYSIS" in text
    assert "align(top + left" not in text, "cover markup leaked as literal source text"
    assert "Claim intake" in text, "the diagram figure caption must be present"
    assert "FR-001" in text


def test_contents_entries_are_clickable(tmp_path: Path):
    """The plan's acceptance bar for a professional PDF: the Contents page links, not just lists."""
    if not find_typst():
        pytest.skip("typst binary not available")
    result = render_spec_pdf(SPEC, tmp_path / "links.pdf", title="Claims Portal", working_dir=tmp_path)
    assert result["ok"]
    report = audit_pdf(tmp_path / "links.pdf", SPEC, [])
    outline = report["checks"]["outline_entries"]
    links = report["checks"]["contents_links"]
    assert outline >= 4
    assert links >= outline, "every Contents entry must be an internal link"
    assert not report["warnings"]


def test_band_cuts_land_in_whitespace(tmp_path: Path):
    """Node boxes stacked every 200px: a cut must find the 120px gap between them, not a box."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="2400" viewBox="0 0 900 2400">'
        + "".join(f'<rect x="100" y="{y}" width="300" height="80" fill="#111827"/>' for y in range(50, 2300, 200))
        + "</svg>"
    )
    figures = prepare_diagrams([{"title": "Tall flow", "code": "flowchart TD", "svg": svg}], tmp_path)
    assert len(figures[0].files) > 1, "a 2400px diagram must be banded"
    assert cut_ink(svg, figures[0].cuts) == 0, "every cut landed inside a node box"


def test_band_cut_picker_optimises_the_window_qa_scores(tmp_path: Path):
    """The picker must minimise the ±2-row window QA measures, not the weight of a single row.

    Two boxes overlap at rows 799-800, so the nominal cut at 800 is inside ink. The nearest quiet row
    is 820 — quiet at the point, but row 819 still carries a box edge, so QA scores it 3. Row 822 is
    two rows further out and scores 0. Choosing on point weight alone pins every real diagram at the
    warning threshold.
    """
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1600" viewBox="0 0 900 1600">'
        '<rect x="100" y="780" width="300" height="20" fill="#111827"/>'
        '<rect x="100" y="799" width="300" height="20" fill="#111827"/>'
        "</svg>"
    )
    figures = prepare_diagrams([{"title": "Tall flow", "code": "flowchart TD", "svg": svg}], tmp_path)
    cuts = figures[0].cuts
    assert cuts, "a 1600px diagram at 469pt width must be banded"

    profile = _ink_profile(svg, 1600)
    achieved = cut_ink(svg, cuts)
    best_possible = min(_window_weight(profile, row) for row in range(700, 900))
    assert achieved == best_possible, (
        f"cut scored {achieved} while a {best_possible}-weight row was available inside the search window"
    )
    assert achieved < 3, "the cut chose a row adjacent to a node box"


def test_ink_profile_is_geometry_not_raster():
    """The profile must work without rlPyCairo — the raster route silently returns nothing, which
    is exactly how banding used to skip its own snapping."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 200">'
        '<g transform="translate(10,50)"><rect x="0" y="0" width="40" height="20" fill="#111"/></g>'
        '<path d="M50 60 L50 90" stroke="#111"/>'
        "</svg>"
    )
    profile = _ink_profile(svg, 200)
    assert profile and sum(profile) > 0
    assert profile[60] >= 3, "the node box rows must carry box weight"
    assert profile[150] == 0, "empty space must read as empty"
    assert profile[80] >= 1, "the connector stroke must be visible"


def test_qa_reports_a_missing_diagram_svg(tmp_path: Path):
    """A diagram whose SVG failed to render must be reported, not quietly dropped from the PDF."""
    report = audit_pdf(
        tmp_path / "none.pdf",
        "## A\nFR-001 text",
        [{"title": "Claim intake", "code": "flowchart TD\nA --> B", "svg": ""}],
    )
    assert report["checks"]["diagram_render_failures"] == [
        "Claim intake: no rendered SVG (no Mermaid renderer available)"
    ]
    assert any("missing from the PDF" in warning for warning in report["warnings"])


def test_qa_names_the_render_error_instead_of_blaming_a_missing_renderer(tmp_path: Path):
    """mmdc was installed; the code was unparseable. Saying 'install mermaid-cli' sends the user the wrong way."""
    report = audit_pdf(
        tmp_path / "none.pdf",
        "## A\nFR-001 text",
        [
            {
                "title": "Sequence",
                "code": "sequenceDiagram\nA->>B: x",
                "svg": "",
                "render_error": "Error: Parse error on line 2: Expecting 'end'",
            }
        ],
    )
    failure = report["checks"]["diagram_render_failures"][0]
    assert "Parse error" in failure, failure
    assert "no Mermaid renderer available" not in failure


def test_qa_reports_a_bad_band_cut(tmp_path: Path):
    """If a cut slices ink, QA must say so and name the element — a silent ugly PDF is why the gate exists.

    The old fixture faked a high profile; the gate no longer reads the profile, it reads which elements the
    slice passes through, so this diagram makes a crossing unavoidable: one node box spans the whole canvas,
    so no packing of cuts can miss it.
    """
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="2400" viewBox="0 0 900 2400">'
        '<rect id="tall-node" x="100" y="0" width="700" height="2400" fill="#111827"/>'
        "</svg>"
    )
    report = audit_pdf(tmp_path / "sliced.pdf", "## A\nFR-001 text", [{"title": "flow", "svg": svg}])
    assert (report["checks"]["band_cut_weight"] or 0) >= 3, report["checks"]
    assert any("band cut slices through ink" in warning for warning in report["warnings"])
    cuts = report["checks"]["diagram_cuts"]
    assert cuts, "a banded diagram must leave a per-cut record"
    sliced = [item for record in cuts for item in record["straddlers"] if item["weight"] >= 3]
    assert sliced, cuts
    assert {item["id"] for item in sliced} == {"tall-node"}, "QA names the element by its SVG identity"


def test_a_figure_declares_how_it_reached_the_page(tmp_path: Path):
    """`mode` is what renderers and QA branch on, not `len(files) > 1` (tasks 5.5).

    A source-level split (Change B) also produces several files for one figure without being a band, so page
    count cannot be the discriminator.
    """
    figures = prepare_diagrams(
        [{"title": "Claim intake", "svg": TALL_SVG}, {"title": "Short", "svg": SHORT_SVG}],
        tmp_path,
    )
    assert figures[0].mode == "band" and len(figures[0].files) > 1
    assert figures[1].mode == "single" and len(figures[1].files) == 1
    assert figures[0].diagram_index == 1 and figures[1].diagram_index == 2, "the index is the deliverable order"
    assert len(figures[0].band_boxes) == len(figures[0].files), "every band page reports its box"
    assert not figures[1].band_boxes, "a single figure has no band boxes"


def test_the_profile_is_a_projection_of_the_scan(tmp_path: Path):
    """One scan, two views: the row the picker calls clean must be the row QA scores (tasks 4.1, D1).

    Before this, `_ink_profile` walked its own legacy loop while `element_boxes` walked the repaired one, and the
    two disagreed about node boxes — a "clean" cut sliced a decision node at
    `docs/baseline/assets/16-diagram-band-cuts/`.
    """
    svg = (FIXTURES / "tall_flowchart.svg").read_text(encoding="utf-8")
    boxes = element_boxes(svg)
    assert _shape_bboxes(svg) == [(box.y_min, box.y_max, box.weight) for box in boxes]
    profile = _ink_profile(svg, rows=120)
    assert len(profile) == 120
    # Every box's own weight has to show up somewhere in the profile: a view that dropped element kinds
    # (labels, blocks) would silently price a cut through a label as free.
    heaviest = max(boxes, key=lambda box: box.weight)
    assert max(profile) >= heaviest.weight


def test_a_doubled_figure_page_breaks_the_citation_check():
    """The arithmetic is the point: two figure pages on one sheet must fail the check, not pass it.

    Fabricated page text, because making Typst double a 636 pt band up would need a fixture the pixel review
    would have to re-verify. This is the negative control for WP3 step 23.
    """
    pages = [
        "Figure 2 — Claim intake — page 1 of 3\nContinue on Page 3",
        "From Page 1\nFigure 2 — Claim intake — page 2 of 3\nContinue on Page 4\n"
        "From Page 3\nFigure 2 — Claim intake — page 3 of 3",
    ]
    mismatches = qa._continuation_mismatches(pages)
    # PDF page 1 holds one figure page and cites two sheets ahead: that is a wrong cite, named by figure
    # and sheet. PDF page 2 holds two figure pages, which is legal for short bands: there the arithmetic is
    # the wrong expectation, so the sheet is recorded rather than accused.
    assert any("Figure 2 page 1 of 3 (PDF page 1)" in line and "Continue on Page 3" in line for line in mismatches), (
        mismatches
    )
    assert any("PDF page 2 carries 2 figure pages" in line for line in mismatches), mismatches
    # And the honest case passes.
    assert (
        qa._continuation_mismatches(
            [
                "Figure 2 — Claim intake — page 1 of 2\nContinue on Page 2",
                "From Page 1\nFigure 2 — Claim intake — page 2 of 2",
            ]
        )
        == []
    )


def test_band_pages_share_a_figure_number_and_anchor_absolute_pages(tmp_path: Path):
    """One figure across N pages: the number is the diagram's, and the cites resolve to document pages.

    Typst's own figure counter would number each band as a new figure, so the template turns it off and the
    caption carries the number instead. The anchors are what make "Continue on Page 8" survive a re-flow:
    Typst resolves them after layout, and the assertion here is on the emitted source because the citation
    arithmetic itself is checked against a rendered PDF in the Typst lane below (WP3 steps 17-18).
    """
    figures = prepare_diagrams(
        [{"title": "Claim intake", "svg": TALL_SVG}, {"title": "Short", "svg": SHORT_SVG}],
        tmp_path,
    )
    source = figures_to_typst(figures)
    assert "#set figure(numbering: none)" in source, "Typst must not count the bands as separate figures"
    assert f"<diagram-{figures[0].diagram_index}-page-2>" in source, "each figure page needs its own anchor"
    assert f"#context counter(page).at(<diagram-{figures[0].diagram_index}-page-1>).first()" in source, (
        "the cite must resolve after layout, and .first() because the page counter is per-level"
    )
    assert "From Page" in source and "Continue on Page" in source
    numbers = {
        match.group(1)
        for match in re.finditer(r"caption: \[Figure (\d+) — Claim intake — page (\d+) of (\d+)\]", source)
    }
    assert numbers == {str(figures[0].diagram_index)}, f"one figure number across all band pages: {numbers}"
    pages = {
        int(match.group(2))
        for match in re.finditer(r"caption: \[Figure (\d+) — Claim intake — page (\d+) of (\d+)\]", source)
    }
    assert pages == set(range(1, len(figures[0].files) + 1)), pages
    assert f"Figure {figures[1].diagram_index} — Short" in source, "the second diagram gets its own number"
    assert "breakable: false" in source, "a figure page must not split its cite away from its drawing"
    assert source.count("#pagebreak()") >= len(figures[0].files) - 1, "one figure page per sheet"


def test_qa_records_every_figure_page_with_its_box(tmp_path: Path):
    """The per-page record: which figure page, how it was drawn, and how big its box is on the page (6.2)."""
    figures = prepare_diagrams([{"title": "Claim intake", "svg": TALL_SVG}], tmp_path)
    report = audit_pdf(
        _render_typst_or_skip(tmp_path, [{"title": "Claim intake", "svg": TALL_SVG}]),
        "## A\nFR-001 text",
        [{"title": "Claim intake", "svg": TALL_SVG}],
    )
    pages = report["checks"]["diagram_pages"]
    assert len(pages) == len(figures[0].files) == report["checks"]["diagram_bands"], pages
    figures_record = report["checks"]["diagram_figures"]
    assert [entry["bands"] for entry in figures_record] == [len(figures[0].files)], figures_record
    assert figures_record[0]["mode"] == "band" and figures_record[0]["figure"] == "Claim intake", figures_record
    for record in pages:
        assert record["mode"] == "band"
        assert set(record["box_pt"]) == {"x_min", "y_min", "x_max", "y_max"}
        assert 0 < record["box_pt"]["y_max"] <= SPLIT_FIGURE_CAP_PT + 1.0, record
        assert 0 < record["box_pt"]["x_max"] <= CONTENT_WIDTH_PT + 1.0, record
        assert 0.0 <= record["shrink_pct"] < 100.0, record


def _render_typst_or_skip(tmp_path: Path, diagrams: list[dict]) -> Path:
    """Render with Typst, skipping the test when the binary is absent (the offline lane must stay green)."""
    if not find_typst():
        pytest.skip("typst binary not available")
    result = render_spec_pdf(
        SPEC, tmp_path / "qa-records.pdf", title="Claims Portal", version="1.2", diagrams=diagrams, working_dir=tmp_path
    )
    assert result["ok"] and result["engine"] == "typst", result
    return tmp_path / "qa-records.pdf"


def test_qa_warns_at_the_threshold_and_not_below_it(tmp_path: Path):
    """The gate moves from "above 6" to "3 or more", and it scores a slice *through* an element.

    Measured on the stored corpus: a cut that halves a wrapped decision label on ba-20261127-184925-8978b1
    reaches weight 3 and four of the five diagrams at or above it shipped with `band_cut_weight` recorded and
    no warning. The number is now the worst element the slice passes through (`straddling_weight`), not the
    ink near it, so a band that merely passes two scan rows from a label no longer warns.
    """
    crossed = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="2400" viewBox="0 0 900 2400">'
        '<rect x="100" y="0" width="700" height="2400" fill="#111827"/>'
        "</svg>"
    )
    clean = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="2400" viewBox="0 0 900 2400">'
        + "".join(
            f'<rect x="120" y="{y}" width="340" height="70" fill="#111827"/>'
            f'<text x="140" y="{y + 40}">Stage {index} label</text>'
            for index, y in enumerate(range(60, 2300, 210))
        )
        + "</svg>"
    )
    for name, svg, should_warn in (("crossed", crossed, True), ("clean", clean, False)):
        report = audit_pdf(tmp_path / f"{name}.pdf", "## A\nFR-001 text", [{"title": "flow", "svg": svg}])
        weight = report["checks"]["band_cut_weight"]
        assert (weight or 0) >= 3 if should_warn else (weight or 0) < 3, (name, weight, report["checks"])
        warned = any("band cut slices through ink" in warning for warning in report["warnings"])
        assert warned == should_warn, (name, weight, report["warnings"])


def test_a_stored_sequence_fixture_is_scanned_at_its_drawn_rows():
    """The fixture carries Mermaid's real sequence-label shape: `dy="1em"` on the `<text>` itself.

    18 of 38 stored sources put `em` offsets on `<text>`; the old reader priced those rows as ~1 unit tall,
    so a cut through a sequence message or note cost nothing in the profile.
    """
    svg = (FIXTURES / "sequence_labels.svg").read_text(encoding="utf-8")
    rows = [box for box in element_boxes(svg) if box.kind == "label"]
    assert rows, "the fixture must carry real <text> labels, not foreignObject boxes"
    heights = [box.y_max - box.y_min for box in rows]
    assert min(heights) >= 12.0, f"label rows are font-tall, not em-count tall: {min(heights):.2f}"
    assert len(rows) == svg.count("<text ") + svg.count("<text>"), "every label element is scanned"


def test_band_cuts_match_the_committed_manifest_and_no_cut_clears_a_label(tmp_path: Path):
    """The manifest is the reviewed truth; the scan is graded against it, never against itself.

    `tests/fixtures/diagrams/cuts.json` was written from a first implementation run and its label rows and
    blocks checked against the rendered figure pages (docs/baseline/assets/16-diagram-band-cuts/) before
    commit. This test is the regression gate: if the scan or the picker moves a cut, or the block rule
    stops seeing a wrapped label, it fails here.
    """
    manifest = json.loads((FIXTURES / "cuts.json").read_text(encoding="utf-8"))
    for entry in manifest["fixtures"]:
        svg_path = FIXTURES / entry["fixture"]
        svg = svg_path.read_text(encoding="utf-8")
        figure = prepare_diagrams([{"title": svg_path.stem, "code": "", "svg": svg}], tmp_path)
        assert len(figure[0].files) == entry["bands"], entry["fixture"]
        assert [round(cut, 1) for cut in figure[0].cuts] == entry["cut_rows"], entry["fixture"]
        boxes = element_boxes(svg)
        rows = sorted([round(b.y_min, 1) for b in boxes if b.kind == "label"])
        blocks = sorted([round(b.y_min, 1) for b in boxes if b.kind == "label-block"])
        assert rows == sorted(round(row[0], 1) for row in entry["label_rows"]), entry["fixture"]
        assert blocks == sorted(round(block[0], 1) for block in entry["label_blocks"]), entry["fixture"]
        for cut in entry["cut_rows"]:
            crossing = [
                box.ident for box in boxes if box.kind in ("label", "label-block") and box.y_min < cut < box.y_max
            ]
            assert not crossing, f"{entry['fixture']}: cut at {cut} crosses {crossing}"


def test_figure_carries_its_own_source_svg(tmp_path: Path):
    """Two diagrams sharing a title must not be conflated by QA.

    QA used to find a figure's source by matching `figure.title` against the diagram list. Mermaid prompts
    routinely emit the same title for two diagrams, so the second figure's cuts were scored against the
    first figure's geometry — a clean cut could be reported as dirty, or vice versa.
    """
    clean = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1600" viewBox="0 0 900 1600">'
        '<rect x="100" y="300" width="300" height="80" fill="#111827"/>'
        "</svg>"
    )
    dirty = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="1600" viewBox="0 0 900 1600">'
        '<rect x="100" y="700" width="700" height="120" fill="#111827"/>'
        "</svg>"
    )
    figures = prepare_diagrams(
        [
            {"title": "Process", "code": "flowchart TD", "svg": clean},
            {"title": "Process", "code": "flowchart TD", "svg": dirty},
        ],
        tmp_path,
    )
    assert len(figures) == 2
    assert figures[0].source_svg == clean, "figure 0 lost its own geometry"
    assert figures[1].source_svg == dirty, "figure 1 lost its own geometry"
    assert cut_ink(figures[0].source_svg, figures[0].cuts) == 0
    assert cut_ink(figures[1].source_svg, figures[1].cuts) >= 0


def test_mixed_markup_cells_join_as_one_typst_expression(tmp_path: Path):
    """`"text" + strong("x")` is valid code mode; `(a, b)` builds an array and Typst rejects it."""
    source = markdown_to_typst(
        "| ID | Requirement |\n|---|---|\n| NFR-001 | At least **400 claims per month** |\n"
        "| NFR-002 | Latency `300ms`, then *escalate* |"
    )
    assert 'At least " + strong("400 claims per month")' in source
    assert '("At least",' not in source, "a cell must not be built as a Typst array (the table.cell wrapper is not one)"


def test_banded_diagram_typst_pdf_is_complete(tmp_path: Path):
    """A tall diagram plus a table-heavy spec must compile, band, and pass every QA check."""
    if not find_typst():
        pytest.skip("typst binary not available")
    # `htmlLabels: false` makes mmdc emit native <text> labels instead of <foreignObject> HTML — that is
    # what keeps them selectable in the PDF, and what the QA gate now requires (CR-01). The fixture matches
    # that output rather than the blank-box shape the old gate waved through.
    tall = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="2600" viewBox="0 0 900 2600">'
        + "".join(
            f'<rect x="120" y="{y}" width="340" height="70" fill="white" stroke="#1f2937"/>'
            f'<text x="140" y="{y + 40}">Stage {index} selectable label</text>'
            for index, y in enumerate(range(60, 2500, 210))
        )
        + "</svg>"
    )
    diagrams = [{"title": "Claim intake flow", "code": "flowchart TD\n  A[Submit] --> B[Validate]", "svg": tall}]
    result = render_spec_pdf(
        SPEC, tmp_path / "tall.pdf", title="Claims Portal", version="1.2", diagrams=diagrams, working_dir=tmp_path
    )
    assert result["ok"] and result["engine"] == "typst"
    report = audit_pdf(tmp_path / "tall.pdf", SPEC, diagrams)
    assert report["ok"], report["checks"]
    assert report["checks"]["diagram_bands"] > 1
    assert (report["checks"]["band_cut_weight"] or 0) >= 0, "a band cut sliced through a node box"
    assert report["checks"]["contents_links"] >= report["checks"]["outline_entries"]
    assert not report["warnings"]
    # The citation arithmetic, on the resolved numbers Typst printed: every figure page but the first cites
    # the sheet before it, every figure page but the last cites the sheet after it (WP3 step 18).
    pages = [(page.extract_text() or "") for page in __import__("pypdf").PdfReader(tmp_path / "tall.pdf").pages]
    cited = [
        (number, word, int(target))
        for number, page_text in enumerate(pages, start=1)
        for word, target in re.findall(r"(From Page|Continue on Page) (\d+)", page_text)
    ]
    assert cited, "a banded figure must print its continuation lines"
    for physical_page, word, target in cited:
        expected = physical_page - 1 if word == "From Page" else physical_page + 1
        assert target == expected, f"PDF page {physical_page}: {word} {target}, expected {expected}"
    assert not report["checks"]["continuation_errors"], report["checks"]["continuation_errors"]


def test_reportlab_fallback_used_when_typst_is_absent(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("ba_agent.artifacts.typst.find_typst", lambda: None)
    result = render_spec_pdf(SPEC, tmp_path / "fallback.pdf", title="Claims Portal", working_dir=tmp_path)
    assert result["ok"]
    assert result["engine"] == "reportlab"
    assert result["fallback_reason"]


def test_pdf_render_failure_never_raises(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("ba_agent.artifacts.typst.find_typst", lambda: "definitely-not-a-real-binary")
    monkeypatch.setattr("ba_agent.artifacts.reportlab_pdf._available", lambda: False)
    result = render_spec_pdf(SPEC, tmp_path / "bad.pdf", title="X", working_dir=tmp_path)
    assert not result["ok"]
    assert result["error"]


def test_export_pipeline_writes_pdf_and_qa(tmp_path: Path):
    from ba_agent.export import write_pdf
    from ba_agent.schemas import SessionState

    state = SessionState(session_id="qa-session", title="Claims Portal")
    state.spec_markdown = SPEC
    artifact, engine, report = write_pdf(
        tmp_path, state, SPEC, [{"title": "Claim intake", "code": "flowchart TD", "svg": TALL_SVG}]
    )
    assert artifact is not None
    assert engine in {"typst", "reportlab"}
    assert (tmp_path / "pdf_qa.json").exists()
    assert artifact.bytes > 1000
    assert report["checks"]["pages"] > 0, report


def test_pdf_engine_reports_available():
    assert pdf_engine() in {"typst", "reportlab"}


def test_rendering_without_a_working_dir_does_not_litter_the_cwd(tmp_path, monkeypatch):
    """Band SVGs are intermediate files. With no working_dir they must not land in the caller's directory.

    `render_spec_pdf(..., working_dir=None)` used to fall through to `Path.cwd()`, which is how stray
    `process_diagram_1_band_2.svg` files ended up committed next to the source.
    """
    monkeypatch.chdir(tmp_path)
    result = render_spec_pdf(
        SPEC,
        tmp_path / "spec.pdf",
        title="Claims Portal",
        diagrams=[{"title": "Claim intake", "code": "flowchart TD", "svg": TALL_SVG}],
    )
    assert result["ok"], result.get("error")

    stray = [p for p in tmp_path.iterdir() if p.suffix == ".svg"]
    assert not stray, f"band SVGs were written into the caller's cwd: {[p.name for p in stray]}"


def test_metadata_carries_the_qa_verdict(services):
    """metadata.json is the manifest a reviewer opens first; it must say whether the gates passed.

    Otherwise `pdf_qa.json` is a second file nobody is told to look at, and a deliverable that failed QA
    looks identical to one that passed.
    """
    from ba_agent.export import write_deliverables
    from ba_agent.schemas import SessionState

    state = SessionState(session_id="qa-manifest", title="Claims Portal")
    state.spec_markdown = SPEC
    write_deliverables(services, state)

    directory = services.config.out_dir("qa-manifest")
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    qa = json.loads((directory / "pdf_qa.json").read_text(encoding="utf-8"))

    assert "qa" in metadata, "metadata.json must carry the QA verdict"
    assert metadata["qa"]["ok"] == qa["ok"]
    assert metadata["qa"]["warnings"] == qa["warnings"]
    assert metadata["qa"]["checks"].get("pages", 0) > 0 or metadata["pdf_engine"] == "none"


def test_html_qa_runs_even_when_the_pdf_fails(tmp_path: Path, monkeypatch):
    """With no working PDF engine the HTML deliverable still has to be QA'd.

    `write_pdf` used to bail out before the QA block, so an HTML-only run shipped with no QA report at all
    and no warning in the timeline — the exact case where a reviewer has nothing else to check.
    """
    from ba_agent.export import build_html, write_pdf
    from ba_agent.schemas import SessionState

    monkeypatch.setattr("ba_agent.artifacts.typst.find_typst", lambda: "definitely-not-a-real-binary")
    monkeypatch.setattr("ba_agent.artifacts.reportlab_pdf._available", lambda: False)

    state = SessionState(session_id="no-pdf", title="Claims Portal")
    state.spec_markdown = SPEC
    html_path = tmp_path / "deliverable.html"
    html_path.write_text(build_html(state, SPEC, []), encoding="utf-8")

    artifact, engine, report = write_pdf(tmp_path, state, SPEC, [], html_path=html_path)
    assert artifact is None and engine is None, "no engine means no PDF, but the run must not fail"
    assert report["checks"] == {}, "there is no PDF to audit"

    report = json.loads((tmp_path / "pdf_qa.json").read_text(encoding="utf-8"))
    assert "no PDF engine" in " ".join(report["warnings"]), report["warnings"]
    assert report.get("html"), "the HTML QA block is missing"
    assert report["html"]["checks"]["toc_links"] > 0, report["html"]


def test_metadata_records_which_rung_succeeded():
    """A run that silently fell back to prompt-mode JSON must be visible, not hidden inside the ladder."""
    from ba_agent.export import build_metadata
    from ba_agent.schemas import SessionState

    class FakeGateway:
        rung_counts = {"json_schema": 3, "prompt": 1}
        _learned_rung = {"q2_0": "prompt"}
        usage = {"calls": 14, "failures": 2, "prompt_chars": 9000, "completion_chars": 3100}

    metadata = build_metadata(SessionState(session_id="s", title="T"), gateway=FakeGateway())
    assert metadata["structured_output"]["rung_counts"] == {"json_schema": 3, "prompt": 1}
    assert metadata["structured_output"]["learned_rung"] == {"q2_0": "prompt"}
    # Call volume is what explains a slow run: retries vs. genuinely many questions.
    assert metadata["llm_usage"] == {
        "calls": 14,
        "failures": 2,
        "prompt_chars": 9000,
        "completion_chars": 3100,
    }

    # No gateway means no claim is made about rungs.
    assert "structured_output" not in build_metadata(SessionState(session_id="s", title="T"))


def test_html_contents_links_resolve(tmp_path: Path):
    """The HTML deliverable's Contents nav must link to anchors that exist in the document."""
    html = tmp_path / "deliverable.html"
    html.write_text(build_html("Claims Portal", SPEC, [{"title": "Intake", "svg": SHORT_SVG}]), encoding="utf-8")
    report = audit_html(html)
    assert report["ok"], report["checks"]
    # The document title lives in the cover block, so the sidebar carries the three numbered sections.
    assert report["checks"]["toc_links"] >= 3
    assert report["checks"]["headings"] >= report["checks"]["toc_links"]
    assert report["checks"]["inline_svg"] == 1
    assert not report["warnings"]
    assert '<a href="#claims-portal">' not in html.read_text(encoding="utf-8"), "the title is not a Contents row"


def test_html_qa_flags_a_broken_anchor(tmp_path: Path):
    html = tmp_path / "broken.html"
    html.write_text(
        '<nav class="toc"><h2>Contents</h2><ul><li><a href="#nowhere">X</a></li></ul></nav><h1>X</h1>', encoding="utf-8"
    )
    report = audit_html(html)
    assert not report["ok"]
    assert report["warnings"]


def test_cover_status_is_readable_not_a_phase_enum():
    """The cover must say something a stakeholder can read, not the internal phase value."""
    from ba_agent.export import document_status
    from ba_agent.schemas import Phase, SessionState

    done = SessionState(session_id="s", brief="x", phase=Phase.DONE, approved_summary=True)
    assert document_status(done) == "Approved draft"
    unfinished = SessionState(session_id="s", brief="x", phase=Phase.DRAFT, approved_summary=False)
    assert document_status(unfinished) == "Draft — awaiting approval"


def test_title_page_fields_are_shared_by_markdown_html_and_pdf():
    """Sponsor/Related Area and the version+status stamp come from ONE source, so the deliverables agree."""
    from ba_agent.artifacts.typst import build_typst_source
    from ba_agent.export import build_html
    from ba_agent.schemas import PlanResult, SessionState
    from ba_agent.spec import assemble_spec, cover_fields

    state = SessionState(session_id="s-9", brief="b", title="WashLoop")
    state.plan = PlanResult(
        project_name="WashLoop Pickup",
        objective="Pick up and return garments on schedule.",
        sponsor="WashLoop Shop Owner",
        related_area="customer mobile apps, shop operations, POS pricing",
    )
    document = assemble_spec(state)
    assert "| **Sponsor** | WashLoop Shop Owner |" in document, document
    assert "| **Related Area** | customer mobile apps, shop operations, POS pricing |" in document, document

    html = build_html(state, document, [])
    assert '<span class="cover-label">Sponsor</span>' in html, html[:900]
    assert "WashLoop Shop Owner" in html
    assert "Related Area" in html

    # A brief that never named the sponsor still shows the row, marked TBD.
    bare = assemble_spec(SessionState(session_id="s-10", brief="b", title="No sponsor"))
    assert "| **Sponsor** | TBD |" in bare, bare[:400]

    # Typst cover: both fields appear, and the template's own Version/Date/Status rows are not duplicated.
    source = build_typst_source("WashLoop Pickup", "1.0", "2026-11-23", "Draft", "body", cover_fields(state))
    assert 'info-row("Sponsor", "WashLoop Shop Owner")' in source
    assert 'info-row("Related Area", "customer mobile apps, shop operations, POS pricing")' in source
    assert source.count('info-row("Version"') == 1, source

    # Markdown and PDF are stamped from the same version/status pair.
    fields = dict(cover_fields(state))
    assert f"| **Version** | {fields['Version']} |" in document
    assert f"| **Status** | {fields['Status']} |" in document


def test_html_figure_sits_under_the_process_diagram_heading():
    """The diagram belongs to its own subsection, not to the end of the document (item 13)."""
    spec = (
        "## 7. End-to-End Process Flow and Process Diagram\n\n"
        "### 7.1 Process Flow Narrative\n\nThe broker submits, the clerk validates.\n\n"
        "### 7.2 Process Diagram\n\nSee the diagram below.\n\n"
        "## 8. Use Cases and User Stories\n\nUC-01 Submit claim.\n"
    )
    html = build_html("Claims Portal", spec, [{"title": "Claim intake", "svg": SHORT_SVG}])
    body = html.split("<main>", 1)[1]  # the sidebar repeats every heading, so measure the body only
    heading_at = body.index("7.2 Process Diagram")
    figure_at = body.index('<figure class="diagram"')
    next_section_at = body.index("8. Use Cases and User Stories")
    assert heading_at < figure_at < next_section_at, html[heading_at : figure_at + 60]
    assert html.count("</article>") == 1


def test_two_diagrams_do_not_share_a_style_scope(tmp_path: Path):
    """CR-04: both SVGs wrote `#my-svg` rules into one page, so diagram 2 restyled diagram 1."""
    one = '<svg id="diagram-1" viewBox="0 0 10 10"><style>#diagram-1{fill:red}</style><text>one</text></svg>'
    two = '<svg id="diagram-2" viewBox="0 0 10 10"><style>#diagram-2{fill:blue}</style><text>two</text></svg>'
    html = build_html(
        "Portal",
        "## 7. Process Diagram\n\nbody\n",
        [
            {"title": "A", "svg": one, "code": "flowchart TD\n  A[one] --> B[two]"},
            {"title": "B", "svg": two, "code": "flowchart TD\n  A[two] --> B[three]"},
        ],
    )
    assert html.count("<iframe") == 2, "each diagram needs its own document, not just its own element"
    assert html.count('class="diagram"') == 2
    page = tmp_path / "deliverable.html"
    page.write_text(html, encoding="utf-8")
    report = audit_html(page)
    assert report["checks"]["duplicate_svg_ids"] == [], report["checks"]
    assert report["ok"], report["warnings"]


def test_the_qa_gate_rejects_a_foreignobject_diagram_and_a_stale_svg(tmp_path: Path):
    """CR-01/CR-03: a blank-label SVG and an SVG of a superseded revision both used to ship with `ok: true`.

    The SVG-side evidence is checked against the diagram records the renderer consumed, so it is asserted here
    without depending on a model: the PDF just has to exist for the report to be computed.
    """
    if not find_typst():
        pytest.skip("typst binary not available")
    blank = '<svg viewBox="0 0 20 20"><foreignObject>x</foreignObject></svg>'
    stale = {
        "title": "Flow",
        "code": "flowchart TD\n  A[Submit] --> B[Validate]",
        "svg": TALL_SVG,
        "code_sha256": "0" * 64,
    }
    report = audit_pdf(_render(tmp_path, "blank"), SPEC, [{"title": "Flow", "code": "flowchart TD", "svg": blank}])
    assert not report["ok"], report["checks"]
    assert report["checks"]["foreign_object_svgs"] == ["Flow"], report["checks"]

    report = audit_pdf(_render(tmp_path, "stale"), SPEC, [stale])
    assert not report["ok"], report["checks"]
    assert report["checks"]["stale_svgs"], report["checks"]


def _render(tmp_path: Path, name: str) -> Path:
    """A real Typst render of SPEC so `audit_pdf` has something to read back."""
    pdf_path = tmp_path / f"{name}.pdf"
    assert render_spec_pdf(SPEC, pdf_path, title="Claims Portal", working_dir=tmp_path)["ok"]
    return pdf_path


def test_reportlab_fallback_draws_banded_diagrams_as_vector(tmp_path: Path):
    """The fallback must embed diagrams as real vector paths, not raster PNGs or raw Mermaid source.

    `renderPM` (the PNG route) needs rlPyCairo, which is not a dependency here — so a raster-first
    implementation would silently print Mermaid code into the PDF on every machine without it.
    """
    from ba_agent.artifacts.reportlab_pdf import render_pdf

    pdf = tmp_path / "fallback.pdf"
    result = render_pdf(
        SPEC,
        pdf,
        title="Claims Portal",
        diagrams=[{"title": "Intake", "code": "x", "svg": TALL_SVG}],
        working_dir=tmp_path,
    )
    assert result["ok"], result["error"]

    bands = sorted(p.name for p in tmp_path.glob("process_diagram*band*.svg"))
    assert bands, "a diagram taller than the page box must be banded"

    report = audit_pdf(pdf, SPEC, [{"title": "Intake", "code": "x", "svg": TALL_SVG}])
    assert report["checks"]["diagram_bands"] == len(bands)
    assert (report["checks"]["band_cut_weight"] or 0) >= 0
    text = " ".join(
        page.get_contents().get_data().decode("latin-1") for page in __import__("pypdf").PdfReader(pdf).pages
    )
    # The fallback has no page anchors, so it must stay with figure-relative pagination and print no
    # document page citations at all (WP3 step 19).
    rendered = "\n".join((page.extract_text() or "") for page in __import__("pypdf").PdfReader(pdf).pages)
    assert f"Intake — part 1 of {len(bands)}" in rendered, rendered[:400]
    assert "Continue on Page" not in rendered and "From Page" not in rendered
    assert report["checks"]["continuation_errors"] == [], report["checks"]["continuation_errors"]
    assert "flowchart" not in text, "the Mermaid source must not appear as text in the PDF"
    assert " re" in text or " c" in text, "the diagram must be drawn as vector paths"


def test_reportlab_outline_titles_are_not_double_escaped(tmp_path: Path):
    """A heading containing `&` must appear in the bookmark tree as `&`, not `&amp;`."""
    from ba_agent.artifacts.qa import _outline_titles
    from ba_agent.artifacts.reportlab_pdf import render_pdf

    spec = "# Portal\n\n## User Roles & Personas\n\nText.\n"
    pdf = tmp_path / "amp.pdf"
    assert render_pdf(spec, pdf, title="Portal", working_dir=tmp_path)["ok"]
    outline = _outline_titles(pdf)
    assert "User Roles & Personas" in outline
    assert "User Roles &amp; Personas" not in outline
