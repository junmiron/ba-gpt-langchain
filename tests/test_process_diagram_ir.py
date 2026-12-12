"""Tests for OpenSpec change `add-process-diagram-ir` (ProcessDiagram IR, traceability, review, QA)."""

from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from ba_agent.artifacts.html import build_html
from ba_agent.artifacts.qa import _text_leaks, audit_html, audit_pdf
from ba_agent.config import AppConfig
from ba_agent.diagram_renderers import Outcome, RenderResult
from ba_agent.export import write_deliverables
from ba_agent.mermaid_utils import mermaid_cli, render_svg_local, validate_mermaid
from ba_agent.models import StructuredResult
from ba_agent.process_ir import (
    Edge,
    Lane,
    Node,
    ProcessDiagram,
    canonical_json,
    enforce_node_budget,
    ir_sha256,
    lint_process_diagram,
    to_mermaid,
)
from ba_agent.process_review import (
    AddNode,
    Finding,
    RelabelNode,
    RemoveNode,
    Review,
    apply_patches,
    grounded,
)
from ba_agent.roles.diagram import generate_diagrams
from ba_agent.schemas import DiagramDraft, DiagramSet, LedgerItem, PlanResult, SessionState
from ba_agent.services import Services
from ba_agent.spec import _step_link_verdicts, render_swimlane_summary
from ba_agent.workflow import WorkflowEngine

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_ir(*, num_extra_tasks: int = 0) -> ProcessDiagram:
    nodes = [
        Node(id="s0", kind="start", label="Start", lane="cust"),
        Node(id="t_sub", kind="task", label="Submit claim", lane="cust", step_ref="FR-001"),
        Node(id="x_chk", kind="xor", label="Approved?", lane="rev", step_ref="FR-002"),
        Node(id="t_pay", kind="task", label="Approve payout", lane="rev", step_ref="FR-002"),
        Node(id="t_fix", kind="task", label="Correct claim", lane="cust"),
        Node(id="e0", kind="end", label="Closed", lane="rev"),
    ]
    edges = [
        Edge(src="s0", dst="t_sub", label="", conditional=False),
        Edge(src="t_sub", dst="x_chk", label="", conditional=False),
        Edge(src="x_chk", dst="t_pay", label="approved", conditional=True),
        Edge(src="x_chk", dst="t_fix", label="needs revision", conditional=True),
        Edge(src="t_fix", dst="t_sub", label="resubmit", conditional=False),
    ]
    prev = "t_pay"
    for i in range(num_extra_tasks):
        nid = f"extra_{i}"
        nodes.append(Node(id=nid, kind="task", label=f"Audit step {i}", lane="rev", step_ref="FR-002"))
        edges.append(Edge(src=prev, dst=nid, label="", conditional=False))
        prev = nid
    edges.append(Edge(src=prev, dst="e0", label="", conditional=False))
    return ProcessDiagram(
        title="Claim Handling",
        lanes=[Lane(id="cust", name="Customer"), Lane(id="rev", name="Reviewer")],
        nodes=nodes,
        edges=edges,
    )


def _make_state(root: Path, *, cfg: AppConfig | None = None) -> tuple[Services, SessionState]:
    cfg = cfg or AppConfig()
    cfg.paths.outputs_dir = root / "outputs"
    cfg.paths.state_dir = root / "state"
    services = Services.create(cfg)
    state = services.store.create_session(brief="Handle claims cleanly", title="Claim Spec")
    state.plan = PlanResult(project_name="Claim System", objective="Handle claims cleanly")
    state.ledger = [
        LedgerItem(
            id="FR-001", kind="requirement", title="Submit Claim", body="Customer submits claim", owner="Customer"
        ),
        LedgerItem(
            id="FR-002", kind="requirement", title="Review Claim", body="Reviewer adjudicates", owner="Reviewer"
        ),
    ]
    state.spec_markdown = (
        "# Claim System\n\n## 1. Scope\n\nFR-001 and FR-002.\n\n## 7.2 Process Diagram\n\nPlaceholder.\n"
    )
    services.store.save_state(state)
    return services, state


