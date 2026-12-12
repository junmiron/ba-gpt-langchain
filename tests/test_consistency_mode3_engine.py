"""Mode 3 hook tests: the feature-flagged report in ``_step_deliver`` (change tasks 3.1-3.3).

The owner-specified scenarios (5.1 no-op rebuild, 5.2 cross-day rebuild, 5.3 in-flight-pass
race, 5.4 no-effect edit) live here too — they are the acceptance surface of the same hook.

Harness patterns mirror ``tests/test_document_versions.py`` (scripted gateway via the house
``services`` fixture, ``_run_to``-style drive to DONE, marker+reopen+``_step_deliver`` for the
rebuild pass) and ``tests/test_document_versions_api.py`` (in-process app for 5.3). The clock
is pinned where a scenario turns on the cover date, so the suite never flakes across midnight.
"""

from __future__ import annotations

import json
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from ba_agent.events import EventType
from ba_agent.runtime import SessionManager
from ba_agent.schemas import AwaitKind, LedgerItem, Phase, RunStatus
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = (
    "We need a portal for insurance brokers to submit and track claims. Today everything is email. "
    "About 300 brokers, peak in winter, must integrate with the existing policy system over REST."
)
ANSWER = "Around 400 claims per month, mostly PDFs."


# --------------------------------------------------------------------------- helpers


async def _run_to_done(services):
    """Drive a scripted run to DONE — the same loop tests/test_document_versions.py uses."""
    state = services.store.create_session(brief=BRIEF)
    engine = WorkflowEngine(services)
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine.advance(state, emit=emit)
    for _ in range(60):
        if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
            break
        if state.awaiting is AwaitKind.ANSWER:
            question = state.current_question
            assert question is not None, "engine said it was waiting but no question is pending"
            await engine.submit_answer(state, question.id, answer=ANSWER, emit=emit)
        elif state.awaiting is AwaitKind.APPROVAL:
            open_items = [i for i in state.gate_items if i not in state.gate_acknowledgements]
            await engine.set_approval(
                state, True, json.dumps({"stories": {}, "fixes": {}, "acknowledge": open_items}), emit=emit
            )
        else:
            pytest.fail(f"stalled phase={state.phase.value} awaiting={state.awaiting.value} error={state.error}")
    assert state.phase is Phase.DONE
    assert state.status is RunStatus.DONE
    return state


def _enable(services) -> None:
    """Turn the Mode 3 flags on (both are required; defaults are off)."""
    services.config.consistency_check.enabled = True
    services.config.consistency_check.mode3_post_edit = True


def _reopen_marker(services, state, *, reopen: bool = True) -> None:
    """Log the durable LEDGER marker a post-delivery ledger edit writes (runtime._apply_ledger_edit)."""
    services.store.log_event(
        state.session_id,
        EventType.LEDGER,
        {"event": "edited", "id": "edit-1", "title": "corrected", "reopen_deliverables": reopen},
    )


async def _rebuild(services, state, emit=None) -> None:
    """The runtime reopen path + a deliver pass — exactly as test_document_versions drives it."""
    from ba_agent.events import null_emitter

    state.spec_markdown = ""
    state.phase = Phase.DELIVER
    state.status = RunStatus.RUNNING
    state.awaiting = AwaitKind.NONE
    services.store.save_state(state)
    engine = WorkflowEngine(services)
    await engine._step_deliver(state, emit=emit or null_emitter)


def _collector() -> tuple[list[tuple[str, dict]], object]:
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    return events, emit


def _rows(services, state, *, boundary: str | None = None, kind: str | None = None) -> list[dict]:
    return [
        r
        for r in services.store.list_versions(state.session_id)
        if (boundary is None or r["boundary"] == boundary) and (kind is None or r["kind"] == kind)
    ]


def _edit_ledger(state, item, **fields) -> None:
    """A direct state edit with a durable reopen marker — the byte-changing correction."""
    for key, value in fields.items():
        setattr(item, key, value)


