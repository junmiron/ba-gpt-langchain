"""Tests for Prototype IR schemas, wire conversion, deterministic lint, coverage, flow IR, and hashing."""

from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from prototype_irs import GOLDEN_PROTOTYPE_CASES, load_golden_prototype

from ba_agent.graphviz_swimlane import MAX_PROCESS_NODES, find_neato, measure_process_width, render_process_svg
from ba_agent.idea_brief import CID_PATTERN
from ba_agent.process_ir import lint_process_diagram
from ba_agent.prototype_ir import (
    BRIEF_CLAIM_ID_RE,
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

    # Unused declared actors must NOT create empty swimlanes that falsely inflate flow width
    p_unused_actors = Prototype(
        title="Pruned Actors Flow",
        actors=wide_actors,
        start_screen="ws_0",
        screens=[
            Screen(
                id=f"ws_{i}",
                title=f"Screen {i}",
                actor=f"actor_{i}",
                archetype="blank",
                states=["default", "empty"],
                slots={"header": [f"wh_{i}"], "actions": [f"wb_{i}"]},
                elements={
                    f"wh_{i}": Element(type="heading", props={"text": f"Screen {i}"}),
                    f"wb_{i}": Element(
                        type="button",
                        props={"label": "Go"},
                        on={"click": {"kind": "goto", "target": f"ws_{(i + 1) % 2}"}},
                    ),
                },
            )
            for i in range(2)
        ],
        flows=[
            FlowEdge(src="ws_0", dst="ws_1", label="Next"),
            FlowEdge(src="ws_1", dst="ws_0", label="Back"),
        ],
    )
    proc_pruned, _ = plan_to_flow_ir(p_unused_actors, enforce_budget=False)
    assert [ln.id for ln in proc_pruned.lanes] == ["actor_0", "actor_1"]
    r_pruned = lint_prototype(p_unused_actors)
    assert not any(e.code == "budget_flow_width" for e in r_pruned.errors), r_pruned.errors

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
    labels = [n.label for n in proc_collapsed.nodes]
    assert all("Collapsed " not in lbl and "see ledger" not in lbl and "bundled check" not in lbl for lbl in labels)
    summary_nodes = [n for n in proc_collapsed.nodes if n.id.startswith("collapsed_steps")]
    assert summary_nodes and summary_nodes[0].label.startswith("+") and "more screen" in summary_nodes[0].label
    collapsed_ids = {eid for e in ledger if e.kind == "collapse" for eid in e.ids}
    assert collapsed_ids and all(eid.startswith("p_") for eid in collapsed_ids)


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


def test_screen_wire_states_schema_bounds_and_dedupe() -> None:
    schema = strict_json_schema(Stage2ScreenOutput)
    states_schema = schema["$defs"]["ScreenWire"]["properties"]["states"]
    assert states_schema["minItems"] == 1
    assert states_schema["maxItems"] == 4
    assert states_schema["uniqueItems"] is True

    # Ensure elements precedes slots in ScreenWire properties
    sw_props = list(schema["$defs"]["ScreenWire"]["properties"].keys())
    assert sw_props.index("elements") < sw_props.index("slots")

    # Wire and internal Screen deduplicate repeated states cleanly
    sw_dict = dict(GOLDEN_PROTOTYPE_CASES["order_checkout_01"][0]["screens"][0])
    sw_dict["states"] = ["default", "error", "error"]
    sw = ScreenWire.model_validate(sw_dict)
    assert sw.states == ["default", "error"]
    scr = wire_to_screen(sw)
    assert scr.states == ["default", "error"]

    # Reject > 4 items even before dedupe
    sw_dict["states"] = ["default", "empty", "loading", "error", "error"]
    with pytest.raises(ValidationError):
        ScreenWire.model_validate(sw_dict)


def test_wire_converter_drops_duplicate_event_handler_with_warning(caplog: pytest.LogCaptureFixture) -> None:
    sw_dict = dict(GOLDEN_PROTOTYPE_CASES["order_checkout_01"][0]["screens"][0])
    elements = [dict(e) for e in sw_dict["elements"]]
    for el in elements:
        if el["id"] == "btn_pay":
            el["on"] = [
                {"event": "click", "kind": "goto", "target": "order_receipt", "text": None},
                {"event": "click", "kind": "toast", "target": None, "text": "Duplicate later click"},
            ]
    sw_dict["elements"] = elements
    sw = ScreenWire.model_validate(sw_dict)

    with caplog.at_level(logging.WARNING, logger="ba_agent.prototype_ir"):
        scr = wire_to_screen(sw)

    assert scr.elements["btn_pay"].on["click"].kind == "goto"
    assert scr.elements["btn_pay"].on["click"].target == "order_receipt"
    assert any(
        "btn_pay" in r.message and "click" in r.message and "duplicate" in r.message.lower() for r in caplog.records
    )


def test_text_length_caps_lint_without_silent_truncation() -> None:
    schema = strict_json_schema(Stage2ScreenOutput)
    assert "maxLength" not in schema["$defs"]["NoteProps"]["properties"]["text"]
    assert "maxLength" not in schema["$defs"]["ButtonProps"]["properties"]["label"]

    # Note text up to 400 chars passes without truncation
    proto_ok = load_golden_prototype("order_checkout_01")
    long_note = "Synthetic explanation sentence repeated safely. " * 6  # ~294 chars (<= 400)
    proto_ok.screens[0].elements["chk_auth_note"].props["text"] = long_note.strip()
    rep_ok = lint_prototype(proto_ok)
    assert rep_ok.ok, rep_ok.errors
    assert proto_ok.screens[0].elements["chk_auth_note"].props["text"] == long_note.strip()

    # Over 400 chars on note body -> preserved full text AND fails lint with text_too_long
    proto_bad = load_golden_prototype("order_checkout_01")
    over_note = "N" * 450
    over_label = "L" * 140
    over_edge = "E" * 55
    proto_bad.screens[0].elements["chk_auth_note"].props["text"] = over_note
    proto_bad.screens[0].elements["btn_pay"].props["label"] = over_label
    proto_bad.flows[0].label = over_edge
    assert len(proto_bad.screens[0].elements["chk_auth_note"].props["text"]) == 450
    rep_bad = lint_prototype(proto_bad)
    assert not rep_bad.ok
    too_long_paths = {e.path for e in rep_bad.errors if e.code == "text_too_long"}
    assert "screens.checkout_form.elements.chk_auth_note.props.text" in too_long_paths
    assert "screens.checkout_form.elements.btn_pay.props.label" in too_long_paths
    assert "flows[0].label" in too_long_paths

    # Stage 1 plan enforces edge cap and title cap too
    plan = ScreenPlan(
        title="X" * 130,
        actors=["shopper"],
        start_screen="checkout_form",
        screens=[
            ScreenPlanItem(
                id="checkout_form",
                title="Checkout",
                actor="shopper",
                archetype="form",
                purpose="Review",
                req_refs=["FR-001"],
            )
        ],
        flows=[FlowEdge(src="checkout_form", dst="checkout_form", label="Z" * 50)],
        row_classifications=[RowClassification(req_id="FR-001", disposition="ui", reason="Shown")],
    )
    rep_plan = lint_screen_plan(plan)
    assert not rep_plan.ok
    assert {"plan.title", "plan.flows[0].label"} <= {e.path for e in rep_plan.errors if e.code == "text_too_long"}


def test_dangling_slot_element_not_dropped_and_names_missing_ids() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].slots["actions"].extend(["ghost_btn_a", "ghost_btn_b"])
    report = lint_prototype(proto)
    assert not report.ok
    dangling = [e for e in report.errors if e.code == "dangling_slot_element"]
    assert len(dangling) == 2
    assert any("ghost_btn_a" in e.message for e in dangling)
    assert any("ghost_btn_b" in e.message for e in dangling)
    assert "ghost_btn_a" not in proto.screens[0].elements


