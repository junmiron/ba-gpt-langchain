"""The explicit re-seal primitive: row-only append, precondition matrix, act-record.

Store-level coverage of the re-seal design's test plan (``.scratch/changes/re-seal``):
items (a)-(c), (e)-(g) store-level portions, (i), (k) + the no-laundering PLUS scenario,
plus the runtime-method portion of (g) (the CLI-verb portions of (g)/(j) live in
tests/test_cli_commands.py; the Mode 3 auto-follow of (d) in
tests/test_consistency_mode3_engine.py, which owns the hook acceptance surface).

Environment discipline: ``unset BA_CONFIG && unset PYTHONPATH`` before the run; never two
pytest suites concurrently.
"""

from __future__ import annotations

import asyncio
import hashlib
import sqlite3
import threading
import time
from pathlib import Path
from typing import cast

import pytest

from ba_agent.events import EventType
from ba_agent.runtime import SessionManager
from ba_agent.schemas import Phase, SessionState
from ba_agent.store import (
    RE_SEAL_BUSY_TIMEOUT_MS,
    RE_SEAL_PRECONDITION_CODES,
    ReSealCode,
    ReSealRefused,
    Store,
    seal_act_type,
)
from ba_agent.versioning import VersionRecorder

# -- fixtures ------------------------------------------------------------------


def _done_session(store: Store, tmp_path: Path) -> tuple[SessionState, Path]:
    """A DONE-phase session whose deliverable file holds well-known bytes."""
    state = store.create_session(brief="re-seal")
    state.phase = Phase.DONE
    store.save_state(state)
    deliverable = tmp_path / "functional_specification.md"
    deliverable.write_bytes(b"# seeded\n")  # bytes, never write_text: Windows CRLF
    # translation would desync the file from the row-8 sha (which hashes markdown.encode("utf-8"))
    return state, deliverable


def _seal(store: Store, recorder: VersionRecorder, state: SessionState, markdown: str) -> dict:
    """Record and seal a shipped row (the FINAL-gate seal the matrix expects); return its metadata."""
    row = recorder.record(
        state,
        "deliver",
        "shipped",
        markdown,
        sealed=True,
        source="human",
        approved_at="2026-12-10T12:00:00.000+00:00",
        notes="ship it",
    )
    assert row is not None
    store.save_state_and_version(state, row)
    seal = store.current_seal(state.session_id)
    assert seal is not None
    return seal


def _rebuild(store: Store, recorder: VersionRecorder, state: SessionState, markdown: str, deliverable: Path) -> dict:
    """Record a post_edit/rebuilt row and keep the on-disk deliverable in sync (matrix row 8)."""
    row = recorder.record(state, "post_edit", "rebuilt", markdown)
    assert row is not None
    store.save_state_and_version(state, row)
    deliverable.write_bytes(markdown.encode("utf-8"))  # bytes: no newline translation (row 8 hashes utf-8)
    full = store.get_version(state.session_id, int(row.seq))
    assert full is not None
    return full


def _session_row(store: Store, session_id: str) -> tuple | None:
    """The raw sessions row — the row-only-append pin compares it before/after."""
    raw = sqlite3.connect(str(store.db_path))
    try:
        return raw.execute(
            "SELECT state_json, updated_at, phase, status, awaiting FROM sessions WHERE id=?", (session_id,)
        ).fetchone()
    finally:
        raw.close()


def _re_seal_acts(store: Store, session_id: str) -> list[dict]:
    """The re-seal act-records: ``type='log'`` + ``payload.event='re-seal'`` (test (i)'s identification)."""
    return [
        event
        for event in store.get_events(session_id)
        if event["type"] == "log" and event["payload"].get("event") == "re-seal"
    ]


# -- (a) the append -------------------------------------------------------------


