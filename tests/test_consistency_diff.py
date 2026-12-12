"""The diff contract: section-level diff, baseline selector, cover normalization, detectors.

Covers OpenSpec change ``add-consistency-check-review`` change tasks 2.1-2.4 — pure functions
over shipped bytes, no model calls, no engine. Patterns follow ``tests/test_document_versions.py``
(store fixtures via ``VersionRecorder``); environment discipline: ``unset BA_CONFIG && unset
PYTHONPATH`` before the run.
"""

from __future__ import annotations

import hashlib

import pytest

from ba_agent.consistency import (
    REPORT_SCHEMA_VERSION,
    build_consistency_report,
    collect_edited_rows,
    diff_section_bodies,
    make_finding_id,
    make_report_id,
    next_version_seq,
    select_baseline_row,
)
from ba_agent.schemas import ConsistencyFinding, LedgerItem, SessionState
from ba_agent.store import Store
from ba_agent.versioning import VersionRecorder

DOC = """# Demo project

## Functional Specification Document

| | |
|---|---|
| **Version** | 1.0 |
| **Date** | 2026-12-11 |
| **Status** | Approved — drafting |
| **Author** | BA agent (LangChain) |
| **Sponsor** | TBD |
| **Related Area** | TBD |

## 1. Introduction

Hello world, this is the introduction.

## 2. Scope

In scope: claims. Out of scope: payments.
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# -- 2.1 diff_section_bodies: section-level, deterministic, one lineage ------------


def test_byte_identical_input_yields_an_empty_change_set():
    """A no-op rebuild's diff is empty — unchanged sections are not listed (spec scenario)."""
    assert diff_section_bodies(DOC, DOC) == []


def test_mixed_lineages_are_refused():
    """Assembled-vs-shipped is never compared (D2): export transforms re-mint register ids."""
    with pytest.raises(ValueError, match="cross-lineage"):
        diff_section_bodies(DOC, DOC, before_lineage="assembled", after_lineage="shipped")
    with pytest.raises(ValueError, match="cross-lineage"):
        diff_section_bodies(DOC, DOC, before_lineage="shipped", after_lineage="assembled")
    with pytest.raises(ValueError, match="unknown lineage"):
        diff_section_bodies(DOC, DOC, before_lineage="git")


def test_changed_sections_are_listed_with_kind_and_hashes():
    """A content edit reports the changed section with its raw body hashes (rule 1/2)."""
    edited = DOC.replace("Hello world, this is the introduction.", "Hello world, revised.")
    diffs = diff_section_bodies(DOC, edited)
    assert len(diffs) == 1
    diff = diffs[0]
    assert diff.section_id == "introduction"
    assert diff.change_kind == "modified"
    assert diff.cover_date_only is False
    assert diff.before_sha256 == _sha(_section_body(DOC, "introduction"))
    assert diff.after_sha256 == _sha(_section_body(edited, "introduction"))


def test_added_and_removed_sections_are_reported():
    """A section present on one side only is added/removed, never silently dropped."""
    without_intro = DOC.replace("## 1. Introduction\n\nHello world, this is the introduction.\n\n", "")
    diffs = diff_section_bodies(DOC, without_intro)
    assert [(d.section_id, d.change_kind) for d in diffs] == [("introduction", "removed")]
    diffs = diff_section_bodies(without_intro, DOC)
    assert [(d.section_id, d.change_kind) for d in diffs] == [("introduction", "added")]


def _section_body(markdown: str, section_id: str) -> str:
    """The raw block text of one section (heading included) — the hash basis of the diff."""
    from ba_agent.consistency import _sections_by_id

    return _sections_by_id(markdown)[section_id]


# -- 2.2 the same-kind baseline selector ------------------------------------------


def _seed_store(tmp_path):
    store = Store(tmp_path / "t.sqlite")
    state = store.create_session(brief="baseline")
    return store, state


