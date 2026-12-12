"""Typed ProcessDiagram review findings, mandatory citation grounding, and atomic patches (Design Section 10)."""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Sequence
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from .process_ir import Edge, Node, ProcessDiagram, _coerce_known_ids, lint_process_diagram

_SPEC_ID_RE = re.compile(r"\b(?:FR|INT|NFR|CON|ASM|KPI)-\d+\b", re.I)

_OP_PRIORITY = {
    "add_node": 0,
    "relabel_node": 1,
    "set_lane": 2,
    "remove_edge": 3,
    "retarget_edge": 4,
    "add_edge": 5,
    "remove_node": 6,
}


class AddNode(BaseModel):
    op: Literal["add_node"] = "add_node"
    node: Node


class RemoveNode(BaseModel):
    op: Literal["remove_node"] = "remove_node"
    node_id: str


class RelabelNode(BaseModel):
    op: Literal["relabel_node"] = "relabel_node"
    node_id: str
    label: str = Field(max_length=80)


class AddEdge(BaseModel):
    op: Literal["add_edge"] = "add_edge"
    edge: Edge


class RemoveEdge(BaseModel):
    op: Literal["remove_edge"] = "remove_edge"
    src: str
    dst: str


class RetargetEdge(BaseModel):
    op: Literal["retarget_edge"] = "retarget_edge"
    src: str
    old_dst: str
    new_dst: str


class SetLane(BaseModel):
    op: Literal["set_lane"] = "set_lane"
    node_id: str
    lane: str | None = None


PatchOp = Annotated[
    AddNode | RemoveNode | RelabelNode | AddEdge | RemoveEdge | RetargetEdge | SetLane,
    Field(discriminator="op"),
]


class Finding(BaseModel):
    severity: Literal["blocker", "major", "minor"]
    evidence: str
    problem: str
    patch: list[PatchOp] = Field(default_factory=list)


class Review(BaseModel):
    verdict: Literal["approve", "revise"]
    findings: list[Finding] = Field(default_factory=list)


def grounded(finding: Finding, known_or_rows: Iterable[str] | Sequence[dict[str, Any]]) -> bool:
    """Return ``True`` iff *finding.evidence* cites a resolvable spec row ID (Design Section 10.2)."""
    known = {k.upper() for k in _coerce_known_ids(known_or_rows)}
    if not known:
        return False
    cited = {m.group(0).upper() for m in _SPEC_ID_RE.finditer(finding.evidence or "")}
    return bool(cited & known)


def _apply_one_op(ir: ProcessDiagram, patch: PatchOp) -> None:
    if isinstance(patch, AddNode):
        if any(n.id == patch.node.id for n in ir.nodes):
            raise ValueError(f"node '{patch.node.id}' already exists")
        ir.nodes.append(copy.deepcopy(patch.node))
    elif isinstance(patch, RemoveNode):
        before = len(ir.nodes)
        ir.nodes = [n for n in ir.nodes if n.id != patch.node_id]
        if len(ir.nodes) == before:
            raise ValueError(f"node '{patch.node_id}' does not exist")
        ir.edges = [e for e in ir.edges if e.src != patch.node_id and e.dst != patch.node_id]
    elif isinstance(patch, RelabelNode):
        for node in ir.nodes:
            if node.id == patch.node_id:
                node.label = patch.label
                return
        raise ValueError(f"node '{patch.node_id}' does not exist")
    elif isinstance(patch, SetLane):
        for node in ir.nodes:
            if node.id == patch.node_id:
                node.lane = patch.lane
                return
        raise ValueError(f"node '{patch.node_id}' does not exist")
    elif isinstance(patch, AddEdge):
        ir.edges.append(copy.deepcopy(patch.edge))
    elif isinstance(patch, RemoveEdge):
        before = len(ir.edges)
        ir.edges = [e for e in ir.edges if not (e.src == patch.src and e.dst == patch.dst)]
        if len(ir.edges) == before:
            raise ValueError(f"edge '{patch.src} -> {patch.dst}' does not exist")
    elif isinstance(patch, RetargetEdge):
        changed = False
        for edge in ir.edges:
            if edge.src == patch.src and edge.dst == patch.old_dst:
                edge.dst = patch.new_dst
                changed = True
                break
        if not changed:
            raise ValueError(f"edge '{patch.src} -> {patch.old_dst}' does not exist")


def apply_patches(
    ir: ProcessDiagram,
    findings: Sequence[Finding],
    *,
    max_nodes: int = 24,
) -> tuple[ProcessDiagram, int, int]:
    """Apply all patch ops atomically in deterministic order; reject the whole batch if lint fails.

    Returns ``(resulting_ir, patches_applied, patches_rejected)``.
    """
    ops = [op for finding in findings for op in finding.patch]
    if not ops:
        return ir, 0, 0

    ordered_ops = sorted(ops, key=lambda op: _OP_PRIORITY[op.op])
    candidate = ir.model_copy(deep=True)
    try:
        for op in ordered_ops:
            _apply_one_op(candidate, op)
        candidate = ProcessDiagram.model_validate(candidate.model_dump())
    except (ValueError, Exception):  # noqa: BLE001 - reject invalid patch batches atomically
        return ir, 0, len(ops)

    lint_errs, _ = lint_process_diagram(candidate, max_nodes=max_nodes)
    if lint_errs:
        return ir, 0, len(ops)
    return candidate, len(ops), 0


__all__ = [
    "AddEdge",
    "AddNode",
    "Finding",
    "PatchOp",
    "RelabelNode",
    "RemoveEdge",
    "RemoveNode",
    "RetargetEdge",
    "Review",
    "SetLane",
    "apply_patches",
    "grounded",
]