class _PinnedDate(date):
    """A ``datetime.date`` stand-in whose ``today()`` is pinned — the cross-day scenarios control it."""

    pinned: date = date(2026, 12, 11)

    @classmethod
    def today(cls):  # type: ignore[override]
        return cls.pinned


@pytest.fixture()
def pinned_date(monkeypatch):
    """Pin the cover-date clock so rebuild scenarios never flake across midnight."""
    from ba_agent import spec as spec_module

    _PinnedDate.pinned = date(2026, 12, 11)
    monkeypatch.setattr(spec_module, "date", _PinnedDate)
    return _PinnedDate


# --------------------------------------------------------------------------- 3.1 the flag gate


@pytest.mark.asyncio
async def test_flag_off_preserves_the_exact_current_reopen_and_rebuild_path(services):
    """Task 3.1 (flag off): the default config keeps today's behaviour byte for byte — the
    rebuild still records its row, but no report is computed, no table is written, and no
    signal is emitted (design Migration Plan: "flag off preserves exact current behavior").
    """
    state = await _run_to_done(services)
    assert state.ledger, "a scripted run always lands ledger items"

    # the requirement row is the one the assembler renders (facts with empty titles are not)
    item = next(i for i in state.ledger if i.kind == "requirement")
    _edit_ledger(state, item, title=item.title + " (corrected)", body=item.body + " Corrected wording.")
    services.store.save_state(state)
    time.sleep(0.01)
    _reopen_marker(services, state)

    events, emit = _collector()
    await _rebuild(services, state, emit=emit)

    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 1, rebuilt  # the current reopen+rebuild path still records
    assert services.store.list_consistency_reports(state.session_id) == []  # no table write
    version_events = [e for e in services.store.get_events(state.session_id) if e["type"] == EventType.VERSION]
    assert version_events and "consistency" not in version_events[-1]["payload"]  # no summary key
    assert [e for e in events if e[0] == EventType.LOG] == []  # and no signal either


@pytest.mark.asyncio
async def test_flag_on_persists_the_report_with_the_rebuilt_row_and_completes(services, pinned_date):
    """Task 3.1 (flag on): a byte-changing rebuild persists the report in the same save as the
    rebuilt row (D6), the pass still completes to DONE, and the ``version`` event carries the
    additive ``consistency`` summary (task 3.3) — no new event type (D5).
    """
    state = await _run_to_done(services)
    assert state.ledger, "a scripted run always lands ledger items"
    shipped = _rows(services, state, kind="shipped")
    assert len(shipped) == 1
    _enable(services)

    # the requirement row is the one the assembler renders (facts with empty titles are not)
    item = next(i for i in state.ledger if i.kind == "requirement")
    _edit_ledger(state, item, title=item.title + " (corrected)", body=item.body + " Corrected wording.")
    services.store.save_state(state)
    time.sleep(0.01)
    _reopen_marker(services, state)

    events, emit = _collector()
    await _rebuild(services, state, emit=emit)

    # the pass still completes
    assert state.phase is Phase.DONE
    assert state.status is RunStatus.DONE

    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 1, rebuilt
    assert rebuilt[0]["sha256"] != shipped[0]["sha256"]  # the edit really changed the bytes

    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    row = reports[0]
    assert row["target_seq"] == rebuilt[0]["seq"]  # atomic with the deliver row (D6)
    report = row["report"]
    assert report["mode"] == "post_edit"
    assert report["status"] == "complete"
    assert report["degraded"] is False
    assert report["base"]["row_seq"] == shipped[0]["seq"]  # baseline = the owner's last-seen row (D3)
    assert report["changed_count"] >= 1
    kinds = {f["kind"] for f in report["findings"]}
    assert kinds and kinds <= {"section_changed", "ledger_field_conflict", "duplicate_agreement"}  # D10

    # task 3.3: the summary rides the existing version event — report id, changed count, status
    version_events = [e for e in services.store.get_events(state.session_id) if e["type"] == EventType.VERSION]
    summary = version_events[-1]["payload"]["consistency"]
    assert summary["report_id"] == row["report_id"]
    assert summary["mode"] == "post_edit"
    assert summary["changed_count"] == report["changed_count"]
    assert summary["status"] == "complete"
    # and no dedupe signal fires: a new row recorded, so there is nothing to disambiguate
    assert [e for e in events if e[0] == EventType.LOG] == []


