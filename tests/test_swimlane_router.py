"""Swimlane edge routing: arrows go around nodes and stop at their borders."""

from __future__ import annotations

import itertools
import logging

import pytest

from ba_agent.graphviz_swimlane import (
    DEFAULT_FONT_FILE,
    EDGE_PT,
    _text_width_measurer,
    find_neato,
    render_process_svg,
    verify_svg_geometry,
)
from ba_agent.process_ir import Edge, Lane, Node, ProcessDiagram
from ba_agent.prototype_authoring import _to_actor_id
from ba_agent.swimlane_router import (
    Box,
    Point,
    RouteEdge,
    _overlap,
    _segment_box,
    place_labels,
    route_edges,
)


def _has_neato() -> bool:
    try:
        find_neato()
    except FileNotFoundError:
        return False
    return True


def _enters(a: Point, b: Point, box: Box) -> bool:
    """True when the axis-aligned segment a-b passes through the inside of *box*."""
    x0, y0, x1, y1 = box
    return (
        min(a[0], b[0]) < x1 - 0.5
        and max(a[0], b[0]) > x0 + 0.5
        and min(a[1], b[1]) < y1 - 0.5
        and max(a[1], b[1]) > y0 + 0.5
    )


def test_skip_and_back_edges_stay_outside_every_node() -> None:
    boxes: dict[str, Box] = {name: (60.0, y, 180.0, y + 36.0) for name, y in (("a", 240), ("b", 150), ("c", 60))}
    edges = [RouteEdge("a", "b"), RouteEdge("b", "c"), RouteEdge("a", "c"), RouteEdge("c", "a", back=True)]
    routes = route_edges(boxes, edges, bounds=(0.0, 0.0, 240.0, 320.0))
    for route in routes:
        assert route is not None
        for p, q in itertools.pairwise(route):
            assert p[0] == q[0] or p[1] == q[1]
            assert not any(_enters(p, q, box) for box in boxes.values())


def test_self_loop_is_visible() -> None:
    routes = route_edges({"a": (10.0, 10.0, 90.0, 46.0)}, [RouteEdge("a", "a")], bounds=(0.0, 0.0, 120.0, 80.0))
    assert routes[0] is not None
    assert len(set(routes[0])) >= 4


def _screen_flow() -> ProcessDiagram:
    ids = ("mis", "heredados", "presentar", "seguimiento")
    pairs = [(a, b) for a, b in itertools.pairwise(ids)]
    pairs += [("mis", "presentar"), ("mis", "seguimiento"), ("heredados", "seguimiento"), ("presentar", "mis")]
    return ProcessDiagram(
        title="Flujo",
        lanes=[Lane(id="com", name="Comercial")],
        nodes=[Node(id=i, kind="task", label=f"Pantalla {i}", lane="com") for i in ids],
        edges=[Edge(src=a, dst=b, label="Abrir siniestro heredado") for a, b in pairs],
    )


@pytest.mark.skipif(not _has_neato(), reason="Graphviz neato binary not available")
def test_rendered_screen_flow_has_no_line_through_any_node() -> None:
    ir = _screen_flow()
    report = verify_svg_geometry(render_process_svg(ir, slug="flow"), ir, slug="flow")
    assert report.edge_count == len(ir.edges)
    assert report.ok, report.edge_crossings


def test_accented_role_names_make_readable_actor_ids() -> None:
    assert _to_actor_id("Dirección de Siniestros") == "direccion_de_siniestros"


_DENSE_LABEL = "Aprobación documento perito"
_DENSE_BOUNDS = (0.0, 0.0, 400.0, 400.0)

