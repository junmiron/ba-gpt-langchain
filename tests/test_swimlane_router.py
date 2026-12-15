"""Swimlane edge routing: arrows go around nodes and stop at their borders."""

from __future__ import annotations

import itertools

import pytest

from ba_agent.graphviz_swimlane import find_neato, render_process_svg, verify_svg_geometry
from ba_agent.process_ir import Edge, Lane, Node, ProcessDiagram
from ba_agent.prototype_authoring import _to_actor_id
from ba_agent.swimlane_router import Box, Point, RouteEdge, route_edges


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
