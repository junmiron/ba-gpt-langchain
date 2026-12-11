"""The document-version record: migration safety, dedup, seal, staleness, restore.

Fixtures and patterns follow tests/test_phase3_persistence.py (older layouts built via
``SCHEMA.replace(...)``) and tests/test_server_fixes.py (the schema-version ratchet).
Environment discipline (change tasks.md): ``unset BA_CONFIG && unset PYTHONPATH`` before
the run; never two pytest suites concurrently.

Note on fixture drift (accepted on the record by the design): a "v3" fixture built from
the current :data:`SCHEMA` minus the v4 block is a true v3 layout; the pre-existing v1
fixture in test_phase3_persistence.py keeps the v4 table by construction and is unaffected.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from pathlib import Path

import pytest

from ba_agent.events import EventType, null_emitter
from ba_agent.schemas import AwaitKind, GeneratedStory, Phase, RunStatus, SessionState
from ba_agent.spec import assemble_spec
from ba_agent.store import (
    _CONSISTENCY_REPORTS_DDL,
    _DOCUMENT_VERSIONS_DDL,
    PRE_V4_BACKUP_SUFFIX,
    SCHEMA,
    SCHEMA_VERSION,
    Store,
)
from ba_agent.versioning import BOUNDARIES, BOUNDARY_KIND, VersionRecorder
from ba_agent.workflow import WorkflowEngine


def _v3_schema() -> str:
    """The current schema minus the v4 block — a true v3 layout for upgrade fixtures.

    The ``consistency_reports`` block (additive, shipped with NO version bump — OpenSpec change
    ``add-consistency-check-review``) post-dates v3 and references ``document_versions`` in a
    composite FK, so a true v3 layout strips both additive blocks.
    """
    stripped = SCHEMA.replace(_DOCUMENT_VERSIONS_DDL, "").replace(_CONSISTENCY_REPORTS_DDL, "")
    assert "document_versions" not in stripped
    return stripped


def _seed_v3(db: Path, sessions: tuple[str, ...] = ("old-0", "old-1")) -> None:
    """Build a v3 store with real, valid state rows."""
    with sqlite3.connect(db) as conn:
        conn.executescript(_v3_schema())
        conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        conn.execute("INSERT INTO schema_version (version) VALUES (3)")
        for session_id in sessions:
            state = SessionState(session_id=session_id, title=f"Old run {session_id}", brief="brief text")
            conn.execute(
                "INSERT INTO sessions (id,title,brief,phase,status,awaiting,created_at,updated_at,state_json)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    session_id,
                    state.title,
                    state.brief,
                    state.phase.value,
                    state.status.value,
                    state.awaiting.value,
                    state.created_at,
                    state.updated_at,
                    state.model_dump_json(),
                ),
            )


def _seal(store: Store, recorder: VersionRecorder, state: SessionState, markdown: str) -> dict:
    """Record and seal a shipped row; returns the seal's metadata row."""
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


# -- migration ---------------------------------------------------------------


def test_a_v3_store_upgrades_to_v4_intact(tmp_path):
    db = tmp_path / "t.sqlite"
    _seed_v3(db)
    store = Store(db)
    try:
        assert store.schema_version == SCHEMA_VERSION == 4
        # the backup exists, and it is a true pre-v4 snapshot: v3 stamp, no version table
        backup = Path(f"{db}{PRE_V4_BACKUP_SUFFIX}")
        assert backup.exists()
        with sqlite3.connect(backup) as check:
            assert check.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 3
            assert check.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 2
            assert check.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='document_versions'").fetchone()[0] == 0
        # every session and its state survive
        assert {row["id"] for row in store.list_sessions()} == {"old-0", "old-1"}
        for session_id in ("old-0", "old-1"):
            state = store.load_state(session_id)
            assert state is not None and state.brief == "brief text"
        # the table is present and readable
        assert store.list_versions("old-0") == []
    finally:
        store.close()


def test_a_fresh_database_has_the_table_and_gets_no_backup(tmp_path):
    db = tmp_path / "fresh.sqlite"
    store = Store(db)
    try:
        assert store.schema_version == SCHEMA_VERSION == 4
        with sqlite3.connect(db) as check:
            tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "document_versions" in tables
        assert not Path(f"{db}{PRE_V4_BACKUP_SUFFIX}").exists()  # fresh: nothing to lose
    finally:
        store.close()


