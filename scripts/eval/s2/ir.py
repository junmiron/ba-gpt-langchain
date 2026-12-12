"""Compatibility re-exports from shipped ``ba_agent.process_ir`` for Spike S2 tooling."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ba_agent.process_ir import (
    ID_PATTERN,
    Edge,
    FidelityLedgerEntry,
    Lane,
    Node,
    NodeKind,
    ProcessDiagram,
    canonical_json,
    coverage_errors,
    derived_process_steps,
    enforce_node_budget,
    ir_sha256,
    lint_process_diagram,
    narration,
    to_mermaid,
)
from ba_agent.process_ir import step_link_verdicts as _shipped_step_link_verdicts


def step_link_verdicts(ir: ProcessDiagram, spec_rows: Sequence[dict[str, Any]]) -> list[tuple[str, str]]:
    """Thin Spike S2 tuple adapter over :func:`ba_agent.process_ir.step_link_verdicts`."""
    return [(row["node_id"], row["verdict"]) for row in _shipped_step_link_verdicts(ir, spec_rows)]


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