# --------------------------------------------------------------------------- 3.2 the dedupe outcome


@pytest.mark.asyncio
async def test_a_deduped_rebuild_without_a_standing_report_signals_no_change(services, pinned_date):
    """Task 3.2 (branch B): ``record()`` returned ``None`` and no report stands for the dedupe
    target (its row was recorded with the flag off), so the hook emits ``consistency_no_change``
    — the disambiguated half of D8.
    """
    state = await _run_to_done(services)

    # first rebuild with the flag OFF: the row lands, no report
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)
    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 1
    assert services.store.list_consistency_reports(state.session_id) == []

    # flag on; an identical rebuild dedupes against the reportless row
    _enable(services)
    time.sleep(0.01)
    _reopen_marker(services, state)
    events, emit = _collector()
    await _rebuild(services, state, emit=emit)

    assert len(_rows(services, state, boundary="post_edit")) == 1  # the dedupe held: no new row
    log_events = [p for (t, p) in events if t == EventType.LOG]
    assert len(log_events) == 1, log_events
    assert log_events[0]["event"] == "consistency_no_change"
    assert log_events[0]["target_sha256"] == rebuilt[0]["sha256"]


@pytest.mark.asyncio
async def test_the_crash_window_dedupe_finds_the_committed_report(services, pinned_date):
    """Task 3.2 (crash-window case, D8): row+report committed, session not yet DONE — a later
    identical rebuild must signal ``consistency_report_recorded`` (with the standing report's
    id), never the false ``consistency_no_change`` a naive hook would emit.
    """
    state = await _run_to_done(services)
    _enable(services)

    # the requirement row is the one the assembler renders (facts with empty titles are not)
    item = next(i for i in state.ledger if i.kind == "requirement")
    _edit_ledger(state, item, title=item.title + " (corrected)")
    services.store.save_state(state)
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)
    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 1
    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 1  # row + report committed atomically

    # the crash: the DONE stamp never lands — the session stands at DELIVER/RUNNING
    state.phase = Phase.DELIVER
    state.status = RunStatus.RUNNING
    state.awaiting = AwaitKind.NONE
    services.store.save_state(state)

    # a later identical rebuild dedupes; the standing report is the signal
    time.sleep(0.01)
    _reopen_marker(services, state)
    events, emit = _collector()
    await _rebuild(services, state, emit=emit)

    assert len(_rows(services, state, boundary="post_edit")) == 1  # still no new row
    log_events = [p for (t, p) in events if t == EventType.LOG]
    assert len(log_events) == 1, log_events
    assert log_events[0]["event"] == "consistency_report_recorded"
    assert log_events[0]["report_id"] == reports[0]["report_id"]


# --------------------------------------------------------------------------- 5.1 / 5.4 the owner scenarios


@pytest.mark.asyncio
async def test_a_noop_rebuild_reports_an_empty_change_set_and_the_second_pass_signals_it(services, pinned_date):
    """Task 5.1: rebuild the same state twice — identical shipped sha, empty change set on the
    first pass, and the second (deduped) pass emits the no-change signal. Never silence.
    """
    state = await _run_to_done(services)
    _enable(services)
    shipped = _rows(services, state, kind="shipped")
    assert len(shipped) == 1

    # first rebuild: no content change, just the reopen marker
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)
    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 1
    assert rebuilt[0]["sha256"] == shipped[0]["sha256"]  # identical shipped sha

    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    report = reports[0]["report"]
    assert report["changed_count"] == 0  # empty change set
    assert report["sections"] == []
    assert report["base"]["row_seq"] == shipped[0]["seq"]

    # second rebuild: byte-identical -> dedupe -> the signal, not silence
    time.sleep(0.01)
    _reopen_marker(services, state)
    events, emit = _collector()
    await _rebuild(services, state, emit=emit)
    assert len(_rows(services, state, boundary="post_edit")) == 1
    log_events = [p for (t, p) in events if t == EventType.LOG]
    assert len(log_events) == 1, log_events
    # D8: a report already stands for the dedupe target, so the signal points at it
    assert log_events[0]["event"] == "consistency_report_recorded"
    assert log_events[0]["report_id"] == reports[0]["report_id"]


