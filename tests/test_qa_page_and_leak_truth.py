"""QA tells the truth about pages and about wrapped leaks (openspec: fix-qa-diagram-records-and-wrapped-leaks).

- 4.5: diagram_cuts/diagram_pages carried only figure-local band numbers ("page 1 of 2" while the
  bands sit on PDF pages 41/42 of ba-20261204-210952-2b9ac6). Entries now carry `pdf_page`.
- 4.3: the pipe-row leak regex was line-anchored, so raw markup WRAPPED in the extracted text layer
  was invisible (leg ba-20261204-181552-1ee5a4: 44 '|' chars, `markdown_leaks: []`).
"""

from __future__ import annotations

from ba_agent.artifacts.qa import _FIGURE_CAPTION_RE, _text_leaks


def test_a_wrapped_pipe_row_is_a_leak():
    text = "and the recorded targets | NFR-040 | Role-permission tests show 0 | NFR-002 | and the rest"
    leaks = _text_leaks(text)
    assert any("NFR-040" in leak for leak in leaks), leaks


def test_prose_with_isolated_pipes_stays_legal():
    assert _text_leaks("the choice | defer or escalate | was recorded once") == []


def test_band_captions_resolve_to_physical_pages():
    page_text = (
        "Broker starts claim submission ... \n"
        "Figure 1 — Broker claim submission and tracking end-to-end flow — page 2 of 2\n"
        "From Page 41\n"
    )
    match = _FIGURE_CAPTION_RE.search(page_text)
    assert match is not None
    assert match.group(2).strip() == "Broker claim submission and tracking end-to-end flow"
    assert int(match.group(3)) == 2