def test_script_language_lint_rejects_unexpected_scripts_and_allows_session_script() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].elements["chk_hdr"].props["text"] = "Review its重试 queue"
    proto.flows[0].label = "dual控制"
    rep_en = lint_prototype(proto, language="en")
    assert not rep_en.ok
    bad_paths = {e.path for e in rep_en.errors if e.code == "unexpected_script_character"}
    assert "screens.checkout_form.elements.chk_hdr.props.text" in bad_paths
    assert "flows[0].label" in bad_paths

    # Cyrillic inside Spanish fails
    proto_cyr = load_golden_prototype("order_checkout_01")
    proto_cyr.screens[0].elements["chk_hdr"].props["text"] = "Pago Проверка"
    rep_es_bad = lint_prototype(proto_cyr, language="es")
    assert any(e.code == "unexpected_script_character" for e in rep_es_bad.errors)

    # Spanish diacritics and punctuation pass cleanly for language="es"
    proto_es = load_golden_prototype("order_checkout_01")
    proto_es.screens[0].elements["chk_hdr"].props["text"] = "Solicitación de autorización — ¿continuar? ¡Sí!"
    proto_es.screens[0].elements["chk_auth_note"].props["text"] = (
        "Nota técnica: verificación síncrona simulada (año 2026)."
    )
    rep_es_ok = lint_prototype(proto_es, language="es")
    assert rep_es_ok.ok, rep_es_ok.errors