def test_reopening_a_migrated_store_is_idempotent(tmp_path):
    db = tmp_path / "t.sqlite"
    _seed_v3(db, sessions=("old-0",))
    first = Store(db)
    first.close()  # first open: v3 -> v4, backup written
    store = Store(db)  # second open: already v4 — no error, no duplicate DDL, no new backup
    try:
        assert store.schema_version == 4
        with sqlite3.connect(db) as check:
            count = check.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='document_versions'"
            ).fetchone()[0]
        assert count == 1
        assert store.list_versions("old-0") == []
    finally:
        store.close()
    assert Path(f"{db}{PRE_V4_BACKUP_SUFFIX}").exists()  # the first open's backup, untouched


def test_a_failed_backup_aborts_the_migration_before_any_ddl(tmp_path):
    db = tmp_path / "t.sqlite"
    _seed_v3(db, sessions=("old-0",))
    blocker = Path(f"{db}{PRE_V4_BACKUP_SUFFIX}")
    blocker.mkdir()  # a directory cannot be opened as a database -> the backup fails
    try:
        with pytest.raises(RuntimeError, match="backup"):
            Store(db)
        # no DDL ran: the store is still v3 and has no version table
        with sqlite3.connect(db) as check:
            assert check.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 3
            assert check.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='document_versions'").fetchone()[0] == 0
    finally:
        blocker.rmdir()


def test_deleting_a_session_removes_its_versions(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="cascade")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "deliver", "shipped", "# v1\n")
        assert row is not None
        store.save_state_and_version(state, row)
        assert len(store.list_versions(state.session_id)) == 1
        assert store.delete_session(state.session_id) is True
        assert store.list_versions(state.session_id) == []
        assert store.load_state(state.session_id) is None
    finally:
        store.close()


def test_restore_from_the_pre_v4_backup_round_trips(tmp_path):
    """The rollback runbook, test-sized: the backup is a true v3 snapshot; restoring it over a
    migrated store yields a complete v3 store that the new build re-migrates with state intact.
    Data written between the upgrade and the restore is honestly lost — that is what a rollback
    means.
    """
    db = tmp_path / "t.sqlite"
    _seed_v3(db, sessions=("old-0", "old-1"))
    store = Store(db)
    store.close()  # clean close checkpoints the WAL; the backup predates every v4 DDL
    backup = Path(f"{db}{PRE_V4_BACKUP_SUFFIX}")
    assert backup.exists()

    # v4-only data written after the upgrade
    store = Store(db)
    state = store.load_state("old-0")
    assert state is not None
    recorder = VersionRecorder(store)
    row = recorder.record(state, "final_gate", "stored", "# v4 record\n")
    assert row is not None
    store.save_state_and_version(state, row)
    store.close()

    # rollback: restore the backup over the migrated database. A clean close already
    # checkpointed the WAL; sweeping the sidecars is belt-and-braces so the restored file
    # is the whole story.
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db}{suffix}")
        if sidecar.exists():
            sidecar.unlink()
    shutil.copyfile(backup, db)

    # the restored store is a complete v3 store: v3 semantics, no version table
    with sqlite3.connect(db) as check:
        assert check.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 3
        assert check.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='document_versions'").fetchone()[0] == 0

    # the new build re-migrates it back to v4 with state intact
    store = Store(db)
    try:
        assert store.schema_version == 4
        assert {row["id"] for row in store.list_sessions()} == {"old-0", "old-1"}
        restored = store.load_state("old-0")
        assert restored is not None and restored.brief == "brief text"
        # the row written after the upgrade is gone — the backup predates it
        assert store.list_versions("old-0") == []
    finally:
        store.close()


# -- recorder: dedup, seal, mapping, identity --------------------------------


def test_the_boundary_kind_mapping_is_pinned():
    assert BOUNDARY_KIND == {
        "review_round": "critic_seen",
        "final_gate": "stored",
        "remediation": "stored",
        "publish": "stored",
        "deliver": "shipped",
        "post_edit": "rebuilt",
    }
    assert tuple(BOUNDARY_KIND) == BOUNDARIES