def test_default_authoring_stays_mermaid_and_emits_no_ir_json(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = AppConfig()
    assert cfg.diagram.authoring == "mermaid"
    assert cfg.diagram.semantic_review is False

    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="100" height="50"/><text x="10" y="25">Submit</text></svg>'

    async def _fake_chain(*_a: Any, **_kw: Any) -> Outcome:
        return Outcome(result=RenderResult(svg=sample_svg, renderer="fake-mmdc", renderer_version="1.0"))

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_chain)

    calls: list[str] = []

    class _Gateway:
        usage: dict[str, Any] = {"calls": 0, "failures": 0, "prompt_chars": 0, "completion_chars": 0}

        async def structured(self, schema: Any, *, step: str = "", **_kw: Any) -> StructuredResult:
            calls.append(schema.__name__)
            return StructuredResult(
                parsed=DiagramSet(
                    diagrams=[
                        DiagramDraft(
                            title="Legacy Flow", diagram_type="flowchart", code="flowchart TD\nA[Submit] --> B[End]"
                        )
                    ]
                ),
                method="json_schema",
                attempts=1,
            )

    services, state = _make_state(tmp_path, cfg=cfg)
    services.gateway = _Gateway()  # type: ignore[assignment]
    diagrams = asyncio.run(generate_diagrams(services, state))
    state.diagrams = diagrams
    state.mermaid_code = diagrams[0]["code"]

    written = write_deliverables(services, state)
    names = {a.name for a in written}
    assert calls == ["DiagramSet"]
    assert "ir" not in diagrams[0]
    assert "process_diagram_1.mmd" in names
    assert "process_diagram_1.json" not in names


def test_ir_authoring_fix_loop_budget_collapse_and_artifacts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = AppConfig()
    cfg.diagram.authoring = "ir"
    assert cfg.diagram.semantic_review is False

    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60"/><text x="10" y="30">Submit claim</text></svg>'

    async def _fake_chain(*_a: Any, **_kw: Any) -> Outcome:
        return Outcome(result=RenderResult(svg=sample_svg, renderer="fake-mmdc", renderer_version="1.0"))

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_chain)

    # First author returns 28 nodes (triggers node budget collapse) + missing FR-001 step_ref; fix restores FR-001.
    over_ir = _make_ir(num_extra_tasks=22)  # 6 + 22 = 28 nodes
    over_ir_missing_ref = over_ir.model_copy(deep=True)
    over_ir_missing_ref.nodes[1].step_ref = None
    assert len(over_ir.nodes) == 28

    calls: list[str] = []

    class _Gateway:
        usage: dict[str, Any] = {"calls": 0, "failures": 0, "prompt_chars": 0, "completion_chars": 0}

        async def structured(self, schema: Any, *, step: str = "", **_kw: Any) -> StructuredResult:
            calls.append(step)
            if step == "diagram:generate":
                return StructuredResult(parsed=over_ir_missing_ref, method="json_schema", attempts=1)
            if step.startswith("diagram:fix"):
                return StructuredResult(parsed=over_ir, method="json_schema", attempts=1)
            raise AssertionError(f"Unexpected call {schema} {step}")

    services, state = _make_state(tmp_path, cfg=cfg)
    services.gateway = _Gateway()  # type: ignore[assignment]
    engine = WorkflowEngine(services)
    asyncio.run(engine._step_diagram(state, lambda *_a: asyncio.sleep(0)))  # type: ignore[arg-type]

    assert calls == ["diagram:generate", "diagram:fix:1"]
    assert len(state.diagrams) == 1
    d = state.diagrams[0]
    assert d["authoring"] == "ir"
    assert d["review_status"] == "skipped"
    assert validate_mermaid(d["code"]).ok
    parsed_ir = ProcessDiagram.model_validate(d["ir"])
    assert len(parsed_ir.nodes) <= 24
    assert lint_process_diagram(parsed_ir)[0] == []
    assert d["code_sha256"] == ir_sha256(parsed_ir)
    assert len(d["fidelity_ledger"]) >= 1
    assert d["fidelity_ledger"][0]["kind"] == "collapse"

    out_dir = cfg.out_dir(state.session_id)
    assert (out_dir / "process_diagram.json").is_file()
    written = write_deliverables(services, state)
    names = {a.name for a in written}
    assert "process_diagram_1.json" in names
    meta = json.loads((out_dir / "metadata.json").read_text(encoding="utf-8"))
    assert meta["diagram_fidelity_ledger"][0]["entries"][0]["kind"] == "collapse"


