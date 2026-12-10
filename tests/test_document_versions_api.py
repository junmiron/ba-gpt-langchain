"""Read surfaces for the document version timeline (change task 3.2).

The delta spec ``document-versioning`` — *read surfaces are metadata-first* — requires a list
endpoint that answers "what happened" without shipping the markdown bytes, and a per-``seq``
endpoint that returns the full row on explicit request. Both are read-only. This suite pins
that contract against a real in-process app (the house ``{session_id}`` convention), not a mock.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ba_agent.server.app import create_app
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