def test_dedup_is_lineage_scoped(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="dedup")
        recorder = VersionRecorder(store)
        same = "# same bytes\n"
        # same lineage, same bytes -> no row
        first = recorder.record(state, "review_round", "critic_seen", same)
        assert first is not None
        store.save_state_and_version(state, first)
        assert recorder.record(state, "review_round", "critic_seen", same) is None
        assert len(store.list_versions(state.session_id)) == 1
        # a different lineage with the same bytes still lands
        stored = recorder.record(state, "final_gate", "stored", same)
        assert stored is not None
        store.save_state_and_version(state, stored)
        assert recorder.record(state, "final_gate", "stored", same) is None
        assert len(store.list_versions(state.session_id)) == 2
        # shipped and rebuilt are separate lineages even though one code path produces them
        shipped = recorder.record(state, "deliver", "shipped", same)
        assert shipped is not None
        store.save_state_and_version(state, shipped)
        rebuilt = recorder.record(state, "post_edit", "rebuilt", same)
        assert rebuilt is not None
        store.save_state_and_version(state, rebuilt)
        assert len(store.list_versions(state.session_id)) == 4
        # and each lineage now dedups against its own latest
        assert recorder.record(state, "deliver", "shipped", same) is None
        assert recorder.record(state, "post_edit", "rebuilt", same) is None
    finally:
        store.close()


def test_a_seal_insert_is_never_deduped(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="seal lands")
        recorder = VersionRecorder(store)
        same = "# shipped bytes\n"
        prior = recorder.record(state, "deliver", "shipped", same)
        assert prior is not None
        store.save_state_and_version(state, prior)
        # the no-op re-delivery seals: same lineage, same sha. A deduped seal insert would
        # strand the session unsealed, so the seal-bearing row lands whatever its bytes.
        sealed = recorder.record(
            state,
            "deliver",
            "shipped",
            same,
            sealed=True,
            source="human",
            approved_at="2026-12-10T12:00:00.000+00:00",
            notes="ship it",
        )
        assert sealed is not None
        store.save_state_and_version(state, sealed)
        rows = store.list_versions(state.session_id)
        assert len(rows) == 2
        seal_rows = [row for row in rows if row["sealed"]]
        assert len(seal_rows) == 1
        assert seal_rows[0]["source"] == "human"
        assert seal_rows[0]["approved_at"] == "2026-12-10T12:00:00.000+00:00"
        assert seal_rows[0]["notes"] == "ship it"
        assert seal_rows[0]["sha256"] == hashlib.sha256(same.encode("utf-8")).hexdigest()
        # the seal is readable through the seal surface
        current = store.current_seal(state.session_id)
        assert current is not None and current["seq"] == sealed.seq
    finally:
        store.close()


def test_a_seal_without_provenance_is_refused(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="provenance")
        recorder = VersionRecorder(store)
        with pytest.raises(ValueError, match="source and approved_at"):
            recorder.record(state, "deliver", "shipped", "# bytes\n", sealed=True)
    finally:
        store.close()


def test_seq_stays_monotonic_when_the_cosmetic_label_decrements(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="labels")
        recorder = VersionRecorder(store)
        state.review_rounds = 3
        row_a = recorder.record(state, "review_round", "critic_seen", "# a\n")
        assert row_a is not None
        store.save_state_and_version(state, row_a)
        state.review_rounds = 2  # a re-run decrements the cosmetic '1.N' stamp
        row_b = recorder.record(state, "review_round", "critic_seen", "# b\n")
        assert row_b is not None
        store.save_state_and_version(state, row_b)
        rows = store.list_versions(state.session_id)
        assert [row["seq"] for row in rows] == [1, 2]
        assert [row["version_label"] for row in rows] == ["1.3", "1.2"]
    finally:
        store.close()


