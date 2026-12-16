"""Tests for Graphviz BPMN-style process lane, C4 IR/mmdc lane, width budgets, geometry QA, and landscape rules."""

from __future__ import annotations

import asyncio
import hashlib
import platform
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest

from ba_agent.artifacts.html import build_html
from ba_agent.artifacts.qa import _text_leaks, audit_html, audit_pdf
from ba_agent.artifacts.typst import figures_to_typst, prepare_diagrams
from ba_agent.c4_ir import (
    MAX_C4_ELEMENTS,
    C4Boundary,
    C4Diagram,
    C4Element,
    C4Relationship,
    c4_sha256,
    canonical_c4_json,
    element_link_verdicts,
    enforce_c4_element_budget,
    lint_c4_diagram,
    normalise_c4_boundaries,
    to_mermaid_c4,
)
from ba_agent.config import AppConfig
from ba_agent.diagram_renderers import Attempt, RenderResult, build_renderer_chain, render_with_chain
from ba_agent.graphviz_swimlane import (
    MAX_PROCESS_NATURAL_WIDTH_PT,
    PINNED_GRAPHVIZ_VERSION,
    VALIDATED_GRAPHVIZ_VERSIONS,
    build_dot,
    enforce_process_width_budget,
    find_neato,
    graphviz_semver,
    measure_process_width,
    render_process_svg,
    verify_svg_geometry,
)
from ba_agent.models import StructuredResult
from ba_agent.process_ir import Edge, Lane, Node, ProcessDiagram, canonical_json, ir_sha256
from ba_agent.roles.diagram import generate_diagrams, render_diagram
from ba_agent.schemas import LedgerItem, PlanResult
from ba_agent.services import Services
from ba_agent.spec import _step_link_verdicts
from ba_agent.svg_checks import effective_min_font_pt


def _has_neato() -> bool:
    try:
        find_neato()
        return True
    except FileNotFoundError:
        return False


PINNED_GOLDEN_PLATFORM = "Windows"
PINNED_PROCESS_SVG_SHA256 = "e3048243ff016827d96dd3c7254feca8cb81e53f94182ef76c33b079fbfa0c96"
# Re-recorded 2026-12-16 after fix-swimlane-label-decollision moved one edge label
# (x 202.36 -> 207.96 on the "missing" label); owner-reviewed old/new pair on
# Graphviz 16.1.3. Prior pin (pre-fix): 3f8537597f0dd12fb2b03797d796df295b0f602fc5c29c7ad1ee3a3619df22be.


def _graphviz_byte_golden_skip_reason(system_name: str, semver: str) -> str | None:
    """Return skip reason when platform/Graphviz is outside the validated byte-hash golden allowlist."""
    if system_name != PINNED_GOLDEN_PLATFORM:
        return f"byte-hash golden validated on {PINNED_GOLDEN_PLATFORM}, running on {system_name}"
    if semver not in VALIDATED_GRAPHVIZ_VERSIONS:
        return f"byte-hash golden validated for Graphviz {', '.join(VALIDATED_GRAPHVIZ_VERSIONS)}, found {semver}"
    return None


def _sample_process_ir(*, wide_parallel: bool = False) -> ProcessDiagram:
    lanes = [
        Lane(id="cust", name="Customer"),
        Lane(id="intake", name="Intake Desk"),
        Lane(id="rev", name="Reviewer"),
    ]
    if wide_parallel:
        lanes.append(Lane(id="erp", name="Finance ERP"))
    nodes = [
        Node(id="s0", kind="start", label="Start", lane="cust"),
        Node(id="t_sub", kind="task", label="Submit claim request", lane="cust", step_ref="FR-001"),
        Node(id="x_valid", kind="xor", label="Docs valid?", lane="intake", step_ref="FR-002"),
        Node(id="a_split", kind="and", label="Parallel checks", lane="rev"),
        Node(
            id="t_med",
            kind="task",
            label="Inspect policy coverage limits and endorsements",
            lane="rev",
            step_ref="FR-002",
        ),
    ]
    edges = [
        Edge(src="s0", dst="t_sub", label="", conditional=False),
        Edge(src="t_sub", dst="x_valid", label="", conditional=False),
        Edge(src="x_valid", dst="t_sub", label="missing", conditional=True),
        Edge(src="x_valid", dst="a_split", label="complete", conditional=True),
        Edge(src="a_split", dst="t_med", label="", conditional=False),
    ]
    join_sources = ["t_med"]
    if wide_parallel:
        for i in range(6):
            pid = f"p_{i}"
            target_lane = "rev" if i < 3 else "erp"
            nodes.append(
                Node(
                    id=pid,
                    kind="task",
                    label=f"Parallel external verification check {i}",
                    lane=target_lane,
                )
            )
            edges.append(Edge(src="a_split", dst=pid, label="", conditional=False))
            join_sources.append(pid)
    nodes.append(Node(id="a_join", kind="and", label="Join", lane="rev"))
    for src in join_sources:
        edges.append(Edge(src=src, dst="a_join", label="", conditional=False))
    nodes.append(Node(id="e0", kind="end", label="Closed", lane="rev"))
    edges.append(Edge(src="a_join", dst="e0", label="", conditional=False))
    return ProcessDiagram(title="Claims Flow", lanes=lanes, nodes=nodes, edges=edges)


