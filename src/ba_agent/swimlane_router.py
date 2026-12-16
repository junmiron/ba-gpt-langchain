"""Obstacle-aware orthogonal edge routing and label placement for swimlane diagrams.

Graphviz ``splines=ortho`` ignores compass ports, so it draws edges into node
interiors. This module routes each edge on a sparse grid around every node box;
Graphviz (``neato -n2``) then draws the routes exactly as supplied. The grid
search with a bend penalty follows the approach of tt-a1i/archify (Apache-2.0).

Coordinates are in points with the origin bottom-left, as in DOT ``pos``.
"""

from __future__ import annotations

import heapq
import itertools
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Point = tuple[float, float]
Box = tuple[float, float, float, float]  # x0, y0, x1, y1

CLEARANCE = 6.0  # minimum distance between a line and a node it does not end on
STUB = 10.0  # straight run leaving and entering a node
TRACKS = (8.0, 17.0, 26.0)  # parallel channels offered beside each node
BEND_COST = 24.0
CROSS_COST = 30.0
MIN_GAP = 4.0

# right, left, up, down
_STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_OPPOSITE = (1, 0, 3, 2)


@dataclass(frozen=True)
class RouteEdge:
    src: str
    dst: str
    back: bool = False


@dataclass(frozen=True)
class _Port:
    point: Point
    out: int  # direction index pointing away from the node
    cost: float


def _ports(box: Box, *, cardinal_only: bool) -> list[_Port]:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    fractions = (0.5,) if cardinal_only else (0.5, 0.25, 0.75)
    ports: list[_Port] = []
    for f in fractions:
        cost = 0.0 if f == 0.5 else 8.0
        ports.append(_Port((x0 + w * f, y1), 2, cost))
        ports.append(_Port((x0 + w * f, y0), 3, cost))
        ports.append(_Port((x0, y0 + h * f), 1, cost))
        ports.append(_Port((x1, y0 + h * f), 0, cost))
    return ports


def _stub_end(port: _Port) -> Point:
    dx, dy = _STEPS[port.out]
    return (round(port.point[0] + dx * STUB, 2), round(port.point[1] + dy * STUB, 2))


def _axis_values(required: set[float], optional: set[float], low: float, high: float) -> list[float]:
    """Keep every port coordinate; add channel coordinates that are not crowding one."""
    kept = sorted(v for v in required if low <= v <= high)
    for value in sorted(optional):
        if not low <= value <= high:
            continue
        i = bisect_left(kept, value)
        if (i == 0 or value - kept[i - 1] >= MIN_GAP) and (i == len(kept) or kept[i] - value >= MIN_GAP):
            kept.insert(i, value)
    return kept


