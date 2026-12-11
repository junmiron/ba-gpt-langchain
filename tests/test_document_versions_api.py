"""Read surfaces for the document version timeline (change task 3.2).

The delta spec ``document-versioning`` — *read surfaces are metadata-first* — requires a list
endpoint that answers "what happened" without shipping the markdown bytes, and a per-``seq``
endpoint that returns the full row on explicit request. Both are read-only. This suite pins
that contract against a real in-process app (the house ``{session_id}`` convention), not a mock.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ba_agent.server.app import create_app
from ba_agent.store import ConsistencyReportRow
from ba_agent.versioning import VersionRecorder
from conftest import FakeGateway


def _seed(app) -> str:
    """Record a small timeline through the manager's own store — the one the endpoints read."""
    store = app.state.manager.services.store
    state = store.create_session(brief="Claims portal for brokers")
    recorder = VersionRecorder(store)
    for boundary, kind, markdown in (
        ("publish", "stored", "# Spec v1\n"),
        ("review_round", "critic_seen", "# Spec v1 (review)\n"),
    ):
        row = recorder.record(state, boundary, kind, markdown)
        assert row is not None
        store.save_state_and_version(state, row)
    row = recorder.record(
        state,
        "deliver",
        "shipped",
        "# Spec final\n",
        sealed=True,
        source="human",
        approved_at="2026-12-10T00:00:00.000+00:00",
        notes="ship it",
    )
    assert row is not None
    store.save_state_and_version(state, row)
    return state.session_id


@pytest.fixture()
def version_env(config, monkeypatch):
    """An in-process app over the throwaway ``config`` root, with one versioned session seeded."""
    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: FakeGateway())
    app = create_app(config)
    client = TestClient(app)
    # Entering the context runs the lifespan, which builds the SessionManager the routes need.
    client.__enter__()
    try:
        yield client, _seed(app)
    finally:
        client.__exit__(None, None, None)


def test_list_versions_is_metadata_first(version_env):
    client, session_id = version_env
    body = client.get(f"/api/sessions/{session_id}/versions").json()
    # one metadata row per boundary, and no markdown column anywhere
    assert len(body["versions"]) == 3
    for row in body["versions"]:
        assert "markdown" not in row
        assert {"seq", "boundary", "kind", "sha256", "bytes"} <= set(row)
    # the seal and the derived staleness state ride along
    assert body["seal"]["source"] == "human"
    assert body["seal"]["boundary"] == "deliver"
    assert body["staleness"] == "current"


def test_per_seq_returns_the_full_row_with_markdown(version_env):
    client, session_id = version_env
    row = client.get(f"/api/sessions/{session_id}/versions/3").json()
    assert row["markdown"] == "# Spec final\n"
    assert row["boundary"] == "deliver"
    assert row["sealed"] == 1


def test_versions_of_unknown_session_is_404(version_env):
    client, _ = version_env
    assert client.get("/api/sessions/no-such-session/versions").status_code == 404
    assert client.get("/api/sessions/no-such-session/versions/1").status_code == 404


def test_per_seq_of_unknown_seq_is_404(version_env):
    client, session_id = version_env
    assert client.get(f"/api/sessions/{session_id}/versions/99").status_code == 404


def test_read_surfaces_do_not_mutate(version_env):
    """Both endpoints are read-only: a repeat list call returns the identical timeline."""
    client, session_id = version_env
    first = client.get(f"/api/sessions/{session_id}/versions").json()
    second = client.get(f"/api/sessions/{session_id}/versions").json()
    assert first == second


# -- consistency reports (OpenSpec change add-consistency-check-review, task 4.2) ----


@pytest.fixture()
def report_env(config, monkeypatch):
    """A session with one Mode 3 report recorded against its rebuilt deliver row."""
    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: FakeGateway())
    app = create_app(config)
    client = TestClient(app)
    client.__enter__()
    try:
        store = app.state.manager.services.store
        state = store.create_session(brief="Claims portal for brokers")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "deliver", "shipped", "# Spec final\n")
        assert row is not None
        store.save_state_and_version(state, row)
        report_row = ConsistencyReportRow(
            report_id="rep-test-0001",
            mode="post_edit",
            target_sha256=row.sha256,
            base_seq=row.seq,
            base_sha256=row.sha256,
            report_json=json.dumps(
                {
                    "report_id": "rep-test-0001",
                    "mode": "post_edit",
                    "status": "complete",
                    "degraded": False,
                    "changed_count": 1,
                    "changed_section_ids": ["2-functional-requirements"],
                    "sections": [],
                    "findings": [
                        {
                            "id": "f-0001",
                            "kind": "section_changed",
                            "detector": "deterministic:section_diff",
                            "severity": "info",
                            "audience": "owner",
                            "status": "open",
                            "source_mode": "mode3_post_edit",
                            "statements": [],
                        }
                    ],
                    "created_at": "2026-12-11T00:00:00.000+00:00",
                }
            ),
            created_at="2026-12-11T00:00:00.000+00:00",
        )
        rebuilt = recorder.record(state, "post_edit", "rebuilt", "# Spec final, edited\n")
        assert rebuilt is not None
        store.save_state_and_version(state, rebuilt, report_row=report_row)
        yield client, state.session_id, "rep-test-0001"
    finally:
        client.__exit__(None, None, None)


def test_consistency_report_endpoint_returns_the_report_with_findings(report_env):
    client, session_id, report_id = report_env
    body = client.get(f"/api/sessions/{session_id}/consistency/reports/{report_id}").json()
    assert body["report_id"] == report_id
    assert body["mode"] == "post_edit"
    report = body["report"]
    assert report["status"] == "complete"
    assert [f["kind"] for f in report["findings"]] == ["section_changed"]


def test_consistency_report_endpoint_is_read_only(report_env):
    """Task 4.2: a repeat call returns the identical report — the read never mutates it."""
    client, session_id, report_id = report_env
    url = f"/api/sessions/{session_id}/consistency/reports/{report_id}"
    first = client.get(url).json()
    second = client.get(url).json()
    assert first == second


def test_consistency_report_endpoint_404s_on_unknown_id(report_env):
    client, session_id, report_id = report_env
    # unknown report id under a real session
    missing = client.get(f"/api/sessions/{session_id}/consistency/reports/does-not-exist")
    assert missing.status_code == 404
    # a real report id under an unknown session
    unknown_session = client.get(f"/api/sessions/nope/consistency/reports/{report_id}")
    assert unknown_session.status_code == 404
