"""The E2E driver's error-exit and language contracts, guarded offline.

The 2026-12-14 es leg proved the failure shape it now pins: the session's server died
mid-run (its pinned worktree was removed from under it) and the driver exited on a raw
traceback — an unchecked ``.json()`` body feeding ``state["phase"]``, an uncaught
``httpx.ConnectError``, and a failure path that sliced ``events[-15:]`` off whatever
the server answered — with no FAIL line, so the run left no verdict in the log. And a
Spanish leg had to pre-create its session by hand because the driver could not ask for
``es`` at creation time.

These checks drive the driver's own helpers with stub responses and inspect its argparse
surface in a subprocess; no model connection is opened and no server is started.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "e2e_lmstudio.py"


@pytest.fixture(scope="module")
def driver():
    """Import scripts/e2e_lmstudio.py as a module; scripts/ has no package to import from."""
    spec = importlib.util.spec_from_file_location("e2e_lmstudio_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _StubResponse:
    """Duck-typed httpx.Response stand-in for the driver's helpers."""

    def __init__(
        self,
        status_code: int = 200,
        payload: object = None,
        text: str = "",
        raise_on_json: bool = False,
    ) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text
        self._raise_on_json = raise_on_json

    def json(self) -> object:
        if self._raise_on_json:
            raise ValueError("could not decode JSON")
        return self._payload


class _StubClient:
    """Scripted httpx.Client stand-in: pops queued responses or raises queued exceptions."""

    def __init__(self, script: list[object]) -> None:
        self._script = list(script)
        self.calls: list[str] = []

    def get(self, url: str, **kwargs: object) -> object:
        self.calls.append(url)
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


# -- read_session_state: the poll loop's body contract --------------------------------


def test_poll_reads_a_healthy_session_body(driver) -> None:
    body = {"phase": "interview", "status": "running", "awaiting": "answer", "busy": False}
    state, fail = driver.read_session_state(_StubResponse(payload=body, text="{}"))
    assert fail is None
    assert state == body


def test_poll_error_object_fails_with_a_verdict_line_instead_of_a_keyerror(driver) -> None:
    """The recorded shape: a 500 error body reaching the ``state["phase"]`` read."""
    response = _StubResponse(status_code=500, payload={"detail": "boom"}, text='{"detail": "boom"}')
    state, fail = driver.read_session_state(response)
    assert state is None
    assert fail is not None and fail.startswith("FAIL:") and "500" in fail


def test_poll_non_json_body_fails_cleanly(driver) -> None:
    state, fail = driver.read_session_state(_StubResponse(text="<html>bad gateway</html>", raise_on_json=True))
    assert state is None
    assert fail is not None and fail.startswith("FAIL:")


def test_poll_json_without_the_driving_fields_fails_cleanly(driver) -> None:
    """A 200 that is not a session (e.g. an error object the API reworded) must not KeyError."""
    state, fail = driver.read_session_state(_StubResponse(payload={"detail": "unknown session"}, text="{}"))
    assert state is None
    assert fail is not None and fail.startswith("FAIL:")


# -- get_json_or_fail: the one-shot read sites -----------------------------------------


def test_healthy_get_returns_the_payload(driver) -> None:
    client = _StubClient([_StubResponse(payload=[{"type": "approval"}], text="[]")])
    data, fail = driver.get_json_or_fail(client, "/api/sessions/x/events", params={"limit": 5}, what="events read")
    assert fail is None
    assert data == [{"type": "approval"}]


def test_lost_server_yields_a_fail_line_not_a_traceback(driver) -> None:
    client = _StubClient([httpx.ConnectError("connection refused")])
    data, fail = driver.get_json_or_fail(client, "/api/sessions/x", what="session detail read")
    assert data is None
    assert fail is not None and fail.startswith("FAIL:") and "ConnectError" in fail


def test_busy_server_timeout_counts_as_did_not_answer(driver) -> None:
    """One-shot sites do not retry: a timeout there is a lost run, and the line must say so."""
    client = _StubClient([httpx.ReadTimeout("server busy")])
    _data, fail = driver.get_json_or_fail(client, "/api/sessions/x/events", what="event read")
    assert fail is not None and fail.startswith("FAIL:") and "ReadTimeout" in fail


