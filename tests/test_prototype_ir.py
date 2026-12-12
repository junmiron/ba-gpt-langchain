"""Tests for Prototype IR schemas, wire conversion, deterministic lint, coverage, flow IR, and hashing."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from prototype_irs import GOLDEN_PROTOTYPE_CASES, load_golden_prototype

from ba_agent.graphviz_swimlane import MAX_PROCESS_NODES, find_neato, measure_process_width, render_process_svg
from ba_agent.process_ir import lint_process_diagram
from ba_agent.prototype_ir import (
    Dataset,
    Element,
    FlowEdge,
    Prototype,
    PrototypeWire,
    RowClassification,
    Screen,
    ScreenPlan,
    ScreenPlanItem,
    ScreenPlanWire,
    ScreenWire,
    Stage2ScreenOutput,
    canonical_prototype_json,
    compute_prototype_coverage,
    lint_prototype,
    lint_screen_plan,
    plan_to_flow_ir,
    prototype_ir_sha256,
    prototype_to_wire,
    strict_json_schema,
    wire_to_prototype,
    wire_to_screen,
)


def _iter_schema_objects(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            found.append(node)
        for v in node.values():
            found.extend(_iter_schema_objects(v))
    elif isinstance(node, list):
        for item in node:
            found.extend(_iter_schema_objects(item))
    return found


@pytest.mark.parametrize("case_name", list(GOLDEN_PROTOTYPE_CASES))
def test_golden_irs_wire_roundtrip_lint_coverage_and_determinism(case_name: str) -> None:
    wire_dict, spec_rows = GOLDEN_PROTOTYPE_CASES[case_name]
    proto = load_golden_prototype(case_name)
    report = lint_prototype(proto, known_spec_rows=spec_rows)
    assert report.ok, f"{case_name} lint errors: {report.errors}"

    cov = compute_prototype_coverage(proto, spec_rows)
    assert cov.dangling_refs == []
    assert cov.gap_count == 0

    proc, ledger = plan_to_flow_ir(proto)
    assert ledger == []
    proc_errors, _ = lint_process_diagram(proc)
    assert proc_errors == []

    # Determinism check twice
    h1 = prototype_ir_sha256(proto)
    h2 = prototype_ir_sha256(wire_to_prototype(prototype_to_wire(proto)))
    assert h1 == h2
    reloaded = wire_to_prototype(PrototypeWire.model_validate(wire_dict))
    assert canonical_prototype_json(proto) == canonical_prototype_json(reloaded)


def test_order_checkout_coverage_classification_and_uc_exclusion() -> None:
    _, spec_rows = GOLDEN_PROTOTYPE_CASES["order_checkout_01"]
    proto = load_golden_prototype("order_checkout_01")
    cov = compute_prototype_coverage(proto, [*spec_rows, {"id": "FR-999", "text": "Uncovered req"}])
    by_id = {row.req_id: row for row in cov.rows}
    assert by_id["FR-001"].status == "shown"
    assert by_id["FR-002"].status == "shown"
    assert by_id["KPI-001"].status == "non-ui"
    assert "telemetry" in by_id["KPI-001"].reason.lower()
    assert by_id["FR-999"].status == "gap"
    assert "INT-001" in cov.supporting_refs
    assert "UC-001" in cov.prose_context_ids
    assert "UC-001" not in by_id

    # Verify 'noted' when a row is only referenced by a note element
    proto_noted = proto.model_copy(deep=True)
    proto_noted.screens[0].elements["chk_auth_note"].req_refs.append("FR-999")
    cov2 = compute_prototype_coverage(proto_noted, [*spec_rows, {"id": "FR-999", "text": "Noted req"}])
    by_id2 = {row.req_id: row for row in cov2.rows}
    assert by_id2["FR-999"].status == "noted"
    assert by_id2["FR-999"].elements == ["checkout_form.chk_auth_note"]


def test_coverage_flags_dangling_req_refs() -> None:
    proto = load_golden_prototype("ticket_triage_05")
    proto.screens[0].elements["auth_hdr"].req_refs.append("FR-888")
    cov = compute_prototype_coverage(proto, GOLDEN_PROTOTYPE_CASES["ticket_triage_05"][1])
    assert cov.dangling_refs == ["FR-888"]

    report = lint_prototype(proto, known_spec_rows=GOLDEN_PROTOTYPE_CASES["ticket_triage_05"][1])
    assert not report.ok
    assert any(e.code == "dangling_req_ref" and "FR-888" in e.message for e in report.errors)


def test_strict_json_schema_structure_for_stage1_and_stage2() -> None:
    for cls in (ScreenPlanWire, Stage2ScreenOutput):
        schema = strict_json_schema(cls)
        objs = _iter_schema_objects(schema)
        assert objs
        for obj in objs:
            assert obj.get("additionalProperties") is False
            props = obj.get("properties", {})
            assert set(obj.get("required", [])) == set(props.keys())
    assert "title" in strict_json_schema(ScreenPlanWire)["properties"]
    assert "title" in strict_json_schema(Stage2ScreenOutput)["$defs"]["ScreenWire"]["properties"]

    # Validate Stage2ScreenOutput roundtrip through wire_to_screen
    raw_screen = GOLDEN_PROTOTYPE_CASES["order_checkout_01"][0]["screens"][0]
    raw_ds = GOLDEN_PROTOTYPE_CASES["order_checkout_01"][0]["datasets"]
    stage2 = Stage2ScreenOutput.model_validate({"screen": raw_screen, "datasets": raw_ds})
    internal = wire_to_screen(stage2.screen)
    assert internal.id == "checkout_form"
    assert "chk_form" in internal.elements


def test_wire_converter_rejects_duplicate_ids() -> None:
    sw_dict = dict(GOLDEN_PROTOTYPE_CASES["ticket_triage_05"][0]["screens"][0])
    dup_el = dict(sw_dict["elements"][0])
    sw_dict["elements"] = [*sw_dict["elements"], dup_el]
    sw = ScreenWire.model_validate(sw_dict)
    with pytest.raises(ValueError, match="duplicate element id"):
        wire_to_screen(sw)


def test_per_type_props_reject_unknown_or_bad_props() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].elements["chk_hdr"].props = {"text": "Title", "unknown_prop": "oops"}
    report = lint_prototype(proto)
    assert not report.ok
    assert any(e.code == "invalid_props" for e in report.errors)


@pytest.mark.parametrize(
    "bad_text",
    [
        "<script>alert(1)</script>",
        "Click <img src=x onerror=alert(1)>",
        "https://cdn.example.org/app.js",
        "http://localhost:9000/leak",
        "javascript:alert(1)",
        "data:text/html,<b>hi</b>",
        "x onclick=alert(1)",
    ],
)
def test_adversarial_active_content_and_urls_rejected(bad_text: str) -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].elements["chk_hdr"].props["text"] = bad_text
    report = lint_prototype(proto)
    assert not report.ok
    assert any(e.code in ("forbidden_active_content", "forbidden_url_or_script") for e in report.errors)


def test_adversarial_navigation_slots_cycles_and_dangling_targets() -> None:
    # 1. Invalid slot for archetype
    p_slot = load_golden_prototype("order_checkout_01")
    p_slot.screens[0].slots["filters"] = ["chk_hdr"]  # 'form' does not allow 'filters'
    r_slot = lint_prototype(p_slot)
    assert any(e.code == "invalid_slot_for_archetype" for e in r_slot.errors)

    # 2. Unreachable screen + dead-end screen without goto back
    p_nav = load_golden_prototype("order_checkout_01")
    p_nav.screens.append(
        Screen(
            id="orphan_page",
            title="Orphan",
            actor="shopper",
            archetype="blank",
            slots={"header": ["orp_h"]},
            elements={"orp_h": Element(type="heading", props={"text": "Orphan"})},
        )
    )
    r_nav = lint_prototype(p_nav)
    codes = {e.code for e in r_nav.errors}
    assert "unreachable_screen" in codes
    assert "no_way_back" in codes

    # 3. Child cycle + dangling modal/goto/state/dataset
    p_cyc = load_golden_prototype("invoice_approval_02")
    p_cyc.screens[1].elements["fld_po"].children = ["vup_form"]  # cycle vup_form -> fld_po -> vup_form
    p_cyc.screens[1].elements["btn_submit_inv"].on["click"].target = "missing_screen"
    p_cyc.screens[0].elements["inq_tbl"].props["dataset"] = "missing_ds"
    p_cyc.screens[2].elements["btn_open_reject"].on["click"].target = "not_a_modal"
    p_cyc.screens[2].elements["btn_approve_inv"].on["change"] = (
        p_cyc.screens[2]
        .elements["btn_approve_inv"]
        .on["click"]
        .model_copy(
            update={"kind": "show_state", "target": "loading"}  # invoice_detail only has default,error
        )
    )
    r_cyc = lint_prototype(p_cyc)
    err_codes = {e.code for e in r_cyc.errors}
    assert {"child_cycle", "dangling_goto", "dangling_dataset", "dangling_modal", "dangling_state"} <= err_codes


def test_table_or_form_requires_empty_or_error_state_unless_waived() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].states = ["default"]
    proto.screens[0].state_waiver = None
    r_fail = lint_prototype(proto)
    assert not r_fail.ok
    assert any(e.code == "missing_alt_state" for e in r_fail.errors)

    proto.screens[0].state_waiver = "Static summary only; errors handled externally"
    r_pass = lint_prototype(proto)
    assert r_pass.ok, r_pass.errors


def test_adversarial_budgets_screens_elements_depth_columns_rows_bytes_and_flow() -> None:
    # > 40 elements
    p_el = load_golden_prototype("order_checkout_01")
    for i in range(45):
        eid = f"extra_{i}"
        p_el.screens[0].elements[eid] = Element(type="text", props={"text": f"Line {i}"})
        p_el.screens[0].slots["main"].append(eid)
    assert any(e.code == "budget_max_elements" for e in lint_prototype(p_el).errors)

    # Nesting depth > 4
    p_depth = load_golden_prototype("order_checkout_01")
    p_depth.screens[0].elements["d1"] = Element(type="card", props={"title": "D1"}, children=["d2"])
    p_depth.screens[0].elements["d2"] = Element(type="card", props={"title": "D2"}, children=["d3"])
    p_depth.screens[0].elements["d3"] = Element(type="card", props={"title": "D3"}, children=["d4"])
    p_depth.screens[0].elements["d4"] = Element(type="card", props={"title": "D4"}, children=["d5"])
    p_depth.screens[0].elements["d5"] = Element(type="text", props={"text": "Too deep"})
    p_depth.screens[0].slots["main"].append("d1")
    assert any(e.code == "budget_max_depth" for e in lint_prototype(p_depth).errors)

    # > 8 table columns and > 10 dataset rows (using model_construct to bypass field max_length)
    p_ds = load_golden_prototype("order_checkout_01")
    p_ds.datasets["cart_items"] = Dataset.model_construct(
        columns=[f"C{i}" for i in range(9)],
        rows=[["x"] * 9 for _ in range(11)],
    )
    ds_codes = {e.code for e in lint_prototype(p_ds).errors}
    assert {"budget_max_columns", "budget_max_rows"} <= ds_codes

    # > 12 screens and > 24 / > 737 pt flow width
    screens: list[Screen] = []
    flows: list[FlowEdge] = []
    for i in range(14):
        sid = f"scr_{i}"
        nxt = f"scr_{(i + 1) % 14}"
        screens.append(
            Screen(
                id=sid,
                title=f"Screen Number {i}",
                actor="shopper",
                archetype="blank",
                slots={"header": [f"h_{i}"], "actions": [f"b_{i}"]},
                elements={
                    f"h_{i}": Element(type="heading", props={"text": f"Screen {i}"}),
                    f"b_{i}": Element(
                        type="button", props={"label": "Next"}, on={"click": {"kind": "goto", "target": nxt}}
                    ),
                },
            )
        )
        flows.append(FlowEdge(src=sid, dst=nxt, label="Next"))
    p_many = Prototype(title="Too Many", actors=["shopper"], start_screen="scr_0", screens=screens, flows=flows)
    assert any(e.code == "budget_max_screens" for e in lint_prototype(p_many).errors)

    # > 737 pt natural width across 6 actors
    wide_actors = [f"actor_{i}" for i in range(6)]
    wide_screens = [
        Screen(
            id=f"ws_{i}",
            title=f"Very Wide Actor Step Screen {i}",
            actor=f"actor_{i}",
            archetype="blank",
            slots={"header": [f"wh_{i}"], "actions": [f"wb_{i}"]},
            elements={
                f"wh_{i}": Element(type="heading", props={"text": f"Wide {i}"}),
                f"wb_{i}": Element(
                    type="button", props={"label": "Go"}, on={"click": {"kind": "goto", "target": f"ws_{(i + 1) % 6}"}}
                ),
            },
        )
        for i in range(6)
    ]
    wide_flows = [FlowEdge(src=f"ws_{i}", dst=f"ws_{(i + 1) % 6}", label="Handoff") for i in range(6)]
    p_wide = Prototype(
        title="Wide Flow", actors=wide_actors, start_screen="ws_0", screens=wide_screens, flows=wide_flows
    )
    r_wide = lint_prototype(p_wide)
    assert any(e.code == "budget_flow_width" for e in r_wide.errors)

    # Strict byte limit failure check (> 262144 bytes)
    big_screens = [
        Screen(
            id=f"b_{s}",
            title="Screen Title " + ("X" * 120),
            actor="shopper",
            archetype="blank",
            slots={"header": [f"bh_{s}"], "main": [f"bt_{s}_{j}" for j in range(35)], "actions": [f"bb_{s}"]},
            elements={
                f"bh_{s}": Element(type="heading", props={"text": "H " + ("Y" * 140)}),
                **{f"bt_{s}_{j}": Element(type="text", props={"text": "Padding " + ("Z" * 145)}) for j in range(35)},
                f"bb_{s}": Element(
                    type="button",
                    props={"label": "Back"},
                    on={"click": {"kind": "goto", "target": "b_0" if s else "b_1"}},
                ),
            },
        )
        for s in range(30)
    ]
    p_big = Prototype(
        title="Oversized Prototype",
        actors=["shopper"],
        start_screen="b_0",
        screens=big_screens,
        flows=[FlowEdge(src=f"b_{s}", dst=f"b_{(s + 1) % 30}") for s in range(30)],
    )
    r_big = lint_prototype(p_big, max_screens=40)
    assert any(e.code == "budget_max_ir_bytes" for e in r_big.errors)

    # Plan budget collapse produces ProcessDiagram under <=24 nodes and <=737 pt with ledger entry
    plan_many = ScreenPlan(
        title="Oversized Plan",
        actors=wide_actors,
        start_screen="p_0",
        screens=[
            ScreenPlanItem(
                id=f"p_{i}",
                title=f"Process Screen Step {i}",
                actor=wide_actors[i % len(wide_actors)],
                archetype="blank",
                purpose="Test flow collapse",
                req_refs=["FR-001"],
            )
            for i in range(26)
        ],
        flows=[FlowEdge(src=f"p_{i}", dst=f"p_{i + 1}", label="Next") for i in range(25)],
        row_classifications=[RowClassification(req_id="FR-001", disposition="ui", reason="Shown")],
    )
    proc_collapsed, ledger = plan_to_flow_ir(plan_many, enforce_budget=True)
    assert len(proc_collapsed.nodes) <= MAX_PROCESS_NODES
    nat_w, _, _ = measure_process_width(proc_collapsed)
    assert nat_w <= 737.0
    assert ledger and any(e.kind in ("collapse", "truncate") for e in ledger)


def test_synthetic_data_privacy_warnings() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[1].elements["rcpt_alert"].props["message"] = "Sent to jane.doe@acme-realcorp.com tel 5551234567"
    report = lint_prototype(proto, sensitive_tokens=["Acme RealCorp", "SecretClient"])
    assert report.ok  # warnings do not block
    warn_codes = {w.code for w in report.warnings}
    assert {"privacy_non_example_email", "privacy_long_digit_run"} <= warn_codes


def test_screen_plan_lint_checks_unclassified_rows() -> None:
    plan = ScreenPlan(
        title="Checkout Plan",
        actors=["shopper"],
        start_screen="checkout_form",
        screens=[
            ScreenPlanItem(
                id="checkout_form",
                title="Checkout",
                actor="shopper",
                archetype="form",
                purpose="Pay",
                req_refs=["FR-001"],
            ),
        ],
        row_classifications=[],
    )
    r = lint_screen_plan(plan, known_spec_rows=[{"id": "FR-001"}, {"id": "FR-002"}])
    assert not r.ok
    assert any(e.code == "unclassified_ui_row" and "FR-002" in e.message for e in r.errors)


def test_wire_conversion_rejects_dataset_exceeding_ten_rows() -> None:
    with pytest.raises(ValidationError):
        Dataset(columns=["A"], rows=[["x"] for _ in range(11)])


def test_plan_to_flow_ir_renders_graphviz_when_neato_available() -> None:
    try:
        find_neato()
    except FileNotFoundError:
        if not shutil.which("neato"):
            pytest.skip("Graphviz neato binary not installed")
    proto = load_golden_prototype("invoice_approval_02")
    proc, ledger = plan_to_flow_ir(proto)
    assert ledger == []
    svg = render_process_svg(proc, slug="proto-test-flow")
    assert "<svg" in svg and "INV-881" not in svg  # flow uses screen titles, not table row content
    assert "AP Invoice Queue" in svg
