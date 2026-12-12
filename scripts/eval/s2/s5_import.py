"""Spike S5: safe text-only Mermaid flowchart extractor to ProcessDiagram IR (Design Section 14.3)."""

from __future__ import annotations

import re

from ba_agent.process_ir import Edge, Lane, Node, NodeKind, ProcessDiagram

_MAX_DEFAULT_BYTES = 50_000
_NODE_TOKEN_RE = re.compile(
    r"""
    (?P<id>[A-Za-z][A-Za-z0-9_]{0,48})
    \s*
    (?:
        \(\[\s*"?(?P<stadium>[^"\]]*?)"?\s*\]\)
        | \(\(\s*"?(?P<circle>[^"\)]*?)"?\s*\)\)
        | \{\s*"?(?P<diamond>[^"\}]*?)"?\s*\}
        | \[\s*"?(?P<rect>[^"\]]*?)"?\s*\]
    )?
    """,
    re.VERBOSE,
)
_EDGE_RE = re.compile(
    r"""
    ^\s*
    (?P<lhs>.+?)
    \s*(?P<arrow>-.->|-->|==>)\s*
    (?:\|\s*"?(?P<pipe_lbl>[^"|]+?)"?\s*\|\s*)?
    (?P<rhs>.+?)
    \s*;?\s*$
    """,
    re.VERBOSE,
)
_SUBGRAPH_RE = re.compile(r'^\s*subgraph\s+(?P<id>[A-Za-z0-9_]+)(?:\s*\[\s*"?(?P<name>[^"\]]+)"?\s*\])?', re.I)
_HEADER_RE = re.compile(r"^\s*(?:flowchart|graph)\b", re.I)
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_QUOTED_EDGE_RE = re.compile(r'^\s*(?P<lhs>.+?)\s+--\s+"(?P<lbl>[^"]+)"\s+-->\s+(?P<rhs>.+?)\s*;?\s*$')


class MermaidImportError(ValueError):
    """Raised when Mermaid source violates S5 trust-boundary or format requirements."""