class _Grid:
    def __init__(self, xs: list[float], ys: list[float], boxes: Sequence[Box], rules: Sequence[float]) -> None:
        self.xs, self.ys = xs, ys
        self.nx, self.ny = len(xs), len(ys)
        # penalty[(node_index, direction)] = extra cost of that unit move; None = blocked.
        self.penalty: dict[tuple[int, int], float | None] = {}
        for x0, y0, x1, y1 in boxes:
            bx0, by0, bx1, by1 = x0 - CLEARANCE, y0 - CLEARANCE, x1 + CLEARANCE, y1 + CLEARANCE
            for j in range(bisect_right(ys, by0), bisect_left(ys, by1)):
                for i in range(max(0, bisect_right(xs, bx0) - 1), min(self.nx - 1, bisect_left(xs, bx1))):
                    self._block(i, j, 0)
            for i in range(bisect_right(xs, bx0), bisect_left(xs, bx1)):
                for j in range(max(0, bisect_right(ys, by0) - 1), min(self.ny - 1, bisect_left(ys, by1))):
                    self._block(i, j, 2)
        # Running along a lane border reads as part of the border.
        for rule in rules:
            for i in range(bisect_right(xs, rule - MIN_GAP), bisect_left(xs, rule + MIN_GAP)):
                for j in range(self.ny - 1):
                    self._add(i, j, 2, (ys[j + 1] - ys[j]) * 4.0)

    def _keys(self, i: int, j: int, direction: int) -> tuple[tuple[int, int], tuple[int, int]]:
        here = j * self.nx + i
        there = here + (1 if direction == 0 else self.nx)
        return (here, direction), (there, _OPPOSITE[direction])

    def _block(self, i: int, j: int, direction: int) -> None:
        for key in self._keys(i, j, direction):
            self.penalty[key] = None

    def _add(self, i: int, j: int, direction: int, cost: float) -> None:
        for key in self._keys(i, j, direction):
            current = self.penalty.get(key, 0.0)
            if current is not None:
                self.penalty[key] = current + cost

    def occupy(self, a: Point, b: Point) -> None:
        """Make later routes avoid running along (heavily) or across (lightly) segment a-b."""
        horizontal = abs(a[1] - b[1]) < 0.01
        along, across = (self.xs, self.ys) if horizontal else (self.ys, self.xs)
        k = 0 if horizontal else 1
        lo, hi = sorted((a[k], b[k]))
        level = a[1 - k]
        first, last = bisect_left(along, lo - 0.01), bisect_right(along, hi + 0.01) - 1
        # Parallel moves on or near the segment.
        for c in range(bisect_left(across, level - 8.0), bisect_right(across, level + 8.0)):
            weight = 8.0 if abs(across[c] - level) < MIN_GAP else 0.6
            for t in range(max(0, first - 1), min(len(along) - 1, last + 1)):
                if min(along[t + 1], hi) - max(along[t], lo) <= 0.01:
                    continue
                i, j = (t, c) if horizontal else (c, t)
                self._add(i, j, 0 if horizontal else 2, (along[t + 1] - along[t]) * weight)
        # Perpendicular moves that step onto or over the segment.
        upper = bisect_right(across, level + 0.01)
        lower = bisect_left(across, level - 0.01) - 1
        for t in range(first, last + 1):
            if not lo < along[t] < hi:
                continue
            for c in range(max(0, lower), min(len(across) - 1, upper)):
                # Charge only the move that ends strictly beyond the line, once per crossing.
                if across[c] <= level + 0.01 < across[c + 1]:
                    i, j = (t, c) if horizontal else (c, t)
                    self._add(i, j, 2 if horizontal else 0, CROSS_COST)

    def search(
        self,
        starts: list[tuple[int, int, float, int]],
        goals: dict[int, list[tuple[float, int, int]]],
    ) -> tuple[list[int], int, int] | None:
        """A* from any start to any goal. Returns (node path, start port, goal port)."""
        xs, ys, nx = self.xs, self.ys, self.nx
        goal_points = [(xs[n % nx], ys[n // nx]) for n in goals]

        def estimate(node: int) -> float:
            x, y = xs[node % nx], ys[node // nx]
            return min(abs(x - gx) + abs(y - gy) for gx, gy in goal_points)

        best: dict[int, float] = {}
        parent: dict[int, int] = {}
        origin: dict[int, int] = {}
        heap: list[tuple[float, float, int]] = []
        for node, direction, cost, port in starts:
            state = node * 4 + direction
            if cost < best.get(state, float("inf")):
                best[state], origin[state] = cost, port
                heapq.heappush(heap, (cost + estimate(node), cost, state))

        finished: tuple[float, int, int] | None = None
        while heap:
            priority, cost, state = heapq.heappop(heap)
            if finished is not None and priority >= finished[0]:
                break
            if cost > best[state]:
                continue
            node, direction = divmod(state, 4)
            for extra, inward, port in goals.get(node, ()):
                if direction != _OPPOSITE[inward]:
                    total = cost + extra + (BEND_COST if direction != inward else 0.0)
                    if finished is None or total < finished[0]:
                        finished = (total, state, port)
            i, j = node % nx, node // nx
            for d, (dx, dy) in enumerate(_STEPS):
                if d == _OPPOSITE[direction]:
                    continue
                ni, nj = i + dx, j + dy
                if not (0 <= ni < nx and 0 <= nj < self.ny):
                    continue
                penalty = self.penalty.get((node, d), 0.0)
                if penalty is None:
                    continue
                target = nj * nx + ni
                step = abs(xs[ni] - xs[i]) + abs(ys[nj] - ys[j]) + penalty
                if d != direction:
                    step += BEND_COST
                new_state = target * 4 + d
                new_cost = cost + step
                if new_cost < best.get(new_state, float("inf")):
                    best[new_state], parent[new_state], origin[new_state] = new_cost, state, origin[state]
                    heapq.heappush(heap, (new_cost + estimate(target), new_cost, new_state))

        if finished is None:
            return None
        _, state, goal_port = finished
        start_port = origin[state]
        nodes = [state // 4]
        while state in parent:
            state = parent[state]
            nodes.append(state // 4)
        return nodes[::-1], start_port, goal_port


def _simplify(points: list[Point]) -> list[Point]:
    out: list[Point] = []
    for p in points:
        if out and abs(p[0] - out[-1][0]) < 0.01 and abs(p[1] - out[-1][1]) < 0.01:
            continue
        if len(out) >= 2 and (
            (abs(out[-2][0] - out[-1][0]) < 0.01 and abs(out[-1][0] - p[0]) < 0.01)
            or (abs(out[-2][1] - out[-1][1]) < 0.01 and abs(out[-1][1] - p[1]) < 0.01)
        ):
            out[-1] = p
            continue
        out.append(p)
    return out


def _straighten(
    route: list[Point],
    src: str,
    dst: str,
    boxes: dict[str, Box],
    others: Sequence[list[Point] | None],
) -> list[Point]:
    """Replace a small kink between two nearly aligned ports with one straight line."""
    if len(route) < 4:
        return route
    (ax, ay), (bx, by) = route[0], route[-1]
    for k in (0, 1):  # 0: a vertical run (shared x), 1: a horizontal run (shared y)
        vertical_ends = abs(route[0][k] - route[1][k]) < 0.01 and abs(route[-1][k] - route[-2][k]) < 0.01
        if not vertical_ends or abs(route[0][k] - route[-1][k]) > 14.0:
            continue
        for level in (route[0][k], route[-1][k]):
            if not all(boxes[n][k] + 6.0 <= level <= boxes[n][k + 2] - 6.0 for n in (src, dst)):
                continue
            start, end = ((level, ay), (level, by)) if k == 0 else ((ax, level), (bx, level))
            run = _segment_box(start, end)
            if any(_overlap(run, box) for nid, box in boxes.items() if nid not in (src, dst)):
                continue
            wide = (
                (run[0] - 3.0, run[1], run[2] + 3.0, run[3]) if k == 0 else (run[0], run[1] - 3.0, run[2], run[3] + 3.0)
            )
            parallel = (
                _segment_box(a, b)
                for other in others
                if other
                for a, b in itertools.pairwise(other)
                if abs(a[k] - b[k]) < 0.01
            )
            if not any(_overlap(wide, seg) for seg in parallel):
                return [start, end]
    return route


def _self_loop(box: Box, *, cardinal: bool) -> list[Point]:
    """A loop around the node's upper right corner, from its right side back to its top."""
    x0, y0, x1, y1 = box
    start_y = y0 + (y1 - y0) * (0.5 if cardinal else 0.75)
    end_x = x0 + (x1 - x0) * (0.5 if cardinal else 0.75)
    out_x, out_y = x1 + STUB, y1 + STUB
    return [(x1, start_y), (out_x, start_y), (out_x, out_y), (end_x, out_y), (end_x, y1)]


def route_edges(
    boxes: dict[str, Box],
    edges: Sequence[RouteEdge],
    *,
    bounds: Box,
    rules: Sequence[float] = (),
    cardinal_only: frozenset[str] = frozenset(),
) -> list[list[Point] | None]:
    """Route every edge around every box. ``None`` marks an edge with no free path."""
    ports = {nid: _ports(box, cardinal_only=nid in cardinal_only) for nid, box in boxes.items()}
    required_x: set[float] = set()
    required_y: set[float] = set()
    for node_ports in ports.values():
        for port in node_ports:
            sx, sy = _stub_end(port)
            required_x.add(sx)
            required_y.add(sy)
    optional_x: set[float] = set()
    optional_y: set[float] = set()
    for x0, y0, x1, y1 in boxes.values():
        for track in TRACKS:
            optional_x.update((round(x0 - track, 2), round(x1 + track, 2)))
            optional_y.update((round(y0 - track, 2), round(y1 + track, 2)))
    for rule in rules:
        optional_x.update((round(rule - 9.0, 2), round(rule + 9.0, 2)))
    bx0, by0, bx1, by1 = bounds
    xs = _axis_values(required_x, optional_x, bx0, bx1)
    ys = _axis_values(required_y, optional_y, by0, by1)
    grid = _Grid(xs, ys, list(boxes.values()), rules)
    x_index = {x: i for i, x in enumerate(xs)}
    y_index = {y: j for j, y in enumerate(ys)}

    def node_of(port: _Port) -> int | None:
        sx, sy = _stub_end(port)
        if sx not in x_index or sy not in y_index:
            return None
        return y_index[sy] * len(xs) + x_index[sx]

    used: dict[tuple[str, Point], str] = {}

    def port_cost(nid: str, port: _Port, role: str) -> float:
        taken = used.get((nid, port.point))
        if taken is None:
            return port.cost
        # Several arrows may share a port in the same role; never an arrow in with an arrow out.
        return port.cost + (60.0 if taken == role else 2000.0)

    def centre(nid: str) -> Point:
        x0, y0, x1, y1 = boxes[nid]
        return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)

    def priority(index: int) -> tuple[bool, float, int]:
        edge = edges[index]
        (ax, ay), (cx, cy) = centre(edge.src), centre(edge.dst)
        return (edge.back, abs(ax - cx) + abs(ay - cy), index)

    routes: list[list[Point] | None] = [None] * len(edges)
    for index in sorted(range(len(edges)), key=priority):
        edge = edges[index]
        if edge.src == edge.dst:
            routes[index] = _self_loop(boxes[edge.src], cardinal=edge.src in cardinal_only)
            for a, b in itertools.pairwise(routes[index] or []):
                grid.occupy(a, b)
            continue
        starts = [
            (node, port.out, STUB + port_cost(edge.src, port, "out"), k)
            for k, port in enumerate(ports[edge.src])
            if (node := node_of(port)) is not None
        ]
        goals: dict[int, list[tuple[float, int, int]]] = {}
        for k, port in enumerate(ports[edge.dst]):
            if (node := node_of(port)) is not None:
                goals.setdefault(node, []).append((STUB + port_cost(edge.dst, port, "in"), _OPPOSITE[port.out], k))
        found = grid.search(starts, goals) if starts and goals else None
        if found is None:
            continue
        nodes, start_port, goal_port = found
        source, target = ports[edge.src][start_port], ports[edge.dst][goal_port]
        used.setdefault((edge.src, source.point), "out")
        used.setdefault((edge.dst, target.point), "in")
        path = [source.point, *((xs[n % len(xs)], ys[n // len(xs)]) for n in nodes), target.point]
        route = _straighten(_simplify(path), edge.src, edge.dst, boxes, routes)
        routes[index] = route
        for a, b in itertools.pairwise(route):
            grid.occupy(a, b)
    return routes


@dataclass(frozen=True)
class LabelSpot:
    lines: tuple[str, ...]
    x: float  # centre
    y: float  # centre


@dataclass(frozen=True)
class LabelPlacement:
    """Result of :func:`place_labels`: the per-label spots, plus the labels that had to
    be relaxed — shipped at their soft-best spot because no collision-free candidate
    existed on their route."""

    spots: list[LabelSpot | None]
    relaxed: tuple[str, ...]


def _overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _segment_box(a: Point, b: Point) -> Box:
    return (min(a[0], b[0]) - 0.5, min(a[1], b[1]) - 0.5, max(a[0], b[0]) + 0.5, max(a[1], b[1]) + 0.5)


def _strict_blockers(
    rect: Box,
    *,
    boxes: dict[str, Box],
    taken: Sequence[Box],
    segments: Sequence[tuple[int, Box]],
    index: int,
) -> tuple[str, ...]:
    """The collision classes a strict candidate must be clear of: another placed label,
    a node box, or another edge's route segment. This label's own edge is related by
    construction, so its segments never block."""
    kinds: list[str] = []
    if any(_overlap(rect, other) for other in taken):
        kinds.append("label")
    if any(_overlap(rect, box) for box in boxes.values()):
        kinds.append("node")
    if any(_overlap(rect, seg) for owner, seg in segments if owner != index):
        kinds.append("line")
    return tuple(kinds)


def _wrappings(text: str) -> list[tuple[str, ...]]:
    words = text.split()
    pairs = [(" ".join(words[:k]), " ".join(words[k:])) for k in range(1, len(words))]
    pairs.sort(key=lambda pair: max(len(part) for part in pair))
    triples = [
        (" ".join(words[:i]), " ".join(words[i:j]), " ".join(words[j:]))
        for i in range(1, len(words))
        for j in range(i + 1, len(words))
    ]
    triples.sort(key=lambda lines: max(len(part) for part in lines))
    return [(" ".join(words),), *pairs[:3], *triples[:2]]


def place_labels(
    labels: Sequence[str],
    routes: Sequence[list[Point] | None],
    boxes: dict[str, Box],
    *,
    bounds: Box,
    measure: Callable[[str], float],
    line_height: float,
) -> LabelPlacement:
    """Put each label beside its own route, strict-first.

    A candidate that overlaps a placed label, a node box, or another edge's route
    segment is skipped while any collision-free candidate exists on this label's
    route; among the remaining candidates the soft score (proximity, travel, wrap
    penalty) decides. Only when no collision-free candidate exists does the
    soft-best ship, and the label is reported in :attr:`LabelPlacement.relaxed`
    rather than presented as clean. Enumeration order is fixed, so placement is
    deterministic.
    """
    segments = [
        (index, _segment_box(a, b)) for index, route in enumerate(routes) if route for a, b in itertools.pairwise(route)
    ]
    taken: list[Box] = []
    spots: list[LabelSpot | None] = []
    relaxed: list[str] = []
    for index, (text, route) in enumerate(zip(labels, routes, strict=True)):
        if not text or not route:
            spots.append(None)
            continue
        best: tuple[float, LabelSpot, Box] | None = None
        strict_best: tuple[float, LabelSpot, Box] | None = None
        travelled = 0.0
        for a, b in itertools.pairwise(route):
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            for lines in _wrappings(text):
                w = max(measure(line) for line in lines) + 2.0
                h = line_height * len(lines)
                for f in (0.5, 0.3, 0.7, 0.15, 0.85, 0.4, 0.6, 0.25):
                    mx, my = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
                    if abs(a[1] - b[1]) < 0.01:
                        centres = ((mx, my + h / 2 + 2.0), (mx, my - h / 2 - 2.0))
                    else:
                        centres = ((mx + w / 2 + 3.0, my), (mx - w / 2 - 3.0, my))
                    for cx, cy in centres:
                        rect = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                        if rect[0] < bounds[0] or rect[2] > bounds[2] or rect[1] < bounds[1] or rect[3] > bounds[3]:
                            continue
                        near = (rect[0] - 4.0, rect[1] - 4.0, rect[2] + 4.0, rect[3] + 4.0)
                        score = (travelled + length * f) * 0.03 + 6.0 * (len(lines) - 1)
                        score += 1000.0 * sum(_overlap(rect, box) for box in boxes.values())
                        score += 800.0 * sum(_overlap(rect, other) for other in taken)
                        score += 120.0 * sum(_overlap(rect, seg) for _, seg in segments)
                        # A label that sits close to another arrow reads as that arrow's label.
                        score += 40.0 * sum(_overlap(near, seg) for owner, seg in segments if owner != index)
                        if best is None or score < best[0]:
                            best = (score, LabelSpot(lines, cx, cy), rect)
                        blockers = _strict_blockers(rect, boxes=boxes, taken=taken, segments=segments, index=index)
                        if not blockers and (strict_best is None or score < strict_best[0]):
                            strict_best = (score, LabelSpot(lines, cx, cy), rect)
            travelled += length
        chosen = strict_best if strict_best is not None else best
        if chosen is None:
            spots.append(None)
            continue
        if strict_best is None:
            relaxed.append(text)
        taken.append(chosen[2])
        spots.append(chosen[1])
    return LabelPlacement(spots=spots, relaxed=tuple(relaxed))
