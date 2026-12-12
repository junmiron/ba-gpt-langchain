"""Mode 3 store contract: the ``consistency_reports`` table, atomicity, and the read helpers.

Covers the OpenSpec change ``add-consistency-check-review`` slice 1, store half (change tasks
1.1-1.3): the DDL ships with NO ``SCHEMA_VERSION`` bump (an old build opens the database
unchanged), the report and the deliver row commit atomically in one transaction, and the read
helpers round-trip the report JSON. The engine hook and the owner scenarios live in
``tests/test_consistency_mode3_engine.py``.

Environment discipline: ``unset BA_CONFIG && unset PYTHONPATH`` before the run.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from ba_agent.store import (
    _CONSISTENCY_REPORTS_DDL,
    SCHEMA,
    SCHEMA_VERSION,
    ConsistencyReportRow,
    Store,
)
from ba_agent.versioning import VersionRecorder


def _pre_consistency_schema() -> str:
    """The current schema minus the consistency block — a true pre-change layout fixture."""
    stripped = SCHEMA.replace(_CONSISTENCY_REPORTS_DDL, "")
    assert "consistency_reports" not in stripped
    return stripped


def _report_row(session_sha: str, **overrides) -> ConsistencyReportRow:
    """A minimal report row carrier; overrides fill the columns a test cares about."""
    kwargs = {
        "report_id": "rep-1",
        "mode": "post_edit",
        "target_sha256": session_sha,
        "report_json": json.dumps(
            {"changed_count": 2, "findings": [{"kind": "section_changed"}], "status": "complete"}
        ),
    }
    kwargs.update(overrides)
    return ConsistencyReportRow(**kwargs)


# -- 1.1 the table ships with no schema-version bump ---------------------------


def test_the_consistency_table_is_created_and_the_version_stamp_is_untouched(tmp_path):
    """A fresh store creates the table; ``SCHEMA_VERSION`` stays 4 (no bump, no migration)."""
    store = Store(tmp_path / "t.sqlite")
    try:
        names = {row[0] for row in store._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "consistency_reports" in names
        assert SCHEMA_VERSION == 4, "the DDL must ship with NO SCHEMA_VERSION bump (design D4)"
        assert store.schema_version == 4
    finally:
        store.close()


def test_an_old_build_opens_a_database_that_already_has_report_rows(tmp_path, monkeypatch):
    """The ratchet compares version stamps only: a build without the table opens the DB unchanged.

    The store opened by the *old* build is simulated by removing the block from ``SCHEMA``
    (the same discipline ``tests/test_document_versions.py`` uses for the v3 layout): the
    database keeps its report rows, the stamp stays 4, and nothing about the open refuses.
    """
    db = tmp_path / "t.sqlite"
    fresh = Store(db)
    try:
        state = fresh.create_session(brief="old build")
        recorder = VersionRecorder(fresh)
        row = recorder.record(state, "post_edit", "rebuilt", "# v1\n")
        assert row is not None
        fresh.save_state_and_version(state, row, report_row=_report_row(row.sha256))
    finally:
        fresh.close()

    import ba_agent.store as store_module

    monkeypatch.setattr(store_module, "SCHEMA", _pre_consistency_schema())
    old_build = Store(db)  # must not raise: the stamp is unchanged, the table is simply invisible
    try:
        assert old_build.schema_version == 4
        count = old_build._conn.execute(
            "SELECT COUNT(*) FROM consistency_reports WHERE session_id=?", (state.session_id,)
        ).fetchone()[0]
        assert count == 1  # the rows survive an old-build open: derived data, never touched
    finally:
        old_build.close()


# -- 1.2 report and deliver row commit atomically -------------------------------


def test_report_and_deliver_row_commit_in_one_transaction(tmp_path):
    """The report lands with ``target_seq`` = the deliver row's allocated seq, same transaction."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="atomic")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "post_edit", "rebuilt", "# v1\n")
        assert row is not None
        report = _report_row(row.sha256, report_id="rep-atomic")
        store.save_state_and_version(state, row, report_row=report)

        assert report.target_seq == row.seq
        versions = store.list_versions(state.session_id)
        assert [v["seq"] for v in versions] == [row.seq]
        stored = store.get_consistency_report(state.session_id, "rep-atomic")
        assert stored is not None
        assert stored["target_seq"] == row.seq
        assert stored["target_sha256"] == row.sha256
        assert stored["mode"] == "post_edit"
    finally:
        store.close()


def test_a_mid_transaction_failure_leaves_neither_the_row_nor_the_report(tmp_path):
    """A forced failure after the version insert rolls the whole transaction back.

    The connection wrapper fails the ``consistency_reports`` insert only — the version insert
    already executed in the same (uncommitted) transaction when the failure lands: a fresh
    connection must see neither row, and the report table must still exist afterwards — the
    report and the deliver row commit together or not at all (design D6).
    """

    class FailingConn:
        """Wraps the sqlite connection; fails every statement touching one table."""

        def __init__(self, conn, fail_on):
            self._conn = conn
            self._fail_on = fail_on

        def execute(self, sql, params=()):
            if self._fail_on in sql:
                raise sqlite3.OperationalError("forced mid-transaction failure")
            return self._conn.execute(sql, params)

        def __getattr__(self, name):
            return getattr(self._conn, name)

    db = tmp_path / "t.sqlite"
    store = Store(db)
    try:
        state = store.create_session(brief="fail")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "post_edit", "rebuilt", "# v1\n")
        assert row is not None
        store._conn = FailingConn(store._conn, "INSERT OR IGNORE INTO consistency_reports")
        with pytest.raises(sqlite3.Error):
            store.save_state_and_version(state, row, report_row=_report_row(row.sha256))
    finally:
        store.close()

    # the uncommitted transaction died with the connection: neither row is durable
    check = sqlite3.connect(db)
    try:
        versions = check.execute(
            "SELECT COUNT(*) FROM document_versions WHERE session_id=?", (state.session_id,)
        ).fetchone()[0]
        reports = check.execute(
            "SELECT COUNT(*) FROM consistency_reports WHERE session_id=?", (state.session_id,)
        ).fetchone()[0]
    finally:
        check.close()
    assert versions == 0, "the version row must not survive a failed transaction"
    assert reports == 0


