"""Tables the writer mangled must still render as tables, and must say so (openspec: fix-deliverable-table-integrity).

Two defects from ba-20261204-181552-1ee5a4 section 4:
  R1  a block opening with the `|---|---|` separator and NO header row - the HTML export
      printed 11 raw `<p>| ... |` paragraphs (QA "unrendered markup"); the typst PDF absorbed
      it without a leak. Fix: render headerless (no invented cells) + lint `table_without_header`.
  R2  a header row whose first cell is a register id (`| NFR-020 | Target | Traces to |`) -
      the model ate NFR-020's data row as the header and its text vanished from the table.
      Fix: lint `register_id_header_row` (the row order cannot be repaired without inventing).
"""

from __future__ import annotations

from ba_agent.artifacts.html import markdown_to_html
from ba_agent.artifacts.typst import markdown_to_typst
from ba_agent.sanitize import register_id_header_rows, separator_first_tables
from ba_agent.schemas import SessionState
from ba_agent.spec import lint_spec

HEADERLESS = """### 4.2 Security and Compliance

| --- | --- | --- |
| NFR-039 | 300 broker accounts by 31 Dec 2026. | NFR-008, NFR-009 |
| NFR-040 | Role-permission tests show 0 violations. | NFR-002 |
"""

EATEN_HEADER = """### 4.1 Availability and Reliability

| NFR-020 | Target | Traces to |
| --- | --- | --- |
| NFR-037 | 0 failed transactions in the load-test report. | NFR-001, NFR-020 |
"""


def test_separator_first_blocks_render_as_tables_not_paragraphs():
    html = markdown_to_html(HEADERLESS, headings=[])
    assert "<p>|" not in html, "the raw-pipe paragraph leak is the defect this closes"
    assert "<table>" in html and "<td>NFR-039</td>" in html, html[:400]
    assert "<th>NFR-039" not in html, "the first data row may not be promoted to a header"
    assert "<thead>" not in html, "no header was written; none may be invented"


def test_separator_first_blocks_render_as_typst_tables_too():
    doc = markdown_to_typst(HEADERLESS)
    assert "#table" in doc, "the PDF lane must not silently keep what the HTML lane leaked"
    assert "NFR-039" in doc
    assert "|" not in doc.split("\n")[0], "no raw pipe row in the typst stream"


def test_register_id_header_is_found_and_reported():
    assert register_id_header_rows(EATEN_HEADER), "a header starting with NFR-020 ate a data row"
    assert not register_id_header_rows(HEADERLESS)  # headerless blocks are the other defect
    good = "| ID | Target | Traces to |\n| --- | --- | --- |\n| NFR-039 | x | y |"
    assert not register_id_header_rows(good), "an honest header stays untouched"


def test_the_lints_name_both_writer_table_defects():
    state = SessionState(session_id="lint-tables", brief="x")
    codes = {f.code for f in lint_spec(state, document=HEADERLESS)}
    assert "table_without_header" in codes, sorted(codes)
    codes = {f.code for f in lint_spec(state, document=EATEN_HEADER)}
    assert "register_id_header_row" in codes, sorted(codes)


def test_a_fence_protects_pipe_rows_from_the_finders():
    fenced = "```\n| --- | --- |\n| a | b |\n```\n"
    assert separator_first_tables(fenced) == [], "pipe rows inside a fence are not tables"
    assert register_id_header_rows(fenced) == []


# Goldfish #34 F34-1/F34-2: a BLANK header (`| | |`, the title table and CR-09's protection) is a
# header with empty cells, not a separator row. The old regex classed it as one, which both
# mis-flagged the defect-free title table and made the separator-first branch shadow the blank
# header, printing a literal `---` row.

BLANK_HEADER = "| | |\n| --- | --- |\n| Version | 1 |\n"


def test_a_blank_header_is_not_a_separator_first_block():
    assert separator_first_tables(BLANK_HEADER) == [], "| | | is an empty header, not a separator"
    state = SessionState(session_id="lint-blank", brief="x")
    codes = {f.code for f in lint_spec(state, document=BLANK_HEADER)}
    assert "table_without_header" not in codes, sorted(codes)


def test_a_blank_header_table_keeps_its_header_slot_in_both_lanes():
    html = markdown_to_html(BLANK_HEADER, headings=[])
    assert "---" not in html, "the separator row must not print as data"
    assert "Version" in html
    doc = markdown_to_typst(BLANK_HEADER)
    assert "---" not in doc
    assert "Version" in doc
