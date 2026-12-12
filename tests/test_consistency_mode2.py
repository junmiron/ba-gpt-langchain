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

from ba_agent.consistency import (
    build_consistency_report,
    make_report_id,
    select_baseline_row,
    select_stored_baseline_row,
)
from ba_agent.schemas import ChangedSectionsReport, SessionState
from ba_agent.store import Store
from ba_agent.versioning import BOUNDARY_KIND, VersionRecorder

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