def test_sha_invariant_holds_across_both_provenances(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="sha")
        recorder = VersionRecorder(store)
        markdown = "# bytes\n\nreal content\n"
        # provenance 1: the recorder hashes the recorded markdown itself
        row = recorder.record(state, "final_gate", "stored", markdown)
        assert row is not None
        store.save_state_and_version(state, row)
        # provenance 2: the caller carries WrittenArtifact.sha256 of the bytes actually written
        artifact_sha = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
        shipped = recorder.record(state, "deliver", "shipped", markdown, sha256=artifact_sha)
        assert shipped is not None
        store.save_state_and_version(state, shipped)
        for meta in store.list_versions(state.session_id):
            full = store.get_version(state.session_id, meta["seq"])
            assert full is not None
            assert hashlib.sha256(full["markdown"].encode("utf-8")).hexdigest() == full["sha256"]
    finally:
        store.close()


def test_a_recorded_row_emits_one_version_event_and_a_deduped_insert_emits_none(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="events")
        recorder = VersionRecorder(store)
        row = recorder.record(state, "review_round", "critic_seen", "# one\n")
        assert row is not None
        store.save_state_and_version(state, row)
        events = [event for event in store.get_events(state.session_id) if event["type"] == EventType.VERSION]
        assert len(events) == 1
        assert events[0]["payload"]["seq"] == 1
        assert events[0]["payload"]["boundary"] == "review_round"
        assert events[0]["payload"]["kind"] == "critic_seen"
        # a deduped insert writes no row and no event
        assert recorder.record(state, "review_round", "critic_seen", "# one\n") is None
        store.save_state_and_version(state, None)
        events = [event for event in store.get_events(state.session_id) if event["type"] == EventType.VERSION]
        assert len(events) == 1
    finally:
        store.close()


# -- staleness (derived, never mutated) ---------------------------------------


def test_a_post_delivery_edit_with_different_bytes_is_stale(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="staleness")
        recorder = VersionRecorder(store)
        seal = _seal(store, recorder, state, "# sealed v1\n")
        assert store.document_is_current(state.session_id) is True
        # the ledger edit reopens the session; the rebuild ships different bytes
        rebuilt = recorder.record(state, "post_edit", "rebuilt", "# edited v2\n")
        assert rebuilt is not None
        store.save_state_and_version(state, rebuilt)
        # the old seal row is untouched, and the document reports changed-after-sign-off
        after = store.current_seal(state.session_id)
        assert after is not None and after["seq"] == seal["seq"]
        assert store.document_is_current(state.session_id) is False
        assert recorder.staleness(state.session_id) == "stale"
    finally:
        store.close()


def test_a_noop_rebuild_stays_current(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="noop rebuild")
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        # a rebuild producing the sealed bytes sha-identically: the rebuilt lineage is empty,
        # so the row lands, but with the sealed sha the any-row rule finds no drift
        rebuilt = recorder.record(state, "post_edit", "rebuilt", "# sealed v1\n")
        assert rebuilt is not None
        store.save_state_and_version(state, rebuilt)
        assert store.document_is_current(state.session_id) is True
        # a second no-op rebuild dedups against the rebuilt lineage and changes nothing
        assert recorder.record(state, "post_edit", "rebuilt", "# sealed v1\n") is None
        assert store.document_is_current(state.session_id) is True
    finally:
        store.close()


def test_a_revert_to_the_sealed_sha_is_still_drift(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="revert")
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        # S1 sealed -> S2 (different) -> S1 (revert): the any-row rule answers "was anything
        # different shipped after the seal?" — S2 qualifies even though the latest bytes match
        drifted = recorder.record(state, "post_edit", "rebuilt", "# edited v2\n")
        assert drifted is not None
        store.save_state_and_version(state, drifted)
        reverted = recorder.record(state, "post_edit", "rebuilt", "# sealed v1\n")
        assert reverted is not None  # dedup compares rebuilt against rebuilt (latest is v2)
        store.save_state_and_version(state, reverted)
        assert store.document_is_current(state.session_id) is False
        assert recorder.staleness(state.session_id) == "stale"
    finally:
        store.close()


def test_engine_held_kinds_never_flip_the_predicate(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="kind mix")
        recorder = VersionRecorder(store)
        _seal(store, recorder, state, "# sealed v1\n")
        for boundary, kind, markdown in (
            ("review_round", "critic_seen", "# engine text A\n"),
            ("final_gate", "stored", "# engine text B\n"),
            ("remediation", "stored", "# engine text C\n"),
            ("publish", "stored", "# engine text D\n"),
        ):
            row = recorder.record(state, boundary, kind, markdown)
            assert row is not None
            store.save_state_and_version(state, row)
        assert store.document_is_current(state.session_id) is True
        assert recorder.staleness(state.session_id) == "current"
    finally:
        store.close()