@pytest.mark.asyncio
async def test_a_no_effect_edit_produces_an_empty_report_then_the_signal(services, pinned_date):
    """Task 5.4: an edit that changes no shipped bytes produces the empty report row on the
    first rebuild and the no-change signal family on later rebuilds — through the real
    ``edit_ledger`` path (durable LEDGER event, reopen marker included).
    """
    state = await _run_to_done(services)
    _enable(services)
    manager = SessionManager(services)
    item = state.ledger[0]
    item_id = item.id

    # an edit that changes nothing: the same title re-applied
    time.sleep(0.01)
    result = await manager.edit_ledger(state.session_id, item_id, {"title": item.title})
    assert result is not None  # the item exists; the edit applied

    # the edit's LEDGER event carries an empty fields diff — no fabricated conflict context
    ledger_events = [
        e
        for e in services.store.get_events(state.session_id)
        if e["type"] == EventType.LEDGER and e["payload"].get("event") == "edited"
    ]
    assert ledger_events[-1]["payload"]["fields"] == []
    assert ledger_events[-1]["payload"]["reopen_deliverables"] is True  # a finished session reopens

    # first rebuild: the empty report row
    live = manager.get_state(state.session_id)
    await _rebuild(services, live)
    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    report = reports[0]["report"]
    assert report["changed_count"] == 0
    assert report["sections"] == []

    # later rebuild: the edit again (the session is DONE once more), then the dedupe signal
    time.sleep(0.01)
    result = await manager.edit_ledger(state.session_id, item_id, {"title": item.title})
    assert result is not None  # the item exists; the edit applied
    events, emit = _collector()
    await _rebuild(services, manager.get_state(state.session_id), emit=emit)
    log_events = [p for (t, p) in events if t == EventType.LOG]
    assert len(log_events) == 1, log_events
    assert log_events[0]["event"] == "consistency_report_recorded"
    assert log_events[0]["report_id"] == reports[0]["report_id"]


# --------------------------------------------------------------------------- 5.2 the cross-day rebuild


@pytest.mark.asyncio
async def test_a_cross_day_rebuild_marks_the_cover_date_and_excludes_it(pinned_date, services):
    """Task 5.2 (D9): rebuilding on a later day moves only the cover date; the diff is marked
    ``cover_date_only`` and excluded from the headline changed count.
    """
    state = await _run_to_done(services)
    _enable(services)

    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)  # same day: byte-identical rebuild
    first = services.store.list_consistency_reports(state.session_id)
    assert len(first) == 1
    assert first[0]["report"]["changed_count"] == 0

    # the next day: only the cover date moves
    pinned_date.pinned = date(2026, 12, 12)
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)

    rebuilt = _rows(services, state, boundary="post_edit")
    assert len(rebuilt) == 2, rebuilt  # bytes differ (the date), so a new row records
    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 2
    report = next(r for r in reports if r["target_seq"] == rebuilt[1]["seq"])["report"]
    # the baseline is the same-kind rule: the latest prior rebuilt row (D3)
    assert report["base"]["row_seq"] == rebuilt[0]["seq"]
    assert report["changed_count"] == 0  # the cover-date-only diff is excluded from the headline
    title_diffs = [s for s in report["sections"] if s["section_id"] == "title"]
    assert len(title_diffs) == 1
    assert title_diffs[0]["cover_date_only"] is True
    assert report["status"] == "complete"
    assert not report["degraded"]