# Task-1.1 fixture, frozen verbatim from a seeded scene search (search_fixtures.py,
# seed 20261216, iteration 417; evidence 2026-12-16): seven identical long labels
# competing across four node boxes — the live es leg's process_diagram_1 shape.
# PRE-fix (soft-best, five fractions) the placer shipped label-on-label overlap
# pair (5, 6) here; POST-fix (strict-first, eight fractions, extended wrappings)
# all seven place collision-free with zero relaxation, e5 through a 3-line
# wrapped gap. Route e2 keeps its collinear duplicate point exactly as generated.
_DENSE_BOXES: dict[str, Box] = {
    "n0": (147.0, 229.0, 252.0, 279.0),
    "n1": (224.0, 138.0, 267.0, 186.0),
    "n2": (203.0, 333.0, 292.0, 371.0),
    "n3": (129.0, 52.0, 204.0, 84.0),
}
_DENSE_ROUTES: list[list[Point]] = [
    [(45.0, 309.0), (93.0, 309.0)],
    [(43.0, 99.0), (73.0, 99.0), (73.0, 201.0), (376.0, 201.0)],
    [(207.0, 27.0), (250.0, 27.0), (250.0, 27.0), (292.0, 27.0)],
    [(73.0, 54.0), (139.0, 54.0), (139.0, 199.0), (261.0, 199.0)],
    [(376.0, 62.0), (376.0, 293.0)],
    [(125.0, 336.0), (322.0, 336.0)],
    [(71.0, 358.0), (242.0, 358.0)],
]

# Owner instruction 2026-12-16: synthetic scenes assert zero overlaps at the
# labels' first-choice (chosen) spots, a FIXED cap on the relaxed count, and log
# how many relaxed. The frozen scene achieves zero relaxation; the cap guards
# that guarantee against regressions.
_DENSE_MAX_RELAXED = 0
_log = logging.getLogger(__name__)


def _placed_rects(spots, measure, line_height: float):
    """The label box the renderer paints for each placed spot, keyed by edge index."""
    out = []
    for i, spot in enumerate(spots):
        if spot is None:
            continue
        w = max(measure(line) for line in spot.lines) + 2.0
        h = line_height * len(spot.lines)
        out.append((i, (spot.x - w / 2, spot.y - h / 2, spot.x + w / 2, spot.y + h / 2)))
    return out


def test_dense_centre_ships_no_label_overlap_with_nodes_labels_or_lines() -> None:
    """The decollision guarantee: every label ships at its first-choice (chosen
    among collision-free candidates) spot, and every placed label box is disjoint
    from every other placed label, from all node boxes, and from the other edges'
    route segments. Relaxation stays under the fixed cap and its count is logged."""

    def measure(text: str) -> float:
        return _text_width_measurer(DEFAULT_FONT_FILE)(text, EDGE_PT)

    line_height = EDGE_PT * 1.2
    placement = place_labels(
        [_DENSE_LABEL] * len(_DENSE_ROUTES),
        _DENSE_ROUTES,
        _DENSE_BOXES,
        bounds=_DENSE_BOUNDS,
        measure=measure,
        line_height=line_height,
    )
    _log.info("dense fixture: %d label(s) relaxed (fixed cap %d)", len(placement.relaxed), _DENSE_MAX_RELAXED)
    assert len(placement.relaxed) <= _DENSE_MAX_RELAXED, (
        f"relaxed labels exceed the fixed cap {_DENSE_MAX_RELAXED}: {placement.relaxed}"
    )
    rects = _placed_rects(placement.spots, measure, line_height)
    assert len(rects) == len(_DENSE_ROUTES), "every labelled edge got a spot"
    label_vs_label = [(i, j) for (i, a), (j, b) in itertools.combinations(rects, 2) if _overlap(a, b)]
    assert not label_vs_label, f"label-on-label overlaps: {label_vs_label}"
    node_hits = [(i, nid) for (i, r), (nid, box) in itertools.product(rects, _DENSE_BOXES.items()) if _overlap(r, box)]
    assert not node_hits, f"labels over node boxes: {node_hits}"
    segments = [
        (idx, _segment_box(p, q))
        for idx, route in enumerate(_DENSE_ROUTES)
        if route
        for p, q in itertools.pairwise(route)
    ]
    line_hits = [
        (i, owner) for (i, r), (owner, seg) in itertools.product(rects, segments) if owner != i and _overlap(r, seg)
    ]
    assert not line_hits, f"labels over unrelated lines: {line_hits}"