def _slug_id(raw: str, *, fallback_prefix: str = "n") -> str:
    cleaned = re.sub(r"[^a-z0-9_]", "_", raw.strip().lower()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{fallback_prefix}_{cleaned}" if cleaned else fallback_prefix
    return cleaned[:40]


def _plain_label(raw: str, max_len: int) -> str:
    no_br = _BR_RE.sub(" ", raw or "")
    collapsed = " ".join(no_br.split()).replace('"', "'")
    if len(collapsed) <= max_len:
        return collapsed.strip()
    cut = collapsed[:max_len].rsplit(" ", 1)[0].strip() if " " in collapsed[:max_len] else collapsed[:max_len].strip()
    for opener, closer in (("(", ")"), ("[", "]"), ("{", "}")):
        if cut.count(opener) > cut.count(closer):
            idx = cut.rfind(opener)
            if idx > 0:
                cut = cut[:idx].rstrip(" ,;:-")
    return cut.strip()


def import_mermaid_to_ir(
    code: str,
    *,
    title: str = "Imported Process",
    max_bytes: int = _MAX_DEFAULT_BYTES,
) -> ProcessDiagram:
    """Extract a ``ProcessDiagram`` from plain Mermaid flowchart text without executing or rendering it."""
    if not isinstance(code, str) or not code.strip():
        raise MermaidImportError("Mermaid source is empty")
    raw_bytes = code.encode("utf-8")
    if len(raw_bytes) > max_bytes:
        raise MermaidImportError(f"Mermaid input ({len(raw_bytes)} bytes) exceeds trust limit ({max_bytes} bytes)")

    lines = [
        ln.strip()
        for ln in code.splitlines()
        if ln.strip() and not ln.strip().startswith("```") and not ln.strip().startswith("%%")
    ]
    if not lines or not _HEADER_RE.match(lines[0]):
        raise MermaidImportError(
            f"Only Mermaid flowchart/graph diagrams are supported by S5 importer (got: {lines[0][:40] if lines else 'empty'})"
        )

    lanes: dict[str, Lane] = {}
    nodes: dict[str, Node] = {}
    edges: list[Edge] = []
    current_lane: str | None = None

    def _register_node(token: str) -> str | None:
        m = _NODE_TOKEN_RE.match(token.strip())
        if not m:
            return None
        raw_id = m.group("id")
        if raw_id.lower() in {"end", "subgraph", "flowchart", "graph", "classdef", "style"}:
            return None
        nid = _slug_id(raw_id)
        stadium = m.group("stadium")
        circle = m.group("circle")
        diamond = m.group("diamond")
        rect = m.group("rect")

        kind: NodeKind = "task"
        raw_lbl = ""
        if stadium is not None or circle is not None:
            raw_lbl = (stadium if stadium is not None else circle) or ""
            lower_lbl = raw_lbl.strip().lower()
            kind = "end" if ("end" in lower_lbl or "done" in lower_lbl or "stop" in lower_lbl) else "start"
        elif diamond is not None:
            raw_lbl = diamond
            kind = "and" if ("parallel" in raw_lbl.lower() or raw_lbl.strip() == "+") else "xor"
        elif rect is not None:
            raw_lbl = rect
            kind = "task"

        label = _plain_label(raw_lbl, 80)
        if nid not in nodes:
            nodes[nid] = Node(
                id=nid,
                kind=kind,
                label=label or (nid if kind == "task" else ""),
                lane=current_lane,
            )
        else:
            existing = nodes[nid]
            if existing.lane is None and current_lane is not None:
                existing.lane = current_lane
            if raw_lbl and existing.label == existing.id:
                existing.kind = kind
                existing.label = label or existing.label
        return nid

    for line in lines[1:]:
        lower = line.lower()
        if lower.startswith(("classdef ", "class ", "style ", "linkstyle ")):
            continue
        sub_m = _SUBGRAPH_RE.match(line)
        if sub_m:
            lid = _slug_id(sub_m.group("id"), fallback_prefix="lane")
            lname = _plain_label(sub_m.group("name") or sub_m.group("id"), 40) or lid
            lanes.setdefault(lid, Lane(id=lid, name=lname))
            current_lane = lid
            continue
        if lower == "end":
            current_lane = None
            continue

        q_m = _QUOTED_EDGE_RE.match(line)
        if q_m:
            src_id = _register_node(q_m.group("lhs"))
            dst_id = _register_node(q_m.group("rhs"))
            if src_id and dst_id:
                edges.append(Edge(src=src_id, dst=dst_id, label=_plain_label(q_m.group("lbl"), 40)))
            continue

        edge_m = _EDGE_RE.match(line)
        if edge_m:
            src_id = _register_node(edge_m.group("lhs"))
            dst_id = _register_node(edge_m.group("rhs"))
            if src_id and dst_id:
                cond = edge_m.group("arrow") == "-.->"
                edges.append(
                    Edge(
                        src=src_id,
                        dst=dst_id,
                        label=_plain_label(edge_m.group("pipe_lbl") or "", 40),
                        conditional=cond,
                    )
                )
            continue

        _register_node(line)

    if not nodes:
        raise MermaidImportError("no nodes extracted from Mermaid flowchart")

    # Normalize entry/exit kinds if Mermaid didn't use stadium nodes
    out_srcs = {e.src for e in edges}
    in_dsts = {e.dst for e in edges}
    if not any(n.kind == "start" for n in nodes.values()):
        root = next((n for n in nodes.values() if n.id not in in_dsts), next(iter(nodes.values())))
        root.kind = "start"
    if not any(n.kind == "end" for n in nodes.values()):
        sinks = [n for n in nodes.values() if n.id not in out_srcs and n.kind != "start"]
        if sinks:
            for sink in sinks:
                sink.kind = "end"
        else:
            last = list(nodes.values())[-1]
            last.kind = "end"

    return ProcessDiagram(
        title=title[:120],
        lanes=list(lanes.values()),
        nodes=list(nodes.values()),
        edges=edges,
    )