# --------------------------------------------------------------------------- 5.3 the in-flight-pass race (D12)


def _race_app(config, monkeypatch):
    """An in-process app over the throwaway config root, with its manager exposed."""
    from ba_agent.server.app import create_app

    monkeypatch.setattr("ba_agent.services.get_gateway", lambda _config: FakeGateway())
    app = create_app(config)
    client = TestClient(app)
    client.__enter__()
    return app, client


def _seed_inflight_session(app, *, phase: Phase) -> tuple[str, str]:
    """A session with one ledger item parked at ``phase``; returns (session_id, item_id)."""
    manager = app.state.manager
    state = manager.services.store.create_session(brief=BRIEF)
    state.ledger.append(
        LedgerItem(id="FR-001", kind="requirement", title="Submit claim online", body="The system shall…")
    )
    state.phase = phase
    state.status = RunStatus.RUNNING
    manager.services.store.save_state(state)
    manager.get_state(state.session_id)  # register the runtime the routes use
    return state.session_id, "FR-001"


def test_an_edit_landing_while_a_pass_completes_reopens_and_schedules(config, monkeypatch):
    """Task 5.3's race, FIXED (the D12 follow-up change): ``app.py`` used to read ``was_finished``
    from the live state BEFORE the lock (taken inside ``manager.edit_ledger``), while an in-flight
    ``_run`` holds the lock across ``engine.advance()``. An edit landing while the pass completes
    to DONE reopened the session (the edit saw DONE under the lock) WITHOUT scheduling ``advance``
    and returned ``deliverables_rebuilt=False``. The fix: ``edit_ledger`` returns the under-lock
    decision (``updated, reopened``) and the endpoint drives scheduling and the return from it —
    the race window is closed.
    """
    app, client = _race_app(config, monkeypatch)
    try:
        manager = app.state.manager
        session_id, item_id = _seed_inflight_session(app, phase=Phase.DELIVER)

        scheduled: list[tuple[str, str]] = []

        async def spy_schedule(session_id: str, reason: str = "advance", **kwargs):
            scheduled.append((session_id, reason))
            return {"queued": False, "busy": False, "reason": reason}

        monkeypatch.setattr(manager, "schedule", spy_schedule)

        real_edit = manager.edit_ledger

        async def racing_edit(session_id: str, item_id: str, patch_data):
            # the in-flight pass completes while the request waits for the lock
            manager.get_state(session_id).phase = Phase.DONE
            return await real_edit(session_id, item_id, patch_data)

        monkeypatch.setattr(manager, "edit_ledger", racing_edit)

        resp = client.post(f"/api/sessions/{session_id}/ledger/{item_id}", json={"title": "corrected"})
        assert resp.status_code == 200, resp.text
        body = resp.json()

        # the under-lock decision won: the endpoint knew the session had finished…
        assert body["deliverables_rebuilt"] is True
        assert scheduled == [(session_id, "advance")]  # …so the reopened session is scheduled
        # the edit itself saw DONE under the lock and reopened (the durable marker says so)
        ledger_events = [
            e
            for e in manager.services.store.get_events(session_id)
            if e["type"] == EventType.LEDGER and e["payload"].get("event") == "edited"
        ]
        assert ledger_events[-1]["payload"]["reopen_deliverables"] is True
        after = manager.services.store.load_state(session_id)
        assert after is not None
        assert after.phase is Phase.DELIVER  # reopened, and the rebuild pass is scheduled
    finally:
        client.__exit__(None, None, None)