def test_relaxed_placement_is_reported_not_presented_as_clean() -> None:
    """Spec scenario 2: when no collision-free candidate exists, the soft-best ships
    AND the relaxation is reported. Pathological scene: the second label's every
    candidate is blocked by the first label's spot or by the node box."""
    bounds = (0.0, 60.0, 200.0, 160.0)
    routes = [[(0.0, 100.0), (200.0, 100.0)], [(0.0, 100.0), (200.0, 100.0)]]
    boxes = {"n": (60.0, 104.0, 140.0, 130.0)}
    label = "Z" * 22  # one word, never wraps: 134 pt wide at 6 pt/char

    def measure(text: str) -> float:
        return 6.0 * len(text)

    placement = place_labels([label, label], routes, boxes, bounds=bounds, measure=measure, line_height=12.0)
    assert placement.spots[0] is not None
    assert placement.spots[1] is not None, "the soft-best still ships"
    assert placement.relaxed == (label,), "the relaxation is reported, not hidden"

    # control: without the node a collision-free candidate exists, nothing relaxes
    clean = place_labels([label, label], routes, {}, bounds=bounds, measure=measure, line_height=12.0)
    assert clean.relaxed == ()


def test_placement_is_deterministic() -> None:
    """The same input places identically — fixed enumeration order, no randomness."""

    def measure(text: str) -> float:
        return 6.0 * len(text)

    first = place_labels(
        [_DENSE_LABEL] * len(_DENSE_ROUTES),
        _DENSE_ROUTES,
        _DENSE_BOXES,
        bounds=_DENSE_BOUNDS,
        measure=measure,
        line_height=12.0,
    )
    second = place_labels(
        [_DENSE_LABEL] * len(_DENSE_ROUTES),
        _DENSE_ROUTES,
        _DENSE_BOXES,
        bounds=_DENSE_BOUNDS,
        measure=measure,
        line_height=12.0,
    )
    assert first == second


def test_long_label_wraps_when_the_single_line_cannot_fit() -> None:
    """Spec scenario 3: a long label whose single-line box cannot fit the corridor
    is placed wrapped instead of shipping one colliding line."""
    bounds = (0.0, 60.0, 100.0, 160.0)  # 100 pt wide: a 122 pt single line never fits
    routes = [[(0.0, 100.0), (200.0, 200.0 - 100.0)]]
    label = "WWWWWWWWWW WWWWWWWWWW"  # two 10-char words: 122 pt single, 62 pt wrapped

    def measure(text: str) -> float:
        return 6.0 * len(text)

    placement = place_labels([label], routes, {}, bounds=bounds, measure=measure, line_height=12.0)
    spot = placement.spots[0]
    assert spot is not None
    assert len(spot.lines) == 2, f"expected the wrapped form, got {spot.lines}"

    # control: with room for the single line the placer does not wrap needlessly
    wide = place_labels([label], routes, {}, bounds=(0.0, 60.0, 240.0, 160.0), measure=measure, line_height=12.0)
    wide_spot = wide.spots[0]
    assert wide_spot is not None
    assert len(wide_spot.lines) == 1


def test_geometry_report_flags_label_overlaps_in_all_three_classes() -> None:
    """The Check-8 audit surface flags a label over a node box, over another label,
    and crossed by another edge's path — the three decollision classes."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<g id="t-n-a"><rect x="40" y="40" width="30" height="20"/></g>'
        '<g id="t-e-0"><path d="M 0,48 H 100"/><text x="50" y="50" font-size="10">A</text></g>'
        '<g id="t-e-1"><path d="M 0,48 H 200"/><text x="52" y="52" font-size="10">B</text></g>'
        "</svg>"
    )
    report = verify_svg_geometry(svg, {"nodes": [], "edges": []}, slug="t")
    assert not report.ok
    assert any("overlaps node" in m for m in report.label_overlaps), report.label_overlaps
    assert any("labels of edges" in m for m in report.label_overlaps), report.label_overlaps
    assert any("crosses edge" in m for m in report.label_overlaps), report.label_overlaps