def test_opt_in_process_review_grounding_atomic_reject_and_unresolved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = AppConfig()
    cfg.diagram.authoring = "ir"
    cfg.diagram.semantic_review = True
    cfg.diagram.max_revision_rounds = 1

    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60"/><text x="10" y="30">Submit claim</text></svg>'

    async def _fake_chain(*_a: Any, **_kw: Any) -> Outcome:
        return Outcome(result=RenderResult(svg=sample_svg, renderer="fake-mmdc", renderer_version="1.0"))

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_chain)

    base_ir = _make_ir()
    review_calls = 0

    class _Gateway:
        usage: dict[str, Any] = {"calls": 0, "failures": 0, "prompt_chars": 0, "completion_chars": 0}

        async def structured(self, schema: Any, *, step: str = "", **_kw: Any) -> StructuredResult:
            nonlocal review_calls
            if schema is ProcessDiagram:
                return StructuredResult(parsed=base_ir, method="json_schema", attempts=1)
            if schema is Review:
                review_calls += 1
                if review_calls == 1:
                    # Round 1: one ungrounded finding (dropped) + one grounded valid relabel patch
                    return StructuredResult(
                        parsed=Review(
                            verdict="revise",
                            findings=[
                                Finding(
                                    severity="minor",
                                    evidence="looks awkward",
                                    problem="Ungrounded style guess",
                                    patch=[RelabelNode(node_id="t_sub", label="Ignored")],
                                ),
                                Finding(
                                    severity="major",
                                    evidence="Per FR-001, clarify initial claim submission",
                                    problem="Wording check",
                                    patch=[RelabelNode(node_id="t_sub", label="Submit claim packet")],
                                ),
                            ],
                        ),
                        method="json_schema",
                        attempts=1,
                    )
                # Round 2: grounded finding with an INVALID patch batch (removing end node e0 breaks lint -> atomic reject)
                return StructuredResult(
                    parsed=Review(
                        verdict="revise",
                        findings=[
                            Finding(
                                severity="blocker",
                                evidence="FR-002 requires closure check",
                                problem="Broken patch batch must reject cleanly",
                                patch=[
                                    AddNode(node=Node(id="extra", kind="task", label="Extra", lane="rev")),
                                    RemoveNode(node_id="e0"),
                                ],
                            )
                        ],
                    ),
                    method="json_schema",
                    attempts=1,
                )
            raise AssertionError(f"Unexpected schema {schema}")

    services, state = _make_state(tmp_path, cfg=cfg)
    services.gateway = _Gateway()  # type: ignore[assignment]
    engine = WorkflowEngine(services)
    asyncio.run(engine._step_diagram(state, lambda *_a: asyncio.sleep(0)))  # type: ignore[arg-type]

    assert review_calls == 2
    d = state.diagrams[0]
    assert d["review_status"] == "unresolved"
    assert len(d["open_findings"]) == 1
    assert "FR-002" in d["open_findings"][0]["evidence"]
    # Round 1 valid relabel survived; Round 2 lint-breaking batch was rejected atomically.
    parsed_ir = ProcessDiagram.model_validate(d["ir"])
    assert next(n for n in parsed_ir.nodes if n.id == "t_sub").label == "Submit claim packet"
    assert any(n.id == "e0" for n in parsed_ir.nodes)
    assert all(n.id != "extra" for n in parsed_ir.nodes)