def test_an_unsealed_session_answers_unsealed(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    try:
        # no rows at all
        empty = store.create_session(brief="empty")
        assert store.document_is_current(empty.session_id) is None
        recorder = VersionRecorder(store)
        assert recorder.staleness(empty.session_id) == "unsealed"
        # rows, but nothing sealed (the crash window leaves exactly this shape)
        state = store.create_session(brief="unsealed")
        row = recorder.record(state, "deliver", "shipped", "# shipped, never sealed\n")
        assert row is not None
        store.save_state_and_version(state, row)
        assert store.current_seal(state.session_id) is None
        assert store.document_is_current(state.session_id) is None
        assert recorder.staleness(state.session_id) == "unsealed"
    finally:
        store.close()


# -- determinism claim ---------------------------------------------------------


def test_assemble_save_reload_assemble_is_byte_identical(tmp_path):
    """The design's determinism claim: the persistence round-trip preserves the assembly
    inputs (``id_seq``, ``generated_stories``), so a second assembly is byte-identical. The
    predecessor's "assemble twice and compare" spike was blind — story-id minting makes a
    second pass trivially different from cache; this is the meaningful claim.
    """
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="determinism", title="Determinism run")
        story_id = state.mint_id("story")  # grows the per-kind counter (US register)
        state.generated_stories.append(
            GeneratedStory(id=story_id, story="As a user I want X", source_fr="FR-001", role="user")
        )
        first = assemble_spec(state)
        store.save_state(state)
        reloaded = store.load_state(state.session_id)
        assert reloaded is not None
        # the fields that make re-assembly deterministic survive the round-trip
        assert reloaded.id_seq == state.id_seq
        assert reloaded.generated_stories == state.generated_stories
        assert assemble_spec(reloaded) == first
    finally:
        store.close()


# -- phase 2: engine wiring ------------------------------------------------------
# The seal intent (task 2.3) and the durable deliver-kind derivation (task 2.4) are
# exercised through the real engine: a scripted run to the post-assembly gate, then the
# gate decision a test dictates. ``_run_to`` mirrors ``tests/test_pipeline.drive`` but
# hands control back at ``Phase.FINAL`` so the test — not the helper — makes the call.

BRIEF = (
    "We need a portal for insurance brokers to submit and track claims. Today everything is email. "
    "About 300 brokers, peak in winter, must integrate with the existing policy system over REST."
)
ANSWER = "Around 400 claims per month, mostly PDFs."


async def _run_to(services, *, stop_at_final: bool, brief: str = BRIEF, max_turns: int = 60):
    state = services.store.create_session(brief=brief)
    engine = WorkflowEngine(services)
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine.advance(state, emit=emit)
    for _ in range(max_turns):
        if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
            break
        if stop_at_final and state.phase is Phase.FINAL:
            break
        if state.awaiting is AwaitKind.ANSWER:
            question = state.current_question
            assert question is not None, "engine said it was waiting but no question is pending"
            await engine.submit_answer(state, question.id, answer=ANSWER, emit=emit)
        elif state.awaiting is AwaitKind.APPROVAL:
            if state.phase is Phase.FINAL:
                open_items = [i for i in state.gate_items if i not in state.gate_acknowledgements]
                await engine.set_approval(
                    state, True, json.dumps({"stories": {}, "fixes": {}, "acknowledge": open_items}), emit=emit
                )
            else:
                await engine.set_approval(state, True, "", emit=emit)
        else:
            pytest.fail(f"stalled phase={state.phase.value} awaiting={state.awaiting.value} error={state.error}")
    return state, engine, events


def _deliver_rows(services, state):
    return [r for r in services.store.list_versions(state.session_id) if r["boundary"] == "deliver"]


def _post_edit_rows(services, state):
    return [r for r in services.store.list_versions(state.session_id) if r["boundary"] == "post_edit"]


