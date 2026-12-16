"""Own-grid vertical swimlane layout, Graphviz neato -n2 rendering, and geometry QA."""

from __future__ import annotations

import html
import itertools
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import ImageFont

from .i18n import DIAGRAM_LABELS, Language
from .process_ir import (
    FidelityLedgerEntry,
    Node,
    ProcessDiagram,
    enforce_node_budget,
)
from .svg_checks import normalise_svg
from .swimlane_router import LabelSpot, Point, RouteEdge, place_labels, route_edges

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FONT_FILE = PROJECT_ROOT / "vendor" / "fonts" / "Inter-Regular.ttf"

#: Pinned baseline Graphviz release recorded for provenance reference.
PINNED_GRAPHVIZ_VERSION = "16.1.0"
#: Graphviz releases proven byte-identical on Windows for the normalised process SVG golden.
VALIDATED_GRAPHVIZ_VERSIONS: tuple[str, ...] = ("16.1.0", "16.1.3")
MAX_PROCESS_NATURAL_WIDTH_PT = 737.0
MAX_PROCESS_NODES = 24
MIN_EFFECTIVE_FONT_PT = 7.0
CONTENT_WIDTH_PT = 469.0
NODE_PT = 11
EDGE_PT = 10
LANE_PT = 14
ROW_GAP = 46
PAD_TOP = 36
PAD_BOTTOM = 18
HEADER_H = 30.0
ARROW_PT = 7.0  # arrowhead length at arrowsize=0.7
WRAP_CHARS = 22
MAX_SVG_BYTES = 5 * 1024 * 1024

_GRAPHVIZ_VERSION_CACHE: dict[str, str] = {}
_NUM_RE = re.compile(r"[-+]?(?:\d+\.\d+|\d+\.?|\.\d+)(?:[eE][-+]?\d+)?")
_PATH_CMD_RE = re.compile(r"([A-Za-z])([^A-Za-z]*)")


@dataclass(frozen=True)
class GeometryReport:
    """Check 8 geometry verification result for rendered process swimlane SVGs."""

    ok: bool
    node_count: int
    edge_count: int
    lane_violations: tuple[str, ...]
    node_overlaps: tuple[str, ...]
    edge_crossings: tuple[str, ...]
    label_overlaps: tuple[str, ...] = ()


def find_neato() -> str:
    """Locate the Graphviz ``neato`` executable without shell lookups."""
    found = shutil.which("neato")
    if found:
        return found
    win_default = Path(r"C:\Program Files\Graphviz\bin\neato.exe")
    if win_default.is_file():
        return str(win_default)
    raise FileNotFoundError("Graphviz neato binary not found")


def graphviz_version(binary: str | None = None) -> str:
    """Return raw ``neato -V`` version string (cached per binary path)."""
    exe = binary or find_neato()
    cached = _GRAPHVIZ_VERSION_CACHE.get(exe)
    if cached is not None:
        return cached
    proc = subprocess.run(
        [exe, "-V"],
        capture_output=True,
        text=True,
        timeout=15,
        stdin=subprocess.DEVNULL,
    )
    raw = (proc.stderr or proc.stdout or "").strip() or "unknown"
    _GRAPHVIZ_VERSION_CACHE[exe] = raw
    return raw


def graphviz_semver(binary: str | None = None) -> str:
    """Return just the numeric Graphviz version token (e.g. ``'16.1.0'``) or ``'unknown'``."""
    raw = graphviz_version(binary)
    match = re.search(r"(\d+\.\d+(?:\.\d+)?)", raw)
    return match.group(1) if match else raw