def test_a_post_delivery_edit_without_the_race_schedules_the_rebuild(config, monkeypatch):
    """The control direction of 5.3: with the session already DONE at edit time (no interleaving),
    the under-lock decision is True and the endpoint schedules the rebuild. Unchanged by the fix —
    this direction always worked; the race above is now closed.
    """
    app, client = _race_app(config, monkeypatch)
    try:
        manager = app.state.manager
        session_id, item_id = _seed_inflight_session(app, phase=Phase.DONE)

        scheduled: list[tuple[str, str]] = []

        async def spy_schedule(session_id: str, reason: str = "advance", **kwargs):
            scheduled.append((session_id, reason))
            return {"queued": False, "busy": False, "reason": reason}

        monkeypatch.setattr(manager, "schedule", spy_schedule)

        resp = client.post(f"/api/sessions/{session_id}/ledger/{item_id}", json={"title": "corrected"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["deliverables_rebuilt"] is True
        assert scheduled == [(session_id, "advance")]
        after = manager.services.store.load_state(session_id)
        assert after is not None and after.phase is Phase.DELIVER  # reopened by the edit
    finally:
        client.__exit__(None, None, None)


# --------------------------------------------------------------------------- (d) the seal auto-follow


@pytest.mark.asyncio
async def test_the_next_post_edit_report_follows_the_seal_to_the_re_seal_row(services, pinned_date):
    """Design verification (d): the Mode 3 seal reference auto-follows. The report reads the
    standing seal at build time (workflow.py:2241), so after an explicit re-seal the next
    post-edit report points at the re-seal row — there is no auto-follow code to break; this
    pins that the read-at-build IS the follow. (The design's allow-list named this file's
    sibling ``test_consistency_mode3.py``; (d) is a hook-surface assertion and lives here,
    with the drive machinery — this file's docstring claims ownership of the hook acceptance
    surface.)"""
    state = await _run_to_done(services)
    _enable(services)
    assert state.ledger, "a scripted run always lands ledger items"

    # edit + rebuild once: the first post-edit report follows the GATE seal.
    item = next(i for i in state.ledger if i.kind == "requirement")
    _edit_ledger(state, item, title=item.title + " (corrected)", body=item.body + " Corrected wording.")
    services.store.save_state(state)
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)
    # the direct-drive helper stops where the runner's save would resume: _step_deliver persists
    # mid-pass (phase still DELIVER) and sets DONE in memory only, so persist the finished state
    # before the re-seal — its row-2 read is the DB's, by design.
    services.store.save_state(state)

    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    gate_seal = services.store.current_seal(state.session_id)
    assert gate_seal is not None, "the scripted run's FINAL gate must have sealed"
    assert reports[0]["report"]["seal_ref"] == {"seq": gate_seal["seq"], "sha256": gate_seal["sha256"]}

    # the owner re-seals the rebuild they just reviewed — the primitive. The deliver pass wrote
    # the on-disk file (write_deliverables), so row 8's provenance check passes on the engine path.
    rebuilt = _rows(services, state, boundary="post_edit")[-1]
    deliverable = services.config.out_dir(state.session_id) / "functional_specification.md"
    seq, sha256, _act = services.store.re_seal(state, deliverable)
    assert sha256 == rebuilt["sha256"]  # the re-seal sealed exactly the reviewed bytes
    assert int(services.store.current_seal(state.session_id)["seq"]) == seq

    # edit + rebuild again: the new report's seal_ref follows the seal to the re-seal row.
    _edit_ledger(state, item, title=item.title + " (again)", body=item.body + " More wording.")
    services.store.save_state(state)
    time.sleep(0.01)
    _reopen_marker(services, state)
    await _rebuild(services, state)

    # the list surface is newest-first (store.py:1211): reports[0] is the new report — its
    # seal_ref follows the seal to the re-seal row, and the earlier report still cites the gate
    # seal it was built against. History stays true; only the standing reference moves.
    reports = services.store.list_consistency_reports(state.session_id)
    assert len(reports) == 2
    assert reports[0]["report"]["seal_ref"] == {"seq": seq, "sha256": sha256}
    assert reports[1]["report"]["seal_ref"] == {"seq": gate_seal["seq"], "sha256": gate_seal["sha256"]}
