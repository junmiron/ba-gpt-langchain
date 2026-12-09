"""Instrument honesty for the critic schema and durability for the driver log (task 4.1, F31-6/F31-7)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from ba_agent.schemas import CriticVerdict


def test_degraded_is_not_offered_to_the_model_schema() -> None:
    """F31-6: `degraded` is our post-parse fallback marker. Advertising it in the JSON schema we
    embed in the critic's system prompt invited a rung to forge its own degraded verdict."""
    schema = CriticVerdict.model_json_schema()
    assert "degraded" not in schema.get("properties", {}), schema
    for definition in schema.get("$defs", {}).values():
        assert "degraded" not in definition.get("properties", {}), definition
    # the fields the critic legitimately answers for are untouched
    assert {"status", "issues", "summary"} <= set(schema.get("properties", {})), schema


def test_the_python_side_marker_still_works() -> None:
    verdict = CriticVerdict.model_validate({"status": "complete", "summary": "x", "degraded": True})
    assert verdict.degraded is True
    stray = CriticVerdict.model_validate({"status": "complete", "forgery": 1})
    assert stray.degraded is False


def _load_driver():
    script = Path(__file__).resolve().parents[1] / "scripts" / "e2e_lmstudio.py"
    spec = importlib.util.spec_from_file_location("e2e_lmstudio_under_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module  # type: ignore[no-any-return]


def test_every_driver_line_lands_in_the_per_run_log_file(tmp_path: Path) -> None:
    """F31-7: the durability record must not depend on the shell remembering `> leg.log`."""
    driver = _load_driver()
    log_file = tmp_path / "e2e_driver_test.log"
    driver._DRIVER_LOG = log_file
    try:
        driver.log("config source: X sha256=deadbeef; deadline_minutes=45.0")
        driver.log("server up on :47831")
    finally:
        driver._DRIVER_LOG = None
    text = log_file.read_text(encoding="utf-8")
    assert "config source" in text and "server up" in text, text


def test_log_survives_without_a_driver_log_file(tmp_path: Path) -> None:
    driver = _load_driver()
    driver._DRIVER_LOG = tmp_path / "missing-dir" / "nested.log"  # unopenable on purpose
    try:
        driver.log("still prints, never sinks the leg")  # OSError swallowed by design
    finally:
        driver._DRIVER_LOG = None
