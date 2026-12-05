"""The geometry lane classes continuations honestly (openspec: fix-qa-continuation-classes-and-single-figure-pages, task 4.4).

Every flow-absent flag on the full-text re-render (pages 8/12/19/76/146) sat on a COMPLETE
row-boundary split - proven by the whole-page vision sweeps of 2026-12-04/05 - yet the lane
booked them among the suspects. And the two header-mismatch flags (pages 10/42) compared band
text that belongs to no source header at all: headerless (separator-first, R1) tables have no
repeated header, so header identity decides nothing about the pair. Both classes move to the
report-only `splits` list; genuinely unprovable pairs stay in `unverified`.
"""

from __future__ import annotations

from ba_agent.artifacts.qa import (
    _PAGE_BOTTOM_PT,
    _PAGE_TOP_PT,
    _headers_unresolvable,
    _pagination_findings,
)

_X0, _X1 = 62.0, 533.0


def _cluster(top: float, ys: list[float], head: str, words: list[tuple[float, float, str]]) -> dict:
    return {"x1": _X0, "x2": _X1, "ys": ys, "head": head, "words": words}


def _floor_clipped_parent() -> dict:
    # three rules: two ordinary rows, then a tall last row reaching the page floor
    return _cluster(
        600.0,
        [600.0, 650.0, 700.0, _PAGE_BOTTOM_PT],
        "row one complete data text",
        [(_X0 + 5, 740.0, "alpha beta gamma delta")],
    )


def _flush_child(head: str, word: str) -> dict:
    return _cluster(
        _PAGE_TOP_PT + 2,
        [_PAGE_TOP_PT + 2, _PAGE_TOP_PT + 60, _PAGE_TOP_PT + 120],
        head,
        [(_X0 + 5, _PAGE_TOP_PT + 80, word)],
    )


def _run(parent: dict, child: dict, md_headers: set[str] | None, streams: list[str]):
    fragments = [[], [], []]
    clusters = [{0: parent}, {0: child}, {}]
    return _pagination_findings(fragments, clusters, [], streams, md_headers)


def test_flow_absent_break_is_a_row_boundary_split_not_a_suspect():
    # matching repeated header, but the band's last words and the child's first words are NOT
    # adjacent in any source cell -> no mid-cell cut; the table continued at a row boundary
    findings = _run(
        _floor_clipped_parent(),
        _flush_child("row one complete data text", "zeta eta theta iota"),
        {"row one complete data text"},
        ["alpha beta gamma delta end of one cell", "start of another zeta eta theta iota"],
    )
    assert findings["tails"] == []
    assert findings["unverified"] == []
    assert len(findings["splits"]) == 1 and "row-boundary continuation" in findings["splits"][0]


def test_a_real_mid_cell_cut_is_still_proven_and_tailed():
    findings = _run(
        _floor_clipped_parent(),
        _flush_child("row one complete data text", "epsilon zeta eta theta"),
        {"row one complete data text"},
        ["alpha beta gamma delta epsilon zeta eta theta iota"],
    )
    assert len(findings["tails"]) == 1 and "row cut mid-cell" in findings["tails"][0]
    assert findings["splits"] == []


def test_headerless_pair_never_books_a_header_mismatch():
    # neither band resolves to a known source header (separator-first table): flow decides instead
    findings = _run(
        _floor_clipped_parent(),
        _flush_child("different data row text", "zeta eta theta iota"),
        {"id requirement"},  # no band matches this
        ["alpha beta gamma delta end of one cell", "start of another zeta eta theta iota"],
    )
    assert findings["unverified"] == []
    assert len(findings["splits"]) == 1


def test_known_but_different_headers_stay_unverified():
    findings = _run(
        _floor_clipped_parent(),
        _flush_child("other known header", "zeta eta theta iota"),
        {"row one complete data text", "other known header"},
        ["alpha beta gamma delta end of one cell", "start of another zeta eta theta iota"],
    )
    assert findings["splits"] == []
    assert len(findings["unverified"]) == 1 and "header text does not match" in findings["unverified"][0]


def test_unresolvable_helper_needs_source_headers_to_claim_headerless():
    assert _headers_unresolvable("a", "b", {"id requirement"})
    assert not _headers_unresolvable("a", "b", set())  # no markdown: the old no-evidence path
    assert not _headers_unresolvable("id requirement", "b", {"id requirement"})