def test_ir_traceability_set_membership_and_cycle_walk(tmp_path: Path) -> None:
    ir = _make_ir()
    ir_with_dangling = ir.model_copy(deep=True)
    ir_with_dangling.nodes[3].step_ref = "FR-999"  # dangling ref (t_pay)

    _services, state = _make_state(tmp_path)
    state.diagrams = [
        {
            "title": "Claim Flow",
            "ir": ir_with_dangling.model_dump(mode="json"),
            "code": to_mermaid(ir_with_dangling),
        }
    ]
    verdicts = _step_link_verdicts(state)
    # Verified: t_sub (FR-001), x_chk (FR-002); dropped: t_pay (FR-999)
    assert verdicts["verified"] == 2
    assert verdicts["unverified"] == 1
    assert verdicts["unlinked"] >= 1
    assert verdicts["dropped"][0]["row_id"] == "FR-999"

    summary = render_swimlane_summary(state)
    assert "approved" in summary
    assert "returns to Submit claim" in summary
    assert "2 steps carry a verified ledger link" in summary
    assert "1 link dropped (FR-999)" in summary


def test_qa_canonical_hash_and_ir_dot_leak_gates(tmp_path: Path) -> None:
    ir = _make_ir()
    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60"/><text x="10" y="30">Submit claim</text></svg>'

    html_clean = tmp_path / "clean.html"
    html_clean.write_text(
        build_html(
            "Claim Spec",
            "# Claim Spec\n\n## 1. Scope\n\n| ID | Req |\n|---|---|\n| FR-001 | Submit claim |\n\n## 7.2 Process Diagram\n\nSee figure.\n",
            [
                {
                    "title": "Claim Handling",
                    "code": to_mermaid(ir),
                    "ir": ir.model_dump(mode="json"),
                    "dot": "digraph G {\n  a -> b;\n}",
                    "svg": sample_svg,
                }
            ],
        ),
        encoding="utf-8",
    )
    assert 'class="diagram-src ir-src"' in html_clean.read_text(encoding="utf-8")
    assert 'class="diagram-src dot-src"' in html_clean.read_text(encoding="utf-8")
    res_clean = audit_html(html_clean)
    assert res_clean["ok"], res_clean["warnings"]

    # Adversarial partner: leaked raw canonical IR JSON or raw DOT in prose must FAIL
    leaked_ir = canonical_json(ir)
    assert _text_leaks(f"Some prose before\n{leaked_ir}\nsome prose after")
    assert _text_leaks("digraph process_flow {\n  s0 -> t_sub;\n}")

    html_leaked = tmp_path / "leaked.html"
    html_leaked.write_text(
        build_html(
            "Claim Spec",
            f"# Claim Spec\n\n## 1. Scope\n\n{ir.model_dump_json(indent=2)}\n",
            [{"title": "Claim Handling", "code": to_mermaid(ir), "svg": sample_svg}],
        ),
        encoding="utf-8",
    )
    assert audit_html(html_leaked)["ok"] is False

    # Hash gate in audit_pdf: valid canonical IR hash vs stale IR after mutation
    spec_md = "# Claim Spec\n\n## 1. Scope\n\nFR-001.\n"
    matching_diag = {
        "title": "Claim Handling",
        "code": to_mermaid(ir),
        "ir": ir.model_dump(mode="json"),
        "code_sha256": ir_sha256(ir),
        "svg": sample_svg,
    }
    pdf_match = audit_pdf(tmp_path / "nonexistent.pdf", spec_md, [matching_diag], engine="typst")
    assert pdf_match["checks"]["stale_svgs"] == []

    mutated = ir.model_copy(deep=True)
    mutated.nodes[1].label = "Mutated label after render"
    stale_diag = {**matching_diag, "ir": mutated.model_dump(mode="json")}
    pdf_stale = audit_pdf(tmp_path / "nonexistent.pdf", spec_md, [stale_diag], engine="typst")
    assert len(pdf_stale["checks"]["stale_svgs"]) == 1