def _sample_c4() -> C4Diagram:
    return C4Diagram(
        kind="c4_container",
        title="Claims Platform Containers",
        boundaries=[C4Boundary(id="b_core", name="Claims Core")],
        elements=[
            C4Element(id="cust", kind="person", name="Claimant", description="Files and tracks claims"),
            C4Element(
                id="web",
                kind="container",
                name="Web Portal",
                technology="TypeScript",
                description="Claim intake SPA",
                boundary="b_core",
                element_ref="FR-001",
            ),
            C4Element(
                id="api",
                kind="container",
                name="Claims API",
                technology="FastAPI",
                description="Validates and routes claims",
                boundary="b_core",
                element_ref="FR-002",
            ),
            C4Element(
                id="erp",
                kind="external_system",
                name="Finance ERP",
                description="Executes claim disbursements",
                element_ref="INT-001",
            ),
        ],
        relationships=[
            C4Relationship(src="cust", dst="web", label="Submits claim", technology="HTTPS"),
            C4Relationship(src="web", dst="api", label="Creates docket", technology="JSON"),
            C4Relationship(src="api", dst="erp", label="Posts payout", technology="REST"),
        ],
    )


@pytest.mark.skipif(not _has_neato(), reason="Graphviz neato binary not available")
def test_graphviz_process_renderer_determinism_normalisation_and_geometry() -> None:
    ir = _sample_process_ir()
    dot, total_w, _total_h, _bands = build_dot(ir, slug="ba-diagram-1")
    assert "shape=circle" in dot
    assert "penwidth=3" in dot
    assert "shape=diamond" in dot
    assert "style=dashed" in dot

    svg1 = render_process_svg(ir, slug="ba-diagram-1")
    svg2 = render_process_svg(ir, slug="ba-diagram-1")
    assert svg1 == svg2, "Graphviz rendering must be deterministic on the same machine"
    assert total_w <= MAX_PROCESS_NATURAL_WIDTH_PT
    assert "<?xml" not in svg1
    assert "<!DOCTYPE" not in svg1
    assert "<title>" not in svg1
    assert "<!--" not in svg1
    assert "&#45;" not in svg1
    assert 'id="ba-diagram-1"' in svg1
    assert 'id="ba-diagram-1-graph"' in svg1
    assert 'id="ba-diagram-1-l-cust"' in svg1
    assert 'id="ba-diagram-1-n-t_sub"' in svg1
    assert 'id="ba-diagram-1-e-0"' in svg1

    geom = verify_svg_geometry(svg1, ir, slug="ba-diagram-1")
    assert geom.ok, f"Expected clean geometry, got {geom}"
    assert geom.node_count == len(ir.nodes)

    cfg = AppConfig()
    chain = build_renderer_chain(cfg.diagram, working_dir=Path("."))
    outcome = asyncio.run(render_with_chain("process", canonical_json(ir), diagram_id="ba-diagram-1", chain=chain))
    assert outcome.result is not None
    assert outcome.result.renderer == "graphviz"
    assert outcome.provenance()["renderer"] == "graphviz"
    assert (
        PINNED_GRAPHVIZ_VERSION.split(".")[0] in outcome.provenance()["renderer_version"]
        or outcome.provenance()["renderer_version"] != "unknown"
    )