def test_empty_screen_slots_is_blocking_lint_error() -> None:
    # Case 1: elements exist on screen, but slots map has empty lists
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].slots = {"header": [], "main": [], "actions": []}
    before_count = len(proto.screens[0].elements)
    rep = lint_prototype(proto)
    assert not rep.ok
    assert any(e.code == "empty_screen_slots" and e.path == "screens.checkout_form.slots" for e in rep.errors)
    assert len(proto.screens[0].elements) == before_count

    # Case 2: zero elements and slots={}
    proto2 = load_golden_prototype("order_checkout_01")
    proto2.screens[0].slots = {}
    proto2.screens[0].elements = {}
    rep2 = lint_prototype(proto2)
    assert not rep2.ok
    assert any(e.code == "empty_screen_slots" and "checkout_form" in e.message for e in rep2.errors)
    assert proto2.screens[0].elements == {}


def test_source_kind_canonical_hash_compatibility_and_wire_roundtrip() -> None:
    from ba_agent.prototype_renderer import build_gallery_prototype

    gallery = build_gallery_prototype()
    assert gallery.source_kind == "spec"
    assert '"source_kind"' not in canonical_prototype_json(gallery)
    assert prototype_ir_sha256(gallery) == "40ca151c6ac576eaa0c4edb467cf98b8b88ab546391685a4f47514a9da3b870d"

    brief_proto = gallery.model_copy(update={"source_kind": "idea_brief"})
    assert '"source_kind":"idea_brief"' in canonical_prototype_json(brief_proto)
    assert prototype_ir_sha256(brief_proto) != prototype_ir_sha256(gallery)

    # Use a golden prototype with normalised default props for strict wire round-trip SHA parity.
    golden_brief = load_golden_prototype("order_checkout_01").model_copy(update={"source_kind": "idea_brief"})
    wire = prototype_to_wire(golden_brief)
    assert wire.source_kind == "idea_brief"
    reloaded = wire_to_prototype(wire)
    assert reloaded.source_kind == "idea_brief"
    assert prototype_ir_sha256(reloaded) == prototype_ir_sha256(golden_brief)

    assert BRIEF_CLAIM_ID_RE.pattern == CID_PATTERN


