"""Unit, golden-set, and adversarial tests for Spike S2 (process diagram IR, review patches, S5 import)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ba_agent.mermaid_utils import validate_mermaid
from ba_agent.models import StructuredResult
from ba_agent.process_review import (
    AddEdge,
    AddNode,
    Finding,
    RelabelNode,
    RemoveNode,
    Review,
    apply_patches,
    grounded,
)
from ba_agent.schemas import DiagramDraft, DiagramSet, StepLink

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_EVAL = REPO_ROOT / "scripts" / "eval"
if str(SCRIPTS_EVAL) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_EVAL))

import compare_runs  # noqa: E402
from s2.ir import (  # noqa: E402
    Edge,
    Lane,
    Node,
    ProcessDiagram,
    coverage_errors,
    ir_sha256,
    lint_process_diagram,
    narration,
    step_link_verdicts,
    to_mermaid,
)
from s2.s5_import import MermaidImportError, import_mermaid_to_ir  # noqa: E402
from s2.variants import (  # noqa: E402
    load_golden_cases,
    run_reviewer_benchmark,
    run_variant_a,
    run_variant_b,
    run_variant_c,
)

GOLDEN_CASES_DIR = REPO_ROOT / "tests" / "golden" / "diagrams" / "cases"


def _sample_ir() -> ProcessDiagram:
    return ProcessDiagram(
        title="Sample Flow",
        lanes=[Lane(id="cust", name="Customer"), Lane(id="sys", name="System")],
        nodes=[
            Node(id="s0", kind="start", label="Start", lane="cust"),
            Node(id="t1", kind="task", label="Submit request", lane="cust", step_ref="FR-001"),
            Node(id="x1", kind="xor", label="Approved?", lane="sys", step_ref="FR-002"),
            Node(id="t2", kind="task", label="Activate account", lane="sys", step_ref="FR-002"),
            Node(id="t3", kind="task", label="Notify rejection", lane="cust", step_ref="FR-002"),
            Node(id="e0", kind="end", label="Done", lane="sys"),
        ],
        edges=[
            Edge(src="s0", dst="t1"),
            Edge(src="t1", dst="x1"),
            Edge(src="x1", dst="t2", label="yes", conditional=True),
            Edge(src="x1", dst="t3", label="no", conditional=True),
            Edge(src="t2", dst="e0"),
            Edge(src="t3", dst="e0"),
        ],
    )


def _sample_rows() -> list[dict[str, str]]:
    return [
        {"id": "FR-001", "actor": "Customer", "kind": "FR", "text": "Customer submits request."},
        {"id": "FR-002", "actor": "System", "kind": "FR", "text": "System approves or rejects."},
    ]


def test_golden_set_structure_mix_and_clean_validation() -> None:
    cases = load_golden_cases(GOLDEN_CASES_DIR)
    assert len(cases) >= 22

    clean = [c for c in cases if "clean" in c.meta.get("tags", [])]
    loop_par = [c for c in cases if any(t in c.meta.get("tags", []) for t in ("loop", "parallel"))]
    cap = [c for c in cases if c.meta.get("size_class") == "large"]
    long_lbl = [c for c in cases if "long_labels" in c.meta.get("tags", [])]
    hard = [c for c in cases if "hard" in c.meta.get("tags", [])]

    assert len(clean) >= 8
    assert len(loop_par) >= 4
    assert len(cap) >= 2
    assert len(long_lbl) >= 2
    assert len(hard) >= 6

    taxonomy_types: set[str] = set()
    seeded_total = 0

    for case in cases:
        assert case.meta.get("source") == "synthetic"
        lint_errs, _ = lint_process_diagram(case.reference_ir)
        assert not lint_errs, f"{case.case_id}: {lint_errs}"
        cov_errs = coverage_errors(case.reference_ir, case.spec_rows)
        assert not cov_errs, f"{case.case_id}: {cov_errs}"
        assert validate_mermaid(case.baseline_mmd).ok, case.case_id

        if case in cap:
            assert 20 <= len(case.reference_ir.nodes) <= 24
        if case in long_lbl:
            assert max(len(n.label) for n in case.reference_ir.nodes) >= 65

        for sf in case.seeded_files:
            seeded_total += 1
            payload = json.loads(sf.read_text(encoding="utf-8"))
            ProcessDiagram.model_validate(payload["diagram_ir"])
            for exp in payload["expected"]:
                taxonomy_types.add(exp["type"])

    assert seeded_total == 8
    assert taxonomy_types == {
        "missing_branch",
        "wrong_actor",
        "wrong_order",
        "unlabelled_outcome",
        "invented_step",
        "missing_step",
    }


def test_lint_process_diagram_clean_and_adversarial_partners() -> None:
    clean = _sample_ir()
    errs, warns = lint_process_diagram(clean)
    assert errs == []
    assert warns == []

    # Unbalanced parallel gateways produce warning only
    unbal = _sample_ir()
    unbal.nodes.append(Node(id="a1", kind="and", label="Parallel", lane="sys"))
    unbal.edges = [e for e in unbal.edges if not (e.src == "s0" and e.dst == "t1")]
    unbal.edges.extend([Edge(src="s0", dst="a1"), Edge(src="a1", dst="t1"), Edge(src="a1", dst="t3")])
    u_errs, u_warns = lint_process_diagram(unbal)
    assert u_errs == []
    assert any("unbalanced parallel" in w for w in u_warns)

    # Adversarial cases
    dup_node = _sample_ir()
    dup_node.nodes.append(Node(id="t1", kind="task", label="Dup", lane="cust"))
    assert any("duplicate node id" in e for e in lint_process_diagram(dup_node)[0])

    bad_lane = _sample_ir()
    bad_lane.nodes[1].lane = "ghost"
    assert any("unknown lane" in e for e in lint_process_diagram(bad_lane)[0])

    bad_edge = _sample_ir()
    bad_edge.edges.append(Edge(src="t1", dst="missing_node"))
    assert any("does not exist" in e for e in lint_process_diagram(bad_edge)[0])

    no_start = _sample_ir()
    no_start.nodes = [n for n in no_start.nodes if n.kind != "start"]
    assert any("'start'" in e for e in lint_process_diagram(no_start)[0])

    no_end = _sample_ir()
    no_end.nodes = [n for n in no_end.nodes if n.kind != "end"]
    assert any("'end'" in e for e in lint_process_diagram(no_end)[0])

    orphan = _sample_ir()
    orphan.nodes.append(Node(id="iso", kind="task", label="Isolated", lane="cust"))
    orphan.edges.append(Edge(src="iso", dst="e0"))
    assert any("unreachable" in e for e in lint_process_diagram(orphan)[0])

    dead_end = _sample_ir()
    dead_end.edges = [e for e in dead_end.edges if e.src != "t3"]
    assert any("no outgoing edge" in e for e in lint_process_diagram(dead_end)[0])

    unlabelled_xor = _sample_ir()
    unlabelled_xor.edges[2].label = ""
    assert any("unlabelled outgoing edge" in e for e in lint_process_diagram(unlabelled_xor)[0])

    markup_lbl = _sample_ir()
    markup_lbl.nodes[1].label = "Line1<br/>Line2"
    assert any("HTML markup" in e for e in lint_process_diagram(markup_lbl)[0])

    over_cap = _sample_ir()
    for idx in range(25):
        nid = f"extra_{idx}"
        over_cap.nodes.append(Node(id=nid, kind="task", label=f"Step {idx}", lane="cust"))
        over_cap.edges.append(Edge(src="s0", dst=nid))
        over_cap.edges.append(Edge(src=nid, dst="e0"))
    assert any("exceeds budget cap" in e for e in lint_process_diagram(over_cap)[0])


def test_traceability_hashing_and_narration_determinism() -> None:
    ir = _sample_ir()
    rows = _sample_rows()
    assert coverage_errors(ir, rows) == []

    # Unlinked nodes are counted as unlinked, not fabricated; dangling step_ref flagged
    ir_dangling = ir.model_copy(deep=True)
    ir_dangling.nodes[1].step_ref = "FR-999"
    verdicts = dict(step_link_verdicts(ir_dangling, rows))
    assert verdicts["s0"] == "unlinked"
    assert verdicts["t1"] == "dangling"
    assert verdicts["t2"] == "verified"
    cov = coverage_errors(ir_dangling, rows)
    assert any("dangling" in e for e in cov)
    assert any("FR-001" in e for e in cov)

    assert ir_sha256(ir) == ir_sha256(ProcessDiagram.model_validate(ir.model_dump()))

    # Narration handles cycles without infinite recursion
    loop_ir = _sample_ir()
    loop_ir.edges.append(Edge(src="t3", dst="t1", label="retry"))
    text1 = narration(loop_ir)
    text2 = narration(loop_ir)
    assert text1 == text2
    assert "returns to t1" in text1


def test_grounded_and_atomic_patch_application() -> None:
    rows = _sample_rows()
    good = Finding(
        severity="major",
        evidence="Per FR-001, clarify submission wording",
        problem="Unclear label",
        patch=[RelabelNode(node_id="t1", label="Submit intake request")],
    )
    bad_uncited = Finding(severity="major", evidence="Looks odd", problem="Style", patch=[])
    bad_fake_id = Finding(severity="major", evidence="FR-999 requires it", problem="Hallucinated", patch=[])

    assert grounded(good, rows) is True
    assert grounded(bad_uncited, rows) is False
    assert grounded(bad_fake_id, rows) is False

    base = _sample_ir()
    patched, applied, rejected = apply_patches(base, [good])
    assert (applied, rejected) == (1, 0)
    assert base.nodes[1].label == "Submit request"
    assert patched.nodes[1].label == "Submit intake request"

    # Batch that leaves an unreachable node or breaks lint rejects the entire batch atomically
    bad_batch = Finding(
        severity="blocker",
        evidence="FR-002",
        problem="Break graph",
        patch=[
            AddNode(node=Node(id="t_new", kind="task", label="Valid step", lane="sys")),
            RemoveNode(node_id="e0"),
        ],
    )
    unchanged, applied2, rejected2 = apply_patches(base, [bad_batch])
    assert (applied2, rejected2) == (0, 2)
    assert unchanged == base

    # Valid multi-op batch succeeds atomically
    good_batch = Finding(
        severity="minor",
        evidence="FR-002",
        problem="Add extra check",
        patch=[
            AddNode(node=Node(id="t4", kind="task", label="Log decision", lane="sys", step_ref="FR-002")),
            AddEdge(edge=Edge(src="t4", dst="e0")),
        ],
    )
    patched2, app3, rej3 = apply_patches(base, [good_batch])
    # t4 is unreachable without an incoming edge -> atomic reject!
    assert (app3, rej3) == (0, 2)
    assert patched2 == base


def test_s5_mermaid_importer_and_trust_boundary() -> None:
    fixtures = REPO_ROOT / "tests" / "fixtures" / "diagrams"
    tall_mmd = (fixtures / "tall_flowchart.mmd").read_text(encoding="utf-8")
    wrapped_mmd = (fixtures / "wrapped_label_flowchart.mmd").read_text(encoding="utf-8")

    tall_ir = import_mermaid_to_ir(tall_mmd, title="Tall Sample")
    assert any(n.kind == "start" for n in tall_ir.nodes)
    assert any(n.kind == "end" for n in tall_ir.nodes)
    assert "<br" not in "".join(n.label for n in tall_ir.nodes).lower()

    wrapped_ir = import_mermaid_to_ir(wrapped_mmd, title="Wrapped Sample")
    assert validate_mermaid(to_mermaid(wrapped_ir)).ok

    seq_mmd = (fixtures / "sequence_labels.mmd").read_text(encoding="utf-8")
    with pytest.raises(MermaidImportError, match="flowchart/graph"):
        import_mermaid_to_ir(seq_mmd)

    with pytest.raises(MermaidImportError, match="exceeds trust limit"):
        import_mermaid_to_ir("flowchart TD\n" + ("A[Step] --> B[End]\n" * 4000))


def test_variant_runners_and_gate_g3_guard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BA_EVAL_ENABLED", "1")
    monkeypatch.setenv("BA_EVAL_DIR", str(tmp_path))
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)

    cases = load_golden_cases(GOLDEN_CASES_DIR)
    target = next(c for c in cases if c.case_id == "invoice_approval_02")

    class _MockGateway:
        def __init__(self) -> None:
            self.calls: list[str] = []

        async def structured(self, schema: Any, *, step: str = "", **_kwargs: Any) -> StructuredResult:
            self.calls.append(step)
            if schema is DiagramSet:
                return StructuredResult(
                    parsed=DiagramSet(
                        diagrams=[
                            DiagramDraft(
                                title="Invoice",
                                diagram_type="flowchart",
                                code=target.baseline_mmd,
                                links=[StepLink(step_ref="upload_inv", row_id="FR-001")],
                            )
                        ]
                    ),
                    method="json_schema",
                    attempts=1,
                    latency_ms=5,
                )
            if schema is ProcessDiagram:
                if step.endswith(":author"):
                    bad_ir = target.reference_ir.model_copy(deep=True)
                    bad_ir.nodes[1].step_ref = None  # force 1 fix round
                    return StructuredResult(parsed=bad_ir, method="json_schema", attempts=1, latency_ms=5)
                return StructuredResult(
                    parsed=target.reference_ir.model_copy(deep=True),
                    method="json_schema",
                    attempts=1,
                    latency_ms=5,
                )
            if schema is Review:
                if "C_rev:seeded" in step:
                    return StructuredResult(
                        parsed=Review(
                            verdict="revise",
                            findings=[
                                Finding(
                                    severity="blocker",
                                    evidence="FR-004 requires vendor rejection notification",
                                    problem="Missing rejection path",
                                    patch=[],
                                ),
                                Finding(
                                    severity="minor",
                                    evidence="ungrounded guess",
                                    problem="Dropped by grounded()",
                                    patch=[],
                                ),
                            ],
                        ),
                        method="json_schema",
                        attempts=1,
                        latency_ms=5,
                    )
                return StructuredResult(
                    parsed=Review(verdict="approve", findings=[]), method="json_schema", attempts=1, latency_ms=5
                )
            raise AssertionError(f"Unexpected schema {schema}")

    gw = _MockGateway()
    res_a = asyncio.run(run_variant_a(gw, target, repetition=1))
    res_b = asyncio.run(run_variant_b(gw, target, repetition=1))
    res_c = asyncio.run(run_variant_c(gw, target, repetition=1))
    res_rev_seed = asyncio.run(run_reviewer_benchmark(gw, target, seeded_file=target.seeded_files[0], repetition=1))
    res_rev_clean = asyncio.run(run_reviewer_benchmark(gw, target, seeded_file=None, repetition=1))

    assert res_a["ok"] is True
    assert res_a["coverage_gaps"] > 0  # only FR-001 linked in mock A
    assert res_b["ok"] is True
    assert res_b["fix_rounds"] == 1
    assert res_b["coverage_gaps"] == 0
    assert res_c["status"] == "approved"
    assert res_rev_seed["seeded_defects_caught"] == 1
    assert res_rev_seed["findings_dropped"] == 1
    assert res_rev_clean["false_positives"] == 0

    summary = compare_runs.summarize_runs(tmp_path)
    assert set(summary) == {"A_mermaid_text", "B_ir", "C_ir_review", "C_reviewer_seeded", "C_reviewer_clean"}

    # CLI Gate G3 refusal without --confirm-llm-calls
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_EVAL / "s2" / "run_s2.py"), "--execute"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2


def test_hard_golden_cases_cover_all_stress_dimensions_and_emit_valid_mermaid() -> None:
    """Explicit regression gate covering the 6 flip-gate (b) hard golden cases."""
    hard_ids = {
        "erp_multi_entity_close_hard_17",
        "contract_redline_loops_hard_18",
        "incident_parallel_dr_hard_19",
        "legacy_migration_ambiguous_hard_20",
        "regulatory_filing_labels_hard_21",
        "clinical_trial_complex_hard_22",
    }
    cases = {c.case_id: c for c in load_golden_cases(GOLDEN_CASES_DIR) if c.case_id in hard_ids}
    assert set(cases) == hard_ids

    tags_seen: set[str] = set()
    for cid, case in cases.items():
        tags_seen.update(case.meta.get("tags", []))
        if case.meta.get("size_class") == "large":
            tags_seen.add("large")
        assert lint_process_diagram(case.reference_ir)[0] == [], cid
        assert coverage_errors(case.reference_ir, case.spec_rows) == [], cid
        assert validate_mermaid(case.baseline_mmd).ok, cid
        assert validate_mermaid(to_mermaid(case.reference_ir)).ok, cid

    assert {"large", "loop", "parallel", "ambiguous", "long_labels"} <= tags_seen
