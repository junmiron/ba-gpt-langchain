"""Tests for Prototype renderer, vendored daisyUI 5.8.3 verification, gallery, QA gates, and FastAPI serving."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

import httpx
import pytest
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from prototype_irs import GOLDEN_PROTOTYPE_CASES, load_golden_prototype

from ba_agent.config import AppConfig, PrototypeConfig
from ba_agent.prototype_ir import (
    Action,
    Dataset,
    Element,
    FlowEdge,
    Prototype,
    PrototypeCoverageReport,
    RowClassification,
    Screen,
    lint_prototype,
)
from ba_agent.prototype_qa import (
    SIZE_FAIL_BYTES,
    SIZE_WARN_BYTES,
    _run_chromium_helper,
    qa_chromium,
    qa_determinism,
    qa_gallery_stability,
    qa_html_structure,
    qa_size_budget,
    run_prototype_qa,
)
from ba_agent.prototype_renderer import (
    DAISYUI_LICENSE,
    DAISYUI_VERSION,
    UI_STRINGS,
    VENDOR_DAISYUI_DIR,
    build_gallery_prototype,
    get_ui_strings,
    render_gallery,
    render_prototype,
    verify_vendored_daisyui,
)
from ba_agent.server.app import DELIVERABLE_CSP, create_app


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_vendored_daisyui_manifest_and_tamper_detection(tmp_path: Path) -> None:
    ok, errs = verify_vendored_daisyui()
    assert ok, f"Vendored daisyUI verification failed: {errs}"

    script_path = Path(__file__).resolve().parents[1] / "scripts" / "vendor_daisyui.py"
    proc = subprocess.run(
        [sys.executable, str(script_path), "--verify"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert f"daisyui@{DAISYUI_VERSION} ({DAISYUI_LICENSE})" in proc.stdout

    # CRLF checkout invariance: Windows git checkouts with core.autocrlf=true must still verify cleanly
    crlf_copy = tmp_path / "crlf_vendor"
    shutil.copytree(VENDOR_DAISYUI_DIR, crlf_copy)
    for rel in ("LICENSE", "theme/light.css", "theme/wireframe.css"):
        p = crlf_copy / rel
        raw_lf = p.read_bytes().replace(b"\r\n", b"\n")
        p.write_bytes(raw_lf.replace(b"\n", b"\r\n"))
    ok_crlf, crlf_errs = verify_vendored_daisyui(crlf_copy)
    assert ok_crlf, f"CRLF-normalised verification failed: {crlf_errs}"

    # Adversarial tamper test: modify a CSS file in a copy and assert verification fails
    copied = tmp_path / "daisyui"
    shutil.copytree(VENDOR_DAISYUI_DIR, copied)
    target_css = copied / "components" / "button.css"
    target_css.write_text(target_css.read_text(encoding="utf-8") + "\n/* tampered */\n", encoding="utf-8")
    ok_bad, bad_errs = verify_vendored_daisyui(copied)
    assert not ok_bad
    assert any("components/button.css" in e for e in bad_errs)


@pytest.mark.parametrize("case_name", list(GOLDEN_PROTOTYPE_CASES))
def test_golden_render_determinism_structure_and_size_budget(case_name: str) -> None:
    proto = load_golden_prototype(case_name)
    html1, meta1 = render_prototype(proto)
    html2, meta2 = render_prototype(proto)
    assert html1 == html2
    assert meta1["html_sha256"] == meta2["html_sha256"]
    assert meta1["daisyui_version"] == DAISYUI_VERSION
    assert meta1["daisyui_license"] == DAISYUI_LICENSE
    assert meta1["unverified_browsers"] == ["firefox_interactions", "safari"]

    g1 = qa_html_structure(html1)
    assert g1.ok, g1.findings
    g5 = qa_determinism(proto)
    assert g5.ok, g5.detail
    g7 = qa_size_budget(html1)
    assert g7.status == "passed"
    assert meta1["raw_bytes"] < SIZE_WARN_BYTES


def test_gallery_passes_lint_and_renders_all_22_elements_and_7_archetypes() -> None:
    gal = build_gallery_prototype()
    report = lint_prototype(gal, known_spec_rows=[{"id": "FR-001", "text": "Gallery showcase"}])
    assert report.ok, f"Gallery IR lint errors: {report.errors}"

    html, meta = render_gallery()
    assert meta["raw_bytes"] < SIZE_WARN_BYTES
    assert qa_html_structure(html).ok

    # All 7 archetypes rendered distinctly
    for arch in ("list", "detail", "form", "dashboard", "wizard", "auth", "blank"):
        assert f"proto-arch-{arch}" in html
        assert f'id="scr-arch_{arch}"' in html

    # All 9 field kinds and key catalog structures present
    for cls_marker in (
        "textarea",
        "<select",
        'type="checkbox" class="checkbox"',
        'type="checkbox" class="toggle"',
        'type="radio"',
        'type="date"',
        'type="file"',
        "timeline-vertical",
        "table-zebra",
        "stats shadow",
        'class="steps"',
        'class="modal"',
        "<svg ",
    ):
        assert cls_marker in html, f"missing expected gallery markup: {cls_marker}"

    # Sticky overlay polish & left-aligned timeline CSS rules present
    assert ".proto-overlay-bar { position: sticky; top: 0;" in html
    assert ".timeline-vertical > li > .timeline-end { grid-column-start: 2; justify-self: stretch;" in html


def test_config_skin_and_language_table_fallback() -> None:
    proto = load_golden_prototype("order_checkout_01")
    cfg_plain = AppConfig(prototype=PrototypeConfig(skin="plain"))
    html_plain, meta_plain = render_prototype(proto, config=cfg_plain)
    assert 'data-theme="light"' in html_plain
    assert meta_plain["skin"] == "plain"

    html_es, meta_es = render_prototype(proto, lang="es-ES")
    assert '<html lang="es-ES" data-theme="wireframe">' in html_es
    assert UI_STRINGS["es"]["banner_prefix"] in html_es
    assert UI_STRINGS["es"]["export_button"] in html_es
    assert meta_es["lang"] == "es-ES"

    html_fr, meta_fr = render_prototype(proto, lang="fr")
    assert '<html lang="fr" data-theme="wireframe">' in html_fr
    assert get_ui_strings("fr")["banner_prefix"] == UI_STRINGS["en"]["banner_prefix"]
    assert UI_STRINGS["en"]["banner_prefix"] in html_fr
    assert meta_fr["lang"] == "fr"


def test_xss_payload_is_escaped_and_passes_gate1() -> None:
    proto = load_golden_prototype("ticket_triage_05")
    proto.screens[0].elements["auth_hdr"].props["text"] = "<script>window.__xss=1</script> \"bad\" & 'quotes'"
    html, _ = render_prototype(proto)
    assert "<script>window.__xss=1</script>" not in html
    assert "&lt;script&gt;window.__xss=1&lt;/script&gt;" in html
    assert qa_html_structure(html).ok


def test_adversarial_qa_gate1_and_gate7_rejections() -> None:
    valid_html, _ = render_prototype(load_golden_prototype("order_checkout_01"))

    bad_dup = valid_html.replace('id="proto-overlay-bar"', 'id="btn-export-json"')
    assert not qa_html_structure(bad_dup).ok

    bad_src = valid_html.replace("</body>", '<script src="https://cdn.example.com/evil.js"></script></body>')
    assert not qa_html_structure(bad_src).ok

    bad_http = valid_html.replace("</body>", '<a href="http://evil.invalid/phish">x</a></body>')
    assert not qa_html_structure(bad_http).ok

    bad_js_url = valid_html.replace("</body>", '<a href="javascript:alert(1)">x</a></body>')
    assert not qa_html_structure(bad_js_url).ok

    bad_eval = valid_html.replace("window.__protoApi", 'eval("1"); window.__protoApi')
    assert not qa_html_structure(bad_eval).ok

    no_csp = valid_html.replace('<meta http-equiv="Content-Security-Policy"', '<meta name="noop"')
    assert not qa_html_structure(no_csp).ok

    warn_size = qa_size_budget("a" * (SIZE_WARN_BYTES + 10))
    assert warn_size.ok and warn_size.status == "warn"

    fail_size = qa_size_budget("a" * (SIZE_FAIL_BYTES + 10))
    assert not fail_size.ok and fail_size.status == "failed"


@pytest.mark.parametrize("case_name", list(GOLDEN_PROTOTYPE_CASES))
def test_chromium_runtime_qa_on_golden_prototypes(case_name: str, tmp_path: Path) -> None:
    proto = load_golden_prototype(case_name)
    html_path = tmp_path / f"{case_name}.html"
    _html, meta, report = run_prototype_qa(proto, html_path=html_path, screenshots_dir=tmp_path / "shots")
    assert report.ok, f"QA failed: {report.gates}"
    assert meta["raw_bytes"] < SIZE_WARN_BYTES

    chrom = next(g for g in report.gates if g.name == "chromium_runtime")
    if chrom.status == "skipped":
        pytest.skip(chrom.detail)
    assert chrom.status == "passed"
    assert report.chrome_version
    assert report.unverified_browsers == ["firefox_interactions", "safari"]


def test_chromium_gallery_stability_and_sticky_overlay(tmp_path: Path) -> None:
    gate, info = qa_gallery_stability(work_dir=tmp_path, run_chromium=True)
    assert gate.ok, gate.detail
    if isinstance(info.get("chromium"), dict) and info["chromium"].get("skipped"):
        pytest.skip(str(info["chromium"].get("reason")))
    assert info["chromium"]["overlayCheck"]["overlayPosition"] == "sticky"
    assert info["chromium"]["galleryStable"] is True


def test_fastapi_artifacts_route_preserves_csp_and_inline_svgs(config, tmp_path: Path) -> None:
    proto = load_golden_prototype("invoice_approval_02")
    html, meta = render_prototype(proto)
    sid = "sess-proto-test"
    out_dir = config.out_dir(sid)
    (out_dir / "prototype.html").write_text(html, encoding="utf-8")

    app = create_app(config)
    port = _free_port()
    uv_cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(uv_cfg)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}/api/artifacts/{sid}/prototype.html"
    try:
        for _ in range(40):
            try:
                r = httpx.get(url, timeout=2.0)
                if r.status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.05)
        else:
            pytest.fail("uvicorn server did not become ready in time")

        assert r.status_code == 200
        assert r.headers.get("content-security-policy") == DELIVERABLE_CSP
        assert "<svg" in r.text
        assert meta["ir_sha256"][:12] in r.text

        chrom_res = _run_chromium_helper({"serverUrl": url})
        if chrom_res.get("skipped"):
            pytest.skip(str(chrom_res.get("reason")))
        sr = chrom_res["serverRun"]
        assert sr["cspViolations"] == []
        assert sr["consoleErrors"] == []
        assert sr["pageErrors"] == []
        assert sr["externalReqs"] == []
        assert sr["serverProbe"]["flowSvgPresent"] is True
        assert sr["serverProbe"]["flowTexts"] >= 5
        assert sr["serverProbe"]["openedModal"] is True
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
        # Ensure we don't hold Elements unused lint warning
        assert Element(type="text", props={"text": "ok"}).type == "text"


def test_inlined_css_carries_mit_license_and_package_data_ships_assets() -> None:
    proto = load_golden_prototype("order_checkout_01")
    html, _ = render_prototype(proto)
    assert f"daisyUI {DAISYUI_VERSION} ({DAISYUI_LICENSE})" in html
    assert "MIT License" in html
    assert "Copyright (c) 2020 Pouya Saadeghi" in html

    # Verify pyproject.toml [tool.setuptools.package-data] globs match every vendored asset and Chromium helper.
    repo_root = Path(__file__).resolve().parents[1]
    pkg_dir = repo_root / "src" / "ba_agent"
    pyproject = tomllib.loads((repo_root / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = pyproject["tool"]["setuptools"]["package-data"]["ba_agent"]
    matched: set[str] = set()
    for pat in patterns:
        for hit in pkg_dir.glob(pat):
            if hit.is_file():
                matched.add(hit.relative_to(pkg_dir).as_posix())

    manifest_data = json.loads((VENDOR_DAISYUI_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert "prototype_qa_chromium.mjs" in matched
    assert "prototype_vendor/daisyui/manifest.json" in matched
    for rel in manifest_data["files"]:
        assert f"prototype_vendor/daisyui/{rel}" in matched, f"missing from package-data globs: {rel}"


def test_cross_screen_shared_element_ids_render_unique_dom_ids() -> None:
    def _make_screen(sid: str, nxt: str) -> Screen:
        return Screen(
            id=sid,
            title=f"Screen {sid}",
            actor="reviewer",
            archetype="blank",
            slots={
                "header": ["hdr"],
                "main": ["shared_note", "shared_radio", "shared_modal"],
                "actions": ["btn_open", "btn_go"],
            },
            elements={
                "hdr": Element(type="heading", props={"text": sid}),
                "shared_note": Element(type="note", props={"text": f"Note on {sid}"}),
                "shared_radio": Element(type="field", props={"kind": "radio", "label": "Mode", "options": ["A", "B"]}),
                "shared_modal": Element(type="modal", props={"title": f"Modal {sid}"}, children=["btn_close"]),
                "btn_close": Element(
                    type="button",
                    props={"label": "Close"},
                    on={"click": Action(kind="close_modal", target="shared_modal")},
                ),
                "btn_open": Element(
                    type="button",
                    props={"label": "Open"},
                    on={"click": Action(kind="open_modal", target="shared_modal")},
                ),
                "btn_go": Element(
                    type="button", props={"label": "Next"}, on={"click": Action(kind="goto", target=nxt)}
                ),
            },
        )

    proto = Prototype(
        prototype_id="shared-ids-test",
        title="Shared IDs Regression",
        actors=["reviewer"],
        start_screen="screen_a",
        screens=[_make_screen("screen_a", "screen_b"), _make_screen("screen_b", "screen_a")],
        flows=[
            FlowEdge(src="screen_a", dst="screen_b", label="Go"),
            FlowEdge(src="screen_b", dst="screen_a", label="Back"),
        ],
    )
    assert lint_prototype(proto).ok
    html, _ = render_prototype(proto)
    assert qa_html_structure(html).ok
    assert 'id="el-screen_a--shared_note"' in html
    assert 'id="el-screen_b--shared_note"' in html
    assert 'id="dlg-screen_a--shared_modal"' in html
    assert 'id="dlg-screen_b--shared_modal"' in html
    assert 'name="rad-screen_a--shared_radio"' in html
    assert 'name="rad-screen_b--shared_radio"' in html
    assert html.count('id="dlg-screen_a--shared_modal"') == 1


def test_stats_css_supports_responsive_wrapping() -> None:
    proto = load_golden_prototype("order_checkout_01")
    proto.screens[0].elements["kpi_bar"] = Element(
        type="stats",
        props={
            "items": [
                "First Long Telemetry Metric Label|12 ms",
                "Second Settlement Hold Metric|4",
                "Third Exception Queue Count|9",
                "Timed Out Settlements Pending Review|18",
            ]
        },
    )
    proto.screens[0].slots["main"].append("kpi_bar")
    html, _ = render_prototype(proto)
    assert (
        ".stats { display: grid; grid-auto-flow: row; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));"
        in html
    )
    assert "white-space: normal; overflow-wrap: break-word;" in html
    assert "Timed Out Settlements Pending Review" in html


def test_stats_four_items_wrap_without_geometry_overflow(tmp_path: Path) -> None:
    proto = Prototype(
        prototype_id="stats-wrap-test",
        title="Stats Wrap Geometry Verification",
        actors=["dispatcher"],
        start_screen="ops_summary",
        screens=[
            Screen(
                id="ops_summary",
                title="Outage Ops Summary",
                actor="dispatcher",
                archetype="dashboard",
                slots={"header": ["hdr"], "main": ["kpi_bar"], "side": ["side_card"], "actions": ["btn_ok"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Outage Ops Summary"}),
                    "kpi_bar": Element(
                        type="stats",
                        props={
                            "items": [
                                "Unacknowledged Critical Timeouts|7",
                                "Crew Dispatch Count|12",
                                "SCADA ACK Health|94%",
                                "Affected Customers|3480",
                            ]
                        },
                    ),
                    "side_card": Element(
                        type="card",
                        props={"title": "Telemetry Feed", "body": "Regional substation feed healthy."},
                    ),
                    "btn_ok": Element(type="button", props={"label": "Acknowledge"}),
                },
            )
        ],
    )
    assert lint_prototype(proto).ok
    html, _ = render_prototype(proto)
    out_html = tmp_path / "stats_wrap.html"
    out_html.write_text(html, encoding="utf-8")
    gate, res = qa_chromium(out_html)
    if res.get("skipped"):
        pytest.skip(str(res.get("reason")))
    assert res.get("geometryIssues") == [], f"Chromium geometry issues: {res.get('geometryIssues')}"
    assert gate.ok, f"Chromium QA failed: {gate.findings}"


def test_wide_table_in_scroll_wrapper_passes_geometry_qa(tmp_path: Path) -> None:
    proto = Prototype(
        prototype_id="wide-table-scroll-test",
        title="Wide Table Scroll Wrapper QA",
        actors=["adjuster"],
        start_screen="claims_queue",
        datasets={
            "claims_ds": Dataset(
                columns=[
                    "Claim ID",
                    "Policyholder Name",
                    "Coverage Determination",
                    "Clinical Provider Reference",
                    "Settlement Breakdown",
                    "Regulatory Hold Reason",
                    "Assigned Adjuster",
                    "Disbursement Status",
                ],
                rows=[
                    [
                        "CLM-10042",
                        "Elena Martinez",
                        "Comprehensive Inpatient Coverage",
                        "Memorial Regional Orthopedics",
                        "Approved USD 4820.00 Net",
                        "Secondary ICD-10 Documentation Review",
                        "J. Holloway",
                        "Pending Disbursement",
                    ],
                    [
                        "CLM-10043",
                        "Marcus Chen",
                        "Emergency Outpatient Diagnostics",
                        "Northside Imaging Specialists",
                        "Approved USD 1140.50 Net",
                        "Completed Clear",
                        "R. Alvarez",
                        "Scheduled Batch",
                    ],
                ],
            )
        },
        screens=[
            Screen(
                id="claims_queue",
                title="Claims Queue",
                actor="adjuster",
                archetype="dashboard",
                states=["default", "empty"],
                slots={"header": ["hdr"], "main": ["tbl"], "side": ["side_card"], "actions": ["btn_ok"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Claims Settlement Queue"}),
                    "tbl": Element(type="table", props={"dataset": "claims_ds", "caption": "Wide Claims Queue"}),
                    "side_card": Element(
                        type="card",
                        props={
                            "title": "Queue Policy",
                            "body": "Wide tables scroll horizontally inside their wrapper.",
                        },
                    ),
                    "btn_ok": Element(type="button", props={"label": "Approve Selected"}),
                },
            )
        ],
    )
    assert lint_prototype(proto).ok
    html, _ = render_prototype(proto)
    out_html = tmp_path / "wide_table.html"
    out_html.write_text(html, encoding="utf-8")
    gate, res = qa_chromium(out_html)
    if res.get("skipped"):
        pytest.skip(str(res.get("reason")))
    assert res.get("geometryIssues") == [], f"Chromium geometry issues: {res.get('geometryIssues')}"
    assert gate.ok, f"Chromium QA failed: {gate.findings}"


def test_broken_stats_without_row_wrap_fails_geometry_qa(tmp_path: Path) -> None:
    proto = Prototype(
        prototype_id="broken-stats-wrap-test",
        title="Broken Stats Wrap Geometry Verification",
        actors=["dispatcher"],
        start_screen="ops_summary",
        screens=[
            Screen(
                id="ops_summary",
                title="Outage Ops Summary",
                actor="dispatcher",
                archetype="dashboard",
                slots={"header": ["hdr"], "main": ["kpi_bar"], "side": ["side_card"], "actions": ["btn_ok"]},
                elements={
                    "hdr": Element(type="heading", props={"text": "Outage Ops Summary"}),
                    "kpi_bar": Element(
                        type="stats",
                        props={
                            "items": [
                                "Unacknowledged Critical Timeouts|7",
                                "Crew Dispatch Count|12",
                                "SCADA ACK Health|94%",
                                "Affected Customers|3480",
                            ]
                        },
                    ),
                    "side_card": Element(
                        type="card",
                        props={"title": "Telemetry Feed", "body": "Regional substation feed healthy."},
                    ),
                    "btn_ok": Element(type="button", props={"label": "Acknowledge"}),
                },
            )
        ],
    )
    assert lint_prototype(proto).ok
    html, _ = render_prototype(proto)
    target_css = (
        ".stats { display: grid; grid-auto-flow: row; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));"
    )
    assert target_css in html
    # Reproduce the exact pre-fix CSS defect (daisyUI grid-auto-flow: column overriding explicit 3-track repeat)
    broken_html = html.replace(
        target_css,
        ".stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));",
        1,
    )
    out_html = tmp_path / "broken_stats.html"
    out_html.write_text(broken_html, encoding="utf-8")
    gate, res = qa_chromium(out_html)
    if res.get("skipped"):
        pytest.skip(str(res.get("reason")))
    assert not gate.ok
    assert res.get("geometryIssues"), "Expected Chromium geometryIssues on deliberately broken .stats layout"


def test_coverage_note_always_visible_lists_non_ui_and_passes_chromium_qa(tmp_path: Path) -> None:
    proto = load_golden_prototype("order_checkout_01")
    non_ui_rows = [
        RowClassification(req_id="KPI-001", disposition="non-ui", reason="Backend P95 SLA telemetry metric."),
        RowClassification(req_id="FR-010", disposition="non-ui", reason="Nightly batch audit; <script>bad()</script>."),
        RowClassification(req_id="FR-011", disposition="non-ui", reason="Internal ops SLA rule with no UI."),
        RowClassification(
            req_id="US-009",
            disposition="noted",
            reason="Forced out of non-ui because US- rows must be ui or noted.",
            forced_noted=True,
        ),
    ]
    partial_cov = PrototypeCoverageReport(
        total_coverage_rows=18,
        shown_count=8,
        noted_count=2,
        non_ui_count=3,
        gap_count=5,
        ui_coverage_ratio=0.6667,
        non_ui_audit=non_ui_rows,
    )
    html1, meta1 = render_prototype(proto, coverage=partial_cov)
    html2, meta2 = render_prototype(proto, coverage=partial_cov)
    assert html1 == html2
    assert meta1["html_sha256"] == meta2["html_sha256"]
    assert 'id="proto-coverage-note"' in html1
    assert "Shows 10 of 18 requirements; 3 are not shown because they are not interface behaviour" in html1
    assert "covers 10 of 15 UI-relevant requirements" in html1
    assert meta1["coverage_summary_note"] == (
        "Shows 10 of 18 requirements; 3 are not shown because they are not interface behaviour"
    )
    assert meta1["partial_coverage_note"] is not None
    # Non-UI rows listed inside #proto-req-box with HTML escaping
    req_box_slice = html1.split('id="proto-req-box"', 1)[1].split("</section>", 1)[0]
    assert 'id="proto-non-ui-details"' in req_box_slice
    assert "KPI-001" in req_box_slice
    assert "Backend P95 SLA telemetry metric." in req_box_slice
    assert "&lt;script&gt;bad()&lt;/script&gt;" in req_box_slice
    assert "<script>bad()</script>" not in html1
    assert "US-009" not in req_box_slice

    # Full coverage (gap_count == 0) still shows the coverage summary and non-ui list, without partial warning
    full_cov = PrototypeCoverageReport(
        total_coverage_rows=13,
        shown_count=8,
        noted_count=2,
        non_ui_count=3,
        gap_count=0,
        ui_coverage_ratio=1.0,
        non_ui_audit=non_ui_rows,
    )
    html_full, meta_full = render_prototype(proto, coverage=full_cov)
    assert 'id="proto-coverage-note"' in html_full
    cov_banner_full = html_full.split('id="proto-coverage-note"', 1)[1].split("</div>", 1)[0]
    assert "Shows 10 of 13 requirements; 3 are not shown because they are not interface behaviour" in cov_banner_full
    assert "Partial coverage:" not in cov_banner_full
    assert meta_full["coverage_summary_note"] is not None
    assert meta_full["partial_coverage_note"] is None
    assert 'id="proto-non-ui-details"' in html_full
    assert "Not shown as interface behaviour (3)" in html_full

    # No coverage object omits the banner and panel details (standalone render backwards compatibility)
    html_none, meta_none = render_prototype(proto, coverage=None)
    assert 'id="proto-coverage-note"' not in html_none
    assert 'id="proto-non-ui-details"' not in html_none
    assert meta_none["coverage_summary_note"] is None
    assert meta_none["partial_coverage_note"] is None

    for label, rendered in (("partial", html1), ("full", html_full)):
        out_html = tmp_path / f"{label}_cov.html"
        out_html.write_text(rendered, encoding="utf-8")
        gate, res = qa_chromium(out_html)
        if res.get("skipped"):
            pytest.skip(str(res.get("reason")))
        assert res.get("geometryIssues") == [], f"{label} geometryIssues: {res.get('geometryIssues')}"
        assert gate.ok, f"{label} QA failed: {gate.findings}"


def test_overview_collapsed_uses_customer_readable_label_and_lists_screens(tmp_path: Path) -> None:
    actors = ["applicant", "reviewer", "manager", "auditor", "finance_ops"]
    screens = [
        Screen(
            id=f"scr_{i}",
            title=f"Workflow Screen Step {i} Overview",
            actor=actors[i % len(actors)],
            archetype="blank",
            slots={"main": [f"txt_{i}"], "actions": [f"btn_{i}"]} if i < 11 else {"main": [f"txt_{i}"]},
            elements={
                f"txt_{i}": Element(type="text", props={"text": f"Screen {i} body copy."}),
                **(
                    {
                        f"btn_{i}": Element(
                            type="button",
                            props={"label": "Next Screen"},
                            on={"click": Action(kind="goto", target=f"scr_{i + 1}")},
                        )
                    }
                    if i < 11
                    else {}
                ),
            },
            req_refs=["FR-001"],
        )
        for i in range(12)
    ]
    flows = [FlowEdge(src=f"scr_{i}", dst=f"scr_{i + 1}", label=f"Step {i}") for i in range(11)]
    proto = Prototype(
        prototype_id="overview-collapse-test",
        title="Overview Collapse Label Test",
        actors=actors,
        start_screen="scr_0",
        screens=screens,
        flows=flows,
    )
    html1, meta1 = render_prototype(proto)
    html2, meta2 = render_prototype(proto)
    assert html1 == html2
    assert meta1["html_sha256"] == meta2["html_sha256"]
    assert meta1["flow_ledger"], "Expected non-empty flow_ledger for oversized 5-actor flow"

    overview_slice = html1.split('id="scr-_overview"', 1)[1].split("</section>", 1)[0]
    assert "Collapsed " not in overview_slice
    assert "see ledger" not in overview_slice
    assert "bundled check" not in overview_slice
    assert 'id="proto-overview-collapsed"' in overview_slice
    assert 'id="proto-overview-collapsed-list"' in overview_slice

    collapsed_ids = [eid for entry in meta1["flow_ledger"] for eid in entry.get("ids", []) if eid.startswith("scr_")]
    assert collapsed_ids, f"Expected collapsed screen ids in flow_ledger: {meta1['flow_ledger']}"
    for csid in collapsed_ids:
        num = csid.split("_", 1)[1]
        assert f'data-target="{csid}"' in overview_slice
        assert f"Workflow Screen Step {num} Overview" in overview_slice
    if "collapsed_steps" in overview_slice:
        expected_more = "+1 more screen" if len(collapsed_ids) == 1 else f"+{len(collapsed_ids)} more screens"
        assert expected_more in overview_slice

    out_html = tmp_path / "overview_collapse.html"
    out_html.write_text(html1, encoding="utf-8")
    gate, res = qa_chromium(out_html)
    if res.get("skipped"):
        pytest.skip(str(res.get("reason")))
    assert res.get("geometryIssues") == [], res.get("geometryIssues")
    assert gate.ok, gate.findings


def test_concept_prototype_chrome_en_es_and_spec_byte_identity() -> None:
    import json
    import re

    from ba_agent.prototype_renderer import CONCEPT_UI_STRINGS, build_gallery_prototype

    # 1. Spec gallery remains byte-identical with no concept_* or source_kind in boot_json.
    # Use include_overview=False to pin the pure-Python HTML digest independently of Graphviz version
    # differences (Windows 16.1.3 vs Ubuntu CI 14.1.2).
    gallery = build_gallery_prototype()
    spec_html, spec_meta = render_prototype(gallery, include_overview=False)
    assert spec_meta["source_kind"] == "spec"
    assert spec_meta["html_sha256"] == "4fadbb175a25cd46c8b50214603a4e658accc1cb7fc648bc1c7b534d0c4d367a"
    m_spec = re.search(r'<script id="proto-meta" type="application/json">(.*?)</script>', spec_html, re.S)
    assert m_spec is not None
    spec_boot = json.loads(m_spec.group(1))
    assert "source_kind" not in spec_boot
    assert not any(k.startswith("concept_") for k in spec_boot["strings"])
    assert render_prototype(gallery)[1]["html_sha256"] == render_prototype(gallery)[1]["html_sha256"]

    # 2. Concept prototype renders EN and ES exploratory chrome
    concept = load_golden_prototype("order_checkout_01").model_copy(update={"source_kind": "idea_brief"})
    concept_cov = PrototypeCoverageReport(
        total_coverage_rows=4,
        shown_count=2,
        noted_count=1,
        non_ui_count=0,
        gap_count=1,
        ui_coverage_ratio=0.75,
    )
    en_html, en_meta = render_prototype(concept, lang="en", coverage=concept_cov)
    assert en_meta["source_kind"] == "idea_brief"
    assert CONCEPT_UI_STRINGS["en"]["banner_prefix"] in en_html
    assert "Brief claims for this screen:" in en_html
    assert "Shows 3 of 4 brief claims; 0 are not shown because they are not interface behaviour" in en_html
    assert "concept_prototype_coverage.json" in en_html
    assert "confirm edge-case handling during the requirements interview" in en_html

    es_html, es_meta = render_prototype(concept, lang="es", coverage=concept_cov)
    assert es_meta["source_kind"] == "idea_brief"
    assert CONCEPT_UI_STRINGS["es"]["banner_prefix"] in es_html
    assert "Afirmaciones del brief en esta pantalla:" in es_html
    assert "Muestra 3 de 4 afirmaciones del brief" in es_html
    assert "concept_prototype_coverage.json" in es_html
    assert "durante la entrevista de requisitos" in es_html