def _esc_dot(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _normalise_lanes_for_layout(
    ir: ProcessDiagram,
    *,
    language: Language = "en",
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    lanes = [{"id": lane.id, "name": lane.name} for lane in ir.lanes]
    lane_ids = {lane["id"] for lane in lanes}
    nodes = [n.model_dump(mode="json") for n in ir.nodes]
    needs_default = not lanes or any(not n.get("lane") or n["lane"] not in lane_ids for n in nodes)
    if needs_default:
        default_id = lanes[0]["id"] if lanes else "system"
        if not lanes:
            lanes = [{"id": default_id, "name": DIAGRAM_LABELS[language]["swimlane"]["system"]}]
        for n in nodes:
            if not n.get("lane") or n["lane"] not in {ln["id"] for ln in lanes}:
                n["lane"] = default_id
    edges = [e.model_dump(mode="json") for e in ir.edges]
    return lanes, nodes, edges


def rank_nodes(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> tuple[dict[str, int], set[tuple[str, str]]]:
    """Longest-path topological rank from start nodes; back edges are identified by DFS and ignored."""
    out: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        out[edge["src"]].append(edge["dst"])
    state: dict[str, int] = {}
    back: set[tuple[str, str]] = set()

    def dfs(u: str) -> None:
        state[u] = 1
        for v in out[u]:
            if state.get(v) == 1:
                back.add((u, v))
            elif v not in state:
                dfs(v)
        state[u] = 2

    for node in nodes:
        if node["kind"] == "start" and node["id"] not in state:
            dfs(node["id"])
    for node in nodes:
        if node["id"] not in state:
            dfs(node["id"])

    rank = {node["id"]: 0 for node in nodes}
    changed = True
    while changed:
        changed = False
        for edge in edges:
            if (edge["src"], edge["dst"]) in back:
                continue
            if edge["src"] in rank and edge["dst"] in rank and rank[edge["dst"]] < rank[edge["src"]] + 1:
                rank[edge["dst"]] = rank[edge["src"]] + 1
                changed = True
    return rank, back


def _edge_pos(route: list[Point]) -> str:
    """Encode a polyline as a DOT ``pos`` spline ending in an arrowhead."""
    (ax, ay), (tx, ty) = route[-2], route[-1]
    length = max(abs(tx - ax) + abs(ty - ay), 0.01)
    base = (tx - (tx - ax) / length * ARROW_PT, ty - (ty - ay) / length * ARROW_PT)
    points = [*route[:-1], base]
    spline = [points[0]]
    for a, b in itertools.pairwise(points):
        spline.extend((a, b, b))
    return f"e,{tx:.1f},{ty:.1f} " + " ".join(f"{x:.1f},{y:.1f}" for x, y in spline)


def _text_width_measurer(font_file: Path | str | None) -> Any:
    path = Path(font_file) if font_file else None
    if path is not None and path.is_file():
        font = ImageFont.truetype(str(path), 40)
        return lambda text, pt: float(font.getlength(text) * pt / 40.0)
    return lambda text, pt: float(len(text) * pt * 0.55)


def build_dot(
    ir: ProcessDiagram,
    *,
    slug: str = "proc1",
    splines: str = "ortho",
    font_name: str = "Inter",
    font_file: Path | str | None = DEFAULT_FONT_FILE,
    language: Language = "en",
    route: bool = True,
) -> tuple[str, float, float, dict[str, tuple[float, float, str]]]:
    """Compute pinned own-grid swimlane coordinates and emit DOT source.

    ``route=False`` skips edge routing when only the canvas size is needed.
    """
    width_fn = _text_width_measurer(font_file)
    lanes_list, nodes, edges = _normalise_lanes_for_layout(ir, language=language)
    rank, back = rank_nodes(nodes, edges)
    lane_ids = [ln["id"] for ln in lanes_list]
    lane_name = {ln["id"]: ln["name"] for ln in lanes_list}

    cell: dict[tuple[str, int], list[str]] = defaultdict(list)
    for node in nodes:
        cell[(node["lane"], rank[node["id"]])].append(node["id"])

    geo: dict[str, tuple[float, float, str]] = {}
    max_line_px = width_fn("x" * WRAP_CHARS, NODE_PT)
    for node in nodes:
        if node["kind"] == "task":
            lines: list[str] = []
            cur = ""
            for word in str(node["label"]).split():
                candidate = f"{cur} {word}".strip()
                if cur and width_fn(candidate, NODE_PT) > max_line_px:
                    lines.append(cur)
                    cur = word
                else:
                    cur = candidate
            if cur:
                lines.append(cur)
            if not lines:
                lines = [""]
            box_w = max(width_fn(line, NODE_PT) for line in lines) + 28.0
            box_h = 15.0 * len(lines) + 20.0
            geo[node["id"]] = (box_w, box_h, "\\n".join(_esc_dot(line) for line in lines))
        elif node["kind"] in ("xor", "and"):
            geo[node["id"]] = (44.0, 44.0, "X" if node["kind"] == "xor" else "+")
        else:
            geo[node["id"]] = (22.0, 22.0, "")

    max_rank = max(rank.values()) if rank else 0
    row_h: dict[int, float] = {}
    for r in range(max_rank + 1):
        heights = [geo[n["id"]][1] for n in nodes if rank[n["id"]] == r]
        row_h[r] = max(heights or [36.0]) + ROW_GAP

    lane_w: dict[str, float] = {}
    min_lane_w = 480.0 / max(1, len(lane_ids))
    for lid in lane_ids:
        rows = [sum(geo[nid][0] for nid in ids) + 12.0 * (len(ids) - 1) for (ln, _), ids in cell.items() if ln == lid]
        lane_w[lid] = max(max(rows or [90.0]) + 40.0, width_fn(lane_name[lid], LANE_PT) + 28.0, min_lane_w)

    xs: dict[str, float] = {}
    acc = 0.0
    for lid in lane_ids:
        xs[lid] = acc + lane_w[lid] / 2.0
        acc += lane_w[lid]

    total_w = acc
    total_h = PAD_TOP + sum(row_h[r] for r in range(max_rank + 1)) + PAD_BOTTOM

    rank_y: dict[int, float] = {}
    cur_y = total_h - PAD_TOP
    for r in range(max_rank + 1):
        rank_y[r] = cur_y - row_h[r] / 2.0
        cur_y -= row_h[r]

    boxes: dict[str, tuple[float, float, float, float]] = {}
    lines_out = [
        "digraph G {",
        f'graph [id="{slug}-graph",splines={splines},fontname="{font_name}",outputorder=edgesfirst];',
        f'node [fontname="{font_name}",fontsize={NODE_PT},fixedsize=true];',
        f'edge [fontname="{font_name}",fontsize={EDGE_PT},arrowsize=0.7];',
        'bb0 [shape=point,style=invis,width=0.001,height=0.001,pos="0,0!"];',
        f'bb1 [shape=point,style=invis,width=0.001,height=0.001,pos="{total_w:.1f},{total_h:.1f}!"];',
    ]

    for node in nodes:
        nid = node["id"]
        w, h, label = geo[nid]
        ids = cell[(node["lane"], rank[nid])]
        row_w = sum(geo[i][0] for i in ids) + 12.0 * (len(ids) - 1)
        left = xs[node["lane"]] - row_w / 2.0 + sum(geo[i][0] + 12.0 for i in ids[: ids.index(nid)])
        x, y = left + w / 2.0, rank_y[rank[nid]]
        shape = {"start": "circle", "end": "circle", "task": "box", "xor": "diamond", "and": "diamond"}[node["kind"]]
        boxes[nid] = (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
        extra = ",style=rounded" if node["kind"] == "task" else (",penwidth=3" if node["kind"] == "end" else "")
        lines_out.append(
            f'{nid} [shape={shape},label="{label}",width={w / 72.0:.3f},height={h / 72.0:.3f},'
            f'pos="{x:.1f},{y:.1f}!",id="{slug}-n-{nid}"{extra}];'
        )

    bounds = (4.0, 4.0, total_w - 4.0, total_h - HEADER_H - 2.0)
    routes: list[list[Point] | None] = [None] * len(edges)
    spots: list[LabelSpot | None] = [None] * len(edges)
    if route:
        routes = route_edges(
            boxes,
            [RouteEdge(e["src"], e["dst"], back=(e["src"], e["dst"]) in back) for e in edges],
            bounds=bounds,
            rules=[xs[lid] + lane_w[lid] / 2.0 for lid in lane_ids[:-1]],
            cardinal_only=frozenset(n["id"] for n in nodes if n["kind"] != "task"),
        )
        placement = place_labels(
            [str(e.get("label") or "") for e in edges],
            routes,
            boxes,
            bounds=bounds,
            measure=lambda text: width_fn(text, EDGE_PT),
            line_height=EDGE_PT * 1.2,
        )
        spots = placement.spots

    for idx, (edge, path, spot) in enumerate(zip(edges, routes, spots, strict=True)):
        attrs = f'id="{slug}-e-{idx}"'
        if path:
            attrs += f',pos="{_edge_pos(path)}"'
        if spot:
            text = "\\n".join(_esc_dot(line) for line in spot.lines)
            attrs += f',label="{text}",lp="{spot.x:.1f},{spot.y:.1f}"'
        elif edge.get("label"):
            attrs += f',xlabel="{_esc_dot(str(edge["label"]))}"'
        if edge.get("conditional"):
            attrs += ",style=dashed"
        lines_out.append(f"{edge['src']} -> {edge['dst']} [{attrs}];")

    lines_out.append("}")
    bands = {lid: (xs[lid] - lane_w[lid] / 2.0, lane_w[lid], lane_name[lid]) for lid in lane_ids}
    return "\n".join(lines_out), total_w, total_h, bands


def measure_process_width(
    ir: ProcessDiagram,
    *,
    font_file: Path | str | None = DEFAULT_FONT_FILE,
    language: Language = "en",
) -> tuple[float, float, float]:
    """Return ``(natural_width_pt, natural_height_pt, effective_node_font_pt)`` without invoking Graphviz."""
    _, total_w, total_h, _ = build_dot(ir, font_file=font_file, language=language, route=False)
    eff_node_pt = float(NODE_PT) * (CONTENT_WIDTH_PT / total_w) if total_w > 0 else float(NODE_PT)
    return round(total_w, 2), round(total_h, 2), round(eff_node_pt, 2)


def _prune_empty_lanes(ir: ProcessDiagram) -> ProcessDiagram:
    if len(ir.lanes) <= 1:
        return ir
    used = {n.lane for n in ir.nodes if n.lane}
    kept_lanes = [ln for ln in ir.lanes if ln.id in used]
    if not kept_lanes:
        kept_lanes = ir.lanes[:1]
    if len(kept_lanes) == len(ir.lanes):
        return ir
    return ir.model_copy(update={"lanes": kept_lanes})


def _collapse_widest_cell_pair(
    ir: ProcessDiagram,
    *,
    language: Language = "en",
    merged_suffix: str | None = None,
) -> tuple[ProcessDiagram, list[str]]:
    """Merge the rightmost pair of same-lane/same-rank sibling tasks to shave horizontal fanout."""
    _lanes_list, nodes, edges = _normalise_lanes_for_layout(ir, language=language)
    rank, _ = rank_nodes(nodes, edges)
    cell: dict[tuple[str, int], list[str]] = defaultdict(list)
    for node in nodes:
        cell[(node["lane"], rank[node["id"]])].append(node["id"])
    multi_cells = [(k, v) for k, v in cell.items() if len(v) > 1]
    if not multi_cells:
        return ir, []

    nodes_by_id: dict[str, Node] = {n.id: n for n in ir.nodes}
    for _, ids in sorted(multi_cells, key=lambda kv: -len(kv[1])):
        task_ids = [nid for nid in ids if nid in nodes_by_id and nodes_by_id[nid].kind == "task"]
        if len(task_ids) >= 2:
            keep_id = task_ids[0]
            drop_id = task_ids[-1]
            new_nodes = [
                (
                    n.model_copy(
                        update={
                            "label": (
                                f"{n.label}{merged_suffix}"[:80]
                                if merged_suffix is not None
                                else DIAGRAM_LABELS[language]["swimlane"]["bundled_check"].format(label=n.label)[:80]
                            )
                        }
                    )
                    if n.id == keep_id
                    else n.model_copy(deep=True)
                )
                for n in ir.nodes
                if n.id != drop_id
            ]
            seen_e: set[tuple[str, str, str]] = set()
            new_edges = []
            for e in ir.edges:
                src = keep_id if e.src == drop_id else e.src
                dst = keep_id if e.dst == drop_id else e.dst
                if src == dst:
                    continue
                ek = (src, dst, e.label)
                if ek in seen_e:
                    continue
                seen_e.add(ek)
                new_edges.append(e.model_copy(update={"src": src, "dst": dst}))
            return _prune_empty_lanes(ir.model_copy(update={"nodes": new_nodes, "edges": new_edges})), [drop_id]
    return ir, []


def enforce_process_width_budget(
    ir: ProcessDiagram,
    *,
    max_width_pt: float = MAX_PROCESS_NATURAL_WIDTH_PT,
    max_nodes: int = MAX_PROCESS_NODES,
    font_file: Path | str | None = DEFAULT_FONT_FILE,
    language: Language = "en",
    summary_label_fmt: str | None = None,
    merged_suffix: str | None = None,
) -> tuple[ProcessDiagram, list[FidelityLedgerEntry]]:
    """Enforce both hard node cap and calibrated natural-width budget (``>= 7 pt`` effective font)."""
    orig_w, _, orig_eff = measure_process_width(ir, font_file=font_file, language=language)
    cur, ledger = enforce_node_budget(ir, max_nodes=max_nodes, language=language, summary_label_fmt=summary_label_fmt)
    cur = _prune_empty_lanes(cur)

    width_dropped: list[str] = []
    cur_w, _, _ = measure_process_width(cur, font_file=font_file, language=language)
    while cur_w > max_width_pt and len(cur.nodes) > 4:
        stepped, merged = _collapse_widest_cell_pair(cur, language=language, merged_suffix=merged_suffix)
        if merged:
            width_dropped.extend(merged)
            cur = stepped
        else:
            next_cap = len(cur.nodes) - 1
            stepped, extra_entries = enforce_node_budget(
                cur, max_nodes=next_cap, language=language, summary_label_fmt=summary_label_fmt
            )
            stepped = _prune_empty_lanes(stepped)
            if not extra_entries or len(stepped.nodes) >= len(cur.nodes):
                break
            for entry in extra_entries:
                width_dropped.extend(entry.ids)
            cur = stepped
        new_w, _, _ = measure_process_width(cur, font_file=font_file, language=language)
        if new_w >= cur_w and not merged and len(cur.nodes) <= 4:
            break
        cur_w = new_w

    if width_dropped:
        final_w, _, final_eff = measure_process_width(cur, font_file=font_file, language=language)
        ledger.append(
            FidelityLedgerEntry(
                kind="collapse",
                ids=list(dict.fromkeys(width_dropped)),
                reason=(
                    f"natural width {orig_w:.1f} pt (> {max_width_pt:.1f} pt, "
                    f"effective font {orig_eff:.2f} pt < {MIN_EFFECTIVE_FONT_PT:.1f} pt) "
                    f"collapsed to {final_w:.1f} pt ({final_eff:.2f} pt)"
                ),
            )
        )
    elif cur_w > max_width_pt:
        ledger.append(
            FidelityLedgerEntry(
                kind="truncate",
                ids=[ln.id for ln in cur.lanes],
                reason=f"natural width {cur_w:.1f} pt still exceeds {max_width_pt:.1f} pt with minimum nodes",
            )
        )
    return cur, ledger


def render_process_svg(
    ir: ProcessDiagram,
    *,
    slug: str = "proc1",
    splines: str = "ortho",
    font_name: str = "Inter",
    font_file: Path | str | None = DEFAULT_FONT_FILE,
    lane_mode: str = "bands_friendly",
    neato_bin: str | None = None,
    timeout: float = 30.0,
    language: Language = "en",
) -> str:
    """Render *ir* via ``neato -n2 -Tsvg`` (no shell, stdin, timeout, output cap) and normalise."""
    dot, _total_w, total_h, bands = build_dot(
        ir,
        slug=slug,
        splines=splines,
        font_name=font_name,
        font_file=font_file,
        language=language,
    )
    exe = neato_bin or find_neato()
    proc = subprocess.run(
        [exe, "-n2", "-Tsvg"],
        input=dot,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip() or f"neato exited with code {proc.returncode}")
    if len(proc.stdout.encode("utf-8")) > MAX_SVG_BYTES:
        raise RuntimeError(f"Graphviz SVG output exceeded {MAX_SVG_BYTES} byte cap")

    svg = proc.stdout
    svg = re.sub(r"^<\?xml[^>]*\?>\s*", "", svg, flags=re.I)
    svg = re.sub(r"<!DOCTYPE[^>]*>\s*", "", svg, flags=re.I)
    svg = re.sub(r"<!--.*?-->\s*", "", svg, flags=re.S)
    svg = re.sub(r"<title>[^<]*</title>\s*", "", svg)
    svg = svg.replace("&#45;", "-")

    layers = ""
    if lane_mode == "rects":
        for lane_id, (x0, w, name) in bands.items():
            layers += (
                f'<g id="{slug}-l-{lane_id}">'
                f'<rect x="{x0:.1f}" y="{-total_h:.1f}" width="{w:.1f}" height="{total_h:.1f}" '
                f'fill="#f4f4f4" stroke="#888888"/>'
                f'<text text-anchor="middle" x="{x0 + w / 2.0:.1f}" y="{-total_h + 22.0:.1f}" '
                f'font-family="{font_name}" font-size="{LANE_PT}.00">{html.escape(name)}</text></g>\n'
            )
    else:
        header_h = HEADER_H
        for lane_id, (x0, w, name) in bands.items():
            layers += (
                f'<g id="{slug}-l-{lane_id}">'
                f'<rect x="{x0:.1f}" y="{-total_h:.1f}" width="{w:.1f}" height="{header_h:.1f}" '
                f'fill="#eef2f6" stroke="#888888"/>'
                f'<line x1="{x0:.1f}" y1="{-total_h + header_h:.1f}" x2="{x0:.1f}" y2="0.0" stroke="#cbd5e1"/>'
                f'<line x1="{x0 + w:.1f}" y1="{-total_h + header_h:.1f}" x2="{x0 + w:.1f}" y2="0.0" stroke="#cbd5e1"/>'
                f'<text text-anchor="middle" x="{x0 + w / 2.0:.1f}" y="{-total_h + 20.0:.1f}" '
                f'font-family="{font_name}" font-size="{LANE_PT}.00">{html.escape(name)}</text></g>\n'
            )
        svg = re.sub(
            r'(<g id="' + re.escape(slug) + r'-graph" class="graph"[^>]*>\s*)<polygon[^>]*/>\s*',
            r"\1",
            svg,
            count=1,
        )

    anchor_re = re.compile(r'(<g id="' + re.escape(slug) + r'-graph" class="graph"[^>]*>(?:\s*<polygon[^>]*/>)?)')
    svg, count = anchor_re.subn(lambda m: m.group(1) + "\n" + layers, svg, count=1)
    if count != 1:
        raise RuntimeError("could not inject lane bands into Graphviz SVG")

    if not re.search(r"<svg\b[^>]*\bid=", svg, re.I):
        svg = svg.replace("<svg ", f'<svg id="{slug}" ', 1)
    return normalise_svg(svg, diagram_id=slug)


def _sample_path(d: str, *, samples_per_cubic: int = 8) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    cx = cy = 0.0
    for cmd, args in _PATH_CMD_RE.findall(d or ""):
        nums = [float(x) for x in _NUM_RE.findall(args)]
        up = cmd.upper()
        rel = cmd.islower()
        i = 0
        while i < len(nums):
            ox, oy = (cx, cy) if rel else (0.0, 0.0)
            if up in ("M", "L") and i + 1 < len(nums):
                cx, cy = nums[i] + ox, nums[i + 1] + oy
                pts.append((cx, cy))
                i += 2
            elif up == "H" and i < len(nums):
                cx = nums[i] + ox
                pts.append((cx, cy))
                i += 1
            elif up == "V" and i < len(nums):
                cy = nums[i] + oy
                pts.append((cx, cy))
                i += 1
            elif up == "C" and i + 5 < len(nums):
                p0 = (cx, cy)
                p1 = (nums[i] + ox, nums[i + 1] + oy)
                p2 = (nums[i + 2] + ox, nums[i + 3] + oy)
                p3 = (nums[i + 4] + ox, nums[i + 5] + oy)
                for step in range(1, samples_per_cubic + 1):
                    t = step / samples_per_cubic
                    u = 1.0 - t
                    x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
                    y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
                    pts.append((x, y))
                cx, cy = p3
                i += 6
            else:
                break
    return pts


def _bbox_of_group(g: ET.Element) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for elem in g.iter():
        tag = elem.tag.rsplit("}", 1)[-1].lower()
        if tag == "rect":
            x, y = float(elem.attrib.get("x", 0)), float(elem.attrib.get("y", 0))
            w, h = float(elem.attrib.get("width", 0)), float(elem.attrib.get("height", 0))
            xs.extend([x, x + w])
            ys.extend([y, y + h])
        elif tag in ("ellipse", "circle"):
            cx, cy = float(elem.attrib.get("cx", 0)), float(elem.attrib.get("cy", 0))
            rx = float(elem.attrib.get("rx", elem.attrib.get("r", 0)))
            ry = float(elem.attrib.get("ry", elem.attrib.get("r", 0)))
            xs.extend([cx - rx, cx + rx])
            ys.extend([cy - ry, cy + ry])
        elif tag in ("polygon", "polyline"):
            nums = [float(x) for x in _NUM_RE.findall(elem.attrib.get("points", ""))]
            xs.extend(nums[i] for i in range(0, len(nums) - 1, 2))
            ys.extend(nums[i + 1] for i in range(0, len(nums) - 1, 2))
        elif tag == "path":
            for px, py in _sample_path(elem.attrib.get("d", "")):
                xs.append(px)
                ys.append(py)
    if not xs or not ys:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def _seg_intersects_box(
    p1: tuple[float, float],
    p2: tuple[float, float],
    box: tuple[float, float, float, float],
    *,
    pad: float = 2.0,
) -> bool:
    """Liang-Barsky segment vs axis-aligned box intersection (inset by *pad*)."""
    x0, y0, x1, y1 = box[0] + pad, box[1] + pad, box[2] - pad, box[3] - pad
    if x0 >= x1 or y0 >= y1:
        return False
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]), (-dy, p1[1] - y0), (dy, y1 - p1[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                t0 = max(t0, r)
            else:
                if r < t0:
                    return False
                t1 = min(t1, r)
    return t0 <= t1


def _boxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    *,
    tol: float = 0.5,
) -> bool:
    """True when two axis-aligned boxes share more than *tol* pt on both axes."""
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def verify_svg_geometry(svg_text: str, ir: ProcessDiagram | dict[str, Any], *, slug: str) -> GeometryReport:
    """Verify lane containment, non-overlapping nodes, edges clear of nodes, and edge
    labels clear of node boxes, other labels, and other edges' paths."""
    ir_dict = ir.model_dump(mode="json") if isinstance(ir, ProcessDiagram) else ir
    root = ET.fromstring(svg_text)
    lanes: dict[str, tuple[float, float]] = {}
    nodes: dict[str, tuple[float, float, float, float]] = {}
    edges: dict[int, list[tuple[float, float]]] = {}
    labels: list[tuple[int, tuple[float, float, float, float], str]] = []
    label_width_fn = _text_width_measurer(DEFAULT_FONT_FILE)

    node_prefix = f"{slug}-n-"
    edge_prefix = f"{slug}-e-"
    lane_prefix = f"{slug}-l-"

    for elem in root.iter():
        gid = elem.attrib.get("id", "")
        if gid.startswith(lane_prefix):
            lane_id = gid[len(lane_prefix) :]
            for child in elem:
                if child.tag.rsplit("}", 1)[-1].lower() == "rect":
                    x = float(child.attrib["x"])
                    w = float(child.attrib["width"])
                    lanes[lane_id] = (x, x + w)
                    break
        elif gid.startswith(node_prefix):
            nid = gid[len(node_prefix) :]
            box = _bbox_of_group(elem)
            if box is not None:
                nodes[nid] = box
        elif gid.startswith(edge_prefix):
            idx_str = gid[len(edge_prefix) :]
            if idx_str.isdigit():
                pts: list[tuple[float, float]] = []
                for child in elem:
                    tag = child.tag.rsplit("}", 1)[-1].lower()
                    if tag == "path" and not pts:
                        pts = _sample_path(child.attrib.get("d", ""))
                    elif tag == "text":
                        content = "".join(child.itertext()).strip()
                        if content:
                            size = float(child.attrib.get("font-size", str(EDGE_PT)))
                            x = float(child.attrib.get("x", "0"))
                            y = float(child.attrib.get("y", "0"))
                            w = label_width_fn(content, size) + 2.0
                            labels.append(
                                (
                                    int(idx_str),
                                    (x - w / 2, y - 0.8 * size, x + w / 2, y + 0.25 * size),
                                    content,
                                )
                            )
                if pts:
                    edges[int(idx_str)] = pts

    lane_violations: list[str] = []
    for node in ir_dict.get("nodes", []):
        nid = node["id"]
        lid = node.get("lane")
        if nid not in nodes or not lid or lid not in lanes:
            continue
        nx0, _, nx1, _ = nodes[nid]
        lx0, lx1 = lanes[lid]
        if nx0 < lx0 - 0.5 or nx1 > lx1 + 0.5:
            lane_violations.append(f"node {nid} [{nx0:.1f}..{nx1:.1f}] crosses lane {lid} [{lx0:.1f}..{lx1:.1f}]")

    node_overlaps: list[str] = []
    nids = sorted(nodes)
    for i, a in enumerate(nids):
        ax0, ay0, ax1, ay1 = nodes[a]
        for b in nids[i + 1 :]:
            bx0, by0, bx1, by1 = nodes[b]
            if min(ax1, bx1) - max(ax0, bx0) > 0.5 and min(ay1, by1) - max(ay0, by0) > 0.5:
                node_overlaps.append(f"nodes {a} and {b} overlap")

    edge_crossings: list[str] = []
    for idx, edge in enumerate(ir_dict.get("edges", [])):
        edge_pts = edges.get(idx)
        if not edge_pts or len(edge_pts) < 2:
            continue
        for nid, box in nodes.items():
            for p1, p2 in itertools.pairwise(edge_pts):
                if _seg_intersects_box(p1, p2, box, pad=2.0):
                    edge_crossings.append(f"edge {idx} ({edge['src']}->{edge['dst']}) crosses node {nid}")
                    break

    label_overlaps: list[str] = []
    for i, (idx_a, box_a, _) in enumerate(labels):
        for nid, node_box in nodes.items():
            if _boxes_overlap(box_a, node_box):
                label_overlaps.append(f"edge {idx_a} label overlaps node {nid}")
        for idx_b, box_b, _ in labels[i + 1 :]:
            if idx_b != idx_a and _boxes_overlap(box_a, box_b):
                label_overlaps.append(f"labels of edges {idx_a} and {idx_b} overlap")
    for idx, box, _ in labels:
        for owner, pts in edges.items():
            if owner == idx or len(pts) < 2:
                continue
            if any(_seg_intersects_box(p1, p2, box, pad=2.0) for p1, p2 in itertools.pairwise(pts)):
                label_overlaps.append(f"edge {idx} label crosses edge {owner}")
                break

    ok = not lane_violations and not node_overlaps and not edge_crossings and not label_overlaps
    return GeometryReport(
        ok=ok,
        node_count=len(nodes),
        edge_count=len(edges),
        lane_violations=tuple(lane_violations),
        node_overlaps=tuple(node_overlaps),
        edge_crossings=tuple(edge_crossings),
        label_overlaps=tuple(label_overlaps),
    )