def test_idea_brief_claim_id_lint_coverage_and_dangling_checks() -> None:
    brief_rows = [
        {"id": "c1", "kind": "problem", "text": "Manual intake delays triage"},
        {"id": "c2", "kind": "scope_in", "text": "Submission form"},
        {"id": "c3", "kind": "risks", "text": "Background reminder cadence"},
        {"id": "c4", "kind": "desired_outcome", "text": "Faster queue visibility"},
    ]
    plan = ScreenPlan(
        title="Concept Plan",
        actors=["broker"],
        start_screen="submit_claim",
        screens=[
            ScreenPlanItem(
                id="submit_claim",
                title="Submit Claim",
                actor="broker",
                archetype="form",
                purpose="Capture intake",
                req_refs=["c1", "c2"],
            )
        ],
        row_classifications=[
            RowClassification(req_id="c1", disposition="ui", reason="Shown on form"),
            RowClassification(req_id="c2", disposition="ui", reason="Form fields"),
            RowClassification(req_id="c3", disposition="non-ui", reason="Background rule"),
            RowClassification(req_id="c4", disposition="ui", reason="Dashboard later"),
        ],
    )
    plan_rep = lint_screen_plan(plan, known_spec_rows=brief_rows, source_kind="idea_brief")
    assert plan_rep.ok, plan_rep.errors
    assert not any(w.code == "non_standard_req_ref" for w in plan_rep.warnings)

    proto = Prototype(
        prototype_id="concept-01",
        title="Concept",
        source_kind="idea_brief",
        actors=["broker"],
        start_screen="submit_claim",
        screens=[
            Screen(
                id="submit_claim",
                title="Submit Claim",
                actor="broker",
                archetype="form",
                states=["default", "empty"],
                req_refs=["c1"],
                slots={"header": ["hdr"], "main": ["fld"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Submit"}, req_refs=["c1"]),
                    "fld": Element(type="field", props={"kind": "text", "label": "Title"}, req_refs=["c2"]),
                },
            )
        ],
        row_classifications=plan.row_classifications,
    )
    rep = lint_prototype(proto, known_spec_rows=brief_rows)
    assert rep.ok, rep.errors
    assert not any(w.code == "non_standard_req_ref" for w in rep.warnings)

    cov = compute_prototype_coverage(proto, brief_rows)
    by_id = {r.req_id: r for r in cov.rows}
    assert by_id["c1"].status == "shown"
    assert by_id["c2"].status == "shown"
    assert by_id["c3"].status == "non-ui"
    assert by_id["c3"].reason == "Background rule"
    assert by_id["c4"].status == "gap"
    assert cov.supporting_refs == []
    assert cov.prose_context_ids == []
    assert cov.dangling_refs == []

    # Unknown claim IDs and spec IDs or scope_out IDs (omitted from known_spec_rows) fail lint & coverage
    bad_proto = proto.model_copy(deep=True)
    bad_proto.screens[0].elements["fld"].req_refs.extend(["c99", "FR-001"])
    bad_proto.row_classifications.append(RowClassification(req_id="c88", disposition="non-ui", reason="Hallucinated"))
    bad_rep = lint_prototype(bad_proto, known_spec_rows=brief_rows)
    assert not bad_rep.ok
    dangling_errs = [e for e in bad_rep.errors if e.code == "dangling_req_ref"]
    assert any("c99" in e.message for e in dangling_errs)
    assert any("FR-001" in e.message for e in dangling_errs)
    assert any("c88" in e.message for e in dangling_errs)
    bad_cov = compute_prototype_coverage(bad_proto, brief_rows)
    assert set(bad_cov.dangling_refs) >= {"FR-001", "c88", "c99"}

    # All-non-ui degeneracy guard
    all_non_ui_plan = plan.model_copy(
        update={
            "screens": [plan.screens[0].model_copy(update={"req_refs": []})],
            "row_classifications": [
                RowClassification(req_id=r["id"], disposition="non-ui", reason="Skipped") for r in brief_rows
            ],
        }
    )
    deg_rep = lint_screen_plan(all_non_ui_plan, known_spec_rows=brief_rows, source_kind="idea_brief")
    assert any(e.code == "all_claims_non_ui" for e in deg_rep.errors)


def test_unconfirmed_brief_claims_require_note_or_badge_disclosure() -> None:
    brief_rows = [
        {"id": "c1", "kind": "problem", "text": "Confirmed problem"},
        {"id": "c2", "kind": "assumptions", "text": "Inferred SSO assumption"},
    ]
    base_proto = Prototype(
        prototype_id="concept-disc",
        title="Concept Disclosure",
        source_kind="idea_brief",
        actors=["broker"],
        start_screen="home",
        screens=[
            Screen(
                id="home",
                title="Home",
                actor="broker",
                archetype="blank",
                slots={"header": ["hdr"], "main": ["btn"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Home"}, req_refs=["c1"]),
                    "btn": Element(type="button", props={"label": "Continue"}, req_refs=["c2"]),
                },
            )
        ],
    )
    rep_fail = lint_prototype(base_proto, known_spec_rows=brief_rows, unconfirmed_ids=["c2"])
    assert not rep_fail.ok
    assert any(e.code == "unconfirmed_claim_missing_disclosure" and "c2" in e.message for e in rep_fail.errors)

    # Adding a note citing c2 passes
    proto_note = base_proto.model_copy(deep=True)
    proto_note.screens[0].elements["disc"] = Element(
        type="note", props={"text": "Assumption — confirm SSO"}, req_refs=["c2"]
    )
    proto_note.screens[0].slots["main"].append("disc")
    rep_note = lint_prototype(proto_note, known_spec_rows=brief_rows, unconfirmed_ids=["c2"])
    assert rep_note.ok, rep_note.errors

    # Adding a badge citing c2 also passes
    proto_badge = base_proto.model_copy(deep=True)
    proto_badge.screens[0].elements["bdg"] = Element(
        type="badge", props={"label": "Assumption", "variant": "warning"}, req_refs=["c2"]
    )
    proto_badge.screens[0].slots["header"].append("bdg")
    rep_badge = lint_prototype(proto_badge, known_spec_rows=brief_rows, unconfirmed_ids=["c2"])
    assert rep_badge.ok, rep_badge.errors
