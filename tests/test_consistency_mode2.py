"""Mode 2 final-gate advisory tests (OpenSpec change add-mode2-final-gate-advisory).

The stored-only baseline selection (design D2) and the generalized report builder's mode
identity (D6) are pure-surface unit tests; the hook outcomes (changed / deduped / no-baseline /
flag-off), the pinned signal discriminators, and the never-blocks / never-touches pins land with
the gate hook itself (tasks 1.1 + 3.1 share a commit — the config audit fails on a knob nothing
reads). Harness patterns: the direct ``_step_final`` drive mirrors ``tests/test_pipeline.py``;
the scripted full run imports ``tests/test_consistency_mode3_engine.py``'s ``_run_to_done``.
Environment discipline: ``unset BA_CONFIG && unset PYTHONPATH`` before the run.
"""

from __future__ import annotations

import hashlib

import pytest

from ba_agent.config import ConsistencyCheckConfig
from ba_agent.consistency import (
    build_consistency_report,
    make_report_id,
    select_baseline_row,
    select_stored_baseline_row,
)
from ba_agent.events import EventType
from ba_agent.schemas import ChangedSectionsReport, Phase, RunStatus, SessionState
from ba_agent.spec import assemble_spec
from ba_agent.store import Store
from ba_agent.versioning import BOUNDARY_KIND, VersionRecorder
from ba_agent.workflow import WorkflowEngine