def test_re_seal_appends_a_sealed_row_carrying_the_rebuilt_bytes(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        rebuilt = _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        sessions_before = _session_row(store, state.session_id)

        seq, sha, act_id = store.re_seal(state, deliverable)

        # the new row is a sealed deliver/shipped row carrying the rebuilt sha/bytes/markdown
        row = store.get_version(state.session_id, seq)
        assert row is not None
        assert row["boundary"] == "deliver"
        assert row["kind"] == "shipped"
        assert int(row["sealed"]) == 1
        assert row["sha256"] == rebuilt["sha256"] == sha
        assert int(row["bytes"]) == int(rebuilt["bytes"])
        assert row["markdown"] == rebuilt["markdown"]
        assert act_id > 0
        # the old seal row is byte-identical (append-only: nothing superseded in place)
        old = store.get_version(state.session_id, int(seal["seq"]))
        assert old is not None
        assert old["sha256"] == seal["sha256"]
        assert int(old["sealed"]) == 1
        assert old["markdown"] == "# sealed v1\n"
        # row-only append: the sessions row is untouched (no state write, no touch)
        assert _session_row(store, state.session_id) == sessions_before
    finally:
        store.close()


# -- (b) staleness flip + the untouched any-row rule ------------------------------


def test_staleness_flips_stale_to_current_after_re_seal(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        assert store.document_is_current(state.session_id) is False

        store.re_seal(state, deliverable)

        # the re-seal row is the newest row: no differing shipped/rebuilt row follows it
        assert store.document_is_current(state.session_id) is True
        assert VersionRecorder(store).staleness(state.session_id) == "current"
        old = store.get_version(state.session_id, int(seal["seq"]))
        assert old is not None and old["sha256"] == seal["sha256"]
    finally:
        store.close()


def test_a_revert_to_the_sealed_sha_is_still_a_legitimate_re_seal(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        sealed_md = "# sealed v1\n"
        _seal(store, recorder, state, sealed_md)
        # S1 sealed -> S2 (different) -> S1 (revert): the any-row rule answers "was anything
        # different shipped after the seal?" — the S2 row qualifies (pinned in test_document_versions)
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        _rebuild(store, recorder, state, sealed_md, deliverable)
        assert store.document_is_current(state.session_id) is False

        seq, sha, _ = store.re_seal(state, deliverable)

        # the revert is a legitimate re-seal: the gate checks drift, not sha equality (Decision 8)
        row = store.get_version(state.session_id, seq)
        assert row is not None
        assert row["sha256"] == hashlib.sha256(sealed_md.encode("utf-8")).hexdigest() == sha
        assert store.document_is_current(state.session_id) is True
    finally:
        store.close()


def test_an_identical_bytes_rebuild_is_refused_no_drift(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        # a no-op rebuild producing the sealed bytes: the any-row rule finds no drift
        # (pinned: test_document_versions.py's noop-rebuild test) — the gate refuses
        _rebuild(store, recorder, state, "# sealed v1\n", deliverable)
        assert store.document_is_current(state.session_id) is True

        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NO_DRIFT
    finally:
        store.close()


# -- (e) one triggering case per refusal code (author-required per-code coverage) --


def test_refusal_no_such_session(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        _, deliverable = _done_session(store, tmp_path)
        ghost = SessionState(session_id="ghost-session", title="ghost", brief="b")
        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(ghost, deliverable)
        assert excinfo.value.code is ReSealCode.NO_SUCH_SESSION
    finally:
        store.close()


def test_refusal_not_done(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="not done")  # phase INTAKE; row 2 fires before the seal checks
        deliverable = tmp_path / "functional_specification.md"
        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NOT_DONE
    finally:
        store.close()


def test_refusal_never_sealed(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NEVER_SEALED
    finally:
        store.close()


def test_refusal_no_drift(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        # sealed, no rebuild: the document is current — nothing to re-seal
        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NO_DRIFT
    finally:
        store.close()


def test_refusal_not_rebuilt(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        # an engine-held stored row lands after the rebuild: the max-seq row is no longer a rebuild
        stored_row = recorder.record(state, "final_gate", "stored", "# engine text\n")
        assert stored_row is not None
        store.save_state_and_version(state, stored_row)

        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NOT_REBUILT
    finally:
        store.close()


def test_refusal_reopen_pending(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        row = recorder.record(state, "post_edit", "rebuilt", "# edited v2\n")
        assert row is not None
        row.created_at = "2026-01-01T00:00:00.000+00:00"  # a deterministic cutoff for the marker scan
        store.save_state_and_version(state, row)
        deliverable.write_bytes(b"# edited v2\n")
        # a reopen marker logged after the rebuilt row: complete the rebuild first
        store.log_event(state.session_id, EventType.LEDGER, {"reopen_deliverables": True})

        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.REOPEN_PENDING
    finally:
        store.close()


def test_refusal_busy_when_a_concurrent_writer_holds_the_lock(tmp_path):
    db = tmp_path / "t.sqlite"
    store = Store(db)
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        # a second connection takes the write lock and never commits (the CUJ 3 colliding writer)
        holder = sqlite3.connect(str(db))
        holder.execute("BEGIN IMMEDIATE")
        try:
            started = time.monotonic()
            with pytest.raises(ReSealRefused) as excinfo:
                store.re_seal(state, deliverable)
            elapsed = time.monotonic() - started
            assert excinfo.value.code is ReSealCode.BUSY
            # the pinned 500 ms budget was actually waited out — not an insta-fail
            assert elapsed >= 0.4
        finally:
            holder.rollback()
            holder.close()
        # the refusal is retryable: once the writer releases, the re-seal lands (CUJ 3)
        seq, _, _ = store.re_seal(state, deliverable)
        assert seq > 0
    finally:
        store.close()


def test_refusal_byte_mismatch(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        # the on-disk deliverable no longer matches the rebuilt row (``ba export`` can rewrite
        # the bundle unrecorded — the audit promise the fail-closed check protects)
        deliverable.write_bytes(b"# tampered\n")

        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.BYTE_MISMATCH
    finally:
        store.close()


def test_a_second_re_seal_without_a_rebuild_is_refused_no_drift(tmp_path):
    """(e) PLUS double-invocation: the retry/idempotency guard — row 4 fires before row 5."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)
        seq, _, _ = store.re_seal(state, deliverable)
        assert seq > 0

        # after success the max-seq row is a sealed shipped row, but row 4 (no drift) fires first
        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.NO_DRIFT
    finally:
        store.close()


# -- (g) store-level concurrency ---------------------------------------------------


def test_two_concurrent_re_seals_one_appends_and_one_refuses(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        results: list[tuple[str, object]] = []
        results_lock = threading.Lock()

        def attempt() -> None:
            try:
                seq, _, _ = store.re_seal(state, deliverable)
                with results_lock:
                    results.append(("ok", seq))
            except ReSealRefused as exc:
                with results_lock:
                    results.append(("refused", exc.code))

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        ok = [item for item in results if item[0] == "ok"]
        refused = [item for item in results if item[0] == "refused"]
        assert len(ok) == 1
        assert len(refused) == 1
        # the loser sees the document current again (row 4 fires before row 5 could matter)
        assert refused[0][1] is ReSealCode.NO_DRIFT
        # exactly one new sealed row + one act-record landed (the TOCTOU correction: all reads
        # inside the transaction — the loser re-read the winner's committed state)
        sealed_rows = [row for row in store.list_versions(state.session_id) if int(row["sealed"]) == 1]
        assert len(sealed_rows) == 2
        assert len(_re_seal_acts(store, state.session_id)) == 1
    finally:
        store.close()


def test_a_concurrent_rebuild_and_re_seal_leave_a_consistent_lineage(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        # the rebuild row is built but not yet saved; the re-seal races against its landing
        rebuilt_row = recorder.record(state, "post_edit", "rebuilt", "# edited v2\n")
        assert rebuilt_row is not None
        deliverable.write_bytes(b"# edited v2\n")

        outcomes: list[str] = []
        outcomes_lock = threading.Lock()

        def land_rebuild() -> None:
            store.save_state_and_version(state, rebuilt_row)
            with outcomes_lock:
                outcomes.append("rebuild")

        def try_re_seal() -> None:
            try:
                store.re_seal(state, deliverable)
                with outcomes_lock:
                    outcomes.append("re_seal")
            except ReSealRefused:
                with outcomes_lock:
                    outcomes.append("refused")

        threads = [threading.Thread(target=land_rebuild), threading.Thread(target=try_re_seal)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        # the worst honest outcome is documented: a rebuild landing after the re-seal leaves the
        # document stale. Either order is consistent — what must never happen is a torn lineage.
        rows = store.list_versions(state.session_id)
        seqs = [int(row["seq"]) for row in rows]
        assert seqs == sorted(seqs)
        assert len(set(seqs)) == len(seqs)  # monotonic, no gaps from torn writes
        if "re_seal" in outcomes:
            # the re-seal landed: its row carries the rebuilt bytes + its act-record exists
            new = [row for row in rows if int(row["sealed"]) == 1 and int(row["seq"]) > int(seal["seq"])]
            assert len(new) == 1
            assert new[0]["sha256"] == hashlib.sha256(b"# edited v2\n").hexdigest()
            assert len(_re_seal_acts(store, state.session_id)) == 1
            assert len(rows) == 3  # seal + rebuild + re-seal
        else:
            # the re-seal refused (the rebuild had not landed): nothing stamped, the rebuild alone
            assert _re_seal_acts(store, state.session_id) == []
            assert len(rows) == 2  # seal + rebuild
            assert outcomes == ["rebuild"]
    finally:
        store.close()


def test_the_transaction_opens_with_begin_immediate_and_restores_the_busy_timeout(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        class _RecordingConn:
            """Delegates to the real connection while recording every statement."""

            def __init__(self, conn: sqlite3.Connection) -> None:
                self._conn = conn
                self.calls: list[str] = []

            def execute(self, sql: str, *args, **kwargs):
                self.calls.append(sql)
                return self._conn.execute(sql, *args, **kwargs)

            def __getattr__(self, name):
                return getattr(self._conn, name)

        previous = store._conn.execute("PRAGMA busy_timeout").fetchone()[0]
        wrapper = _RecordingConn(store._conn)
        store._conn = cast(sqlite3.Connection, wrapper)  # the spy delegates every statement
        try:
            store.re_seal(state, deliverable)
        finally:
            store._conn = wrapper._conn

        # the NEW load-bearing machinery: the write lock at transaction START (Decision 1)
        assert "BEGIN IMMEDIATE" in wrapper.calls
        # the pinned 500 ms budget, set for the transaction's duration...
        assert f"PRAGMA busy_timeout={RE_SEAL_BUSY_TIMEOUT_MS}" in wrapper.calls
        # ...and restored after: the connection is shared with the engine's saves
        assert store._conn.execute("PRAGMA busy_timeout").fetchone()[0] == previous
    finally:
        store.close()


# -- (i) the act-record + the post-commit version event ------------------------------


def test_success_records_the_act_record_and_the_version_event(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        seq, sha, act_id = store.re_seal(state, deliverable)

        # the act-record: type='log' + payload.event='re-seal' (Decision 3's pinned identification)
        acts = _re_seal_acts(store, state.session_id)
        assert len(acts) == 1
        act = acts[0]
        assert act["id"] == act_id
        payload = act["payload"]
        assert set(payload) == {
            "event",
            "message",
            "actor",
            "pre_seq",
            "pre_sha256",
            "post_seq",
            "post_sha256",
        }  # the seven pinned fields — nothing more, nothing less
        assert payload["actor"] == "owner"
        assert payload["pre_seq"] == int(seal["seq"])
        assert payload["pre_sha256"] == seal["sha256"]
        assert payload["post_seq"] == seq
        assert payload["post_sha256"] == sha
        assert payload["message"] == f"re-sealed v{int(seal['seq'])} → v{seq}"

        # the post-commit version event (Decision 11): the automatic event's payload shape
        versions = [
            event
            for event in store.get_events(state.session_id)
            if event["type"] == "version" and event["payload"].get("seq") == seq
        ]
        assert len(versions) == 1
        event_payload = versions[0]["payload"]
        assert event_payload["sealed"] is True
        assert event_payload["source"] == "human"
        assert event_payload["boundary"] == "deliver"
        assert event_payload["kind"] == "shipped"
        # RECONSTRUCTABLE from the row (ODC-1): every event field mirrors the row — a missed
        # event loses nothing; the sealed row is the durable record
        row = store.get_version(state.session_id, seq)
        assert row is not None
        assert event_payload["seq"] == int(row["seq"])
        assert event_payload["sha256"] == row["sha256"]
        assert int(event_payload["bytes"]) == int(row["bytes"])
    finally:
        store.close()


def test_a_refusal_leaves_nothing_stamped(tmp_path):
    """(i)'s IFR invariant: a failed append leaves nothing half-recorded — including the act-record."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        deliverable.write_bytes(b"# tampered\n")  # row 8 fails mid-transaction
        events_before = len(store.get_events(state.session_id))
        rows_before = len(store.list_versions(state.session_id))

        with pytest.raises(ReSealRefused) as excinfo:
            store.re_seal(state, deliverable)
        assert excinfo.value.code is ReSealCode.BYTE_MISMATCH

        # the refusal raised AFTER the transaction opened: rolled back, nothing stamped
        assert len(store.get_events(state.session_id)) == events_before
        assert len(store.list_versions(state.session_id)) == rows_before
        assert _re_seal_acts(store, state.session_id) == []
    finally:
        store.close()


# -- (k) enum honesty (author-required) + the PLUS scenarios --------------------------


def test_enum_honesty_the_codes_equal_the_pinned_matrix_rows():
    # the enum's members equal exactly the codes the pinned (precondition, code) table carries:
    # a matrix row added or dropped without the enum following fails here, not in a message match
    assert {member.value for member in ReSealCode} == {code for _, code in RE_SEAL_PRECONDITION_CODES}
    # the table pins all eight rows in evaluation order (row 7 included: entry-level asymmetry)
    assert [row for row, _ in RE_SEAL_PRECONDITION_CODES] == list(range(1, 9))


def test_current_seal_returns_the_re_seal_row_and_earlier_seals_stay_true(tmp_path):
    """(c): the newest sealed row is the standing one; earlier seals stay historically true."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        seq, _, _ = store.re_seal(state, deliverable)

        current = store.current_seal(state.session_id)
        assert current is not None
        assert int(current["seq"]) == seq
        assert int(current["sealed"]) == 1
        assert current["source"] == "human"
        sealed_seqs = [int(row["seq"]) for row in store.list_versions(state.session_id) if int(row["sealed"]) == 1]
        assert sealed_seqs == [int(seal["seq"]), seq]
    finally:
        store.close()


def test_the_owner_act_reads_as_human_and_the_notes_payload_parses(tmp_path):
    """PLUS no-laundering: the owner act honestly reads as human (Decision 7); legacy notes stay tolerant."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state, deliverable = _done_session(store, tmp_path)
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        _rebuild(store, recorder, state, "# edited v2\n", deliverable)

        seq, _, _ = store.re_seal(state, deliverable)

        row = store.get_version(state.session_id, seq)
        assert row is not None
        assert row["source"] == "human"  # a re-seal IS an owner act — the stamp is honest, not laundered
        assert row["approved_at"]  # the seal guards ran: an ISO attestation stamp is present
        assert seal_act_type(row["notes"]) == "re-seal"
        # the pre-convention seal's free-text notes read as "(unknown)" — never a guess
        old = store.get_version(state.session_id, int(seal["seq"]))
        assert old is not None
        assert seal_act_type(old["notes"]) == "(unknown)"
    finally:
        store.close()


def test_seal_act_type_reads_tolerantly():
    """The pinned notes encoding ``{"seal_act": "<value>"}``; everything else reads "(unknown)"."""
    assert seal_act_type('{"seal_act": "re-seal"}') == "re-seal"
    assert seal_act_type('{"seal_act": "gate"}') == "gate"
    assert seal_act_type(None) == "(unknown)"
    assert seal_act_type("") == "(unknown)"
    assert seal_act_type("ship it") == "(unknown)"  # free-text legacy rows
    assert seal_act_type("{not json") == "(unknown)"  # malformed
    assert seal_act_type('["seal_act"]') == "(unknown)"  # JSON, not an object
    assert seal_act_type('{"seal_act": 42}') == "(unknown)"  # wrong value type
    assert seal_act_type('{"seal_act": ""}') == "(unknown)"  # empty value
    assert seal_act_type('{"other": 1}') == "(unknown)"  # missing key


# -- runtime entry (design (g), runtime portion) ----------------------------------


def _deliverable(services, session_id: str) -> Path:
    """The deliverable path the runtime entry hands the primitive: ``session_dir/<sid>/...``.

    ``out_dir`` creates the directory; ``session_dir`` does not (config.py:430-437).
    """
    return services.config.out_dir(session_id) / "functional_specification.md"


async def _runtime_env(services):
    """A SessionManager over the house ``services`` fixture with one re-sealable session.

    Mirrors the store fixtures above through the manager: a DONE session, a gate seal, and a
    rebuild whose bytes are on disk at the path the runtime entry resolves.
    """
    manager = SessionManager(services)
    await manager.create_session("Claims Portal", start=False)
    session_id = manager.list_sessions()[0]["id"]
    state = manager.get_state(session_id)
    assert state is not None
    state.phase = Phase.DONE
    services.store.save_state(state)
    recorder = VersionRecorder(services.store)
    gate = _seal(services.store, recorder, state, "# spec\n")
    rebuilt = _rebuild(services.store, recorder, state, "# spec v2\n", _deliverable(services, session_id))
    return manager, session_id, state, gate, rebuilt


@pytest.mark.asyncio
async def test_runtime_re_seal_returns_the_primitive_confirmation(services):
    manager, session_id, state, gate, rebuilt = await _runtime_env(services)
    seq, sha256, act_id = await manager.re_seal(session_id)
    assert sha256 == rebuilt["sha256"]  # the re-seal sealed exactly the reviewed bytes
    assert act_id > 0
    seal = services.store.current_seal(session_id)
    assert seal is not None
    assert int(seal["seq"]) == seq and seal_act_type(seal["notes"]) == "re-seal"
    assert services.store.document_is_current(session_id) is True
    # no phase transition and no state write: the act is row-only, through the runtime entry too
    assert state.phase is Phase.DONE
    acts = _re_seal_acts(services.store, session_id)
    assert len(acts) == 1
    assert acts[0]["payload"]["actor"] == "owner"
    assert int(gate["seq"]) < seq  # the gate seal stays historically true


@pytest.mark.asyncio
async def test_runtime_re_seal_refuses_an_unknown_session_before_the_lock(services):
    """The pre-lock existence check (design :268): lock acquisition itself would raise KeyError
    for a session the runtime never registered — the refusal must name the code, not the KeyError."""
    manager = SessionManager(services)
    with pytest.raises(ReSealRefused) as exc:
        await manager.re_seal("does-not-exist")
    assert exc.value.code is ReSealCode.NO_SUCH_SESSION


@pytest.mark.asyncio
async def test_runtime_re_seal_refuses_a_busy_session_and_succeeds_once_it_settles(services):
    """Matrix row 7 at the runtime entry: the in-process ``runtime.busy`` check, the ``_exclusive``
    shape. The refusal stamps nothing (test (i) holds through the entry), and the same act lands
    once the in-flight task settles."""
    manager, session_id, _state, gate, rebuilt = await _runtime_env(services)
    runtime = manager._runtime(session_id)
    release = asyncio.Event()

    async def holder():
        await release.wait()

    runtime.task = asyncio.create_task(holder())
    try:
        assert runtime.busy
        with pytest.raises(ReSealRefused) as exc:
            await manager.re_seal(session_id)
        assert exc.value.code is ReSealCode.BUSY
        assert _re_seal_acts(services.store, session_id) == []
        assert int(services.store.current_seal(session_id)["seq"]) == int(gate["seq"])
    finally:
        release.set()
        await runtime.task
    _seq, sha256, _act = await manager.re_seal(session_id)
    assert sha256 == rebuilt["sha256"]


@pytest.mark.asyncio
async def test_runtime_re_seal_propagates_a_store_refusal_with_its_code(services):
    """The runtime entry adds no refusals of its own beyond rows 1 and 7: a store-level refusal
    (here row 4 — a current document with nothing to re-seal) propagates with its code intact."""
    manager = SessionManager(services)
    await manager.create_session("Claims Portal", start=False)
    session_id = manager.list_sessions()[0]["id"]
    state = manager.get_state(session_id)
    assert state is not None
    state.phase = Phase.DONE
    services.store.save_state(state)
    recorder = VersionRecorder(services.store)
    _seal(services.store, recorder, state, "# spec\n")
    with pytest.raises(ReSealRefused) as exc:
        await manager.re_seal(session_id)
    assert exc.value.code is ReSealCode.NO_DRIFT