@pytest.mark.skipif(not _has_neato(), reason="Graphviz neato binary not available")
def test_geometry_verifier_adversarial_partners() -> None:
    ir = _sample_process_ir()
    clean_svg = render_process_svg(ir, slug="ba-diagram-1")
    assert verify_svg_geometry(clean_svg, ir, slug="ba-diagram-1").ok

    # Adversarial 1: shift node t_sub far right into another lane
    bad_lane = clean_svg.replace(
        'id="ba-diagram-1-n-t_sub" class="node">',
        'id="ba-diagram-1-n-t_sub" class="node"><rect x="900" y="-200" width="80" height="40"/>',
    )
    rep_lane = verify_svg_geometry(bad_lane, ir, slug="ba-diagram-1")
    assert not rep_lane.ok and rep_lane.lane_violations

    # Adversarial 2: make two nodes overlap
    root = ET.fromstring(clean_svg)
    t_sub_g = next(el for el in root.iter() if el.attrib.get("id") == "ba-diagram-1-n-t_sub")
    x_valid_g = next(el for el in root.iter() if el.attrib.get("id") == "ba-diagram-1-n-x_valid")
    for child in list(x_valid_g):
        x_valid_g.remove(child)
    for child in t_sub_g:
        x_valid_g.append(child)
    rep_overlap = verify_svg_geometry(ET.tostring(root, encoding="unicode"), ir, slug="ba-diagram-1")
    assert not rep_overlap.ok and rep_overlap.node_overlaps

    # Adversarial 3: route edge 0 (s0 -> t_sub) straight through unrelated node t_med box
    t_med_g = next(el for el in root.iter() if el.attrib.get("id") == "ba-diagram-1-n-t_med")
    from ba_agent.graphviz_swimlane import _bbox_of_group

    box = _bbox_of_group(t_med_g)
    assert box is not None
    cx = (box[0] + box[2]) / 2.0
    cy = (box[1] + box[3]) / 2.0
    bad_edge_svg = clean_svg.replace(
        '<g id="ba-diagram-1-e-0" class="edge">',
        f'<g id="ba-diagram-1-e-0" class="edge"><path d="M{box[0] - 20},{cy} L{cx},{cy} L{box[2] + 20},{cy}"/>',
    )
    rep_edge = verify_svg_geometry(bad_edge_svg, ir, slug="ba-diagram-1")
    assert not rep_edge.ok and rep_edge.edge_crossings


def test_graphviz_process_width_budget_collapses_with_ledger_and_no_landscape() -> None:
    wide_ir = _sample_process_ir(wide_parallel=True)
    raw_w, _, raw_eff = measure_process_width(wide_ir)
    assert raw_w > MAX_PROCESS_NATURAL_WIDTH_PT
    assert raw_eff < 7.0

    bounded_ir, ledger = enforce_process_width_budget(wide_ir)
    new_w, _, _ = measure_process_width(bounded_ir)
    assert ledger and ledger[0].kind == "collapse"
    assert "natural width" in ledger[0].reason
    assert new_w < raw_w

    # Process diagrams MUST NEVER trigger landscape fallback even when very wide
    wide_svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="500" viewBox="0 0 1200 500"><rect x="0" y="0" width="1200" height="500"/><text x="20" y="30" font-size="11">Task</text></svg>'
    figs = (
        prepare_diagrams(
            [{"title": "Wide Process", "diagram_type": "process", "svg": wide_svg}],
            Path("."),
        )
        if False
        else None
    )
    assert figs is None  # constructed with tmp_path in dedicated test below