def test_a_report_row_without_a_version_row_is_refused(tmp_path):
    """``report_row`` has no ``target_seq`` without the row it describes — refused up front."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="guard")
        with pytest.raises(ValueError, match="version_row"):
            store.save_state_and_version(state, None, report_row=_report_row("sha"))
    finally:
        store.close()


# -- 1.3 read helpers round-trip the report JSON --------------------------------


def test_read_helpers_round_trip_the_report_json(tmp_path):
    """GET-style reads return the stored report JSON parsed, by id, by session and by target seq."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="reads")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "post_edit", "rebuilt", "# v1\n")
        assert row is not None
        payload = {"changed_count": 3, "findings": [{"kind": "section_changed"}], "status": "complete"}
        report = _report_row(row.sha256, report_id="rep-read", report_json=json.dumps(payload))
        store.save_state_and_version(state, row, report_row=report)

        by_id = store.get_consistency_report(state.session_id, "rep-read")
        assert by_id is not None
        assert by_id["report"] == payload  # round-tripped, no encoding left in the way
        assert "report_json" not in by_id

        listed = store.list_consistency_reports(state.session_id)
        assert [r["report_id"] for r in listed] == ["rep-read"]

        by_target = store.find_consistency_report_by_target(state.session_id, row.seq)
        assert by_target is not None and by_target["report_id"] == "rep-read"
        assert store.find_consistency_report_by_target(state.session_id, 999) is None
        assert store.get_consistency_report(state.session_id, "unknown") is None
    finally:
        store.close()


def test_a_corrupt_report_json_degrades_to_an_empty_report_but_the_row_reads(tmp_path):
    """A corrupt ``report_json`` never breaks the read surface: the row still answers."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="corrupt")
        store._conn.execute(
            "INSERT INTO document_versions"
            " (session_id,seq,boundary,kind,version_label,sha256,bytes,markdown,sealed,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                state.session_id,
                1,
                "post_edit",
                "rebuilt",
                "1.0",
                "sha",
                4,
                "# v1\n",
                0,
                "2026-12-11T00:00:00.000+00:00",
            ),
        )
        store._conn.execute(
            "INSERT INTO consistency_reports"
            " (session_id,report_id,mode,target_seq,target_sha256,base_seq,base_sha256,report_json,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                state.session_id,
                "rep-bad",
                "post_edit",
                1,
                "sha",
                None,
                None,
                "{not json",
                "2026-12-11T00:00:00.000+00:00",
            ),
        )
        store._conn.commit()
        got = store.get_consistency_report(state.session_id, "rep-bad")
        assert got is not None
        assert got["report"] is None
        assert got["report_id"] == "rep-bad"
    finally:
        store.close()


def test_two_reports_tied_on_created_at_come_back_newest_first(tmp_path):
    """A same-millisecond ``created_at`` tie must break by insertion order, never by ``report_id``.

    Regression for the re-seal auto-follow flake (``test_consistency_mode3_engine.py``'s
    seal-follow test): two post-edit reports built in the same millisecond tie on ``created_at``
    (millisecond resolution), and the older report's ``report_id`` -- a content hash, design D6 --
    happened to sort lexicographically first, so the "newest first" list surfaced the stale
    gate-seal report at ``reports[0]`` instead of the re-seal one. ~50% of CI runs hit it (the
    hash order is a coin flip); the list contract is newest-first by insertion order (``rowid
    DESC``), which is what this pins. The older report is inserted FIRST (lower rowid) and its
    ``report_id`` sorts first, so the old ``report_id`` tiebreak would return it first.
    """
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="tie")
        tied = "2026-12-12T11:00:00.000+00:00"
        # two version rows (seq 1 older, seq 2 newer) so each report's target_seq is a real row
        for seq, markdown in ((1, "# older\n"), (2, "# newer\n")):
            store._conn.execute(
                "INSERT INTO document_versions"
                " (session_id,seq,boundary,kind,version_label,sha256,bytes,markdown,sealed,created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (state.session_id, seq, "post_edit", "rebuilt", "1.0", f"sha{seq}", 8, markdown, 0, tied),
            )
        # both reports share ONE created_at; report_ids chosen so the OLDER one sorts first
        for report_id, target_seq in (("rep-aaa-older", 1), ("rep-zzz-newer", 2)):
            store._conn.execute(
                "INSERT INTO consistency_reports"
                " (session_id,report_id,mode,target_seq,target_sha256,base_seq,base_sha256,"
                "report_json,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    state.session_id,
                    report_id,
                    "post_edit",
                    target_seq,
                    f"sha{target_seq}",
                    None,
                    None,
                    json.dumps({"status": "complete"}),
                    tied,
                ),
            )
        store._conn.commit()

        listed = store.list_consistency_reports(state.session_id)
        assert [r["report_id"] for r in listed] == ["rep-zzz-newer", "rep-aaa-older"], (
            "a created_at tie must break by insertion order (rowid DESC), newest first -- "
            "never by the content-hash report_id"
        )
    finally:
        store.close()
