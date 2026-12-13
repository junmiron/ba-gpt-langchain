"""Tests for the ordered diagram renderer chain, shared SVG acceptance, normalisation, and provenance."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from ba_agent.artifacts.qa import audit_pdf
from ba_agent.config import DiagramConfig, load_config
from ba_agent.diagram_renderers import (
    MmdcRenderer,
    RemoteRenderer,
    build_renderer_chain,
    render_with_chain,
)
from ba_agent.export import write_deliverables
from ba_agent.mermaid_utils import mermaid_cli, render_svg_local
from ba_agent.roles.diagram import render_diagram
from ba_agent.schemas import SessionState
from ba_agent.svg_checks import (
    accept_svg,
    check_native_text_labels,
    check_no_external_refs,
    check_no_foreign_object,
    check_usable_geometry,
    check_well_formed_xml,
    normalise_svg,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "diagrams"
GOLDEN_DIR = Path(__file__).resolve().parent.parent / ".scratch" / "changes" / "diagram-ir" / "p1-golden"

VALID_MERMAID = "flowchart TD\n  A[Submit order] --> B[Approve]"
GOOD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 120" width="240" height="120">'
    '<defs><marker id="arrow"><path d="M0,0 L4,2 L0,4 z"/></marker></defs>'
    '<rect id="node1" x="10" y="10" width="80" height="30"/>'
    '<path d="M90,25 L140,25" marker-end="url(#arrow)"/>'
    '<text x="20" y="30">Submit order</text></svg>'
)
FOREIGN_OBJECT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 120" width="240" height="120">'
    "<foreignObject width='100' height='30'><div>Submit order</div></foreignObject></svg>"
)


# ---------------------------------------------------------------------------
# 6.8 Adversarial & positive tests for every shared predicate in svg_checks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_xml",
    [
        "",
        "   ",
        "not xml",
        "<svg><unclosed>",
        "<html><body>not svg</body></html>",
        '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><svg>&xxe;</svg>',
        '<!ENTITY foo "bar"><svg/>',
    ],
)
def test_well_formed_xml_rejects_adversarial_inputs(bad_xml: str):
    assert check_well_formed_xml(bad_xml) is not None


def test_well_formed_xml_accepts_valid_and_public_doctype_svg():
    assert check_well_formed_xml(GOOD_SVG) is None
    with_doctype = (
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
        '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
        + GOOD_SVG
    )
    assert check_well_formed_xml(with_doctype) is None


@pytest.mark.parametrize(
    "bad_geo",
    [
        "<svg><text>no box</text></svg>",
        '<svg width="100%" style="max-width: 120px"><text>pct</text></svg>',
        '<svg viewBox="0 0 0 100"><text>zero w</text></svg>',
        '<svg viewBox="0 0 100 -5"><text>neg h</text></svg>',
        '<svg viewBox="0 0 a b"><text>nan</text></svg>',
        '<svg width="0" height="50"><text>zero</text></svg>',
    ],
)
def test_usable_geometry_rejects_adversarial_inputs(bad_geo: str):
    assert check_usable_geometry(bad_geo) is not None


def test_usable_geometry_accepts_viewbox_and_numeric_dimensions():
    assert check_usable_geometry('<svg viewBox="-50 -10 884 623"><text>ok</text></svg>') is None
    assert check_usable_geometry('<svg width="240" height="120"><text>ok</text></svg>') is None


def test_no_foreign_object_predicate():
    assert check_no_foreign_object(FOREIGN_OBJECT_SVG) is not None
    assert check_no_foreign_object("<svg><FOREIGNOBJECT/></svg>") is not None
    assert check_no_foreign_object(GOOD_SVG) is None


def test_native_text_labels_predicate():
    no_text = '<svg viewBox="0 0 100 50"><rect x="0" y="0" width="50" height="20"/></svg>'
    assert check_native_text_labels(no_text, expect_labels=True) is not None
    assert check_native_text_labels(no_text, expect_labels=False) is None
    assert check_native_text_labels(GOOD_SVG, expect_labels=True) is None


@pytest.mark.parametrize(
    "hostile",
    [
        '<svg viewBox="0 0 10 10"><script>alert(1)</script><text>x</text></svg>',
        '<svg viewBox="0 0 10 10" onload="alert(1)"><text>x</text></svg>',
        '<svg viewBox="0 0 10 10"><a href="javascript:alert(1)"><text>x</text></a></svg>',
        '<svg viewBox="0 0 10 10"><image href="https://evil.example/a.png"/><text>x</text></svg>',
        '<svg viewBox="0 0 10 10"><use xlink:href="https://evil.example/a.svg#x"/><text>x</text></svg>',
        '<svg viewBox="0 0 10 10"><rect style="fill:url(https://evil.example/g)"/><text>x</text></svg>',
        '<svg viewBox="0 0 10 10"><style>@import "https://evil.example/s.css";</style><text>x</text></svg>',
    ],
)
def test_no_external_refs_rejects_adversarial_inputs(hostile: str):
    assert check_no_external_refs(hostile) is not None


def test_no_external_refs_allows_fragment_refs_and_xmlns():
    assert check_no_external_refs(GOOD_SVG) is None
    fragment = (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10">'
        '<defs><path id="p" d="M0,0 L5,5"/></defs><use xlink:href="#p"/><text>ok</text></svg>'
    )
    assert check_no_external_refs(fragment) is None


def test_accept_svg_reports_all_violated_predicates():
    verdict = accept_svg(FOREIGN_OBJECT_SVG, kind="mermaid", source=VALID_MERMAID)
    assert not verdict.ok
    assert any("foreign_object" in r for r in verdict.reasons)
    assert any("missing_text_labels" in r for r in verdict.reasons)


# ---------------------------------------------------------------------------
# 6.2 - 6.4 Ordered chain & fall-through tests
# ---------------------------------------------------------------------------


class _FakeRenderer:
    def __init__(self, name: str, *, result_svg: str | None = None, exc: Exception | None = None, ver: str = "1.0"):
        self.name = name
        self.kinds = frozenset({"mermaid"})
        self._result_svg = result_svg
        self._exc = exc
        self._ver = ver
        self.last_error: str | None = "no svg returned" if result_svg is None else None
        self.calls = 0

    def version(self) -> str:
        return self._ver

    async def render(self, kind: str, source: str, *, diagram_id: str, language: str = "en"):
        self.calls += 1
        if self._exc is not None:
            raise self._exc
        if self._result_svg is None:
            return None
        from ba_agent.diagram_renderers import RenderResult

        return RenderResult(svg=self._result_svg, renderer=self.name, renderer_version=self._ver)


async def test_remote_foreign_object_rejected_and_mmdc_wins():
    remote = _FakeRenderer("remote", result_svg=FOREIGN_OBJECT_SVG, ver="0.25.0")
    local = _FakeRenderer("mmdc", result_svg=GOOD_SVG, ver="12.2.0")
    outcome = await render_with_chain(
        "mermaid",
        VALID_MERMAID,
        diagram_id="ba-diagram-1",
        chain={"mermaid": [remote, local]},
    )
    assert outcome.result is not None
    assert outcome.result.renderer == "mmdc"
    assert outcome.result.renderer_version == "12.2.0"
    assert len(outcome.attempts) == 2
    assert outcome.attempts[0].renderer == "remote"
    assert outcome.attempts[0].outcome == "rejected"
    assert any("foreign_object" in r for r in outcome.attempts[0].reasons)
    assert outcome.attempts[1].outcome == "accepted"


@pytest.mark.parametrize(
    "remote_renderer",
    [
        _FakeRenderer("remote", result_svg=None),
        _FakeRenderer("remote", exc=httpx.TimeoutException("timed out")),
        _FakeRenderer("remote", exc=RuntimeError("connection reset")),
    ],
)
async def test_remote_missing_timeout_or_raising_falls_through_to_mmdc(remote_renderer):
    local = _FakeRenderer("mmdc", result_svg=GOOD_SVG, ver="12.2.0")
    outcome = await render_with_chain(
        "mermaid",
        VALID_MERMAID,
        diagram_id="ba-diagram-1",
        chain={"mermaid": [remote_renderer, local]},
    )
    assert outcome.result is not None
    assert outcome.result.renderer == "mmdc"
    assert outcome.attempts[0].outcome in {"no_result", "error"}
    assert outcome.attempts[1].outcome == "accepted"


async def test_remote_accepted_does_not_invoke_mmdc():
    remote = _FakeRenderer("remote", result_svg=GOOD_SVG, ver="0.25.0")
    local = _FakeRenderer("mmdc", result_svg=GOOD_SVG, ver="12.2.0")
    outcome = await render_with_chain(
        "mermaid",
        VALID_MERMAID,
        diagram_id="ba-diagram-1",
        chain={"mermaid": [remote, local]},
    )
    assert outcome.result is not None and outcome.result.renderer == "remote"
    assert remote.calls == 1 and local.calls == 0


async def test_all_producers_failing_matches_today_no_svg_path(services, tmp_path):
    services.config.diagram.validator_url = "https://kroki.example"
    services.config.diagram.local_renderer = False

    class _DownClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("down")

    state = SessionState(session_id="s-all-fail", title="Test")
    item = {"title": "Order Flow", "code": VALID_MERMAID}
    # Stub httpx at module usage time
    orig_client = httpx.AsyncClient
    httpx.AsyncClient = _DownClient  # type: ignore[misc]
    try:
        rendered = await render_diagram(services, state, item, position=1)
    finally:
        httpx.AsyncClient = orig_client  # type: ignore[misc]

    assert rendered["svg"] == ""
    assert rendered["render_error"]
    assert rendered["provenance"]["renderer"] is None
    assert rendered["provenance"]["attempts"][0]["outcome"] == "no_result"

    qa = audit_pdf(tmp_path / "missing.pdf", "## 1. Scope\nFR-001", [rendered])
    assert not qa["ok"]
    assert qa["checks"]["diagram_render_failures"]


# ---------------------------------------------------------------------------
# 6.5 Producer-independent normalisation & idempotence
# ---------------------------------------------------------------------------


def test_normalise_svg_prefixes_colliding_ids_and_is_idempotent():
    remote_svg = (
        '<svg id="my-svg" width="100%" style="max-width: 120px" viewBox="0 0 240 120" '
        'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
        "<style>#my-svg .node{fill:#fff;} #node1{stroke:#000;}</style>"
        '<defs><marker id="arrow"><path d="M0,0 L4,2 L0,4 z"/></marker></defs>'
        '<g id="node1"><rect width="80" height="30"/><text x="10" y="20">Step</text></g>'
        '<path d="M80,15 L120,15" marker-end="url(#arrow)"/>'
        '<use xlink:href="#node1"/></svg>'
    )
    norm1 = normalise_svg(remote_svg, diagram_id="ba-diagram-1")
    norm2 = normalise_svg(remote_svg, diagram_id="ba-diagram-2")

    assert 'id="ba-diagram-1"' in norm1 and 'id="ba-diagram-2"' in norm2
    assert 'id="ba-diagram-1-node1"' in norm1 and 'id="ba-diagram-2-node1"' in norm2
    assert "url(#ba-diagram-1-arrow)" in norm1 and "url(#ba-diagram-2-arrow)" in norm2
    assert 'xlink:href="#ba-diagram-1-node1"' in norm1
    assert "#ba-diagram-1 .node" in norm1 and "#ba-diagram-1-node1{stroke:#000;}" in norm1
    assert 'width="240.0" height="120.0"' in norm1
    assert "max-width" not in norm1

    import re

    ids1 = set(re.findall(r'\bid="([^"]+)"', norm1))
    ids2 = set(re.findall(r'\bid="([^"]+)"', norm2))
    assert not (ids1 & ids2), f"colliding ids between inlined diagrams: {ids1 & ids2}"
    # Idempotent on second pass
    assert normalise_svg(norm1, diagram_id="ba-diagram-1") == norm1


def test_normalise_svg_is_byte_identical_on_already_normalised_fixtures():
    for svg_path in sorted(FIXTURES.glob("*.svg")):
        raw = svg_path.read_text(encoding="utf-8")
        # Extract the fixture's existing root id
        import re

        root_id = re.search(r'<svg[^>]*\bid="([^"]+)"', raw).group(1)  # type: ignore[union-attr]
        once = normalise_svg(raw, diagram_id=root_id)
        twice = normalise_svg(once, diagram_id=root_id)
        assert once == twice
        if 'width="100%"' not in raw:
            assert once == raw


# ---------------------------------------------------------------------------
# 6.1 Golden test against mmdc (and pre-change golden captures if present)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not mermaid_cli(), reason="mermaid-cli not installed")
async def test_default_chain_produces_byte_identical_svgs_to_golden(tmp_path):
    chain = build_renderer_chain(DiagramConfig(local_renderer=True, validator_url=None), working_dir=tmp_path)
    golden_manifest = (
        json.loads((GOLDEN_DIR / "manifest.json").read_text(encoding="utf-8"))
        if (GOLDEN_DIR / "manifest.json").is_file()
        else {}
    )
    for idx, mmd_path in enumerate(sorted(FIXTURES.glob("*.mmd")), start=1):
        code = mmd_path.read_text(encoding="utf-8")
        diagram_id = f"ba-diagram-{idx}"
        outcome = await render_with_chain("mermaid", code, diagram_id=diagram_id, chain=chain)
        if outcome.result is None and outcome.error and "2147483651" in outcome.error:
            pytest.skip("mmdc headless browser launch blocked by OS sandbox")
        assert outcome.result is not None, outcome.error
        assert outcome.result.renderer == "mmdc"

        direct_svg, _, direct_err = render_svg_local(code, tmp_path / f"direct_{idx}", svg_id=diagram_id)
        assert direct_svg and not direct_err
        assert outcome.result.svg == direct_svg

        if mmd_path.name in golden_manifest:
            expected_svg = (GOLDEN_DIR / f"{mmd_path.stem}.svg").read_text(encoding="utf-8")
            assert outcome.result.svg == expected_svg
            assert (
                hashlib.sha256(outcome.result.svg.encode("utf-8")).hexdigest()
                == golden_manifest[mmd_path.name]["sha256_run1"]
            )


# ---------------------------------------------------------------------------
# 6.6 Provenance in QA report and manifest (+ older bundle compatibility)
# ---------------------------------------------------------------------------


async def test_provenance_recorded_in_qa_and_manifest_and_older_bundles_remain_valid(services, monkeypatch, tmp_path):
    response_bad = httpx.Response(200, text=FOREIGN_OBJECT_SVG)

    class _RemoteBadClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

        async def post(self, *_args, **_kwargs):
            return response_bad

    monkeypatch.setattr(httpx, "AsyncClient", _RemoteBadClient)
    monkeypatch.setattr(
        "ba_agent.mermaid_utils.render_svg_local",
        lambda code, wd, **kw: (GOOD_SVG, None, None),
    )
    monkeypatch.setattr("ba_agent.mermaid_utils.mermaid_cli", lambda: None)

    services.config.diagram.validator_url = "https://kroki.example"
    services.config.diagram.local_renderer = True
    state = SessionState(session_id="s-prov", title="Order System", brief="b")
    item = await render_diagram(services, state, {"title": "Order Flow", "code": VALID_MERMAID}, position=1)
    assert item["code_sha256"] == hashlib.sha256(item["code"].encode("utf-8")).hexdigest()
    assert item["provenance"]["renderer"] == "mmdc"
    assert item["provenance"]["renderer_version"] == "unknown"
    assert item["provenance"]["attempts"][0]["renderer"] == "remote"
    assert item["provenance"]["attempts"][0]["outcome"] == "rejected"

    state.diagrams = [item]
    state.spec_markdown = "# Order System\n\n## 1. Scope\nFR-001 submit\n"
    written = write_deliverables(services, state)
    by_name = {w.name: Path(w.path) for w in written}
    qa_json = json.loads((by_name["metadata.json"].parent / "pdf_qa.json").read_text(encoding="utf-8"))
    meta_json = json.loads(by_name["metadata.json"].read_text(encoding="utf-8"))

    assert qa_json["checks"]["diagram_provenance"][0]["renderer"] == "mmdc"
    assert qa_json["checks"]["diagram_provenance"][0]["attempts"][0]["outcome"] == "rejected"
    assert meta_json["diagram_provenance"] == qa_json["checks"]["diagram_provenance"]

    # Older bundle dict without provenance remains valid in audit_pdf
    legacy_diagram = {"title": "Legacy", "code": VALID_MERMAID, "svg": GOOD_SVG}
    legacy_qa = audit_pdf(by_name["functional_specification.pdf"], state.spec_markdown, [legacy_diagram])
    assert legacy_qa["checks"]["diagram_provenance"][0]["renderer"] is None
    assert legacy_qa["checks"]["diagram_provenance"][0]["renderer_version"] == "unknown"


# ---------------------------------------------------------------------------
# 6.7 Config compatibility: BA_KROKI_URL and validator_url
# ---------------------------------------------------------------------------


def test_config_compatibility_maps_ba_kroki_url_and_validator_url(monkeypatch, tmp_path):
    default_chain = build_renderer_chain(DiagramConfig(), working_dir=tmp_path)
    assert [r.name for r in default_chain["mermaid"]] == ["mmdc"]

    monkeypatch.setenv("BA_KROKI_URL", "https://kroki.local")
    cfg = load_config()
    assert cfg.diagram.validator_url == "https://kroki.local"
    remote_chain = build_renderer_chain(cfg.diagram, working_dir=tmp_path)
    assert [r.name for r in remote_chain["mermaid"]] == ["remote", "mmdc"]
    assert isinstance(remote_chain["mermaid"][0], RemoteRenderer)
    assert isinstance(remote_chain["mermaid"][1], MmdcRenderer)
