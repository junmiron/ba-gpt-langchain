"""Tests for the opt-in evaluation harness (JSONL always + optional Langfuse forwarding)."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from ba_agent.artifacts.html import build_html
from ba_agent.config import AppConfig
from ba_agent.diagram_renderers import RenderResult
from ba_agent.eval_harness import (
    Eval,
    JsonlEval,
    LangfuseForwarder,
    NoOpEval,
    get_eval,
    use_eval,
)
from ba_agent.models import StructuredResult
from ba_agent.roles.diagram import generate_diagrams
from ba_agent.schemas import DiagramDraft, DiagramSet, SessionState
from ba_agent.services import Services


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_eval_disabled_by_default_is_noop_and_writes_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("BA_EVAL_ENABLED", raising=False)
    monkeypatch.setenv("BA_EVAL_DIR", str(tmp_path))

    ev = get_eval()
    assert isinstance(ev, NoOpEval)
    assert isinstance(ev, Eval)

    with ev.run("run-off", {"variant": "A"}) as run_obs:
        run_obs.update(extra="ignored")
        with ev.stage("diagram.author", prompt_version="abc") as st_obs:
            st_obs.update(detail="ignored")
            with ev.llm_call("diagram:generate", "local-model", "abc") as gen_obs:
                gen_obs.update(tokens_in=10)
            ev.score("lint_ok_first_try", True, scope="stage")

    assert list(tmp_path.iterdir()) == []


def test_eval_enabled_writes_jsonl_nesting_and_prompt_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BA_EVAL_ENABLED", "1")
    monkeypatch.setenv("BA_EVAL_DIR", str(tmp_path))
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)

    ev = get_eval()
    assert isinstance(ev, JsonlEval)

    with ev.run("run:alpha/01", {"variant": "B_ir", "repetition": 1}):
        with ev.stage("diagram.author", prompt_version="pv-1234", session_id="run:alpha/01"):
            with ev.llm_call("diagram:generate", "qwen-coder", "") as gen_obs:
                gen_obs.update(tokens_in=120, tokens_out=45, attempts=1)
            ev.score("lint_ok_first_try", True, scope="stage")
        ev.score("qa_ok", True, scope="trace")

    run_file = tmp_path / "run_alpha_01" / "run.jsonl"
    assert run_file.exists()
    events = _read_jsonl(run_file)
    assert [e["event"] for e in events] == [
        "run_start",
        "llm_call",
        "score",
        "stage",
        "score",
        "run_end",
    ]
    llm_ev = events[1]
    assert llm_ev["stage"] == "diagram.author"
    assert llm_ev["prompt_version"] == "pv-1234"
    assert llm_ev["attrs"]["tokens_in"] == 120
    assert llm_ev["latency_ms"] >= 0
    assert events[5]["ok"] is True
    assert events[5]["meta"] if "meta" in events[5] else events[0]["meta"] == {"variant": "B_ir", "repetition": 1}


def test_eval_records_exception_and_reraises_while_isolating_langfuse_errors(tmp_path: Path) -> None:
    class _BrokenLangfuseClient:
        @contextmanager
        def start_as_current_observation(self, **_kwargs: Any):
            raise RuntimeError("langfuse network timeout")
            yield  # pragma: no cover

        def score_current_trace(self, **_kwargs: Any) -> None:
            raise ConnectionError("langfuse unavailable")

        def score_current_span(self, **_kwargs: Any) -> None:
            raise ConnectionError("langfuse unavailable")

        def flush(self) -> None:
            raise OSError("flush failed")

    forwarder = LangfuseForwarder(client=_BrokenLangfuseClient())
    ev = JsonlEval(tmp_path, forwarder=forwarder)

    with pytest.raises(ValueError, match="boom"), ev.run("run-err", {"variant": "C"}):
        ev.score("coverage_gaps", 2, scope="trace")
        with ev.stage("diagram.author"):
            raise ValueError("boom")

    events = _read_jsonl(tmp_path / "run-err" / "run.jsonl")
    stage_ev = next(e for e in events if e["event"] == "stage")
    end_ev = next(e for e in events if e["event"] == "run_end")
    assert stage_ev["ok"] is False
    assert "ValueError: boom" in (stage_ev["error"] or "")
    assert end_ev["ok"] is False
    assert "ValueError: boom" in (end_ev["error"] or "")


def test_langfuse_forwarder_forwards_trace_generation_and_scores(tmp_path: Path) -> None:
    calls: list[tuple[str, Any]] = []

    class _Obs:
        def __init__(self, label: str) -> None:
            self.label = label

        def update(self, **kwargs: Any) -> None:
            calls.append(("update", self.label, kwargs))

    class _FakeLangfuseClient:
        @contextmanager
        def start_as_current_observation(self, **kwargs: Any):
            calls.append(("start", kwargs))
            yield _Obs(str(kwargs.get("name")))

        def update_current_trace(self, **kwargs: Any) -> None:
            calls.append(("update_trace", kwargs))

        def score_current_trace(self, **kwargs: Any) -> None:
            calls.append(("score_trace", kwargs))

        def score_current_span(self, **kwargs: Any) -> None:
            calls.append(("score_span", kwargs))

        def flush(self) -> None:
            calls.append(("flush", None))

    forwarder = LangfuseForwarder(client=_FakeLangfuseClient())
    ev = JsonlEval(tmp_path, forwarder=forwarder)

    with use_eval(ev), get_eval().run("run-lf", {"variant": "C_ir_review", "repetition": 2}):
        with get_eval().stage("diagram.review", prompt_version="v-abc"):
            with get_eval().llm_call("review", "qwen", "v-abc") as obs:
                obs.update(tokens_in=50, tokens_out=20)
            get_eval().score("lint_ok_first_try", True, scope="stage")
        get_eval().score("fix_rounds", 1, scope="trace")

    assert any(c[0] == "start" and c[1].get("as_type") == "generation" for c in calls)
    assert any(
        c[0] == "score_span" and c[1].get("name") == "lint_ok_first_try" and c[1].get("data_type") == "BOOLEAN"
        for c in calls
    )
    assert any(c[0] == "score_trace" and c[1].get("name") == "fix_rounds" and c[1].get("value") == 1.0 for c in calls)
    assert ("flush", None) in calls


def test_pipeline_output_is_byte_identical_with_eval_on_and_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sample_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 60"><rect width="120" height="60"/><text x="10" y="30">StartOrder</text></svg>'

    async def _fake_chain(*_args: Any, **_kwargs: Any):
        from ba_agent.diagram_renderers import Outcome

        return Outcome(
            result=RenderResult(svg=sample_svg, renderer="fake-mmdc", renderer_version="1.0"),
            attempts=(),
            error=None,
        )

    monkeypatch.setattr("ba_agent.roles.diagram.render_with_chain", _fake_chain)

    class _FakeGateway:
        usage: dict[str, Any] = {
            "calls": 0,
            "failures": 0,
            "prompt_chars": 0,
            "completion_chars": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }

        async def structured(self, _schema: Any, **_kwargs: Any) -> StructuredResult:
            with get_eval().llm_call("diagram:generate", "fake-model", ""):
                return StructuredResult(
                    parsed=DiagramSet(
                        diagrams=[
                            DiagramDraft(
                                title="Order Flow",
                                diagram_type="flowchart",
                                code="flowchart TD\nA[StartOrder] --> B[End]",
                                notes="Simple flow",
                            )
                        ]
                    ),
                    method="json_schema",
                    attempts=1,
                    latency_ms=12,
                    model="fake-model",
                )

    def _run_once(root_dir: Path, enabled: bool) -> tuple[list[dict[str, Any]], bytes]:
        if enabled:
            monkeypatch.setenv("BA_EVAL_ENABLED", "1")
            monkeypatch.setenv("BA_EVAL_DIR", str(root_dir / "eval"))
            # Unreachable Langfuse must never fail or alter pipeline output.
            monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
            monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
            monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:1")
        else:
            monkeypatch.delenv("BA_EVAL_ENABLED", raising=False)
            monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
            monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)

        cfg = AppConfig()
        cfg.paths.outputs_dir = root_dir / "outputs"
        cfg.paths.state_dir = root_dir / "state"
        services = Services.create(cfg)
        services.gateway = _FakeGateway()  # type: ignore[assignment]
        state = SessionState(
            session_id="sess-parity", title="Order Spec", spec_markdown="# Order Spec\n\n## 7.2 Process Diagram\n"
        )

        with get_eval().run(state.session_id, {"variant": "A_mermaid_text"}):
            diagrams = asyncio.run(generate_diagrams(services, state))

        html_bytes = build_html("Order Spec", state.spec_markdown, diagrams).encode("utf-8")
        return diagrams, html_bytes

    diagrams_off, html_off = _run_once(tmp_path / "off", False)
    diagrams_on, html_on = _run_once(tmp_path / "on", True)

    assert diagrams_off == diagrams_on
    assert html_off == html_on
    assert not (tmp_path / "off" / "eval").exists()
    jsonl_events = _read_jsonl(tmp_path / "on" / "eval" / "sess-parity" / "run.jsonl")
    assert any(e["event"] == "score" and e["name"] == "lint_ok_first_try" and e["value"] is True for e in jsonl_events)
    assert any(e["event"] == "llm_call" and e["stage"] == "diagram.author" for e in jsonl_events)


def test_compare_runs_aggregates_variants(tmp_path: Path) -> None:
    scripts_eval = Path(__file__).resolve().parents[1] / "scripts" / "eval"
    sys.path.insert(0, str(scripts_eval))
    try:
        import compare_runs  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)

    for variant, run_id, lint_ok, rounds in [
        ("A_mermaid_text", "r1", False, 1),
        ("A_mermaid_text", "r2", True, 0),
        ("B_ir", "r3", True, 0),
        ("B_ir", "r4", True, 0),
    ]:
        p = tmp_path / run_id / "run.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            json.dumps({"event": "run_start", "run_id": run_id, "meta": {"variant": variant}}),
            json.dumps({"event": "llm_call", "run_id": run_id, "attrs": {"tokens_in": 100, "tokens_out": 40}}),
            json.dumps({"event": "score", "run_id": run_id, "name": "lint_ok_first_try", "value": lint_ok}),
            json.dumps({"event": "score", "run_id": run_id, "name": "fix_rounds", "value": rounds}),
            json.dumps({"event": "run_end", "run_id": run_id, "ok": True, "latency_ms": 50.0}),
        ]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = compare_runs.summarize_runs(tmp_path)
    assert summary["A_mermaid_text"]["bool_scores"]["lint_ok_first_try"]["passed"] == 1
    assert summary["B_ir"]["bool_scores"]["lint_ok_first_try"]["rate"] == 1.0
    assert summary["B_ir"]["num_scores"]["fix_rounds"]["mean"] == 0.0
    md = compare_runs.format_markdown_table(summary)
    assert "A_mermaid_text" in md and "B_ir" in md
