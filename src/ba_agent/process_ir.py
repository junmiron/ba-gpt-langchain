"""ProcessDiagram IR schema, deterministic lint, budget collapse ledger, emitters, and traceability."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .i18n import DIAGRAM_LABELS, Language, fold_accents
from .mermaid_utils import RESERVED_IDS

ID_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"
NodeKind = Literal["start", "end", "task", "xor", "and"]
_HTML_MARKUP_RE = re.compile(r"<\s*/?\s*(?:br|b|i|strong|em|p|div|span|script|a|img)\b[^>]*>", re.I)


def _fold_ir_id(value: object) -> object:
    """Accent-fold and case-fold an IR identifier before the ASCII pattern validates it.

    A Spanish-authored IR sometimes carries ``Decisión`` or ``INICIO`` as a node id (design
    add-spanish-support §4: ``fold_accents()`` ``mode="before"``). Folding lets those reach the
    strict ``ID_PATTERN`` instead of burning an IR-repair cycle; every id field shares this one
    normaliser, so node, lane and edge references stay consistent. Non-string payloads pass
    through for pydantic to reject. Display labels are never folded — ids only.
    """
    if not isinstance(value, str):
        return value
    return fold_accents(value.strip(), mode="before").lower()


class Lane(BaseModel):
    id: str = Field(pattern=ID_PATTERN)
    name: str = Field(min_length=1, max_length=40)

    _fold_id = field_validator("id", mode="before")(_fold_ir_id)


class Node(BaseModel):
    id: str = Field(pattern=ID_PATTERN)
    kind: NodeKind
    label: str = Field("", max_length=80)
    lane: str | None = None
    step_ref: str | None = None

    _fold_id = field_validator("id", mode="before")(_fold_ir_id)


class Edge(BaseModel):
    src: str = Field(pattern=ID_PATTERN)
    dst: str = Field(pattern=ID_PATTERN)
    label: str = Field("", max_length=40)
    conditional: bool = False

    _fold_ids = field_validator("src", "dst", mode="before")(_fold_ir_id)


class FidelityLedgerEntry(BaseModel):
    """Audit record for any deterministic collapse, merge, drop, or truncation (Design Section 7.6)."""

    kind: Literal["collapse", "merge", "drop", "truncate"]
    ids: list[str]
    reason: str


class ProcessDiagram(BaseModel):
    kind: Literal["process"] = "process"
    title: str = Field(min_length=1, max_length=120)
    lanes: list[Lane] = Field(default_factory=list)
    nodes: list[Node]
    edges: list[Edge]


def _coerce_known_ids(known_or_rows: Iterable[str] | Sequence[dict[str, Any]]) -> set[str]:
    known: set[str] = set()
    for item in known_or_rows:
        if isinstance(item, dict):
            rid = str(item.get("id") or "").strip()
            if rid:
                known.add(rid)
        else:
            rid = str(item).strip()
            if rid:
                known.add(rid)
    return known


def _escape_mermaid_label(text: str) -> str:
    cleaned = " ".join((text or "").split()).replace('"', "'").replace("|", "/").replace(";", ",")
    # Map brackets/braces to parentheses and flatten nested or unbalanced delimiters so
    # Mermaid parsers and validate_mermaid() never misread inner groups as nested nodes.
    out: list[str] = []
    open_positions: list[int] = []
    depth = 0
    for ch in cleaned:
        if ch in "([{":
            if depth == 0:
                open_positions.append(len(out))
                out.append("(")
            elif out and out[-1] not in " (,/:-":
                out.append(" ")
            depth += 1
        elif ch in ")]}":
            if depth > 1:
                depth -= 1
            elif depth == 1:
                depth = 0
                open_positions.pop()
                out.append(")")
        else:
            out.append(ch)
    for pos in open_positions:
        out[pos] = ""
    collapsed = re.sub(r"\s+", " ", "".join(out))
    collapsed = re.sub(r"\(\s+", "(", collapsed)
    collapsed = re.sub(r"\s+\)", ")", collapsed)
    collapsed = re.sub(r"\(\s*\)", "", collapsed)
    return re.sub(r"\s+", " ", collapsed).strip()


def _mmd_node_id(node_id: str) -> str:
    return f"n_{node_id}" if node_id in RESERVED_IDS else node_id


def lint_process_diagram(ir: ProcessDiagram, *, max_nodes: int = 24) -> tuple[list[str], list[str]]:
    """Return ``(errors, warnings)`` enforcing Design Section 7.4 deterministic IR rules."""
    errors: list[str] = []
    warnings: list[str] = []

    seen_lanes: set[str] = set()
    for lane in ir.lanes:
        if lane.id in seen_lanes:
            errors.append(f"duplicate lane id '{lane.id}'")
        seen_lanes.add(lane.id)
        if _HTML_MARKUP_RE.search(lane.name):
            errors.append(f"lane '{lane.id}' contains HTML markup")

    nodes_by_id: dict[str, Node] = {}
    for node in ir.nodes:
        if node.id in nodes_by_id:
            errors.append(f"duplicate node id '{node.id}'")
        nodes_by_id[node.id] = node
        if node.lane is not None and node.lane not in seen_lanes:
            errors.append(f"node '{node.id}' references unknown lane '{node.lane}'")
        if node.kind == "task" and not node.label.strip():
            errors.append(f"task node '{node.id}' must have a non-empty label")
        if _HTML_MARKUP_RE.search(node.label):
            errors.append(f"node '{node.id}' label contains HTML markup")

    if len(ir.nodes) > max_nodes:
        errors.append(f"node count {len(ir.nodes)} exceeds budget cap {max_nodes}")

    outgoing: dict[str, list[Edge]] = defaultdict(list)
    incoming: dict[str, list[Edge]] = defaultdict(list)
    for idx, edge in enumerate(ir.edges):
        if edge.src not in nodes_by_id:
            errors.append(f"edge #{idx} src '{edge.src}' does not exist")
        if edge.dst not in nodes_by_id:
            errors.append(f"edge #{idx} dst '{edge.dst}' does not exist")
        if _HTML_MARKUP_RE.search(edge.label):
            errors.append(f"edge #{idx} label contains HTML markup")
        outgoing[edge.src].append(edge)
        incoming[edge.dst].append(edge)

    starts = [n.id for n in ir.nodes if n.kind == "start"]
    ends = [n.id for n in ir.nodes if n.kind == "end"]
    if not starts:
        errors.append("diagram must contain at least one 'start' node")
    if not ends:
        errors.append("diagram must contain at least one 'end' node")

    if starts:
        visited: set[str] = set()
        queue: deque[str] = deque(starts)
        while queue:
            cur = queue.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            for edge in outgoing.get(cur, ()):
                if edge.dst in nodes_by_id and edge.dst not in visited:
                    queue.append(edge.dst)
        for node in ir.nodes:
            if node.id not in visited:
                errors.append(f"node '{node.id}' is unreachable from start")

    and_splits = 0
    and_joins = 0
    for node in ir.nodes:
        out_edges = outgoing.get(node.id, [])
        in_edges = incoming.get(node.id, [])
        if node.kind != "end" and not out_edges:
            errors.append(f"non-end node '{node.id}' has no outgoing edge")
        if node.kind == "xor" and len(out_edges) >= 2:
            for edge in out_edges:
                if not edge.label.strip():
                    errors.append(f"xor split '{node.id}' has unlabelled outgoing edge to '{edge.dst}'")
        if node.kind == "and":
            if len(out_edges) >= 2:
                and_splits += 1
            if len(in_edges) >= 2:
                and_joins += 1

    if and_splits != and_joins:
        warnings.append(f"unbalanced parallel gateways: {and_splits} and-split(s) vs {and_joins} and-join(s)")

    return errors, warnings


def enforce_node_budget(
    ir: ProcessDiagram,
    *,
    max_nodes: int = 24,
    language: Language = "en",
    summary_label_fmt: str | None = None,
) -> tuple[ProcessDiagram, list[FidelityLedgerEntry]]:
    """Collapse excess tail steps when ``len(ir.nodes) > max_nodes``, recording a ledger entry."""
    if len(ir.nodes) <= max_nodes:
        return ir, []

    nodes_by_id = {n.id: n for n in ir.nodes}
    outgoing: dict[str, list[Edge]] = defaultdict(list)
    for edge in ir.edges:
        outgoing[edge.src].append(edge)

    starts = [n.id for n in ir.nodes if n.kind == "start"]
    ends = [n.id for n in ir.nodes if n.kind == "end"]
    bfs_order: list[str] = []
    seen_bfs: set[str] = set()
    q: deque[str] = deque(starts)
    while q:
        cur = q.popleft()
        if cur in seen_bfs or cur not in nodes_by_id:
            continue
        seen_bfs.add(cur)
        bfs_order.append(cur)
        for edge in outgoing.get(cur, ()):
            if edge.dst not in seen_bfs:
                q.append(edge.dst)
    for node in ir.nodes:
        if node.id not in seen_bfs:
            bfs_order.append(node.id)

    # Preserve start nodes and as many end nodes as possible while keeping 1 slot for the summary node.
    terminals = list(dict.fromkeys([*starts[:1], *ends[:1]]))
    middle = [nid for nid in bfs_order if nid not in set(terminals)]
    keep_middle_count = max(0, max_nodes - len(terminals) - 1)
    kept_set = set(terminals) | set(middle[:keep_middle_count])
    collapsed_ids = [n.id for n in ir.nodes if n.id not in kept_set]
    if not collapsed_ids:
        return ir, []

    summary_id = "collapsed_steps"
    while summary_id in kept_set:
        summary_id = f"{summary_id}_n"[:40]
    summary_lane = next((nodes_by_id[nid].lane for nid in collapsed_ids if nodes_by_id[nid].lane is not None), None)
    summary_tpl = (
        summary_label_fmt
        if summary_label_fmt is not None
        else DIAGRAM_LABELS[language]["process_ir"]["collapsed_steps"]
    )
    summary_label = summary_tpl.format(count=len(collapsed_ids))[:80]
    summary_node = Node(id=summary_id, kind="task", label=summary_label, lane=summary_lane, step_ref=None)

    kept_nodes = [n.model_copy(deep=True) for n in ir.nodes if n.id in kept_set and n.kind != "end"]
    kept_ends = [n.model_copy(deep=True) for n in ir.nodes if n.id in kept_set and n.kind == "end"]
    new_nodes = [*kept_nodes, summary_node, *kept_ends]

    new_edges: list[Edge] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for edge in ir.edges:
        src = edge.src if edge.src in kept_set else summary_id
        dst = edge.dst if edge.dst in kept_set else summary_id
        if src == dst:
            continue
        key = (src, dst, edge.label)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        new_edges.append(Edge(src=src, dst=dst, label=edge.label, conditional=edge.conditional))

    # Guarantee connectivity of the summary node so lint_process_diagram passes cleanly.
    if kept_ends and not any(e.src == summary_id for e in new_edges):
        new_edges.append(Edge(src=summary_id, dst=kept_ends[0].id, label="", conditional=False))
    if not any(e.dst == summary_id for e in new_edges) and starts:
        anchor = next((nid for nid in kept_set if nid not in ends), starts[0])
        new_edges.append(Edge(src=anchor, dst=summary_id, label="", conditional=False))

    collapsed = ProcessDiagram(
        title=ir.title,
        lanes=[ln.model_copy(deep=True) for ln in ir.lanes],
        nodes=new_nodes,
        edges=new_edges,
    )
    entry = FidelityLedgerEntry(
        kind="collapse",
        ids=collapsed_ids,
        reason=f"collapsed {len(collapsed_ids)} node(s) exceeding node budget {max_nodes}",
    )
    return collapsed, [entry]


def canonical_json(ir: ProcessDiagram) -> str:
    """Deterministic canonical JSON for stable hashing (Design Section 7.5)."""
    return json.dumps(ir.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def ir_sha256(ir: ProcessDiagram) -> str:
    """SHA-256 hex digest over canonical JSON of *ir*."""
    return hashlib.sha256(canonical_json(ir).encode("utf-8")).hexdigest()


def to_mermaid(ir: ProcessDiagram, *, language: Language = "en") -> str:
    """Compatibility emitter: ``ProcessDiagram`` -> plain Mermaid ``flowchart TD`` (Design Section 8.1)."""
    proc_labels = DIAGRAM_LABELS[language]["process_ir"]
    lines: list[str] = ["flowchart TD"]
    nodes_by_lane: dict[str | None, list[Node]] = defaultdict(list)
    for node in ir.nodes:
        nodes_by_lane[node.lane].append(node)

    def _decl(node: Node) -> str:
        mid = _mmd_node_id(node.id)
        if node.kind == "start":
            lbl = _escape_mermaid_label(node.label or proc_labels["start"])
            return f'{mid}(["{lbl}"])'
        if node.kind == "end":
            lbl = _escape_mermaid_label(node.label or proc_labels["end"])
            return f'{mid}(["{lbl}"])'
        if node.kind == "xor":
            lbl = _escape_mermaid_label(node.label or proc_labels["decision"])
            return f'{mid}{{"{lbl}"}}'
        if node.kind == "and":
            lbl = _escape_mermaid_label(node.label or proc_labels["parallel"])
            return f'{mid}{{"{lbl}"}}'
        lbl = _escape_mermaid_label(node.label)
        return f'{mid}["{lbl}"]'

    for node in nodes_by_lane.get(None, []):
        lines.append(f"    {_decl(node)}")

    for lane in ir.lanes:
        lane_nodes = nodes_by_lane.get(lane.id, [])
        if not lane_nodes:
            continue
        lane_mid = f"lane_{lane.id}"
        lines.append(f'    subgraph {lane_mid}["{_escape_mermaid_label(lane.name)}"]')
        for node in lane_nodes:
            lines.append(f"        {_decl(node)}")
        lines.append("    end")

    for edge in ir.edges:
        src = _mmd_node_id(edge.src)
        dst = _mmd_node_id(edge.dst)
        arrow = "-.->" if edge.conditional else "-->"
        lbl = _escape_mermaid_label(edge.label)
        if lbl:
            edge_text = f'"{lbl}"' if any(c in "()" for c in lbl) else lbl
            lines.append(f"    {src} {arrow}|{edge_text}| {dst}")
        else:
            lines.append(f"    {src} {arrow} {dst}")

    return "\n".join(lines)


def step_link_verdicts(
    ir: ProcessDiagram,
    known_or_rows: Iterable[str] | Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    """Verify node ``step_ref`` values against ledger ids by set membership (Design Section 9)."""
    known = _coerce_known_ids(known_or_rows)
    verdicts: list[dict[str, str]] = []
    for node in ir.nodes:
        ref = (node.step_ref or "").strip()
        if not ref:
            verdicts.append({"node_id": node.id, "step_ref": "", "verdict": "unlinked"})
        elif ref in known:
            verdicts.append({"node_id": node.id, "step_ref": ref, "verdict": "verified"})
        else:
            verdicts.append({"node_id": node.id, "step_ref": ref, "verdict": "dangling"})
    return verdicts


def coverage_errors(ir: ProcessDiagram, spec_rows: Sequence[dict[str, Any]]) -> list[str]:
    """Check FR-/INT- row coverage and dangling ``step_ref`` values (Design Section 9)."""
    in_scope = [str(r["id"]) for r in spec_rows if str(r.get("id") or "").startswith(("FR-", "INT-"))]
    known = _coerce_known_ids(spec_rows)
    errors: list[str] = []
    referenced: set[str] = set()

    for node in ir.nodes:
        if node.step_ref:
            if node.step_ref not in known:
                errors.append(f"node '{node.id}' has dangling step_ref '{node.step_ref}'")
            else:
                referenced.add(node.step_ref)

    for row_id in in_scope:
        if row_id not in referenced:
            errors.append(f"uncovered spec row '{row_id}': no diagram node references it")
    return errors


def _kind_fallback(kind: str, language: Language) -> str:
    """Display label for a node whose ``label`` is empty (lint only guarantees labels on task nodes).

    Spanish maps the gateway kinds onto the catalog's process-IR labels; ``task`` keeps the
    capitalised kind (unreachable in lint-valid IRs, where task labels are mandatory).
    """
    if language == "es":
        proc = DIAGRAM_LABELS["es"]["process_ir"]
        mapped = {"start": proc["start"], "end": proc["end"], "xor": proc["decision"], "and": proc["parallel"]}.get(
            kind
        )
        if mapped is not None:
            return mapped
    return kind.capitalize()


def derived_process_steps(ir: ProcessDiagram, *, language: Language = "en") -> list[dict[str, Any]]:
    """Deterministic DFS walk from ``start`` over edges for section 7.2 swimlane summary (Design Section 9)."""
    proc_labels = DIAGRAM_LABELS[language]["process_ir"]
    nodes_by_id = {n.id: n for n in ir.nodes}
    lanes_by_id = {ln.id: ln.name for ln in ir.lanes}
    outgoing: dict[str, list[Edge]] = defaultdict(list)
    for edge in ir.edges:
        outgoing[edge.src].append(edge)

    rows: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    visited_nodes: set[str] = set()

    def _walk(node_id: str) -> None:
        if node_id not in nodes_by_id or node_id in visited_nodes:
            return
        visited_nodes.add(node_id)
        src_node = nodes_by_id[node_id]
        src_label = src_node.label or _kind_fallback(src_node.kind, language)
        actor = lanes_by_id.get(src_node.lane or "", src_node.lane) if src_node.lane else None

        for edge in outgoing.get(node_id, ()):
            edge_key = (edge.src, edge.dst, edge.label)
            if edge_key in seen_edges or edge.dst not in nodes_by_id:
                continue
            seen_edges.add(edge_key)
            dst_node = nodes_by_id[edge.dst]
            dst_label = dst_node.label or _kind_fallback(dst_node.kind, language)
            stage = f"{src_label} — {edge.label}" if edge.label else src_label
            is_cycle = edge.dst in visited_nodes
            if is_cycle:
                status = proc_labels["returns_to"].format(dst=dst_label)
                action = status
            else:
                status = (
                    f"{dst_label} {proc_labels['decision_marker']}" if dst_node.kind in ("xor", "and") else dst_label
                )
                action = dst_label
            rows.append(
                {
                    "stage": stage,
                    "actor": actor,
                    "action": action,
                    "status": status,
                    "node_label": src_node.label or "",
                    "source": edge.src,
                    "target": edge.dst,
                    "step_ref": src_node.step_ref,
                }
            )
            if not is_cycle:
                _walk(edge.dst)

    starts = [n.id for n in ir.nodes if n.kind == "start"]
    if not starts and ir.nodes:
        starts = [ir.nodes[0].id]
    for start_id in starts:
        _walk(start_id)

    return rows


def narration(ir: ProcessDiagram) -> str:
    """Deterministic IR-to-prose walk for semantic review without rendering images (Design Section 10.3)."""
    nodes_by_id = {n.id: n for n in ir.nodes}
    lanes_by_id = {ln.id: ln.name for ln in ir.lanes}
    outgoing: dict[str, list[Edge]] = defaultdict(list)
    for edge in ir.edges:
        outgoing[edge.src].append(edge)

    def _desc(node_id: str) -> str:
        node = nodes_by_id[node_id]
        actor = f" [{lanes_by_id.get(node.lane, node.lane)}]" if node.lane else ""
        ref = f" ({node.step_ref})" if node.step_ref else ""
        lbl = node.label or node.kind
        return f"{node_id}{actor}: {lbl}{ref}"

    lines: list[str] = [f"Process: {ir.title}"]
    starts = [n.id for n in ir.nodes if n.kind == "start"]
    visited: set[str] = set()

    def _walk(node_id: str, depth: int) -> None:
        indent = "  " * depth
        if node_id in visited:
            lines.append(f"{indent}-> returns to {node_id} ({nodes_by_id[node_id].label or nodes_by_id[node_id].kind})")
            return
        visited.add(node_id)
        lines.append(f"{indent}- {_desc(node_id)}")
        for edge in outgoing.get(node_id, ()):
            tag = f"[{edge.label}] " if edge.label else ""
            if edge.dst in visited:
                target_lbl = nodes_by_id[edge.dst].label or nodes_by_id[edge.dst].kind
                lines.append(f"{indent}  -> {tag}returns to {edge.dst} ({target_lbl})")
            elif edge.dst in nodes_by_id:
                if tag:
                    lines.append(f"{indent}  {tag.strip()}")
                _walk(edge.dst, depth + 1)

    for start_id in starts:
        _walk(start_id, 0)

    for node in ir.nodes:
        if node.id not in visited:
            lines.append(f"- [unreachable] {_desc(node.id)}")

    return "\n".join(lines)


__all__ = [
    "ID_PATTERN",
    "Edge",
    "FidelityLedgerEntry",
    "Lane",
    "Node",
    "NodeKind",
    "ProcessDiagram",
    "canonical_json",
    "coverage_errors",
    "derived_process_steps",
    "enforce_node_budget",
    "ir_sha256",
    "lint_process_diagram",
    "narration",
    "step_link_verdicts",
    "to_mermaid",
]