GATE_DOC = """# Demo project

## Functional Specification Document

| | |
|---|---|
| **Version** | 1.0 |
| **Date** | 2026-12-11 |
| **Status** | Approved — drafting |

## 1. Introduction

The system shall do the thing.
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _session_with_rows(store: Store, docs: list[tuple[str, str]]) -> SessionState:
    """One session; each (boundary, markdown) pair records and saves a row (the kind is the
    1:1 mapping's — ``BOUNDARY_KIND[boundary]``)."""
    state = store.create_session(brief="mode2 grounding")
    recorder = VersionRecorder(store)
    for boundary, markdown in docs:
        row = recorder.record(state, boundary, BOUNDARY_KIND[boundary], markdown)
        assert row is not None
        store.save_state_and_version(state, row)
    return state


# -- 2.1 stored-only baseline selection ------------------------------------------------


def test_select_stored_baseline_takes_the_latest_stored_row(tmp_path):
    """D2: the baseline is the latest prior ``stored`` row — publish/remediation/final_gate all
    record stored, and the newest wins over the older ones."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = _session_with_rows(store, [("publish", "# a\n"), ("final_gate", "# b\n"), ("publish", "# c\n")])
        baseline = select_stored_baseline_row(store, state.session_id)
        assert baseline is not None
        assert baseline["kind"] == "stored"
        assert baseline["sha256"] == _sha("# c\n")  # rows are metadata; markdown lives in get_version
        assert baseline["seq"] == max(v["seq"] for v in store.list_versions(state.session_id))
    finally:
        store.close()


def test_select_stored_baseline_never_falls_back_to_the_shipped_family(tmp_path):
    """D2 + the lineage rule: with no ``stored`` row, ``select_baseline_row`` would hand back a
    deliver/post_edit row (cross-lineage); the Mode 2 selector returns None instead — the caller
    signals no-baseline rather than diff assembled bytes against shipped bytes."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = _session_with_rows(store, [("deliver", "# shipped\n"), ("post_edit", "# rebuilt\n")])
        assert select_stored_baseline_row(store, state.session_id) is None
        # the contrast that makes the rule worth pinning: the general selector DOES fall back
        # (to the shipped family — deliver/post_edit), the Mode 2 selector refuses to
        fallback = select_baseline_row(store, state.session_id, kind="stored")
        assert fallback is not None and fallback["kind"] != "stored"
    finally:
        store.close()


def test_a_newer_shipped_row_does_not_displace_the_stored_baseline(tmp_path):
    """The selector reads the stored family only: a newer deliver row (shipped) never becomes
    the assembled-vs-assembled baseline."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = _session_with_rows(store, [("publish", "# stored\n"), ("deliver", "# shipped\n")])
        baseline = select_stored_baseline_row(store, state.session_id)
        assert baseline is not None
        assert baseline["kind"] == "stored"
        assert baseline["sha256"] == _sha("# stored\n")
    finally:
        store.close()


# -- 2.2 the generalized builder: mode identity -----------------------------------------


def test_the_builder_carries_the_final_gate_mode_and_identity():
    """D6: mode is ``final_gate`` and the canonical report_id includes the mode — the same triple
    under a different mode is a different identity (insert-or-ignore stays honest)."""
    state = SessionState(session_id="mode2", brief="x")
    state.dirty_sections = []
    base = GATE_DOC
    target = GATE_DOC.replace("do the thing", "do the other thing")
    report = build_consistency_report(
        mode="final_gate",
        session_id="mode2",
        state=state,
        baseline={"seq": 1, "sha256": _sha(base), "boundary": "publish", "kind": "stored", "version_label": "1.0"},
        base_markdown=base,
        target_markdown=target,
        target_sha256=_sha(target),
        target_seq=2,
    )
    assert report.mode == "final_gate"
    assert report.degraded is False
    assert report.status == "complete"
    assert report.report_id == make_report_id(
        mode="final_gate", base_seq=1, base_sha256=_sha(base), target_seq=2, target_sha256=_sha(target)
    )
    # the same triple under Mode 3's mode is a DIFFERENT identity
    assert report.report_id != make_report_id(
        mode="post_edit", base_seq=1, base_sha256=_sha(base), target_seq=2, target_sha256=_sha(target)
    )


def _gate_report(state: SessionState, base_md: str, target_md: str) -> ChangedSectionsReport:
    """One final-gate report build over the given pair — the recompute-identity fixture."""
    return build_consistency_report(
        mode="final_gate",
        session_id=state.session_id,
        state=state,
        baseline={
            "seq": 1,
            "sha256": _sha(base_md),
            "boundary": "final_gate",
            "kind": "stored",
            "version_label": "1.0",
        },
        base_markdown=base_md,
        target_markdown=target_md,
        target_sha256=_sha(target_md),
        target_seq=2,
    )


def test_an_unchanged_triple_recomputes_to_the_same_report_id():
    """D6: recompute-identity — the same inputs yield the same canonical report_id, so the
    store's insert-or-ignore makes a recompute a no-op."""
    state = SessionState(session_id="recompute", brief="x")
    state.dirty_sections = []
    first = _gate_report(state, GATE_DOC, GATE_DOC.replace("do the thing", "do the other thing"))
    second = _gate_report(state, GATE_DOC, GATE_DOC.replace("do the thing", "do the other thing"))
    assert first.report_id == second.report_id


def test_a_cover_date_only_gate_change_is_not_counted():
    """Cover-page normalization holds in the final-gate mode too: gate rounds spanning days
    differ only in the cover date — marked ``cover_date_only``, listed, excluded from the
    headline ``changed_count`` (the risk register's cross-day gate-round case)."""
    state = SessionState(session_id="cover-gate", brief="x")
    state.dirty_sections = []
    next_day = GATE_DOC.replace("2026-12-11", "2026-12-12")
    report = build_consistency_report(
        mode="final_gate",
        session_id="cover-gate",
        state=state,
        baseline={
            "seq": 1,
            "sha256": _sha(GATE_DOC),
            "boundary": "final_gate",
            "kind": "stored",
            "version_label": "1.0",
        },
        base_markdown=GATE_DOC,
        target_markdown=next_day,
        target_sha256=_sha(next_day),
        target_seq=2,
    )
    assert report.status == "complete"
    assert report.degraded is False
    assert [s.section_id for s in report.sections] == ["title"]  # stays listed (mark, not exclude)
    assert report.sections[0].cover_date_only is True
    assert report.changed_section_ids == []
    assert report.changed_count == 0
    assert report.findings == []  # no content change -> no section_changed finding


# -- 1.1 the flag itself ------------------------------------------------------------------


def test_mode2_defaults_off_and_the_flag_is_a_real_knob():
    """1.1 + Migration Plan: the flag ships off (rollback = flag off, byte-identical legacy
    path), and it is a real config field — the outcome tests below flip it on the loaded
    config and the hook reads it there (the config audit's knob rule: flag + reading hook in
    the same commit)."""
    cfg = ConsistencyCheckConfig()
    assert cfg.enabled is False
    assert cfg.mode2_final_gate is False
    assert cfg.mode3_post_edit is False
    cfg.mode2_final_gate = True  # mutable like every other config field
    assert cfg.mode2_final_gate is True


# -- 3.1 the four hook outcomes -----------------------------------------------------------

MINIMAL_SPEC = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400


def _enable_mode2(services) -> None:
    """The Mode 2 flag gate on the loaded config (design D4: enabled AND mode2_final_gate)."""
    services.config.consistency_check.enabled = True
    services.config.consistency_check.mode2_final_gate = True


def _gate_drive(services):
    """One direct drive of the final-gate approval path on a fresh session: phase FINAL + a
    minimal assembled document, then the owner's approve decision.

    The recording boundary (design D1) lives in ``_apply_final_approval`` — the door out of
    Phase.FINAL — not in the presenting ``_step_final``, so the drive approves. A fixture gate
    item holds the gate AFTER the record + advisory land (a non-lint item survives
    ``_refresh_gate_items``): the design's intended held-gate case — the advisory rides the
    record, and the drive stops there. ``final_pass`` is disabled so the drive is deterministic:
    the advisory's inputs are the gate's own reassembly, not a model pass. The proceed-to-
    approval path is pinned by the full-run test below.
    """
    state = services.store.create_session(brief="mode2 hook grounding")
    services.config.final_pass.enabled = False
    engine = WorkflowEngine(services)
    state.phase = Phase.FINAL
    state.spec_markdown = MINIMAL_SPEC
    state.gate_items = ["sponsor hold: fixture item"]
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    return state, engine, events, emit


def _seed_baseline(services, state, markdown: str):
    """A prior assembled state to compare against (D2: the latest prior ``stored`` row)."""
    row = VersionRecorder(services.store).record(state, "publish", BOUNDARY_KIND["publish"], markdown)
    assert row is not None
    services.store.save_state_and_version(state, row)
    return row


@pytest.mark.asyncio
async def test_a_changed_gate_persists_the_advisory_with_the_gate_row(services):
    """3.1 changed outcome + 3.3 atomicity: the advisory report row and the gate row commit in
    one transaction — the report's target_seq is the gate row's allocated seq, and the gate
    row's ``version`` event carries the additive ``consistency`` summary (D5: no new event
    type)."""
    _enable_mode2(services)
    state, engine, _events, emit = _gate_drive(services)
    baseline = _seed_baseline(services, state, "# earlier assembled state\n")

    await engine._apply_final_approval(state, True, "", emit=emit)

    store = services.store
    gate_rows = [r for r in store.list_versions(state.session_id) if r["boundary"] == "final_gate"]
    assert len(gate_rows) == 1  # the gate recorded (its bytes differ from the baseline)
    reports = store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    row = reports[0]
    assert row["mode"] == "final_gate"
    assert row["target_seq"] == gate_rows[0]["seq"]  # one transaction (3.3)
    assert row["base_seq"] == baseline.seq  # D2: the latest prior stored row
    report = row["report"]
    assert report["mode"] == "final_gate"
    assert report["status"] == "complete" and report["degraded"] is False
    assert report["changed_count"] >= 1  # the gate's content really changed
    kinds = {f["kind"] for f in report["findings"]}
    assert kinds <= {"section_changed", "ledger_field_conflict", "duplicate_agreement"}  # D10
    # the gate row's version event carries the additive consistency summary (3.3)
    version_events = [
        e
        for e in store.get_events(state.session_id)
        if e["type"] == EventType.VERSION and int(e["payload"].get("seq", 0)) == gate_rows[0]["seq"]
    ]
    assert version_events and "consistency" in version_events[-1]["payload"]
    summary = version_events[-1]["payload"]["consistency"]
    assert summary["mode"] == "final_gate"
    assert summary["report_id"] == row["report_id"]


@pytest.mark.asyncio
async def test_a_byte_identical_gate_emits_a_no_change_notice(services):
    """3.1 deduped outcome + D5/D8: the gate's bytes are sha-identical to the latest ``stored``
    row, so ``record()`` deduped and no row was written — the owner still gets a notice, never
    silence. The target sha equals the baseline's: that is exactly why the recorder deduped."""
    _enable_mode2(services)
    state, engine, events, emit = _gate_drive(services)
    store = services.store
    # the baseline IS what the gate will reassemble: same state, same bytes -> dedupe
    baseline = _seed_baseline(services, state, assemble_spec(state))

    await engine._apply_final_approval(state, True, "", emit=emit)

    gate_rows = [r for r in store.list_versions(state.session_id) if r["boundary"] == "final_gate"]
    assert gate_rows == []  # deduped: nothing recorded
    assert store.list_consistency_reports(state.session_id) == []  # no report
    notices = [p for t, p in events if t == EventType.LOG and p.get("event") == "consistency_gate_no_change"]
    assert len(notices) == 1
    assert notices[0]["message"]  # the log case renders payload.message
    assert notices[0]["base_seq"] == baseline.seq
    assert notices[0]["target_sha256"] == baseline.sha256


@pytest.mark.asyncio
async def test_the_first_gate_round_emits_a_no_baseline_notice(services):
    """3.1 no-baseline outcome + D2: the gate records (the first ``stored`` row) but there is
    nothing to compare against — no report is stored, and the owner still hears from the gate."""
    _enable_mode2(services)
    state, engine, events, emit = _gate_drive(services)  # fresh session: no stored rows at all

    await engine._apply_final_approval(state, True, "", emit=emit)

    store = services.store
    gate_rows = [r for r in store.list_versions(state.session_id) if r["boundary"] == "final_gate"]
    assert len(gate_rows) == 1  # the gate recorded
    assert store.list_consistency_reports(state.session_id) == []  # no report (D2)
    notices = [p for t, p in events if t == EventType.LOG and p.get("event") == "consistency_gate_no_baseline"]
    assert len(notices) == 1
    assert notices[0]["message"]
    assert notices[0]["target_sha256"] == gate_rows[0]["sha256"]  # the gate's own bytes


@pytest.mark.asyncio
async def test_the_flag_off_preserves_the_exact_current_gate_path(services):
    """3.1 flag-off + D4/Migration Plan: defaults are off — the gate records exactly as today,
    no advisory computed, no report stored, no signal emitted."""
    state, engine, events, emit = _gate_drive(services)
    store = services.store
    _seed_baseline(services, state, "# earlier assembled state\n")

    await engine._apply_final_approval(state, True, "", emit=emit)

    gate_rows = [r for r in store.list_versions(state.session_id) if r["boundary"] == "final_gate"]
    assert len(gate_rows) == 1  # the gate still records
    assert store.list_consistency_reports(state.session_id) == []  # no advisory
    assert [p for t, p in events if t == EventType.LOG and str(p.get("event", "")).startswith("consistency_gate")] == []


# -- 3.1 scenarios: the advisory never gates, parks, or blocks ----------------------------


@pytest.mark.asyncio
async def test_an_advisory_never_touches_the_gate_parking(services):
    """3.1 scenario: the advisory never gates, parks, or blocks — with the advisory present
    (findings on a changed gate), the gate's ``awaiting``/``status`` land exactly where the
    flag-off drive lands them."""
    # flag-off drive (defaults)
    state_off, engine_off, _, emit_off = _gate_drive(services)
    store = services.store
    _seed_baseline(services, state_off, "# earlier assembled state\n")
    await engine_off._apply_final_approval(state_off, True, "", emit=emit_off)

    # flag-on drive (changed gate -> advisory with findings)
    _enable_mode2(services)
    state_on, engine_on, _, emit_on = _gate_drive(services)
    _seed_baseline(services, state_on, "# earlier assembled state\n")
    await engine_on._apply_final_approval(state_on, True, "", emit=emit_on)

    reports = store.list_consistency_reports(state_on.session_id)
    assert len(reports) == 1  # the advisory really fired on the second drive
    assert (state_on.awaiting, state_on.status) == (state_off.awaiting, state_off.status)


@pytest.mark.asyncio
async def test_an_advisory_never_blocks_approval(services):
    """3.1 scenario: the gate produces an advisory with findings; the session still proceeds
    through hold-check, remediation and approval to DONE — nothing waits on the owner because
    of the advisory. (Scripted run: tests/test_consistency_mode3_engine's drive.)"""
    from test_consistency_mode3_engine import _run_to_done

    _enable_mode2(services)
    state = await _run_to_done(services)
    assert state.phase is Phase.DONE and state.status is RunStatus.DONE
    store = services.store
    reports = store.list_consistency_reports(state.session_id)
    assert len(reports) == 1
    assert reports[0]["mode"] == "final_gate"
    gate_rows = [r for r in store.list_versions(state.session_id) if r["boundary"] == "final_gate"]
    assert reports[0]["target_seq"] == gate_rows[0]["seq"]