def test_landscape_allowed_for_c4_only_and_bpmn_style_html_disclosure(tmp_path: Path) -> None:
    wide_proc = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="500" viewBox="0 0 1200 500">'
        '<rect x="10" y="10" width="1180" height="480"/><text x="20" y="30" font-size="11">Wide Task</text></svg>'
    )
    wide_c4 = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="820" height="450" viewBox="0 0 820 450">'
        '<rect x="10" y="10" width="800" height="430"/><text x="20" y="30" font-size="11">C4 System</text></svg>'
    )
    assert (effective_min_font_pt(wide_c4) or 0) < 7.0
    figs = prepare_diagrams(
        [
            {"title": "Process", "diagram_type": "process", "code": "", "svg": wide_proc},
            {"title": "Context", "diagram_type": "c4_context", "code": "", "svg": wide_c4},
        ],
        tmp_path,
    )
    assert figs[0].landscape is False
    assert figs[1].landscape is True
    typ = figures_to_typst(figs, with_heading=False)
    assert "#page(flipped: true)[" in typ
    assert typ.count("#page(flipped: true)[") == 1

    html_out = tmp_path / "spec.html"
    html_out.write_text(
        build_html(
            "Claims",
            "# Claims\n\n## 7.2 Process Diagram\n\nBody.\n",
            [
                {
                    "title": "Claims Flow",
                    "diagram_type": "process",
                    "code": "flowchart TD\nA-->B",
                    "dot": "digraph G { a -> b; }",
                    "svg": wide_proc,
                }
            ],
        ),
        encoding="utf-8",
    )
    raw_html = html_out.read_text(encoding="utf-8")
    assert "process flow (BPMN-style)" in raw_html
    assert "bpmn-js" not in raw_html.lower()
    assert audit_html(html_out)["ok"]


def test_graphviz_missing_falls_back_to_mmdc_preserving_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = AppConfig()
    services = Services.create(cfg)
    state = services.store.create_session(brief="Claims", title="Claims")
    ir = _sample_process_ir()
    mmdc_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="100" height="50"/><text x="10" y="25">Submit</text></svg>'

    monkeypatch.setattr(
        "ba_agent.diagram_renderers.find_neato", lambda: (_ for _ in ()).throw(FileNotFoundError("no neato"))
    )

    async def _fake_render_chain(kind: str, source: str, *, diagram_id: str, chain: Any, language: str = "en") -> Any:
        if kind == "process":
            from ba_agent.diagram_renderers import Outcome

            return Outcome(
                result=None,
                attempts=(Attempt(renderer="graphviz", outcome="no_result", reasons=("no neato",)),),
                error="no neato",
            )
        from ba_agent.diagram_renderers import Outcome

        return Outcome(
            result=RenderResult(svg=mmdc_svg, renderer="mmdc", renderer_version="12.2.0"),
            attempts=(Attempt(renderer="mmdc", outcome="accepted", renderer_version="12.2.0"),),
        )

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_render_chain)
    item = {
        "title": "Claims",
        "diagram_type": "process",
        "ir": ir.model_dump(mode="json"),
        "code": "flowchart TD\n s0((Start)) --> t_sub[Submit]",
    }
    res = asyncio.run(render_diagram(services, state, item, position=1))
    assert res["svg"] == mmdc_svg
    assert res["code_sha256"] == ir_sha256(ir)
    assert [a["renderer"] for a in res["provenance"]["attempts"]] == ["graphviz", "mmdc"]