def _reopen(services, state, *, reopen: bool = True) -> None:
    """Log the durable LEDGER marker a post-delivery ledger edit writes (runtime._apply_ledger_edit)."""
    services.store.log_event(
        state.session_id,
        EventType.LEDGER,
        {"event": "edited", "id": "edit-1", "title": "corrected", "reopen_deliverables": reopen},
    )


# -- 2.3 the seal rides on the shipped row --------------------------------------


@pytest.mark.asyncio
async def test_the_human_lane_seal_carries_its_provenance_and_the_shipped_sha(services):
    state, engine, _ = await _run_to(services, stop_at_final=True)
    assert state.phase is Phase.FINAL
    await engine.set_approval(state, True, "ship it", emit=null_emitter)  # advances through deliver

    deliver = _deliver_rows(services, state)
    assert len(deliver) == 1, deliver
    row = deliver[0]
    assert row["kind"] == "shipped"
    assert row["sealed"] == 1
    assert row["source"] == "human"
    assert row["notes"] == "ship it"
    assert row["approved_at"], "the accept timestamp rides on the seal"
    # the seal pins the bytes actually written: the row sha is the artifact sha, and it self-verifies
    spec_path = services.config.out_dir(state.session_id) / "functional_specification.md"
    assert row["sha256"] == hashlib.sha256(spec_path.read_bytes()).hexdigest()
    full = services.store.get_version(state.session_id, row["seq"])
    assert hashlib.sha256(full["markdown"].encode("utf-8")).hexdigest() == full["sha256"]
    seal = services.store.current_seal(state.session_id)
    assert seal is not None and seal["seq"] == row["seq"] and seal["source"] == "human"


@pytest.mark.asyncio
async def test_the_simulated_lane_seal_carries_its_source(services):
    state, engine, _ = await _run_to(services, stop_at_final=True)
    assert state.phase is Phase.FINAL
    await engine._simulate_sponsor_approval(state, emit=null_emitter)
    await engine.advance(state, emit=null_emitter)

    deliver = _deliver_rows(services, state)
    assert len(deliver) == 1, deliver
    assert deliver[0]["sealed"] == 1
    assert deliver[0]["source"] == "simulated"


@pytest.mark.asyncio
async def test_a_reject_at_the_final_gate_stamps_nothing(services):
    state, engine, _ = await _run_to(services, stop_at_final=True)
    assert state.phase is Phase.FINAL
    await engine.set_approval(state, False, "please add the approval step", emit=null_emitter)

    assert state.phase is Phase.FINAL, "a change request re-presents the gate; it does not deliver"
    assert _deliver_rows(services, state) == []
    assert services.store.current_seal(state.session_id) is None
    assert state.session_id not in engine._seal_intents, "the reject path sets no intent"


@pytest.mark.asyncio
async def test_two_interleaving_sessions_consume_only_their_own_intent(services):
    state_a, engine, _ = await _run_to(services, stop_at_final=True)
    state_b, _, _ = await _run_to(services, stop_at_final=True)
    # one engine serves both sessions; the accepts interleave before either delivers
    await engine._apply_final_approval(state_a, True, "notes-a", emit=null_emitter)
    await engine._apply_final_approval(state_b, True, "notes-b", emit=null_emitter)
    assert set(engine._seal_intents) == {state_a.session_id, state_b.session_id}

    await engine._step_deliver(state_a, emit=null_emitter)
    await engine._step_deliver(state_b, emit=null_emitter)

    seal_a = _deliver_rows(services, state_a)[0]
    seal_b = _deliver_rows(services, state_b)[0]
    assert (seal_a["sealed"], seal_a["notes"]) == (1, "notes-a")
    assert (seal_b["sealed"], seal_b["notes"]) == (1, "notes-b")
    assert engine._seal_intents == {}, "each deliver pass popped its own intent"


