"""Offline tests for on-demand prototype authoring, bounded fix loop, review grounding, CLI, and HTTP route."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from prototype_irs import ORDER_CHECKOUT_WIRE

from ba_agent import cli
from ba_agent.config import AppConfig, PrototypeConfig
from ba_agent.eval_harness import JsonlEval
from ba_agent.prototype_authoring import (
    CONTEXT_SAFETY_MARGIN_TOKENS,
    INITIAL_MAX_TOKENS,
    MAX_RETRY_OUTPUT_TOKENS,
    STAGE1_CLASSIFY_BATCH_SIZE,
    GatewayStrictJsonCaller,
    PrototypeAuthoringError,
    extract_prototype_spec_input,
    generate_prototype_for_session,
    resolve_session_language,
)
from ba_agent.prototype_ir import Prototype, prototype_ir_sha256
from ba_agent.prototype_renderer import DAISYUI_LICENSE, DAISYUI_VERSION, RENDERER_VERSION
from ba_agent.schemas import (
    GeneratedStory,
    LedgerItem,
    Phase,
    PlanResult,
    RequirementCategory,
    RunStatus,
    SessionState,
)
from ba_agent.server.app import DELIVERABLE_CSP, create_app
from ba_agent.services import Services


def _build_finished_session(*, session_id: str = "sess-proto-auth-01", language: str | None = None) -> SessionState:
    metrics: dict[str, Any] = {}
    if language is not None:
        metrics["language"] = language
    state = SessionState(
        session_id=session_id,
        title="Order Checkout Portal" if language != "es" else "Portal de Pagos",
        brief="B2C web checkout allowing shoppers to review cart items and inspect order receipts.",
        phase=Phase.DONE,
        status=RunStatus.DONE,
        plan=PlanResult(
            project_name="Order Checkout Portal" if language != "es" else "Portal de Pagos",
            objective="Streamline web checkout and receipt lookup.",
            sponsor="AcmeSyntheticSponsor",
            summary="B2C checkout flow with cart review, payment form, and receipt history.",
        ),
        ledger=[
            LedgerItem(
                id="FR-001",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title="Cart and Checkout",
                body="Shoppers review cart items and submit shipping/payment checkout.",
            ),
            LedgerItem(
                id="FR-002",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title="Order Receipt",
                body="Shoppers view order receipt and historical confirmed/declined orders.",
            ),
            LedgerItem(
                id="INT-001",
                kind="requirement",
                category=RequirementCategory.INTEGRATION,
                title="Payment Gateway",
                body="Synchronous REST payment gateway authorisation.",
            ),
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                category=RequirementCategory.REPORTING,
                title="Gateway Latency",
                body="Checkout authorisation latency under 2 seconds.",
            ),
        ],
        generated_stories=[
            GeneratedStory(
                id="US-001",
                story="As a shopper, I review cart items and complete checkout.",
                source_fr="FR-001",
                role="shopper",
            ),
            GeneratedStory(
                id="US-002",
                story="As a payment gateway, I return sync authorisation tokens.",
                source_fr="INT-001",
                role="payment_gateway",
            ),
        ],
        sections={
            "use_cases": "## Use Cases\n- UC-001 Happy-path checkout flow (planner context only).\n",
        },
        spec_markdown="# Functional Specification\n\n## 1. Purpose\nOriginal shipped specification.\n",
        metrics=metrics,
    )
    return state


def _persist_session(services: Services, state: SessionState) -> SessionState:
    created = services.store.create_session(brief=state.brief or state.title or "brief", title=state.title)
    persisted = state.model_copy(update={"session_id": created.session_id})
    services.store.save_state(persisted)
    return persisted


def _stage1_payload_from_wire(wire: dict[str, Any], *, include_us: bool = True) -> dict[str, Any]:
    screens = [
        {
            "id": s["id"],
            "title": s["title"],
            "actor": s["actor"],
            "archetype": s["archetype"],
            "purpose": f"Support {s['title']}",
            "req_refs": [*s["req_refs"], *(["US-001"] if include_us and s["id"] == "checkout_form" else [])],
        }
        for s in wire["screens"]
    ]
    rcs = list(wire["row_classifications"])
    if include_us:
        rcs.append({"req_id": "US-001", "disposition": "ui", "reason": "Covered on checkout screen"})
        rcs.append({"req_id": "US-002", "disposition": "non-ui", "reason": "Backend gateway token response"})
    return {
        "title": wire["title"],
        "actors": list(wire["actors"]),
        "start_screen": wire["start_screen"],
        "screens": screens,
        "flows": list(wire["flows"]),
        "row_classifications": rcs,
    }


def _stage2_payload_for_screen(wire: dict[str, Any], screen_id: str) -> dict[str, Any]:
    scr = copy.deepcopy(next(s for s in wire["screens"] if s["id"] == screen_id))
    datasets = [
        ds for ds in wire["datasets"] if any(el.get("props", {}).get("dataset") == ds["id"] for el in scr["elements"])
    ]
    return {"screen": scr, "datasets": copy.deepcopy(datasets)}


class _ScriptedStrictCaller:
    """Deterministic fake StrictJsonCaller returning queued replies per call prefix or schema."""

    def __init__(
        self,
        *,
        stage1_replies: list[dict[str, Any]],
        stage2_scripts: dict[str, list[dict[str, Any]]],
        review_reply: dict[str, Any] | None = None,
    ) -> None:
        self.stage1_replies = list(stage1_replies)
        self.stage2_scripts = {k: list(v) for k, v in stage2_scripts.items()}
        self.review_reply = review_reply
        self.recorded_calls: list[dict[str, Any]] = []

    async def complete_json(
        self,
        *,
        call_name: str,
        schema_name: str,
        schema: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, str]:
        self.recorded_calls.append(
            {
                "call_name": call_name,
                "schema_name": schema_name,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "strict_keys": bool(schema),
            }
        )
        if schema_name == "screen_plan":
            payload = self.stage1_replies.pop(0)
            return json.dumps(payload), "Qwen4-35B-A3B-Fake"
        if schema_name == "stage2_screen":
            for sid, queue in self.stage2_scripts.items():
                if f"_{sid}_" in call_name and queue:
                    payload = queue.pop(0) if len(queue) > 1 else queue[0]
                    return json.dumps(payload), "Qwen4-35B-A3B-Fake"
            raise AssertionError(f"unexpected stage2 call '{call_name}'")
        if schema_name == "prototype_review":
            assert self.review_reply is not None
            return json.dumps(self.review_reply), "Qwen4-35B-A3B-Fake"
        raise AssertionError(f"unknown schema '{schema_name}'")


@pytest.mark.asyncio
async def test_persisted_session_generates_four_flat_files_and_preserves_deliverables(config: AppConfig) -> None:
    services = Services.create(config)
    state = _persist_session(services, _build_finished_session())

    out_dir = config.out_dir(state.session_id)
    (out_dir / "functional_specification.md").write_text("# Untouched spec\n", encoding="utf-8")
    (out_dir / "metadata.json").write_text('{"untouched": true}\n', encoding="utf-8")

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )

    loaded = services.store.load_state(state.session_id)
    assert loaded is not None
    result = await generate_prototype_for_session(services, loaded, caller=caller, run_chromium=False)

    assert [w.name for w in result.written] == [
        "prototype.html",
        "prototype_ir.json",
        "prototype_coverage.json",
        "prototype_metadata.json",
    ]
    assert result.lint_report.ok, result.lint_report.errors
    assert result.qa_report.ok
    assert result.metadata["model_id"] == "Qwen4-35B-A3B-Fake"
    assert result.metadata["renderer_version"] == RENDERER_VERSION
    assert result.metadata["daisyui_version"] == DAISYUI_VERSION
    assert result.metadata["daisyui_license"] == DAISYUI_LICENSE
    assert result.metadata["ir_sha256"] == prototype_ir_sha256(result.prototype)
    assert result.metadata["flow_ledger"] == []
    assert result.metadata["t4_rubric_status"] == "open"
    assert result.metadata["review"]["executed"] is False
    assert (out_dir / "functional_specification.md").read_text(encoding="utf-8") == "# Untouched spec\n"
    assert (out_dir / "metadata.json").read_text(encoding="utf-8") == '{"untouched": true}\n'

    loaded_ir = Prototype.model_validate_json((out_dir / "prototype_ir.json").read_text(encoding="utf-8"))
    assert prototype_ir_sha256(loaded_ir) == result.metadata["ir_sha256"]


@pytest.mark.asyncio
async def test_fix_loop_recovers_empty_slots_dangling_long_text_and_script_without_truncation(
    config: AppConfig,
) -> None:
    services = Services.create(config)
    state = _build_finished_session()

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    broken_s2_r0 = _stage2_payload_for_screen(wire, "checkout_form")
    broken_s2_r0["screen"]["slots"] = []  # triggers empty_screen_slots
    broken_s2_r0["screen"]["elements"][0]["props"]["text"] = "Checkout 重试 " + ("A" * 130)  # script + text_too_long

    broken_s2_r1 = _stage2_payload_for_screen(wire, "checkout_form")
    for binding in broken_s2_r1["screen"]["slots"]:
        if binding["slot"] == "actions":
            binding["element_ids"].append("missing_ghost_btn")  # triggers dangling_slot_element

    clean_s2_r2 = _stage2_payload_for_screen(wire, "checkout_form")

    caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={
            "checkout_form": [broken_s2_r0, broken_s2_r1, clean_s2_r2],
            "order_receipt": [_stage2_payload_for_screen(wire, "order_receipt")],
            "order_list": [_stage2_payload_for_screen(wire, "order_list")],
        },
    )

    res = await generate_prototype_for_session(services, state, caller=caller, run_chromium=False)
    assert res.lint_report.ok, res.lint_report.errors
    assert res.metadata["stage2_fix_rounds"] == 2

    fix_prompts = [c["user_prompt"] for c in caller.recorded_calls if "checkout_form_fix" in c["call_name"]]
    assert len(fix_prompts) == 2
    assert "empty_screen_slots" in fix_prompts[0]
    assert "text_too_long" in fix_prompts[0]
    assert "unexpected_script_character" in fix_prompts[0]
    assert "A" * 130 in fix_prompts[0]  # full string kept without silent truncation
    assert "dangling_slot_element" in fix_prompts[1]
    assert "missing_ghost_btn" in fix_prompts[1]

    # When max_fix_rounds=1 is exhausted without recovering, halt cleanly at round 1
    cfg_cap1 = config.model_copy(deep=True)
    cfg_cap1.prototype.max_fix_rounds = 1
    svc_cap1 = Services.create(cfg_cap1)
    exhausted_caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={
            "checkout_form": [broken_s2_r0, broken_s2_r1],
            "order_receipt": [_stage2_payload_for_screen(wire, "order_receipt")],
            "order_list": [_stage2_payload_for_screen(wire, "order_list")],
        },
    )
    res_fail = await generate_prototype_for_session(svc_cap1, state, caller=exhausted_caller, run_chromium=False)
    assert not res_fail.lint_report.ok
    assert res_fail.metadata["stage2_fix_rounds"] == 1
    assert any(e["code"] == "dangling_slot_element" for e in res_fail.metadata["lint_errors"])


@pytest.mark.asyncio
async def test_session_language_spanish_propagates_to_prompts_lint_and_html(config: AppConfig) -> None:
    services = Services.create(config)
    state = _build_finished_session(session_id="sess-es-01", language="es")
    assert resolve_session_language(state) == "es"
    assert resolve_session_language(state, override="en-US") == "en-us"
    # Explicit SessionState.language also resolves directly and overrides legacy metrics["language"]
    explicit_es = SessionState(session_id="sess-es-field", language="es")
    explicit_en = SessionState(session_id="sess-en-field", language="en", metrics={"language": "es"})
    assert resolve_session_language(explicit_es) == "es"
    assert resolve_session_language(explicit_en) == "en"

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    wire["title"] = "Portal de Pagos y Pedidos"
    wire["screens"][0]["elements"][0]["props"]["text"] = "Solicitación de autorización — ¿continuar?"
    caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )

    res = await generate_prototype_for_session(services, state, caller=caller, run_chromium=False)
    html_text = (config.out_dir(state.session_id) / "prototype.html").read_text(encoding="utf-8")
    assert res.language == "es"
    assert '<html lang="es" data-theme="wireframe">' in html_text
    assert "PROTOTIPO — NO ES DISEÑO FINAL" in html_text
    assert all("Session language: es" in c["user_prompt"] for c in caller.recorded_calls)


@pytest.mark.asyncio
async def test_optional_review_filters_ungrounded_findings_and_documents_caveat(config: AppConfig) -> None:
    cfg = config.model_copy(deep=True)
    cfg.prototype = PrototypeConfig(review=True)
    services = Services.create(cfg)
    state = _build_finished_session()

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
        review_reply={
            "verdict": "revise",
            "findings": [
                {
                    "severity": "major",
                    "screen_id": "checkout_form",
                    "evidence": "Per FR-002 declined guidance should stand out",
                    "problem": "Clarify retry label wording.",
                },
                {
                    "severity": "minor",
                    "screen_id": "checkout_form",
                    "evidence": "General styling opinion citing FR-999 nonexistent row",
                    "problem": "Ungrounded speculation.",
                },
            ],
        },
    )

    res = await generate_prototype_for_session(services, state, caller=caller, run_chromium=False)
    rev = res.metadata["review"]
    assert rev["enabled"] is True
    assert rev["executed"] is True
    assert rev["dropped_ungrounded_count"] == 1
    assert len(rev["open_findings"]) == 1
    assert "FR-002" in rev["open_findings"][0]["evidence"]
    assert "shares the author's local model" in rev["model_caveat"]


def test_cli_prototype_generate_unknown_and_persisted_session(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    services = Services.create(config)
    persisted = _persist_session(services, _build_finished_session())
    sid = persisted.session_id

    monkeypatch.setattr(cli, "get_config", lambda: config)
    rc_missing = cli.main(["prototype", "generate", "does-not-exist", "--no-chromium"])
    assert rc_missing == 2
    assert "unknown session" in capsys.readouterr().err

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    fake_caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )

    from ba_agent import prototype_authoring

    monkeypatch.setattr(
        prototype_authoring,
        "GatewayStrictJsonCaller",
        lambda *_args, **_kwargs: fake_caller,
    )
    rc_ok = cli.main(["prototype", "generate", sid, "--skin", "plain", "--no-chromium"])
    assert rc_ok == 0
    out_dir = config.out_dir(sid)
    assert (out_dir / "prototype.html").is_file()
    assert (out_dir / "prototype_metadata.json").is_file()
    assert 'data-theme="light"' in (out_dir / "prototype.html").read_text(encoding="utf-8")


def test_fastapi_prototype_route_artifacts_csp_and_empty_session_409(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(config)
    with TestClient(app) as client:
        services: Services = app.state.services
        good = _persist_session(services, _build_finished_session())
        empty_created = services.store.create_session(brief="Empty", title="Empty")
        empty = SessionState(
            session_id=empty_created.session_id, title="Empty", phase=Phase.DONE, status=RunStatus.DONE
        )
        services.store.save_state(empty)

        wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
        fake_caller = _ScriptedStrictCaller(
            stage1_replies=[_stage1_payload_from_wire(wire)],
            stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
        )
        from ba_agent import prototype_authoring

        monkeypatch.setattr(
            prototype_authoring,
            "GatewayStrictJsonCaller",
            lambda *_args, **_kwargs: fake_caller,
        )

        resp_missing = client.post("/api/sessions/no-such-id/prototype", json={"run_chromium": False})
        assert resp_missing.status_code == 404

        resp_empty = client.post(f"/api/sessions/{empty.session_id}/prototype", json={"run_chromium": False})
        assert resp_empty.status_code == 409

        resp_ok = client.post(
            f"/api/sessions/{good.session_id}/prototype",
            json={"skin": "wireframe", "run_chromium": False},
        )
        assert resp_ok.status_code == 200
        body = resp_ok.json()
        assert body["ok"] is True
        assert body["html_url"] == f"/api/artifacts/{good.session_id}/prototype.html"

        art_resp = client.get(body["html_url"])
        assert art_resp.status_code == 200
        assert art_resp.headers.get("content-security-policy") == DELIVERABLE_CSP
        assert "Order Checkout Portal" in art_resp.text


@pytest.mark.asyncio
async def test_eval_enabled_on_vs_off_writes_jsonl_and_byte_identical_html(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from ba_agent import eval_harness

    services = Services.create(config)
    state = _build_finished_session(session_id="sess-eval-parity")
    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)

    monkeypatch.delenv("BA_EVAL_ENABLED", raising=False)
    monkeypatch.setattr(
        eval_harness, "_ACTIVE_EVAL", eval_harness.contextvars.ContextVar("test_eval_off", default=None)
    )
    caller_off = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )
    res_off = await generate_prototype_for_session(services, state, caller=caller_off, run_chromium=False)
    html_off = (config.out_dir(state.session_id) / "prototype.html").read_text(encoding="utf-8")

    jsonl_dir = tmp_path / "eval_runs"
    monkeypatch.setenv("BA_EVAL_ENABLED", "1")
    monkeypatch.setattr(
        "ba_agent.prototype_authoring.get_eval",
        lambda: JsonlEval(output_dir=jsonl_dir, forwarder=None),
    )
    caller_on = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )
    res_on = await generate_prototype_for_session(services, state, caller=caller_on, run_chromium=False)
    html_on = (config.out_dir(state.session_id) / "prototype.html").read_text(encoding="utf-8")

    assert html_off == html_on
    assert res_off.metadata["html_sha256"] == res_on.metadata["html_sha256"]
    run_jsonl = jsonl_dir / "prototype_sess-eval-parity" / "run.jsonl"
    assert run_jsonl.is_file()
    assert "lint_ok" in run_jsonl.read_text(encoding="utf-8")


def test_empty_session_extraction_raises_authoring_error() -> None:
    empty = SessionState(session_id="sess-no-rows", title="Empty", brief="Just prose.")
    with pytest.raises(PrototypeAuthoringError, match="no FR-, US-, or KPI- rows"):
        extract_prototype_spec_input(empty)


@pytest.mark.asyncio
async def test_http_prototype_guard_rejects_concurrent_double_start_busy_session_and_cross_origin(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    import httpx as real_httpx

    from ba_agent import prototype_authoring
    from ba_agent.runtime import SessionRuntime

    app = create_app(config)
    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)

    class _SlowStrictCaller(_ScriptedStrictCaller):
        def __init__(self) -> None:
            super().__init__(
                stage1_replies=[_stage1_payload_from_wire(wire)],
                stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
            )
            self.entered = asyncio.Event()
            self.release = asyncio.Event()

        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            if call_name == "prototype_stage1_r0":
                self.entered.set()
                await self.release.wait()
            return await super().complete_json(
                call_name=call_name,
                schema_name=schema_name,
                schema=schema,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )

    slow_caller = _SlowStrictCaller()
    monkeypatch.setattr(prototype_authoring, "GatewayStrictJsonCaller", lambda *_args, **_kwargs: slow_caller)

    async with app.router.lifespan_context(app):
        services: Services = app.state.services
        manager = app.state.manager
        good = _persist_session(services, _build_finished_session())

        transport = real_httpx.ASGITransport(app=app)
        async with real_httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Cross-origin CSRF guard & path hygiene
            r_csrf = await client.post(
                f"/api/sessions/{good.session_id}/prototype",
                headers={"Origin": "http://evil.example"},
                json={"run_chromium": False},
            )
            assert r_csrf.status_code == 403

            r_bad_id = await client.post("/api/sessions/bad..id/prototype", json={"run_chromium": False})
            assert r_bad_id.status_code == 400

            # 2. Busy workflow runtime guard (409)
            busy_task = asyncio.create_task(asyncio.sleep(10))
            manager.runtimes[good.session_id] = SessionRuntime(session_id=good.session_id, state=good, task=busy_task)
            try:
                r_busy = await client.post(f"/api/sessions/{good.session_id}/prototype", json={"run_chromium": False})
                assert r_busy.status_code == 409
                assert "active workflow step" in r_busy.json()["detail"]
            finally:
                busy_task.cancel()
                manager.runtimes.pop(good.session_id, None)

            # 3. Concurrent double-start returns 409 without clobbering the first run
            t1 = asyncio.create_task(
                client.post(f"/api/sessions/{good.session_id}/prototype", json={"run_chromium": False})
            )
            await asyncio.wait_for(slow_caller.entered.wait(), timeout=5.0)
            r_dup = await client.post(f"/api/sessions/{good.session_id}/prototype", json={"run_chromium": False})
            assert r_dup.status_code == 409
            assert "already in progress" in r_dup.json()["detail"]
            slow_caller.release.set()
            r1 = await t1
            assert r1.status_code == 200
            assert r1.json()["ok"] is True


@pytest.mark.asyncio
async def test_zip_export_includes_flat_prototype_files_and_does_not_disturb_deliverable_qa(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import zipfile

    from ba_agent import prototype_authoring
    from ba_agent.artifacts.qa import audit_html
    from ba_agent.export import write_deliverables

    services = Services.create(config)
    state = _persist_session(services, _build_finished_session())
    write_deliverables(services, state)

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    fake_caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )
    await generate_prototype_for_session(services, state, caller=fake_caller, run_chromium=False)

    out_dir = config.out_dir(state.session_id)
    assert audit_html(out_dir / "deliverable.html")["ok"] is True

    app = create_app(config)
    with TestClient(app) as client:
        monkeypatch.setattr(prototype_authoring, "GatewayStrictJsonCaller", lambda *_a, **_kw: fake_caller)
        resp = client.get(f"/api/sessions/{state.session_id}/export")
        assert resp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            names = set(zf.namelist())
        assert {
            "functional_specification.md",
            "deliverable.html",
            "metadata.json",
            "prototype.html",
            "prototype_ir.json",
            "prototype_coverage.json",
            "prototype_metadata.json",
        } <= names


@pytest.mark.asyncio
async def test_large_ledger_batches_stage1_classifications_and_assembles_cleanly(config: AppConfig) -> None:
    import math
    import re

    services = Services.create(config)
    ledger: list[LedgerItem] = []
    for i in range(1, 161):
        ledger.append(
            LedgerItem(
                id=f"FR-{i:03d}",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title=f"Capability {i}",
                body=f"Users can inspect and submit synthetic broker claim workflow step {i}.",
            )
        )
    for i in range(1, 91):
        ledger.append(
            LedgerItem(
                id=f"KPI-{i:03d}",
                kind="requirement",
                category=RequirementCategory.REPORTING,
                title=f"Metric {i}",
                body=f"Track broker portal SLA or throughput metric {i}.",
            )
        )
    for i in range(1, 101):
        ledger.append(
            LedgerItem(
                id=f"NFR-{i:03d}",
                kind="requirement",
                category=RequirementCategory.NON_FUNCTIONAL,
                title=f"NFR {i}",
                body=f"Maintain synthetic auditability and uptime constraint {i}.",
            )
        )
    for i in range(1, 46):
        ledger.append(
            LedgerItem(
                id=f"DAT-{i:03d}",
                kind="requirement",
                category=RequirementCategory.DATA,
                title=f"Entity {i}",
                body=f"Persist synthetic claim data field {i}.",
            )
        )
    for i in range(1, 21):
        ledger.append(
            LedgerItem(
                id=f"INT-{i:03d}",
                kind="requirement",
                category=RequirementCategory.INTEGRATION,
                title=f"API {i}",
                body=f"Integrate with existing policy system REST endpoint {i}.",
            )
        )
    stories = [
        GeneratedStory(
            id=f"US-{i:03d}",
            role="broker",
            story=f"As a broker, I can complete portal task {i} for insurance claims.",
        )
        for i in range(1, 26)
    ]

    state = SessionState(
        session_id="sess-large-440-rows",
        title="Large Broker Claims Portal",
        brief="Portal for 300 insurance brokers integrating with the existing policy system over REST.",
        phase=Phase.DONE,
        status=RunStatus.DONE,
        plan=PlanResult(
            project_name="Large Broker Claims Portal",
            objective="Replace email intake with trackable claim submission and REST validation.",
            summary="Broker portal covering 440 spec rows across intake, queue, and settlement tracking.",
        ),
        ledger=ledger,
        generated_stories=stories,
    )
    _persist_session(services, state)

    spec_input = extract_prototype_spec_input(state)
    assert len(spec_input.rows) == 440

    class _LargeBatchedCaller:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []
            self.non_ui_ids: set[str] = set()
            self.assigned_refs: dict[str, list[str]] = {}

        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            del system_prompt
            self.calls.append({"call_name": call_name, "schema_name": schema_name, "schema": schema})
            if schema_name == "row_classification_batch":
                batch_ids = re.findall(r"^- ((?:FR|US|KPI)-\d+) \[(?:FR|US|KPI)\]:", user_prompt, re.M)
                assert 1 <= len(batch_ids) <= STAGE1_CLASSIFY_BATCH_SIZE
                items: list[dict[str, str]] = []
                for rid in batch_ids:
                    if rid.startswith("KPI-") and int(rid.split("-")[1]) % 3 == 0:
                        self.non_ui_ids.add(rid)
                        items.append(
                            {
                                "req_id": rid,
                                "disposition": "non-ui",
                                "reason": "Backend SLA telemetry with no user interface.",
                            }
                        )
                    else:
                        items.append(
                            {
                                "req_id": rid,
                                "disposition": "ui",
                                "reason": "Rendered inside the broker claim portal screens.",
                            }
                        )
                return json.dumps({"row_classifications": items}), "Qwen4-35B-A3B-Fake"

            if schema_name == "screen_plan_outline":
                for non_ui_id in self.non_ui_ids:
                    assert f"- {non_ui_id} [" not in user_prompt
                ui_ids = re.findall(r"^- ((?:FR|US|KPI)-\d+) \[(?:ui|noted)\]:", user_prompt, re.M)
                third = max(1, len(ui_ids) // 3)
                s1 = ui_ids[:third]
                s2 = ui_ids[third : 2 * third]
                s3 = ui_ids[2 * third :]
                self.assigned_refs = {
                    "broker_login": s1,
                    "claims_queue": s2,
                    "claim_detail": s3,
                }
                outline = {
                    "title": "Large Broker Claims Portal",
                    "actors": ["broker"],
                    "start_screen": "broker_login",
                    "screens": [
                        {
                            "id": "broker_login",
                            "title": "Broker Sign In",
                            "actor": "broker",
                            "archetype": "auth",
                            "purpose": "Authenticate brokers and start claim entry.",
                            "req_refs": s1,
                        },
                        {
                            "id": "claims_queue",
                            "title": "Claims Queue",
                            "actor": "broker",
                            "archetype": "list",
                            "purpose": "Browse and filter submitted claims.",
                            "req_refs": s2,
                        },
                        {
                            "id": "claim_detail",
                            "title": "Claim Detail",
                            "actor": "broker",
                            "archetype": "detail",
                            "purpose": "Inspect policy REST validation and status history.",
                            "req_refs": s3,
                        },
                    ],
                    "flows": [
                        {"src": "broker_login", "dst": "claims_queue", "label": "Sign in"},
                        {"src": "claims_queue", "dst": "claim_detail", "label": "Open claim"},
                        {"src": "claim_detail", "dst": "claims_queue", "label": "Back to queue"},
                    ],
                }
                return json.dumps(outline), "Qwen4-35B-A3B-Fake"

            if schema_name == "stage2_screen":
                sid = call_name.replace("prototype_stage2_", "").rsplit("_r0", 1)[0]
                refs = self.assigned_refs[sid]
                target = "claims_queue" if sid != "claims_queue" else "claim_detail"
                arch = {"broker_login": "auth", "claims_queue": "list", "claim_detail": "detail"}[sid]
                payload = {
                    "screen": {
                        "id": sid,
                        "title": sid.replace("_", " ").title(),
                        "actor": "broker",
                        "archetype": arch,
                        "states": ["default", "empty"],
                        "req_refs": refs,
                        "elements": [
                            {"type": "heading", "id": "hdr", "props": {"text": sid.replace("_", " ").title()}},
                            {
                                "type": "card",
                                "id": "summary_card",
                                "props": {"title": "Assigned Scope", "body": "Synthetic coverage summary."},
                                "req_refs": refs,
                            },
                            {
                                "type": "button",
                                "id": "nav_btn",
                                "props": {"label": "Continue", "variant": "primary"},
                                "on": [{"event": "click", "kind": "goto", "target": target}],
                            },
                        ],
                        "slots": [
                            {"slot": "header", "element_ids": ["hdr"]},
                            {"slot": "main", "element_ids": ["summary_card"]},
                            {"slot": "actions", "element_ids": ["nav_btn"]},
                        ],
                    },
                    "datasets": [],
                }
                return json.dumps(payload), "Qwen4-35B-A3B-Fake"
            raise AssertionError(f"unexpected call {call_name} ({schema_name})")

    caller = _LargeBatchedCaller()
    res = await generate_prototype_for_session(services, state, caller=caller, run_chromium=False)

    expected_batches = math.ceil(275 / STAGE1_CLASSIFY_BATCH_SIZE)
    assert expected_batches == 5
    classify_calls = [c for c in caller.calls if c["schema_name"] == "row_classification_batch"]
    outline_calls = [c for c in caller.calls if c["schema_name"] == "screen_plan_outline"]
    stage2_calls = [c for c in caller.calls if c["schema_name"] == "stage2_screen"]
    assert len(classify_calls) == 5
    assert len(outline_calls) == 1
    assert len(stage2_calls) == 3

    assert res.lint_report.ok, res.lint_report.errors
    assert res.qa_report.ok, res.qa_report.gates
    assert res.metadata["stage1_batched"] is True
    assert res.metadata["stage1_classify_batches"] == 5
    assert res.coverage.total_coverage_rows == 275
    assert res.coverage.non_ui_count == len(caller.non_ui_ids)
    assert res.coverage.gap_count == 0
    assert res.coverage.ui_coverage_ratio == 1.0


@pytest.mark.asyncio
async def test_gateway_strict_json_caller_retries_bounded_with_timeout_and_logging(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import asyncio
    import logging
    from contextlib import asynccontextmanager

    import httpx

    from ba_agent.models import ModelInfo

    services = Services.create(config)
    state = _build_finished_session()

    async def _fake_resolve(_override: str | None = None) -> str:
        return "Qwen4-35B-A3B"

    ctx_len = {"value": 262144}

    async def _fake_model_info(_model_id: str | None) -> ModelInfo:
        return ModelInfo(id="Qwen4-35B-A3B", max_context_length=ctx_len["value"])

    @asynccontextmanager
    async def _fake_lane(_model_id: str):
        yield

    monkeypatch.setattr(services.gateway, "resolve_model", _fake_resolve)
    monkeypatch.setattr(services.gateway, "model_info", _fake_model_info)
    monkeypatch.setattr(services.gateway, "_lane", _fake_lane)

    sent_payloads: list[dict[str, Any]] = []
    responses: list[dict[str, Any] | str] = [
        # Case 1: huge 262k context -> retry max_tokens bounded at MAX_RETRY_OUTPUT_TOKENS (65536)
        {
            "choices": [{"finish_reason": "length", "message": {"content": '{"title": "Brok'}}],
            "usage": {
                "prompt_tokens": 1200,
                "completion_tokens": 16384,
                "completion_tokens_details": {"reasoning_tokens": 12288},
            },
        },
        {
            "choices": [{"finish_reason": "stop", "message": {"content": '{"title": "Complete"}'}}],
            "usage": {
                "prompt_tokens": 1200,
                "completion_tokens": 5000,
                "completion_tokens_details": {"reasoning_tokens": 4100},
            },
        },
        # Case 2: tighter 32k context -> retry max_tokens bounded to server_ctx - prompt - safety margin
        {
            "choices": [{"finish_reason": "length", "message": {"content": '{"title": "Half'}}],
            "usage": {
                "prompt_tokens": 4000,
                "completion_tokens": 16384,
                "completion_tokens_details": {"reasoning_tokens": 12288},
            },
        },
        {
            "choices": [{"finish_reason": "stop", "message": {"content": '{"title": "Complete32k"}'}}],
            "usage": {
                "prompt_tokens": 4000,
                "completion_tokens": 6000,
                "completion_tokens_details": {"reasoning_tokens": 4000},
            },
        },
        # Case 3: clean finish -> no retry
        {
            "choices": [{"finish_reason": "stop", "message": {"content": '{"title": "NoRetry"}'}}],
            "usage": {
                "prompt_tokens": 400,
                "completion_tokens": 600,
                "completion_tokens_details": {"reasoning_tokens": 300},
            },
        },
        # Case 4: slow call -> wall-clock timeout fires cleanly
        "SLEEP_TIMEOUT",
    ]

    async def _fake_post(self: httpx.AsyncClient, url: str, **kwargs: Any) -> httpx.Response:
        del self
        sent_payloads.append(copy.deepcopy(kwargs["json"]))
        body = responses.pop(0)
        if body == "SLEEP_TIMEOUT":
            await asyncio.sleep(0.5)
            return httpx.Response(200, json={}, request=httpx.Request("POST", url))
        assert isinstance(body, dict)
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", _fake_post)

    caller = GatewayStrictJsonCaller(services, state, wall_timeout_s=0.1)
    with caplog.at_level(logging.WARNING, logger="ba_agent.prototype_authoring"):
        content1, model1 = await caller.complete_json(
            call_name="prototype_stage1_r0",
            schema_name="screen_plan",
            schema={"type": "object"},
            system_prompt="sys",
            user_prompt="usr",
        )
        assert model1 == "Qwen4-35B-A3B"
        assert content1 == '{"title": "Complete"}'
        assert sent_payloads[0]["max_tokens"] == INITIAL_MAX_TOKENS
        assert sent_payloads[1]["max_tokens"] == MAX_RETRY_OUTPUT_TOKENS

        ctx_len["value"] = 32768
        content2, _ = await caller.complete_json(
            call_name="prototype_stage2_s1_r0",
            schema_name="stage2_screen",
            schema={"type": "object"},
            system_prompt="sys",
            user_prompt="usr",
        )
        assert content2 == '{"title": "Complete32k"}'
        assert sent_payloads[2]["max_tokens"] == INITIAL_MAX_TOKENS
        assert sent_payloads[3]["max_tokens"] == 32768 - 4000 - CONTEXT_SAFETY_MARGIN_TOKENS

        content3, _ = await caller.complete_json(
            call_name="prototype_stage1_classify_b1_r0",
            schema_name="row_classification_batch",
            schema={"type": "object"},
            system_prompt="sys",
            user_prompt="usr",
        )
        assert content3 == '{"title": "NoRetry"}'
        assert len(sent_payloads) == 5
        assert sent_payloads[4]["max_tokens"] == INITIAL_MAX_TOKENS

        with pytest.raises(PrototypeAuthoringError, match="exceeded wall-clock timeout"):
            await caller.complete_json(
                call_name="prototype_stage2_slow",
                schema_name="stage2_screen",
                schema={"type": "object"},
                system_prompt="sys",
                user_prompt="usr",
            )

    retry_logs = [r.message for r in caplog.records if "hit finish_reason=length" in r.message]
    timeout_logs = [r.message for r in caplog.records if "timed out after" in r.message]
    assert len(retry_logs) == 2
    assert "max_tokens=65536" in retry_logs[0]
    assert f"max_tokens={32768 - 4000 - CONTEXT_SAFETY_MARGIN_TOKENS}" in retry_logs[1]
    assert len(timeout_logs) == 1


@pytest.mark.asyncio
async def test_coverage_note_always_visible_and_partial_adds_gap_warning(config: AppConfig) -> None:
    services = Services.create(config)
    state = _build_finished_session()
    state.ledger.append(
        LedgerItem(
            id="FR-999",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            title="Unmapped extra capability",
            body="Extra synthetic workflow omitted by 12-screen prototype budget.",
        )
    )

    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    wire["row_classifications"].append(
        {"req_id": "FR-999", "disposition": "ui", "reason": "UI feature outside compact 3-screen slice"}
    )
    for s in wire["screens"]:
        if s["id"] == "checkout_form":
            s["req_refs"] = [*s.get("req_refs", []), "FR-999"]
    stage1_with_gap = _stage1_payload_from_wire(wire)
    caller_with_gap = _ScriptedStrictCaller(
        stage1_replies=[stage1_with_gap],
        stage2_scripts={
            s["id"]: [_stage2_payload_for_screen(ORDER_CHECKOUT_WIRE, s["id"])] for s in ORDER_CHECKOUT_WIRE["screens"]
        },
    )
    res_partial = await generate_prototype_for_session(services, state, caller=caller_with_gap, run_chromium=False)
    html_partial = (config.out_dir(state.session_id) / "prototype.html").read_text(encoding="utf-8")
    assert res_partial.coverage.gap_count == 3
    assert res_partial.coverage.non_ui_count == 1
    assert 'id="proto-coverage-note"' in html_partial
    partial_banner = html_partial.split('id="proto-coverage-note"', 1)[1].split("</div>", 1)[0]
    assert "Shows 2 of 6 requirements; 1 are not shown because they are not interface behaviour" in partial_banner
    assert "covers 2 of 5 UI-relevant requirements" in partial_banner
    assert 'id="proto-non-ui-details"' in html_partial
    assert "KPI-001" in html_partial
    assert res_partial.qa_report.ok

    # Full coverage case still shows the coverage summary and non-UI list, without the partial-coverage warning
    state_full = _build_finished_session(session_id="sess-full-cov-01")
    wire_full = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    wire_full["screens"][0]["elements"][0]["req_refs"].extend(["US-001", "US-002"])
    caller_full = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire_full)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire_full, s["id"])] for s in wire_full["screens"]},
    )
    res_full = await generate_prototype_for_session(services, state_full, caller=caller_full, run_chromium=False)
    html_full = (config.out_dir(state_full.session_id) / "prototype.html").read_text(encoding="utf-8")
    assert res_full.coverage.gap_count == 0
    assert res_full.coverage.non_ui_count == 1
    assert 'id="proto-coverage-note"' in html_full
    full_banner = html_full.split('id="proto-coverage-note"', 1)[1].split("</div>", 1)[0]
    assert "Shows 4 of 5 requirements; 1 are not shown because they are not interface behaviour" in full_banner
    assert "Partial coverage:" not in full_banner
    assert 'id="proto-non-ui-details"' in html_full
    assert "KPI-001" in html_full


def test_route_lint_errors_skips_flow_width_errors_for_stage2() -> None:
    from prototype_irs import load_golden_prototype

    from ba_agent.prototype_authoring import _route_lint_errors_to_screens
    from ba_agent.prototype_ir import LintFinding, PrototypeLintReport, ScreenPlan

    proto = load_golden_prototype("order_checkout_01")
    plan = ScreenPlan.model_validate(
        {
            "title": proto.title,
            "actors": list(proto.actors),
            "start_screen": proto.start_screen,
            "screens": [
                {
                    "id": s.id,
                    "title": s.title,
                    "actor": s.actor,
                    "archetype": s.archetype,
                    "purpose": s.title,
                    "req_refs": list(s.req_refs),
                }
                for s in proto.screens
            ],
            "flows": [f.model_dump() for f in proto.flows],
            "row_classifications": [r.model_dump() for r in proto.row_classifications],
        }
    )
    rep = PrototypeLintReport(
        ok=False,
        errors=[
            LintFinding(
                code="budget_flow_width",
                path="flows",
                message="screen-flow width 900.0 pt (> 737.0 pt)",
                severity="error",
            )
        ],
    )
    assert _route_lint_errors_to_screens(plan, proto, rep, []) == {}


def test_stage1_rubric_tightens_non_ui_scope_for_roles_transitions_and_user_stories() -> None:
    from ba_agent.prototype_authoring import build_stage1_classify_system_prompt, build_stage1_system_prompt

    for prompt in (build_stage1_system_prompt(max_screens=12), build_stage1_classify_system_prompt()):
        low = prompt.lower()
        assert 'strictly restrict `"non-ui"` only' in low
        assert "kpi/sla" in low
        assert "training" in low
        assert "user roles" in low
        assert "workflow state rules or transitions" in low
        assert "user stories" in low
        assert 'never `"non-ui"`' in low


@pytest.mark.asyncio
async def test_classify_prototype_rows_batched_preserves_order_and_retries_lint() -> None:
    from ba_agent.prototype_authoring import (
        STAGE1_CLASSIFY_BATCH_SIZE,
        PrototypeSpecInput,
        classify_prototype_rows,
    )

    total = STAGE1_CLASSIFY_BATCH_SIZE + 3
    rows = [{"id": f"FR-{i:03d}", "kind": "FR", "text": f"Feature {i} rule"} for i in range(1, total)]
    rows.append({"id": "KPI-001", "kind": "KPI", "text": "P95 latency under 2 seconds"})

    class _ClassifyCaller:
        def __init__(self) -> None:
            self.calls: list[str] = []

        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            assert schema_name == "row_classification_batch"
            self.calls.append(call_name)
            if call_name == "prototype_stage1_classify_b1_r0":
                # Deliberately omit last item to force 1 fix round
                items = [{"req_id": f"FR-{i:03d}", "disposition": "ui", "reason": "UI screen"} for i in range(1, 10)]
                return json.dumps({"row_classifications": items}), "Qwen4-35B-A3B-Test"
            if call_name == "prototype_stage1_classify_b1_r1":
                items = [
                    {"req_id": r["id"], "disposition": "ui", "reason": "User workflow action"}
                    for r in rows[:STAGE1_CLASSIFY_BATCH_SIZE]
                ]
                return json.dumps({"row_classifications": items}), "Qwen4-35B-A3B-Test"
            items = [
                {
                    "req_id": r["id"],
                    "disposition": "non-ui" if r["id"].startswith("KPI-") else "noted",
                    "reason": "Metric SLA" if r["id"].startswith("KPI-") else "Visible status rule",
                }
                for r in rows[STAGE1_CLASSIFY_BATCH_SIZE:]
            ]
            return json.dumps({"row_classifications": items}), "Qwen4-35B-A3B-Test"

    spec_in = PrototypeSpecInput(
        session_id="sess-cls-batch",
        title="Batch Classify",
        domain_summary="Synthetic large spec",
        actors=["user"],
        rows=rows,
    )
    caller = _ClassifyCaller()
    classified, model_id, rounds, batch_count = await classify_prototype_rows(spec_in, caller=caller)
    assert model_id == "Qwen4-35B-A3B-Test"
    assert rounds == 1
    assert batch_count == 2
    assert len(classified) == total
    assert [c.req_id for c in classified] == [r["id"] for r in rows]
    assert classified[-1].req_id == "KPI-001"
    assert classified[-1].disposition == "non-ui"
    assert caller.calls == [
        "prototype_stage1_classify_b1_r0",
        "prototype_stage1_classify_b1_r1",
        "prototype_stage1_classify_b2_r0",
    ]


@pytest.mark.asyncio
async def test_us_row_non_ui_reclassified_to_noted_with_forced_noted_audit(config: AppConfig) -> None:
    import re

    from ba_agent.prototype_authoring import STAGE1_CLASSIFY_BATCH_SIZE, PrototypeSpecInput, classify_prototype_rows

    # 1) Single-call path: scripted caller returns "non-ui" for US-002
    services = Services.create(config)
    state = _build_finished_session(session_id="sess-us-forced-noted")
    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    caller = _ScriptedStrictCaller(
        stage1_replies=[_stage1_payload_from_wire(wire)],
        stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
    )
    res = await generate_prototype_for_session(services, state, caller=caller, run_chromium=False)

    rc_by_id = {rc.req_id: rc for rc in res.prototype.row_classifications}
    assert rc_by_id["US-002"].disposition == "noted"
    assert rc_by_id["US-002"].forced_noted is True
    assert rc_by_id["US-002"].reason == "Backend gateway token response"

    audit_by_id = {rc.req_id: rc for rc in res.coverage.non_ui_audit}
    assert "US-002" in audit_by_id
    assert audit_by_id["US-002"].disposition == "noted"
    assert audit_by_id["US-002"].forced_noted is True
    assert audit_by_id["US-002"].reason == "Backend gateway token response"

    cov_rows_by_id = {r.req_id: r for r in res.coverage.rows}
    assert cov_rows_by_id["US-002"].status != "non-ui"
    assert all(not (r.req_id.startswith("US-") and r.status == "non-ui") for r in res.coverage.rows)

    cov_disk = json.loads((config.out_dir(state.session_id) / "prototype_coverage.json").read_text(encoding="utf-8"))
    disk_audit = {item["req_id"]: item for item in cov_disk["non_ui_audit"]}
    assert disk_audit["US-002"]["forced_noted"] is True
    assert disk_audit["US-002"]["disposition"] == "noted"
    assert disk_audit["US-002"]["reason"] == "Backend gateway token response"

    # 2) Batched path: scripted caller returns "non-ui" for US-001
    batch_rows = [
        {"id": f"FR-{i:03d}", "kind": "FR", "text": f"Feature {i}"} for i in range(1, STAGE1_CLASSIFY_BATCH_SIZE + 1)
    ]
    batch_rows.append({"id": "US-001", "kind": "US", "text": "As a broker, I check submission rules."})
    batch_rows.append({"id": "KPI-001", "kind": "KPI", "text": "99% uptime SLA."})

    class _UsNonUiBatchCaller:
        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            del schema_name, schema, system_prompt
            batch_ids = re.findall(r"^- ((?:FR|US|KPI)-\d+) \[(?:FR|US|KPI)\]:", user_prompt, re.M)
            items = []
            for rid in batch_ids:
                if rid == "US-001":
                    items.append({"req_id": rid, "disposition": "non-ui", "reason": "Wrongly marked non-ui by model"})
                elif rid == "KPI-001":
                    items.append({"req_id": rid, "disposition": "non-ui", "reason": "Service availability KPI"})
                else:
                    items.append({"req_id": rid, "disposition": "ui", "reason": f"UI screen for {call_name}"})
            return json.dumps({"row_classifications": items}), "Qwen4-35B-A3B-Test"

    spec_in = PrototypeSpecInput(
        session_id="sess-batch-us-force",
        title="Batch US Force",
        domain_summary="Synthetic spec",
        actors=["broker"],
        rows=batch_rows,
    )
    classified, _, _, _ = await classify_prototype_rows(spec_in, caller=_UsNonUiBatchCaller())
    by_id = {rc.req_id: rc for rc in classified}
    assert by_id["US-001"].disposition == "noted"
    assert by_id["US-001"].forced_noted is True
    assert by_id["US-001"].reason == "Wrongly marked non-ui by model"
    assert by_id["KPI-001"].disposition == "non-ui"
    assert by_id["KPI-001"].forced_noted is False


def _sample_idea_brief(*, language: str = "en", include_set_language: bool = True) -> Any:
    from ba_agent.idea_brief import Claim, IdeaBrief, Objection

    kwargs: dict[str, Any] = {
        "title": "Broker Intake Concept",
        "hypothesis": "Streamline broker claim intake into one portal.",
        "claims": [
            Claim(
                id="c1",
                field="problem",
                text="Email intake causes delays and duplicate keying.",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            ),
            Claim(
                id="c2",
                field="actors",
                text="Claims adjusters who triage daily, and the broker submitters: external firms / finance reviewers",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            ),
            Claim(
                id="c3",
                field="assumptions",
                text="Confirmed assumption: SSO uses corporate directory.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1],
            ),
            Claim(
                id="c4",
                field="desired_outcome",
                text="Reduce intake turnaround to one day.",
                status="inferred",
                proposed_by="model",
                source_turns=[],
            ),
            Claim(
                id="c5",
                field="scope_out",
                text="Mobile native app is out of scope.",
                status="inferred",
                proposed_by="model",
                source_turns=[],
            ),
            Claim(
                id="c6",
                field="constraints",
                text="Unknown retention schedule.",
                status="unknown",
                proposed_by="model",
                source_turns=[],
            ),
        ],
        "objections": [
            Objection(
                lens="scope",
                claim_ids=["c1"],
                objection="Duplicate detection is unspecified.",
                counter_argument="Manual intake already catches most dupes.",
                question_for_user="Should duplicates be blocked or flagged?",
                severity="major",
            )
        ],
    }
    if include_set_language:
        kwargs["language"] = language
    return IdeaBrief(**kwargs)


def _brief_stage1_payload(brief_title: str = "Broker Intake Concept") -> dict[str, Any]:
    return {
        "title": brief_title,
        "actors": ["claims_adjusters", "broker_submitters"],
        "start_screen": "intake_form",
        "screens": [
            {
                "id": "intake_form",
                "title": "Intake Form",
                "actor": "broker_submitters",
                "archetype": "form",
                "purpose": "Submit claim",
                "req_refs": ["c1", "c2", "c3", "c4"],
            },
            {
                "id": "triage_queue",
                "title": "Triage Queue",
                "actor": "claims_adjusters",
                "archetype": "blank",
                "purpose": "Review intake",
                "req_refs": ["c1"],
            },
        ],
        "flows": [
            {"src": "intake_form", "dst": "triage_queue", "label": "Submit"},
            {"src": "triage_queue", "dst": "intake_form", "label": "Back"},
        ],
        "row_classifications": [
            {"req_id": "c1", "disposition": "ui", "reason": "Main form"},
            {"req_id": "c2", "disposition": "ui", "reason": "Actor roles"},
            {"req_id": "c3", "disposition": "noted", "reason": "SSO assumption"},
            {"req_id": "c4", "disposition": "noted", "reason": "Unconfirmed target"},
        ],
    }


def _brief_stage2_payload(screen_id: str) -> dict[str, Any]:
    if screen_id == "intake_form":
        return {
            "screen": {
                "id": "intake_form",
                "title": "Intake Form",
                "actor": "broker_submitters",
                "archetype": "form",
                "states": ["default", "empty"],
                "req_refs": ["c1", "c2", "c3", "c4"],
                "state_waiver": None,
                "slots": [
                    {"slot": "header", "element_ids": ["hdr"]},
                    {"slot": "main", "element_ids": ["fld_ref", "assump_note"]},
                    {"slot": "actions", "element_ids": ["btn_next"]},
                ],
                "elements": [
                    {
                        "id": "hdr",
                        "type": "heading",
                        "props": {"text": "Intake Form", "subtitle": None, "level": 2},
                        "children": [],
                        "on": [],
                        "req_refs": ["c1", "c2"],
                    },
                    {
                        "id": "fld_ref",
                        "type": "field",
                        "props": {
                            "kind": "text",
                            "label": "Claim Reference",
                            "placeholder": "CLM-1",
                            "hint": "",
                            "options": [],
                            "required": False,
                            "checked": False,
                        },
                        "children": [],
                        "on": [],
                        "req_refs": ["c3"],
                    },
                    {
                        "id": "assump_note",
                        "type": "note",
                        "props": {"text": "Assumption: confirm turnaround target in interview."},
                        "children": [],
                        "on": [],
                        "req_refs": ["c4"],
                    },
                    {
                        "id": "btn_next",
                        "type": "button",
                        "props": {"label": "Open Queue", "variant": "primary"},
                        "children": [],
                        "on": [{"event": "click", "kind": "goto", "target": "triage_queue", "text": None}],
                        "req_refs": ["c1"],
                    },
                ],
            },
            "datasets": [],
        }
    return {
        "screen": {
            "id": "triage_queue",
            "title": "Triage Queue",
            "actor": "claims_adjusters",
            "archetype": "blank",
            "states": ["default"],
            "req_refs": ["c1"],
            "state_waiver": None,
            "slots": [
                {"slot": "header", "element_ids": ["thdr"]},
                {"slot": "actions", "element_ids": ["tbtn"]},
            ],
            "elements": [
                {
                    "id": "thdr",
                    "type": "heading",
                    "props": {"text": "Triage Queue", "subtitle": None, "level": 2},
                    "children": [],
                    "on": [],
                    "req_refs": ["c1"],
                },
                {
                    "id": "tbtn",
                    "type": "button",
                    "props": {"label": "Back", "variant": "ghost"},
                    "children": [],
                    "on": [{"event": "click", "kind": "goto", "target": "intake_form", "text": None}],
                    "req_refs": ["c1"],
                },
            ],
        },
        "datasets": [],
    }


def test_extract_prototype_input_from_brief_routing_actors_language_and_errors(tmp_path: Path) -> None:
    from ba_agent.idea_brief import Claim, IdeaBrief, Objection, brief_to_wire
    from ba_agent.prototype_authoring import (
        CONCEPT_MAX_SCREENS,
        STAGE1_CLASSIFY_BATCH_SIZE,
        extract_prototype_input_from_brief,
        load_idea_brief_for_session,
    )

    assert CONCEPT_MAX_SCREENS == 6

    state_es = SessionState(session_id="sess-brief-es", language="es")
    brief = _sample_idea_brief(include_set_language=False)
    spec_in = extract_prototype_input_from_brief(state_es, brief)
    assert spec_in.source_kind == "idea_brief"
    # Unset IdeaBrief.language default "en" must NOT override explicit Spanish session language.
    assert spec_in.language == "es"
    row_by_id = {r["id"]: r for r in spec_in.rows}
    # scope_out beats inferred; unknown omitted; confirmed assumptions kept; inferred tagged in Spanish.
    assert set(row_by_id) == {"c1", "c2", "c3", "c4"}
    assert "c5" not in row_by_id
    assert "c6" not in row_by_id
    assert spec_in.scope_out == ["c5: Mobile native app is out of scope."]
    assert spec_in.unconfirmed_ids == ["c4"]
    assert row_by_id["c4"]["text"].startswith("[SUPUESTO — SIN CONFIRMAR] ")
    # Concise leading-phrase actors extracted cleanly (":" breaks clause description)
    assert spec_in.actors == ["claims_adjusters", "broker_submitters", "finance_reviewers"]
    assert len(spec_in.open_objections) == 1
    assert spec_in.readiness_missing

    # Clipped confirmed claim + long title + 400-char prefixed inferred claim stay bounded
    long_text = "x" * 400
    clipped_brief = IdeaBrief(
        title="T" * 200,
        language="en",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text=long_text,
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
                text_clipped=True,
                original_len=550,
            ),
            Claim(
                id="c2",
                field="desired_outcome",
                text=long_text,
                status="inferred",
                proposed_by="model",
                source_turns=[],
                text_clipped=True,
                original_len=600,
            ),
        ],
    )
    clipped_in = extract_prototype_input_from_brief(SessionState(session_id="sess-clip"), clipped_brief)
    assert len(clipped_in.title) == 120
    assert clipped_in.clipped_claim_ids == ["c1", "c2"]
    clipped_rows = {r["id"]: r for r in clipped_in.rows}
    assert clipped_rows["c1"]["text"].startswith("[clipped] ")
    assert len(clipped_rows["c1"]["text"]) <= 400
    assert clipped_rows["c2"]["text"].startswith("[clipped] [ASSUMPTION — UNCONFIRMED] ")
    assert len(clipped_rows["c2"]["text"]) <= 400
    assert clipped_in.actors == ["primary_user", "operator"]

    # Zero-confirmed (inferred-only) refused
    inferred_only = IdeaBrief(
        title="Only Inferred",
        claims=[Claim(id="c1", field="problem", text="Maybe slow", status="inferred", proposed_by="model")],
    )
    with pytest.raises(PrototypeAuthoringError, match="zero confirmed"):
        extract_prototype_input_from_brief(SessionState(session_id="s-inf"), inferred_only)

    # lint_idea_brief failure (dangling objection citation) refused
    bad_lint = IdeaBrief(
        title="Bad Lint",
        claims=[Claim(id="c1", field="problem", text="Slow", status="confirmed", proposed_by="user", source_turns=[0])],
        objections=[
            Objection(
                lens="need",
                claim_ids=["c99"],
                objection="Missing",
                counter_argument="None",
                question_for_user="Who?",
                severity="minor",
            )
        ],
    )
    with pytest.raises(PrototypeAuthoringError, match="failed lint"):
        extract_prototype_input_from_brief(SessionState(session_id="s-lint"), bad_lint)

    # > 60 usable claims refused (single-call Stage 1 limit)
    too_many = IdeaBrief(
        title="Too Many",
        claims=[
            Claim(
                id=f"c{i}",
                field="problem",
                text=f"Claim {i}",
                status="confirmed",
                proposed_by="user",
                source_turns=[0],
            )
            for i in range(1, STAGE1_CLASSIFY_BATCH_SIZE + 2)
        ],
    )
    with pytest.raises(PrototypeAuthoringError, match="single-call Stage 1 limit"):
        extract_prototype_input_from_brief(SessionState(session_id="s-many"), too_many)

    # load_idea_brief_for_session decodes IdeaBriefWire from disk & wraps corrupt JSON
    disk_dir = tmp_path / "sess_disk"
    disk_dir.mkdir()
    (disk_dir / "idea_brief.json").write_text(brief_to_wire(brief).model_dump_json(indent=2), encoding="utf-8")
    loaded = load_idea_brief_for_session(SessionState(session_id="s-disk"), disk_dir)
    assert loaded is not None and loaded.title == brief.title
    assert "language" in loaded.model_fields_set
    # Wire-loaded default "en" brief must NOT override an explicit Spanish session language.
    wire_es_in = extract_prototype_input_from_brief(
        SessionState(session_id="sess-brief-es-wire", language="es"), loaded
    )
    assert wire_es_in.language == "es"

    # Wire-loaded explicit Spanish brief propagates "es" onto a default "en" session.
    es_brief_dir = tmp_path / "sess_es_brief"
    es_brief_dir.mkdir()
    es_brief = _sample_idea_brief(language="es", include_set_language=True)
    (es_brief_dir / "idea_brief.json").write_text(brief_to_wire(es_brief).model_dump_json(indent=2), encoding="utf-8")
    loaded_es = load_idea_brief_for_session(SessionState(session_id="s-disk-es"), es_brief_dir)
    assert loaded_es is not None
    assert extract_prototype_input_from_brief(SessionState(session_id="sess-en-default"), loaded_es).language == "es"
    # Explicit language_override wins over both Spanish session and Spanish brief.
    assert (
        extract_prototype_input_from_brief(
            SessionState(session_id="sess-es-override", language="es"),
            loaded_es,
            language_override="en",
        ).language
        == "en"
    )

    corrupt_dir = tmp_path / "sess_corrupt"
    corrupt_dir.mkdir()
    (corrupt_dir / "idea_brief.json").write_text("{bad-json", encoding="utf-8")
    with pytest.raises(PrototypeAuthoringError, match=r"invalid idea_brief\.json"):
        load_idea_brief_for_session(SessionState(session_id="s-corrupt"), corrupt_dir)


@pytest.mark.asyncio
async def test_concept_prototype_bundle_grounded_review_and_source_selection(
    config: AppConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ba_agent.idea_brief import brief_to_wire
    from ba_agent.prototype_authoring import author_prototype_ir, extract_prototype_input_from_brief

    services = Services.create(config)
    brief = _sample_idea_brief()
    state = _persist_session(
        services,
        SessionState(session_id="sess-concept-only", title="Concept", idea_brief=brief_to_wire(brief).model_dump()),
    )

    out_dir = config.out_dir(state.session_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Pre-existing spec prototype files must NOT be clobbered
    sentinel = out_dir / "prototype.html"
    sentinel.write_text("SPEC_SENTINEL", encoding="utf-8")
    brief_md = out_dir / "idea_brief.md"
    brief_md.write_text("BRIEF_SENTINEL", encoding="utf-8")

    # Grounded review matches lowercase c1 inside prose evidence + enforces CONCEPT_MAX_SCREENS
    seen_sys_prompts: list[str] = []

    class _ConceptCaller(_ScriptedStrictCaller):
        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            seen_sys_prompts.append(system_prompt)
            if schema_name == "prototype_review":
                return (
                    json.dumps(
                        {
                            "verdict": "revise",
                            "findings": [
                                {
                                    "severity": "major",
                                    "screen_id": "intake_form",
                                    "evidence": "Per c1, duplicate check missing.",
                                    "problem": "Clarify duplicate warning.",
                                },
                                {
                                    "severity": "minor",
                                    "screen_id": "intake_form",
                                    "evidence": "Per c99, invented claim.",
                                    "problem": "Should be dropped.",
                                },
                            ],
                        }
                    ),
                    "Qwen4-35B-A3B-Test",
                )
            return await super().complete_json(
                call_name=call_name,
                schema_name=schema_name,
                schema=schema,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )

    spec_in = extract_prototype_input_from_brief(state, brief)
    _, _, auth_meta = await author_prototype_ir(
        spec_in,
        caller=_ConceptCaller(
            stage1_replies=[_brief_stage1_payload()],
            stage2_scripts={
                "intake_form": [_brief_stage2_payload("intake_form")],
                "triage_queue": [_brief_stage2_payload("triage_queue")],
            },
        ),
        config=config,
        review=True,
    )
    assert "never exceed 6" in seen_sys_prompts[0]
    assert len(auth_meta["review"]["open_findings"]) == 1
    assert auth_meta["review"]["dropped_ungrounded_count"] == 1

    # source="auto" falls back to idea_brief when no FR/US/KPI rows exist
    htmls: list[str] = []
    for eval_flag in ("0", "1"):
        monkeypatch.setenv("BA_EVAL_ENABLED", eval_flag)
        caller = _ScriptedStrictCaller(
            stage1_replies=[_brief_stage1_payload()],
            stage2_scripts={
                "intake_form": [_brief_stage2_payload("intake_form")],
                "triage_queue": [_brief_stage2_payload("triage_queue")],
            },
        )
        res = await generate_prototype_for_session(services, state, source="auto", caller=caller, run_chromium=False)
        assert res.prototype.source_kind == "idea_brief"
        assert res.lint_report.ok, res.lint_report.errors
        assert {w.name for w in res.written} == {
            "concept_prototype.html",
            "concept_prototype_ir.json",
            "concept_prototype_coverage.json",
            "concept_prototype_metadata.json",
        }
        assert res.metadata["source_kind"] == "idea_brief"
        assert "ready" in res.metadata["brief_readiness"]
        assert "missing" in res.metadata["brief_readiness"]
        assert res.metadata["unconfirmed_claim_ids"] == ["c4"]
        assert res.metadata["scope_out_count"] == 1
        assert res.metadata["open_objections_count"] == 1
        assert res.metadata["clipped_claim_ids"] == []
        assert res.metadata["title_clipped"] is False
        assert res.metadata["hypothesis_clipped"] is False
        htmls.append((out_dir / "concept_prototype.html").read_text(encoding="utf-8"))
    assert htmls[0] == htmls[1]
    assert sentinel.read_text(encoding="utf-8") == "SPEC_SENTINEL"
    assert brief_md.read_text(encoding="utf-8") == "BRIEF_SENTINEL"

    # Explicit source="idea_brief" works even when FR/US/KPI rows exist; source="auto" stays on "spec"
    mixed = _build_finished_session(session_id="sess-mixed-source")
    mixed.idea_brief = brief_to_wire(brief).model_dump()
    mixed = _persist_session(services, mixed)
    wire = copy.deepcopy(ORDER_CHECKOUT_WIRE)
    spec_res = await generate_prototype_for_session(
        services,
        mixed,
        source="auto",
        caller=_ScriptedStrictCaller(
            stage1_replies=[_stage1_payload_from_wire(wire)],
            stage2_scripts={s["id"]: [_stage2_payload_for_screen(wire, s["id"])] for s in wire["screens"]},
        ),
        run_chromium=False,
    )
    assert spec_res.prototype.source_kind == "spec"
    concept_res = await generate_prototype_for_session(
        services,
        mixed,
        source="idea_brief",
        caller=_ScriptedStrictCaller(
            stage1_replies=[_brief_stage1_payload()],
            stage2_scripts={
                "intake_form": [_brief_stage2_payload("intake_form")],
                "triage_queue": [_brief_stage2_payload("triage_queue")],
            },
        ),
        run_chromium=False,
    )
    assert concept_res.prototype.source_kind == "idea_brief"
    assert (config.out_dir(mixed.session_id) / "prototype.html").is_file()
    assert (config.out_dir(mixed.session_id) / "concept_prototype.html").is_file()

    # Neither spec rows nor idea_brief -> PrototypeAuthoringError
    empty_state = SessionState(session_id="sess-nothing")
    with pytest.raises(PrototypeAuthoringError, match="neither"):
        await generate_prototype_for_session(services, empty_state, source="auto", run_chromium=False)


def test_concept_cli_http_and_export_include_concept(config: AppConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    import io
    import zipfile

    from fastapi.testclient import TestClient

    from ba_agent import cli, prototype_authoring
    from ba_agent.idea_brief import Claim, IdeaBrief, brief_to_wire
    from ba_agent.server.app import create_app

    services = Services.create(config)
    brief = _sample_idea_brief()
    mixed = _build_finished_session(session_id="sess-http-concept")
    mixed.idea_brief = brief_to_wire(brief).model_dump()
    mixed = _persist_session(services, mixed)

    only_brief = _persist_session(
        services,
        SessionState(session_id="sess-http-brief-only", idea_brief=brief_to_wire(brief).model_dump()),
    )

    bad_brief_sess = _persist_session(
        services,
        SessionState(
            session_id="sess-http-bad-brief",
            idea_brief=brief_to_wire(
                IdeaBrief(
                    title="Inferred Only",
                    claims=[Claim(id="c1", field="problem", text="Guess", status="inferred", proposed_by="model")],
                )
            ).model_dump(),
        ),
    )

    class _FakeGatewayCaller:
        def __init__(self, _services: Any, state: SessionState, **_: Any) -> None:
            self._state = state

        async def complete_json(
            self,
            *,
            call_name: str,
            schema_name: str,
            schema: dict[str, Any],
            system_prompt: str,
            user_prompt: str,
        ) -> tuple[str, str]:
            del schema, system_prompt, user_prompt
            if schema_name == "screen_plan":
                return json.dumps(_brief_stage1_payload()), "Qwen4-35B-A3B-Test"
            sid = "intake_form" if "intake_form" in call_name else "triage_queue"
            return json.dumps(_brief_stage2_payload(sid)), "Qwen4-35B-A3B-Test"

    monkeypatch.setattr(prototype_authoring, "GatewayStrictJsonCaller", _FakeGatewayCaller)
    monkeypatch.setattr(cli, "get_config", lambda: config)

    # CLI --source idea_brief succeeds, bad brief exits non-zero
    assert cli.main(["prototype", "generate", mixed.session_id, "--source", "idea_brief", "--no-chromium"]) == 0
    assert (config.out_dir(mixed.session_id) / "concept_prototype.html").is_file()
    assert (
        cli.main(["prototype", "generate", bad_brief_sess.session_id, "--source", "idea_brief", "--no-chromium"]) == 1
    )

    app = create_app(config)
    with TestClient(app) as client:
        # source="auto" on brief-only session selects idea_brief
        r1 = client.post(
            f"/api/sessions/{only_brief.session_id}/prototype",
            json={"source": "auto", "run_chromium": False},
        )
        assert r1.status_code == 200, r1.text
        body1 = r1.json()
        assert body1["source_kind"] == "idea_brief"
        assert body1["html_url"] == f"/api/artifacts/{only_brief.session_id}/concept_prototype.html"

        # source="idea_brief" on mixed session
        r2 = client.post(
            f"/api/sessions/{mixed.session_id}/prototype",
            json={"source": "idea_brief", "run_chromium": False},
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["source_kind"] == "idea_brief"

        # Invalid brief -> 409
        r3 = client.post(
            f"/api/sessions/{bad_brief_sess.session_id}/prototype",
            json={"source": "idea_brief", "run_chromium": False},
        )
        assert r3.status_code == 409

        # Export ZIP excludes concept_prototype* by default, includes with ?include_concept=true
        z_default = client.get(f"/api/sessions/{only_brief.session_id}/export")
        assert z_default.status_code == 200
        with zipfile.ZipFile(io.BytesIO(z_default.content)) as zf:
            names = zf.namelist()
        assert not any(n.startswith(("concept_prototype_", "concept_prototype.")) for n in names)

        z_opt_in = client.get(f"/api/sessions/{only_brief.session_id}/export?include_concept=true")
        assert z_opt_in.status_code == 200
        with zipfile.ZipFile(io.BytesIO(z_opt_in.content)) as zf:
            names_in = zf.namelist()
        assert "concept_prototype.html" in names_in
        assert "concept_prototype_ir.json" in names_in


def test_extract_actors_from_brief_breaks_before_copulas() -> None:
    from ba_agent.idea_brief import Claim, IdeaBrief
    from ba_agent.prototype_authoring import _extract_actors_from_brief

    def _brief_with_actors(text: str) -> IdeaBrief:
        return IdeaBrief(
            title="Actor Check",
            claims=[
                Claim(
                    id="c1",
                    field="actors",
                    text=text,
                    status="confirmed",
                    proposed_by="user",
                    source_turns=[0],
                )
            ],
        )

    assert _extract_actors_from_brief(
        _brief_with_actors("Insurance brokers are the primary users; the claims manager is responsible for sign-off")
    ) == ["insurance_brokers", "claims_manager"]
    assert _extract_actors_from_brief(
        _brief_with_actors(
            "Los corredores de seguros son los usuarios principales; el ajustador de siniestros es quien revisa"
        )
    ) == ["corredores_de_seguros", "ajustador_de_siniestros"]
    assert _extract_actors_from_brief(_brief_with_actors("Warehouse advisors / gestores de siniestros")) == [
        "warehouse_advisors",
        "gestores_de_siniestros",
    ]