def test_c4_ir_lint_budget_emitter_traceability_and_leak_audit(tmp_path: Path) -> None:
    c4 = _sample_c4()
    errs, warns = lint_c4_diagram(c4)
    assert not errs and not warns
    assert c4_sha256(c4) == c4_sha256(C4Diagram.model_validate_json(canonical_c4_json(c4)))

    # Emitter includes calibrated init config and escapes quotes
    c4_quoted = c4.model_copy(deep=True)
    c4_quoted.elements[0].description = 'Submits "urgent" claims<br/>now'
    errs_q, _ = lint_c4_diagram(c4_quoted)
    assert any("HTML or directive markup" in e for e in errs_q)
    c4_quoted.elements[0].description = 'Submits "urgent" claims'
    mmd = to_mermaid_c4(c4_quoted)
    assert '"c4ShapeInRow":2' in mmd
    assert '"c4BoundaryInRow":1' in mmd
    assert "C4Container" in mmd
    assert "System_Boundary(b_core," in mmd
    assert "Submits 'urgent' claims" in mmd

    # External placeholder boundary is normalised cleanly and never silently dropped by to_mermaid_c4
    ext_c4 = c4.model_copy(deep=True)
    ext_c4.elements[0].boundary = "external"
    assert "Person(cust," in to_mermaid_c4(ext_c4)
    norm_ext = normalise_c4_boundaries(ext_c4)
    assert norm_ext.elements[0].boundary is None
    assert not lint_c4_diagram(norm_ext)[0]

    # Budget collapse over MAX_C4_ELEMENTS = 9
    extra = [
        C4Element(id=f"svc_{i}", kind="container", name=f"Svc {i}", technology="Py", boundary="b_core")
        for i in range(8)
    ]
    over = c4.model_copy(update={"elements": [*c4.elements, *extra]})
    trimmed, ledger = enforce_c4_element_budget(over)
    assert len(trimmed.elements) == MAX_C4_ELEMENTS
    assert ledger and ledger[0].kind == "collapse"

    # Traceability set membership for C4 element_ref (with one dangling INT-999)
    dangling = c4.model_copy(deep=True)
    dangling.elements[3].element_ref = "INT-999"
    lv = element_link_verdicts(dangling, {"FR-001", "FR-002", "INT-001"})
    assert lv["verified"] == 2
    assert lv["unverified"] == 1
    assert lv["unlinked"] == 1

    cfg = AppConfig()
    cfg.paths.outputs_dir = tmp_path / "outputs"
    cfg.paths.state_dir = tmp_path / "state"
    services = Services.create(cfg)
    state = services.store.create_session(brief="Claims", title="Claims")
    state.plan = PlanResult(project_name="Claims", objective="Handle claims")
    state.ledger = [
        LedgerItem(id="FR-001", kind="requirement", title="Portal", body="Portal"),
        LedgerItem(id="FR-002", kind="requirement", title="API", body="API"),
        LedgerItem(id="INT-001", kind="requirement", category="integration", title="ERP", body="ERP"),
    ]
    state.diagrams = [
        {
            "title": "Claims Context",
            "diagram_type": "c4_container",
            "ir": dangling.model_dump(mode="json"),
            "code": to_mermaid_c4(dangling),
        }
    ]
    spec_verdicts = _step_link_verdicts(state)
    assert spec_verdicts["verified"] == 2
    assert spec_verdicts["unverified"] == 1
    assert spec_verdicts["unlinked"] == 1

    # Adversarial leak check on unenclosed canonical C4 JSON
    leaked_c4 = canonical_c4_json(c4)
    assert _text_leaks(f"Prose\n{leaked_c4}\nMore prose")

    # C4 hash mismatch detected by audit_pdf when Typst missing -> verify stale detection directly via fake PDF
    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="100" height="50"/><text x="10" y="25">Claimant</text></svg>'
    pdf_path = tmp_path / "dummy.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    res_stale = audit_pdf(
        pdf_path,
        "# Claims\n",
        [
            {
                "title": "Claims Container",
                "diagram_type": "c4_container",
                "ir": c4.model_dump(mode="json"),
                "code": mmd,
                "code_sha256": "0" * 64,
                "svg": sample_svg,
            }
        ],
    )
    assert res_stale["checks"]["stale_svgs"]


def test_closed_set_kind_selection_generates_process_and_c4_within_max_diagrams(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = AppConfig()
    cfg.diagram.authoring = "ir"
    cfg.diagram.max_diagrams = 3
    cfg.paths.outputs_dir = tmp_path / "outputs"
    cfg.paths.state_dir = tmp_path / "state"
    services = Services.create(cfg)
    state = services.store.create_session(brief="Claims with ERP integration", title="Claims")
    state.plan = PlanResult(
        project_name="Claims",
        objective="Process claims and post to ERP",
        related_area="Portal, Claims API, ERP",
    )
    state.ledger = [
        LedgerItem(id="FR-001", kind="requirement", title="Submit", body="Submit", owner="Customer"),
        LedgerItem(id="FR-002", kind="requirement", title="Validate", body="Validate", owner="Reviewer"),
        LedgerItem(
            id="INT-001",
            kind="requirement",
            category="integration",
            title="ERP Sync",
            body="Post payout to ERP",
            owner="Claims API",
        ),
    ]
    state.spec_markdown = "# Claims\n\n## 1. Scope\n\nFR-001 FR-002 INT-001\n\n## 7.2 Process Diagram\n\nPlaceholder.\n"

    proc_ir = _sample_process_ir()
    proc_ir.nodes[4].step_ref = "INT-001"
    c4_ir = _sample_c4()
    c4_ir.elements[1].element_ref = "FR-001"
    c4_ir.elements[2].element_ref = "FR-002"
    c4_ir.elements[3].element_ref = "INT-001"

    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60"/><text x="10" y="30">Label</text></svg>'

    async def _fake_chain(kind: str, _src: str, *, diagram_id: str, chain: Any, language: str = "en") -> Any:
        from ba_agent.diagram_renderers import Outcome

        r_name = "graphviz" if kind == "process" else "mmdc"
        return Outcome(result=RenderResult(svg=sample_svg, renderer=r_name, renderer_version="16.1.0"))

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_chain)

    calls: list[str] = []

    class _Gateway:
        usage: dict[str, Any] = {"calls": 0, "failures": 0, "prompt_chars": 0, "completion_chars": 0}

        async def structured(self, schema: Any, *, step: str = "", **_kw: Any) -> StructuredResult:
            calls.append(step)
            if schema is ProcessDiagram:
                return StructuredResult(parsed=proc_ir, method="json_schema", attempts=1)
            if schema is C4Diagram:
                return StructuredResult(parsed=c4_ir, method="json_schema", attempts=1)
            raise AssertionError(f"Unexpected call: {schema} {step}")

    services.gateway = _Gateway()  # type: ignore[assignment]
    diagrams = asyncio.run(generate_diagrams(services, state))
    assert calls == ["diagram:generate", "diagram:c4:generate"]
    assert [d["diagram_type"] for d in diagrams] == ["process", "c4_container"]
    assert diagrams[0]["provenance"]["renderer"] == "graphviz"
    assert diagrams[1]["provenance"]["renderer"] == "mmdc"
    assert len(diagrams) <= cfg.diagram.max_diagrams