def test_baseline_is_the_row_the_recorder_dedupe_against(tmp_path):
    """The selector returns exactly the dedupe target: the latest prior row of the same kind."""
    store, state = _seed_store(tmp_path)
    recorder = VersionRecorder(store)
    shipped = recorder.record(state, "deliver", "shipped", "# v1\n")
    assert shipped is not None
    store.save_state_and_version(state, shipped)
    rebuilt_a = recorder.record(state, "post_edit", "rebuilt", "# v2\n")
    assert rebuilt_a is not None
    store.save_state_and_version(state, rebuilt_a)
    rebuilt_b = recorder.record(state, "post_edit", "rebuilt", "# v3\n")
    assert rebuilt_b is not None
    store.save_state_and_version(state, rebuilt_b)

    baseline = select_baseline_row(store, state.session_id, kind="rebuilt")
    assert baseline is not None
    assert baseline["seq"] == rebuilt_b.seq  # the latest rebuilt row — not the older one
    # the dedupe target proof: a record() with rebuilt_b's bytes dedupes (returns None), and the
    # selector's row is exactly the row those bytes were compared against
    assert recorder.record(state, "post_edit", "rebuilt", "# v3\n") is None

    # a shipped pass falls back to the shipped lineage when no rebuilt row exists yet
    store2, state2 = _seed_store(tmp_path / "second.sqlite")
    rec2 = VersionRecorder(store2)
    first = rec2.record(state2, "deliver", "shipped", "# first\n")
    assert first is not None
    store2.save_state_and_version(state2, first)
    baseline2 = select_baseline_row(store2, state2.session_id, kind="rebuilt")
    assert baseline2 is not None
    assert baseline2["kind"] == "shipped"  # no prior rebuilt row -> the owner's last-seen state
    store.close()
    store2.close()


def test_baseline_is_none_when_no_rows_exist(tmp_path):
    """No version rows at all -> no baseline (the report builder degrades on it)."""
    store, state = _seed_store(tmp_path)
    assert select_baseline_row(store, state.session_id, kind="rebuilt") is None
    assert next_version_seq(store, state.session_id) == 1
    store.close()


def test_next_version_seq_tracks_the_allocated_seq(tmp_path):
    """The seq the next row will get — the report identity's target part before the save."""
    store, state = _seed_store(tmp_path)
    recorder = VersionRecorder(store)
    row = recorder.record(state, "deliver", "shipped", "# v1\n")
    assert row is not None
    store.save_state_and_version(state, row)
    assert next_version_seq(store, state.session_id) == row.seq + 1
    store.close()


# -- 2.3 cover-page normalization --------------------------------------------------


def test_cover_date_and_status_only_diff_is_marked_and_excluded_from_the_headline():
    """A cross-day rebuild is cover-page-only: marked, listed, excluded from the count (D9)."""
    next_day = DOC.replace("2026-12-11", "2026-12-12")
    diffs = diff_section_bodies(DOC, next_day)
    assert len(diffs) == 1
    assert diffs[0].section_id == "title"
    assert diffs[0].change_kind == "modified"
    assert diffs[0].cover_date_only is True

    status_only = DOC.replace("Approved — drafting", "Approved draft")
    diffs = diff_section_bodies(DOC, status_only)
    assert len(diffs) == 1 and diffs[0].cover_date_only is True

    # any other cover-page difference forces the marker false (F6): the author line is not volatile
    author_edit = DOC.replace("BA agent (LangChain)", "Someone else")
    diffs = diff_section_bodies(DOC, author_edit)
    assert len(diffs) == 1 and diffs[0].cover_date_only is False


