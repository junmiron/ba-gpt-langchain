"""Schema, lint, budget enforcement, canonical hashing, traceability, and Mermaid emitter for C4 diagrams."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .i18n import DIAGRAM_LABELS, Language
from .process_ir import FidelityLedgerEntry, _fold_ir_id

_ID_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"
_MARKUP_RE = re.compile(r"<br\s*/?>|%%|\r|\n", re.I)

C4Kind = Literal["person", "system", "external_system", "container", "component"]
C4Level = Literal["c4_context", "c4_container", "c4_component"]
MAX_C4_ELEMENTS = 9


class _StrictIR(BaseModel):
    model_config = ConfigDict(extra="forbid")


class C4Element(_StrictIR):
    """One C4 node (person, system, external system, container, or component)."""

    id: str = Field(pattern=_ID_PATTERN)
    kind: C4Kind
    name: str = Field(max_length=60)
    description: str = Field("", max_length=120)
    technology: str = Field("", max_length=40)
    boundary: str | None = None
    element_ref: str | None = None

    _fold_id = field_validator("id", mode="before")(_fold_ir_id)


class C4Boundary(_StrictIR):
    """Logical grouping boundary around C4 elements."""

    id: str = Field(pattern=_ID_PATTERN)
    name: str = Field(max_length=60)
    parent: str | None = None

    _fold_id = field_validator("id", mode="before")(_fold_ir_id)


class C4Relationship(_StrictIR):
    """Directed interaction between two C4 elements."""

    src: str
    dst: str
    label: str = Field(max_length=60)
    technology: str = Field("", max_length=40)

    # Same normaliser as the element/boundary ids so a Spanish-authored ``Decisión`` reference
    # still resolves to the folded element id during lint (design add-spanish-support §4).
    _fold_ids = field_validator("src", "dst", mode="before")(_fold_ir_id)


class C4Diagram(_StrictIR):
    """Typed C4 architecture IR authored as JSON; compiled deterministically to Mermaid C4."""

    kind: C4Level = "c4_context"
    title: str = Field(max_length=120)
    elements: list[C4Element]
    boundaries: list[C4Boundary] = Field(default_factory=list)
    relationships: list[C4Relationship] = Field(default_factory=list)


def normalise_c4_boundaries(ir: C4Diagram) -> C4Diagram:
    """Clear placeholder or undeclared ``boundary`` values so external actors sit at top level."""
    declared = {b.id for b in ir.boundaries}
    changed = False
    fixed_elements: list[C4Element] = []
    for elem in ir.elements:
        bnd = elem.boundary
        if bnd is not None and (
            not bnd.strip() or bnd.strip().lower() in {"external", "none", "null", "ninguno"} or bnd not in declared
        ):
            fixed_elements.append(elem.model_copy(update={"boundary": None}))
            changed = True
        else:
            fixed_elements.append(elem)
    return ir.model_copy(update={"elements": fixed_elements}) if changed else ir


def _escape_plain(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", (text or "").replace("\r", " ").replace("\n", " ")).strip()
    return collapsed.replace('"', "'").replace("`", "'")


def lint_c4_diagram(ir: C4Diagram) -> tuple[list[str], list[str]]:
    """Deterministic lint checks for C4Diagram structure and reference integrity."""
    errors: list[str] = []
    warnings: list[str] = []

    if not ir.elements:
        errors.append("c4 diagram has no elements")
        return errors, warnings

    elem_counts = Counter(e.id for e in ir.elements)
    for eid, count in sorted(elem_counts.items()):
        if count > 1:
            errors.append(f"duplicate element id '{eid}'")
    elem_ids = set(elem_counts)

    bnd_counts = Counter(b.id for b in ir.boundaries)
    for bid, count in sorted(bnd_counts.items()):
        if count > 1:
            errors.append(f"duplicate boundary id '{bid}'")
    bnd_ids = set(bnd_counts)

    for bnd in ir.boundaries:
        if not bnd.name.strip():
            errors.append(f"boundary '{bnd.id}' has empty name")
        if bnd.parent is not None:
            if bnd.parent not in bnd_ids:
                errors.append(f"boundary '{bnd.id}' references unknown parent '{bnd.parent}'")
            elif bnd.parent == bnd.id:
                errors.append(f"boundary '{bnd.id}' cannot be its own parent")

    for elem in ir.elements:
        if not elem.name.strip():
            errors.append(f"element '{elem.id}' has empty name")
        if _MARKUP_RE.search(elem.name) or _MARKUP_RE.search(elem.description):
            errors.append(f"element '{elem.id}' contains HTML or directive markup; labels must be plain text")
        if elem.boundary is not None and elem.boundary not in bnd_ids:
            errors.append(f"element '{elem.id}' references unknown boundary '{elem.boundary}'")
        if elem.kind in ("container", "component") and not elem.technology.strip():
            warnings.append(f"{elem.kind} '{elem.id}' has empty technology")

    for idx, rel in enumerate(ir.relationships):
        if rel.src not in elem_ids:
            errors.append(f"relationship #{idx} src '{rel.src}' is unknown")
        if rel.dst not in elem_ids:
            errors.append(f"relationship #{idx} dst '{rel.dst}' is unknown")
        if rel.src == rel.dst:
            errors.append(f"relationship #{idx} '{rel.src}' cannot self-loop")
        if not rel.label.strip():
            errors.append(f"relationship #{idx} ({rel.src}->{rel.dst}) has empty label")

    return errors, warnings


def enforce_c4_element_budget(
    ir: C4Diagram,
    *,
    max_elements: int = MAX_C4_ELEMENTS,
) -> tuple[C4Diagram, list[FidelityLedgerEntry]]:
    """Retain at most *max_elements* C4 elements, recording dropped elements in the fidelity ledger."""
    if len(ir.elements) <= max_elements:
        return ir, []

    degree: Counter[str] = Counter()
    for rel in ir.relationships:
        degree[rel.src] += 1
        degree[rel.dst] += 1

    # Score keeps spec-referenced elements and central hubs first, preserving original order on ties.
    ranked = sorted(
        enumerate(ir.elements),
        key=lambda pair: (
            -(1 if pair[1].element_ref else 0),
            -(1 if pair[1].kind in ("person", "system") else 0),
            -degree[pair[1].id],
            pair[0],
        ),
    )
    kept_indices = sorted(idx for idx, _ in ranked[:max_elements])
    kept_ids = {ir.elements[idx].id for idx in kept_indices}
    dropped_ids = [el.id for el in ir.elements if el.id not in kept_ids]

    kept_elements = [ir.elements[idx].model_copy(deep=True) for idx in kept_indices]
    used_boundaries = {el.boundary for el in kept_elements if el.boundary}
    # Keep ancestor boundaries if nested
    bnd_map = {b.id: b for b in ir.boundaries}
    for bid in list(used_boundaries):
        cur = bnd_map.get(bid)
        while cur and cur.parent and cur.parent in bnd_map:
            used_boundaries.add(cur.parent)
            cur = bnd_map[cur.parent]

    kept_boundaries = [b.model_copy(deep=True) for b in ir.boundaries if b.id in used_boundaries]
    kept_rels = [r.model_copy(deep=True) for r in ir.relationships if r.src in kept_ids and r.dst in kept_ids]

    trimmed = C4Diagram(
        kind=ir.kind,
        title=ir.title,
        elements=kept_elements,
        boundaries=kept_boundaries,
        relationships=kept_rels,
    )
    ledger = [
        FidelityLedgerEntry(
            kind="collapse",
            ids=dropped_ids,
            reason=f"omitted {len(dropped_ids)} C4 element(s) exceeding budget {max_elements}",
        )
    ]
    return trimmed, ledger


def canonical_c4_json(ir: C4Diagram) -> str:
    """Deterministic canonical JSON representation for C4 hashing and storage."""
    return json.dumps(ir.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def c4_sha256(ir: C4Diagram) -> str:
    """SHA-256 hex digest of :func:`canonical_c4_json`."""
    return hashlib.sha256(canonical_c4_json(ir).encode("utf-8")).hexdigest()


def element_link_verdicts(ir: C4Diagram, valid_ids: Iterable[str]) -> dict[str, Any]:
    """Verify ``element_ref`` links on C4 elements by exact set membership."""
    ledger_set = {rid.strip() for rid in valid_ids if rid and rid.strip()}
    verified: list[dict[str, str]] = []
    dropped: list[dict[str, str]] = []
    unlinked = 0
    for elem in ir.elements:
        ref = (elem.element_ref or "").strip()
        if not ref:
            unlinked += 1
            continue
        if ref in ledger_set:
            verified.append({"step": _escape_plain(elem.name), "row_id": ref})
        else:
            dropped.append({"step": _escape_plain(elem.name), "row_id": ref})
    return {
        "verified": len(verified),
        "unverified": len(dropped),
        "unlinked": unlinked,
        "links": verified,
        "dropped": dropped,
    }


def _render_element_line(elem: C4Element, indent: str = "    ", *, language: Language = "en") -> str:
    name = _escape_plain(elem.name)
    desc = _escape_plain(elem.description)
    tech = _escape_plain(elem.technology)
    c4_labels = DIAGRAM_LABELS[language]["c4_ir"]
    if elem.kind == "person":
        return f'{indent}Person({elem.id}, "{name}", "{desc}")'
    if elem.kind == "external_system":
        return f'{indent}System_Ext({elem.id}, "{name}", "{desc}")'
    if elem.kind == "container":
        return f'{indent}Container({elem.id}, "{name}", "{tech or c4_labels["service"]}", "{desc}")'
    if elem.kind == "component":
        return f'{indent}Component({elem.id}, "{name}", "{tech or c4_labels["module"]}", "{desc}")'
    return f'{indent}System({elem.id}, "{name}", "{desc}")'


def to_mermaid_c4(ir: C4Diagram, *, language: Language = "en") -> str:
    """Emit Mermaid 12.2.0 C4 text with calibrated layout config (Design §8.4, P6 calibration)."""
    shape_in_row = 2 if len(ir.elements) <= 5 else 3
    init_cfg = {
        "c4": {
            "c4ShapeInRow": shape_in_row,
            "c4BoundaryInRow": 1,
            "diagramMarginX": 16,
            "diagramMarginY": 8,
            "c4ShapeMargin": 20,
            "c4ShapePadding": 12,
            "width": 160,
            "height": 55,
            "personFontSize": 16,
            "systemFontSize": 16,
            "external_systemFontSize": 16,
            "system_dbFontSize": 16,
            "system_queueFontSize": 16,
            "containerFontSize": 16,
            "container_dbFontSize": 16,
            "container_queueFontSize": 16,
            "componentFontSize": 16,
            "boundaryFontSize": 16,
            "messageFontSize": 14,
        }
    }
    header_map = {
        "c4_context": "C4Context",
        "c4_container": "C4Container",
        "c4_component": "C4Component",
    }
    boundary_macro = "Container_Boundary" if ir.kind == "c4_component" else "System_Boundary"
    lines = [
        f"%%{{init: {json.dumps(init_cfg, separators=(',', ':'))}}}%%",
        header_map[ir.kind],
        f"    title {_escape_plain(ir.title)}",
    ]

    by_boundary: dict[str | None, list[C4Element]] = {}
    for elem in ir.elements:
        by_boundary.setdefault(elem.boundary, []).append(elem)

    child_boundaries: dict[str | None, list[C4Boundary]] = {}
    for bnd in ir.boundaries:
        child_boundaries.setdefault(bnd.parent, []).append(bnd)

    rendered_boundaries: set[str] = set()
    rendered_elements: set[str] = set()

    def emit_boundary(bnd: C4Boundary, depth: int = 1) -> None:
        if bnd.id in rendered_boundaries:
            return
        rendered_boundaries.add(bnd.id)
        pad = "    " * depth
        lines.append(f'{pad}{boundary_macro}({bnd.id}, "{_escape_plain(bnd.name)}") {{')
        for elem in by_boundary.get(bnd.id, ()):
            lines.append(_render_element_line(elem, indent="    " * (depth + 1), language=language))
            rendered_elements.add(elem.id)
        for sub in child_boundaries.get(bnd.id, ()):
            emit_boundary(sub, depth + 1)
        lines.append(f"{pad}}}")

    for elem in by_boundary.get(None, ()):
        lines.append(_render_element_line(elem, indent="    ", language=language))
        rendered_elements.add(elem.id)
    for bnd in child_boundaries.get(None, ()):
        emit_boundary(bnd, depth=1)
    for bnd in ir.boundaries:
        if bnd.id not in rendered_boundaries:
            emit_boundary(bnd, depth=1)
    for elem in ir.elements:
        if elem.id not in rendered_elements:
            lines.append(_render_element_line(elem, indent="    ", language=language))
            rendered_elements.add(elem.id)

    for rel in ir.relationships:
        label = _escape_plain(rel.label)
        tech = _escape_plain(rel.technology)
        if tech:
            lines.append(f'    Rel({rel.src}, {rel.dst}, "{label}", "{tech}")')
        else:
            lines.append(f'    Rel({rel.src}, {rel.dst}, "{label}")')

    return "\n".join(lines)