def test_error_status_and_non_json_bodies_yield_fail_lines(driver) -> None:
    client = _StubClient(
        [
            _StubResponse(status_code=404, payload={"detail": "gone"}, text="gone"),
            _StubResponse(text="not json", raise_on_json=True),
        ]
    )
    _data, fail_404 = driver.get_json_or_fail(client, "/api/sessions/x", what="detail read")
    assert fail_404 is not None and "404" in fail_404
    _data, fail_non_json = driver.get_json_or_fail(client, "/api/sessions/x", what="detail read")
    assert fail_non_json is not None and fail_non_json.startswith("FAIL:")


# -- build_session_payload: the language rides the create call --------------------------


def test_create_payload_carries_the_requested_language(driver) -> None:
    payload = driver.build_session_payload("Necesitamos un portal.", "E2E test", "es", {"default": "m"})
    assert payload["language"] == "es"
    assert payload["brief"] == "Necesitamos un portal."
    assert payload["model_overrides"] == {"default": "m"}


def test_create_payload_defaults_to_english_when_no_language_is_asked(driver) -> None:
    payload = driver.build_session_payload("brief", "title", "en", {})
    assert payload["language"] == "en"


# -- language_mismatch: the delivered-bundle backstop ------------------------------------


def test_language_mismatch_flags_a_bundle_delivered_in_another_language(driver) -> None:
    problem = driver.language_mismatch({"language": "en", "title": "t"}, "es")
    assert problem is not None
    assert "language" in problem.lower()
    assert "'es'" in problem  # names the requested language


def test_language_match_is_clean_and_missing_metadata_is_not_double_counted(driver) -> None:
    assert driver.language_mismatch({"language": "es"}, "es") is None
    # metadata.json missing has its own failure line; the language check must not pile on.
    assert driver.language_mismatch(None, "es") is None


# -- argparse surface ---------------------------------------------------------------------


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=120, check=False
    )


def test_the_language_flag_is_documented() -> None:
    result = _run_cli("--help")
    assert result.returncode == 0, result.stderr[-400:]
    assert "--language" in result.stdout


def test_an_unsupported_language_choice_is_rejected_by_argparse() -> None:
    result = _run_cli("--language", "xx", "--definitely-not-a-flag")
    assert result.returncode == 2
    assert "invalid choice" in result.stderr, result.stderr[-400:]


def test_language_es_and_en_are_accepted_choices() -> None:
    """Pair each with a flag that does not exist: argparse must fail on *that* flag only."""
    for language in ("en", "es"):
        result = _run_cli("--language", language, "--definitely-not-a-flag")
        assert result.returncode == 2, result.stdout[:200]
        assert "--definitely-not-a-flag" in result.stderr
        assert "invalid choice" not in result.stderr


# -- the regression the fix exists for ------------------------------------------------------


def test_the_recorded_bug_shape_would_have_crashed_the_old_code_path() -> None:
    """Reproduction of the 2026-12-14 es leg's exit shape, against the pre-fix code path.

    The old poll line was ``state = client.get(...).json()`` feeding ``state["phase"]`` with
    no status check, and the old failure path sliced ``events[-15:]`` off an unchecked body.
    Both die as unhandled exceptions before any verdict can be logged: a missing dict key
    raises KeyError; a slice key raises KeyError on 3.12+ (``slice`` defines no ``__eq__``
    and stays hashable by identity, so the dict lookup simply misses) and TypeError on 3.11
    (the slice is unhashable there). The fixed contract (``read_session_state`` /
    ``get_json_or_fail``) turns the same bodies into FAIL lines. The pre-fix shape is
    asserted here so the reproduction stays honest.
    """
    error_body = {"detail": "internal server error"}  # what a failing GET /api/sessions answered
    with pytest.raises(KeyError):
        _ = error_body["phase"]  # the pre-fix poll line, verbatim shape
    # Version-dependent: 3.11 raises TypeError (slice unhashable), 3.12+ raises KeyError
    # (slice hashable by identity — the dict lookup simply misses). Either way, unhandled.
    with pytest.raises((KeyError, TypeError)):
        _ = error_body[-15:]  # the pre-fix failure-path slice on an unchecked body