@pytest.mark.asyncio
async def test_a_crash_between_gate_and_deliver_leaves_an_unsealed_shipped_row(services):
    state, engine, _ = await _run_to(services, stop_at_final=True)
    assert state.phase is Phase.FINAL
    accepted: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        accepted.append((event_type, payload or {}))

    await engine._apply_final_approval(state, True, "ship it", emit=emit)
    assert state.phase is Phase.DELIVER
    assert state.session_id in engine._seal_intents, "the accept stashed its intent"

    # the crash: a fresh engine (in-memory intents gone) picks the session up and delivers
    engine2 = WorkflowEngine(services)
    assert state.session_id not in engine2._seal_intents
    await engine2._step_deliver(state, emit=null_emitter)

    deliver = _deliver_rows(services, state)
    assert len(deliver) == 1
    assert deliver[0]["sealed"] == 0, "the intent was lost with the crashed process: unsealed"
    # the APPROVAL accept event remains as the recovery source that the gate did accept
    assert any(t == EventType.APPROVAL and p.get("approved") is True for t, p in accepted), accepted


# -- 2.4 the deliver kind is derived from a durable marker ----------------------


@pytest.mark.asyncio
async def test_deliver_boundary_is_shipped_when_no_reopen_marker_is_in_the_window(services):
    state = services.store.create_session(brief="boundary")
    recorder = VersionRecorder(services.store)
    row = recorder.record(state, "deliver", "shipped", "# v1\n")
    services.store.save_state_and_version(state, row)
    assert recorder.deliver_boundary(state) == ("deliver", "shipped")
    # and with no deliver row at all the whole-log scan still finds no marker
    fresh = services.store.create_session(brief="boundary-fresh")
    assert recorder.deliver_boundary(fresh) == ("deliver", "shipped")


@pytest.mark.asyncio
async def test_a_reopen_marker_newer_than_the_last_deliver_row_tags_the_pass_rebuilt(services):
    state = services.store.create_session(brief="reopen")
    recorder = VersionRecorder(services.store)
    row = recorder.record(state, "deliver", "shipped", "# v1\n")
    services.store.save_state_and_version(state, row)
    time.sleep(0.01)  # the marker must be strictly newer than the row it windows against
    _reopen(services, state)
    assert recorder.deliver_boundary(state) == ("post_edit", "rebuilt")


@pytest.mark.asyncio
async def test_a_second_edit_inside_the_window_cannot_shadow_the_reopen(services):
    state = services.store.create_session(brief="shadow")
    recorder = VersionRecorder(services.store)
    row = recorder.record(state, "deliver", "shipped", "# v1\n")
    services.store.save_state_and_version(state, row)
    time.sleep(0.01)
    _reopen(services, state, reopen=True)
    time.sleep(0.01)
    _reopen(services, state, reopen=False)  # a later edit logs false; it must not clear the marker
    assert recorder.deliver_boundary(state) == ("post_edit", "rebuilt")


@pytest.mark.asyncio
async def test_the_kind_derivation_is_per_session(services):
    state_a = services.store.create_session(brief="kind-a")
    state_b = services.store.create_session(brief="kind-b")
    recorder = VersionRecorder(services.store)
    for state in (state_a, state_b):
        row = recorder.record(state, "deliver", "shipped", f"# {state.session_id}\n")
        services.store.save_state_and_version(state, row)
    time.sleep(0.01)
    _reopen(services, state_a, reopen=True)  # only session A is reopened
    assert recorder.deliver_boundary(state_a) == ("post_edit", "rebuilt")
    assert recorder.deliver_boundary(state_b) == ("deliver", "shipped")


@pytest.mark.asyncio
async def test_a_reopen_deliver_records_rebuilt_end_to_end(services):
    state, _, _ = await _run_to(services, stop_at_final=False)  # drive to DONE: a sealed shipped row
    assert state.phase is Phase.DONE
    assert len(_deliver_rows(services, state)) == 1

    time.sleep(0.01)
    _reopen(services, state)
    # the runtime reopen path: clear the spec, re-enter DELIVER as a running session
    state.spec_markdown = ""
    state.phase = Phase.DELIVER
    state.status = RunStatus.RUNNING
    state.awaiting = AwaitKind.NONE
    services.store.save_state(state)

    engine2 = WorkflowEngine(services)  # a rebuild is not a gate accept: no intent
    await engine2._step_deliver(state, emit=null_emitter)

    rebuilt = _post_edit_rows(services, state)
    assert len(rebuilt) == 1, rebuilt
    assert rebuilt[0]["kind"] == "rebuilt"
    assert rebuilt[0]["sealed"] == 0
    # the original seal still stands (append-only); the shipped row is untouched
    assert len(_deliver_rows(services, state)) == 1