def test_enforce_node_budget_idempotent_below_cap_and_grounded_sets() -> None:
    ir = _make_ir()
    same, entries = enforce_node_budget(ir, max_nodes=24)
    assert entries == []
    assert same == ir
    assert grounded(Finding(severity="minor", evidence="See INT-009", problem="x"), {"INT-009"}) is True
    assert grounded(Finding(severity="minor", evidence="No id", problem="x"), {"INT-009"}) is False

    unchanged, app, rej = apply_patches(ir, [])
    assert (app, rej) == (0, 0) and unchanged == ir


def test_no_src_module_imports_scripts() -> None:
    for py_file in (REPO_ROOT / "src" / "ba_agent").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("scripts"), py_file
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("scripts"), py_file


def test_to_mermaid_escapes_brackets_braces_and_nested_delimiters_from_hard_labels(tmp_path: Path) -> None:
    """Regression: inner `[...]`/`{...}`/`(...)` from spec_rows (hard_21/hard_22) must never fail validate_mermaid."""
    ir = ProcessDiagram(
        title="Filing & Clinical Labels [Hard]",
        lanes=[
            Lane(id="fin", name="Compliance (SEC [10-K])"),
            Lane(id="clin", name="Clinical {Safety [SAE]}"),
        ],
        nodes=[
            Node(id="s0", kind="start", label="Start", lane="fin"),
            Node(
                id="t_10k",
                kind="task",
                label="Assemble SEC Form 10-K/8-K packet [XBRL v2.4 | GAAP Taxonomy (2026)]",
                lane="fin",
                step_ref="FR-001",
            ),
            Node(
                id="t_sox",
                kind="task",
                label="Verify SOX-404 controls (precision >= 99.5% & zero unmapped accounts [A/B])",
                lane="fin",
                step_ref="FR-002",
            ),
            Node(
                id="t_cert",
                kind="task",
                label="Sign officer certification (Rule 13a-14(a): CEO/CFO attestation [USD/EUR])",
                lane="fin",
                step_ref="FR-003",
            ),
            Node(
                id="t_sae",
                kind="task",
                label="Log SAE report within 24h [Protocol v4.2 (Dose >= 50mg/mL)] and lock eCRF",
                lane="clin",
                step_ref="FR-001",
            ),
            Node(
                id="t_ind",
                kind="task",
                label="Submit 7-day IND safety report (Form 3500A [XML E2B(R3)]) to regulator",
                lane="clin",
                step_ref="INT-002",
            ),
            Node(
                id="t_unbal",
                kind="task",
                label='Unbalanced [bracket and {brace and "quote" and | pipe; tail',
                lane="clin",
            ),
            Node(id="e0", kind="end", label="Filed", lane="clin"),
        ],
        edges=[
            Edge(src="s0", dst="t_10k"),
            Edge(src="t_10k", dst="t_sox", label="Form [10-K | XBRL]; ready"),
            Edge(src="t_sox", dst="t_cert"),
            Edge(src="t_cert", dst="t_sae"),
            Edge(src="t_sae", dst="t_ind"),
            Edge(src="t_ind", dst="t_unbal"),
            Edge(src="t_unbal", dst="e0"),
        ],
    )
    errs, _ = lint_process_diagram(ir)
    assert errs == []

    mmd = to_mermaid(ir)
    rep = validate_mermaid(mmd)
    assert rep.ok, f"validate_mermaid errors on to_mermaid(ir): {rep.errors}"
    assert rep.errors == []

    if mermaid_cli() is not None:
        svg, _png, err = render_svg_local(rep.code, tmp_path)
        assert svg is not None and not err
        assert "&#91;" not in svg and "&amp;#91;" not in svg