def test_normalise_c4_boundaries_clears_placeholder_and_undeclared_preserving_declared() -> None:
    """Regression: external/placeholder/undeclared C4 boundaries normalise cleanly without dropping declared ones."""
    c4 = _sample_c4()
    dirty = c4.model_copy(
        update={
            "elements": [
                c4.elements[0].model_copy(update={"boundary": "external"}),
                c4.elements[1].model_copy(update={"boundary": "b_core"}),
                c4.elements[2].model_copy(update={"boundary": "undeclared_zone"}),
                c4.elements[3].model_copy(update={"boundary": "None"}),
                C4Element(id="ops", kind="person", name="Ops", description="Monitor", boundary="null"),
                C4Element(id="aud", kind="person", name="Auditor", description="Audit", boundary="   "),
                C4Element(id="ext_mix", kind="external_system", name="IdP", description="SSO", boundary="External"),
            ],
            "relationships": [],
        }
    )
    norm = normalise_c4_boundaries(dirty)
    by_id = {e.id: e.boundary for e in norm.elements}
    assert by_id["web"] == "b_core"
    for eid in ("cust", "api", "erp", "ops", "aud", "ext_mix"):
        assert by_id[eid] is None, f"expected {eid} boundary cleared, got {by_id[eid]}"
    errs, _ = lint_c4_diagram(norm)
    assert errs == []
    # Idempotent and preserves identity when already clean
    assert normalise_c4_boundaries(norm) is norm


def test_graphviz_byte_golden_skip_guard_adversarial() -> None:
    """Skip guard allows validated Windows Graphviz releases and rejects any other version/platform."""
    for ver in VALIDATED_GRAPHVIZ_VERSIONS:
        assert _graphviz_byte_golden_skip_reason("Windows", ver) is None
    assert _graphviz_byte_golden_skip_reason("Linux", PINNED_GRAPHVIZ_VERSION) is not None
    assert _graphviz_byte_golden_skip_reason("Windows", "2.43.0") is not None
    assert _graphviz_byte_golden_skip_reason("Windows", "16.1.4") is not None


def test_graphviz_process_byte_hash_golden_matches_on_pinned_platform() -> None:
    """Byte-hash golden matches on Windows + validated Graphviz allowlist (16.1.0, 16.1.3) and skips otherwise."""
    if not _has_neato():
        pytest.skip("Graphviz neato binary not available")
    reason = _graphviz_byte_golden_skip_reason(platform.system(), graphviz_semver())
    if reason:
        pytest.skip(reason)
    svg = render_process_svg(_sample_process_ir(), slug="ba-diagram-1")
    digest = hashlib.sha256(svg.encode("utf-8")).hexdigest()
    assert digest == PINNED_PROCESS_SVG_SHA256