def test_report_excludes_cover_page_only_sections_from_the_headline_count():
    """The report keeps the section listed but changed_count/changed_section_ids exclude it."""
    state = SessionState(session_id="cover", brief="x")
    state.dirty_sections = []
    next_day = DOC.replace("2026-12-11", "2026-12-12")
    report = build_consistency_report(
        session_id="cover",
        state=state,
        baseline={"seq": 1, "sha256": _sha(DOC), "boundary": "post_edit", "kind": "rebuilt", "version_label": "1.0"},
        base_markdown=DOC,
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
    assert report.report_id == make_report_id(
        base_seq=1, base_sha256=_sha(DOC), target_seq=2, target_sha256=_sha(next_day)
    )


def test_degraded_report_without_a_baseline_uses_dirty_sections():
    """No baseline row -> degraded, reason no_baseline, dirty ids as unknown changes (rule 3)."""
    state = SessionState(session_id="degraded", brief="x")
    state.dirty_sections = ["introduction", "scope", "introduction"]  # deduped, order preserved
    report = build_consistency_report(
        session_id="degraded",
        state=state,
        baseline=None,
        base_markdown=None,
        target_markdown=DOC,
        target_sha256=_sha(DOC),
        target_seq=1,
    )
    assert report.degraded is True
    assert report.status == "degraded"
    assert report.incomplete_reason == "no_baseline"
    assert report.base is None
    assert report.changed_section_ids == ["introduction", "scope"]
    assert report.changed_count == 2
    assert all(s.change_kind == "unknown" for s in report.sections)
    assert all(s.cover_date_only is False for s in report.sections)  # unknown sections never cover-only


# -- 2.4 the three deterministic detectors, tolerant enum --------------------------


EDIT_PAYLOAD = [
    {"id": "FR-001", "title": "Submit a claim", "fields": [{"field": "priority", "before": "must", "after": "could"}]},
    {
        "id": "FR-002",
        "title": "Attach evidence",
        "fields": [{"field": "priority", "before": "should", "after": "should"}],
    },
]


def _state_with_ledger():
    state = SessionState(session_id="detectors", brief="x")
    state.ledger = [
        LedgerItem(
            id="FR-001",
            kind="requirement",
            title="Submit a claim",
            body="Brokers submit claims.",
            target="functional_requirements",
            priority="must",
        ),
        LedgerItem(
            id="FR-002",
            kind="requirement",
            title="Attach evidence",
            body="Brokers attach evidence.",
            target="functional_requirements",
            priority="should",
        ),
    ]
    return state


def test_edit_payload_produces_a_ledger_field_conflict_and_no_other_kinds():
    """The field diff from the edit event yields ledger_field_conflict findings only (task 2.4).

    FR-001's priority changed must -> could: one finding. FR-002's field did not actually change
    (before == after): no finding. No section_changed/duplicate_agreement leaks in from this
    detector — each producer emits only its own kind.
    """
    state = _state_with_ledger()
    report = build_consistency_report(
        session_id="detectors",
        state=state,
        baseline={"seq": 1, "sha256": _sha(DOC), "boundary": "post_edit", "kind": "rebuilt", "version_label": "1.0"},
        base_markdown=DOC,
        target_markdown=DOC,  # identical bytes -> no section changes
        target_sha256=_sha(DOC),
        target_seq=2,
        edit_rows=EDIT_PAYLOAD,
    )
    kinds = {f.kind for f in report.findings}
    assert kinds == {"ledger_field_conflict"}
    assert len(report.findings) == 1
    finding = report.findings[0]
    assert finding.severity == "warning"
    assert finding.statement_a is not None and "priority: must" in finding.statement_a.text
    assert finding.statement_b is not None and "priority: could" in finding.statement_b.text
    assert finding.detector == "deterministic:ledger_field_conflict"
    assert finding.source_mode == "post_edit"


def test_section_changed_findings_track_the_headline_sections():
    """One section_changed finding per headline changed section; cover-only churn emits none."""
    state = _state_with_ledger()
    edited = DOC.replace("Hello world, this is the introduction.", "Hello world, revised.")
    report = build_consistency_report(
        session_id="detectors",
        state=state,
        baseline={"seq": 1, "sha256": _sha(DOC), "boundary": "post_edit", "kind": "rebuilt", "version_label": "1.0"},
        base_markdown=DOC,
        target_markdown=edited,
        target_sha256=_sha(edited),
        target_seq=2,
    )
    section_findings = [f for f in report.findings if f.kind == "section_changed"]
    assert [f.statement_a.anchor if f.statement_a else "" for f in section_findings] == ["introduction"]
    assert report.changed_section_ids == ["introduction"]
    assert report.changed_count == 1

    # cover-only churn: listed but no findings at all
    cover_report = build_consistency_report(
        session_id="detectors",
        state=state,
        baseline={"seq": 1, "sha256": _sha(DOC), "boundary": "post_edit", "kind": "rebuilt", "version_label": "1.0"},
        base_markdown=DOC,
        target_markdown=DOC.replace("2026-12-11", "2026-12-12"),
        target_sha256=_sha(DOC.replace("2026-12-11", "2026-12-12")),
        target_seq=2,
    )
    assert cover_report.findings == []


def test_duplicate_agreement_is_an_overlap_signal_never_a_contradiction():
    """Near-duplicate register rows carry over as duplicate_agreement, never promoted."""
    state = _state_with_ledger()
    # two requirement rows stating the same commitment under different ids: the lint needs
    # >= 8 content words per row and >= 0.8 overlap against the shorter one — FR-003 restates
    # FR-001's title and body verbatim, so the pair scores 1.0 (FR-002 stays under the floor).
    restated = (
        "Brokers shall submit insurance claims with evidence attachments recorded",
        "The system allows brokers to submit insurance claims together with evidence attachments during submission.",
    )
    state.ledger[0].title = restated[0]
    state.ledger[0].body = restated[1]
    state.ledger.append(
        LedgerItem(
            id="FR-003",
            kind="requirement",
            title=restated[0],
            body=restated[1],
            target="functional_requirements",
            priority="must",
        )
    )
    report = build_consistency_report(
        session_id="detectors",
        state=state,
        baseline={"seq": 1, "sha256": _sha(DOC), "boundary": "post_edit", "kind": "rebuilt", "version_label": "1.0"},
        base_markdown=DOC,
        target_markdown=DOC,
        target_sha256=_sha(DOC),
        target_seq=2,
    )
    duplicates = [f for f in report.findings if f.kind == "duplicate_agreement"]
    assert len(duplicates) == 1
    finding = duplicates[0]
    anchors = (
        {finding.statement_a.anchor, finding.statement_b.anchor}
        if finding.statement_a and finding.statement_b
        else set()
    )
    assert anchors == {"FR-001", "FR-003"}
    assert finding.detector == "deterministic:near_duplicate_rows"
    # the only kinds any slice-1 producer emits
    assert {f.kind for f in report.findings} <= {"section_changed", "ledger_field_conflict", "duplicate_agreement"}


def test_finding_ids_are_deterministic_and_pair_bound():
    """Same pair + same versions -> same id; a changed base/target supersedes (new id)."""
    a = make_finding_id("s", "base1", "target1", "section_changed", "intro", "intro", "x", "y")
    b = make_finding_id("s", "base1", "target1", "section_changed", "intro", "intro", "x", "y")
    c = make_finding_id("s", "base2", "target1", "section_changed", "intro", "intro", "x", "y")
    assert a == b  # whitespace-normalized stable identity
    assert a != c  # rerun supersedes only when base/target changed


def test_report_id_is_the_canonical_triple_hash():
    """report_id = sha256(schema | mode | base | target) — unchanged triple, same id (D6)."""
    first = make_report_id(base_seq=3, base_sha256="abc", target_seq=4, target_sha256="def")
    again = make_report_id(base_seq=3, base_sha256="abc", target_seq=4, target_sha256="def")
    changed = make_report_id(base_seq=3, base_sha256="abc", target_seq=5, target_sha256="def")
    assert first == again
    assert first != changed
    assert len(first) == 64
    degraded = make_report_id(base_seq=None, base_sha256=None, target_seq=1, target_sha256="def")
    assert degraded != first


def test_report_schema_version_is_in_the_id():
    """A detector-logic bump changes the id even for an unchanged triple (F9)."""
    old = make_report_id(base_seq=1, base_sha256="a", target_seq=2, target_sha256="b", report_schema_version=1)
    new = make_report_id(base_seq=1, base_sha256="a", target_seq=2, target_sha256="b", report_schema_version=2)
    assert old != new
    assert REPORT_SCHEMA_VERSION == 1


def test_unknown_finding_kinds_load_unchanged():
    """The tolerant enum: a reserved/future kind round-trips without validation error (D10)."""
    finding = ConsistencyFinding(id="x", kind="semantic_contradiction", severity="warning")
    dumped = finding.model_dump()
    assert dumped["kind"] == "semantic_contradiction"
    assert ConsistencyFinding.model_validate(dumped).kind == "semantic_contradiction"


# -- the edit context source: LEDGER events -----------------------------------------


def test_collect_edited_rows_reads_the_field_diff_from_ledger_events(tmp_path):
    """The durable LEDGER log is the edit context: fields diffs ride the existing event payload."""
    store = Store(tmp_path / "t.sqlite")
    try:
        state = store.create_session(brief="events")
        store.log_event(
            state.session_id,
            "ledger",
            {
                "event": "edited",
                "id": "FR-001",
                "title": "T",
                "reopen_deliverables": True,
                "fields": [{"field": "priority", "before": "high", "after": "low"}],
            },
        )
        store.log_event(state.session_id, "ledger", {"event": "edited", "id": "FR-002", "title": "U"})  # no fields key
        store.log_event(state.session_id, "ledger", {"event": "added", "id": "FR-003"})  # not an edit
        rows = collect_edited_rows(store, state.session_id)
        assert rows == [
            {"id": "FR-001", "title": "T", "fields": [{"field": "priority", "before": "high", "after": "low"}]}
        ]
        # the since filter: an edit logged before the baseline stands outside the report's scope
        later = collect_edited_rows(store, state.session_id, since="2999-01-01T00:00:00.000+00:00")
        assert later == []
    finally:
        store.close()
