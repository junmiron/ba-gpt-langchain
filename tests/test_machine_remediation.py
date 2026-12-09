"""The machine-only remediation loop (change `machine-review-loop-and-swimlane-attribution`, tasks 2.1-2.4).

Owner ruling, 2026-12-02 (verbatim where quoted): the interview and review question budgets protect the
human's attention and stay; after the questioning closes the system "should be able to do as many review
and fix loops as possible if the information exist, a cap can be set up to avoid infinite loop but should
it be high" — and "all human review loop should be completed before the machine only loops". The loop is
machine-only: it never parks the session on a person and never emits a question.
"""

from __future__ import annotations

import pytest

from ba_agent.models import StructuredResult
from ba_agent.schemas import (
    AwaitKind,
    CriticVerdict,
    FinalFixItem,
    FinalPassReport,
    Phase,
    RequirementCategory,
    RunStatus,
)
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "A portal for insurance brokers to submit and track claims."


def test_review_issues_carry_who_can_resolve_them_without_asking() -> None:
    """Task 2.2: a `resolvable` classification rides the review payload without touching `Issue.kind`.

    A KPI-owner blocker the sibling rows already evidence is machine-class; "no privacy regime stated" is
    the human-class definition — an undecided position. Payloads written before the field (every ledger on
    disk) keep loading, unclassified, exactly as today.
    """
    verdict = CriticVerdict.model_validate(
        {
            "status": "needs_user",
            "summary": "two blockers, one fillable from the register",
            "issues": [
                {
                    "section_id": "6",
                    "kind": "user",
                    "severity": "blocker",
                    "resolvable": "machine",
                    "description": "KPI-001 names no owner although sibling KPI-002 names the claims desk",
                },
                {
                    "section_id": "12",
                    "kind": "user",
                    "severity": "blocker",
                    "resolvable": "human",
                    "description": "no privacy regime stated for stored broker documents",
                },
                {
                    "section_id": "7",
                    "kind": "internal",
                    "severity": "warning",
                    "description": "an issue written before the field existed",
                },
                {"section_id": "7", "kind": "weird-kind", "severity": "warning", "resolvable": "stakeholder"},
            ],
        }
    )
    assert verdict.issues[0].resolvable == "machine", verdict.issues[0]
    assert verdict.issues[1].resolvable == "human", verdict.issues[1]
    assert verdict.issues[2].resolvable == "", "unclassified payloads must stay unclassified"
    assert verdict.issues[3].resolvable == "human", "'stakeholder' normalises to human"
    # Issue.kind's coercion is untouched (design D4): the old field still means what it meant.
    assert verdict.issues[3].kind == "internal"
    assert verdict.status == "needs_user"


def test_machine_rounds_is_configured_live_and_out_of_the_settings_surface() -> None:
    """Task 2.1: the cap lives in config (default 12), not in the env overrides or the settings UI."""
    from ba_agent.config import _ENV_MAP, ReviewConfig

    cfg = ReviewConfig()
    assert cfg.machine_rounds == 12, "the owner asked for a high anti-infinite-loop cap"
    assert not any(mapping[1] == "machine_rounds" for mapping in _ENV_MAP.values()), (
        "machine_rounds is config-only in v1 by decision; parity with the UI would otherwise have to move too"
    )


@pytest.mark.asyncio
async def test_the_machine_loop_fills_what_the_record_evidences_and_never_parks(services) -> None:
    """Tasks 2.3/2.4 spine: after the human gate is satisfied, the loop applies evidenced fills,
    re-renders, and stops on no-progress — with no question and no park anywhere in the machine phase."""

    class RemediationGateway(FakeGateway):
        def __init__(self) -> None:
            super().__init__()
            self.final_pass_calls = 0

        async def structured(self, schema, **kwargs):  # type: ignore[no-untyped-def]
            if kwargs.get("role") == "final_pass":
                self.final_pass_calls += 1
                self.calls.append(("final_pass", kwargs.get("step", "")))
                self.usage["calls"] += 1
                fixes: list[FinalFixItem] = []
                if self.final_pass_calls == 1:
                    fixes = [
                        FinalFixItem(
                            item_id="KPI-001",
                            field="owner",
                            value="Claims Desk Officer",
                            evidence="sibling KPI-002 names the desk as owner",
                        ),
                        FinalFixItem(
                            item_id="KPI-001",
                            field="cadence",
                            value="monthly",
                            evidence="KPI-002 reports monthly",
                        ),
                    ]
                return StructuredResult(
                    parsed=FinalPassReport(fixes=fixes, observations=[]),
                    raw_text="{}",
                    method="test",
                    attempts=1,
                    model="scripted-final-pass",
                )
            return await super().structured(schema, **kwargs)

    services.gateway = RemediationGateway()
    state = services.store.create_session(brief=BRIEF)
    engine = WorkflowEngine(services)
    state.phase = Phase.FINAL
    state.spec_markdown = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400
    from ba_agent.schemas import LedgerItem

    state.ledger.extend(
        [
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                title="Claim intake volume",
                body="The system shall report claims received per week.",
                category=RequirementCategory.REPORTING,
            ),
            LedgerItem(
                id="KPI-002",
                kind="requirement",
                title="Claim exception ageing",
                body="The system shall report ageing of exception-held claims.",
                category=RequirementCategory.REPORTING,
                owner="Claims Desk Officer",
                cadence="monthly",
            ),
        ]
    )

    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine._apply_final_approval(state, True, "", emit=emit)

    # The machine-class work: both evidenced fills landed, and they landed in the rendered document.
    kpi1 = next(item for item in state.ledger if item.id == "KPI-001")
    assert kpi1.owner == "Claims Desk Officer", state.machine_remediation
    assert kpi1.cadence == "monthly", state.machine_remediation
    assert "Claims Desk Officer" in state.spec_markdown, "the remediation work must reach the published document"

    # Honest exhaustion: the round that changed no value stopped the loop; the cap was never the reason.
    metrics = state.machine_remediation
    assert metrics["applied"] and len(metrics["applied"]) == 2, metrics
    assert metrics["stop"] in {"no_progress", "green"}, metrics
    assert 1 <= metrics["rounds"] <= services.config.review.machine_rounds, metrics

    # The machine half never re-opens the human door.
    assert state.phase is Phase.DELIVER, f"error={state.error}"
    assert state.awaiting is not AwaitKind.ANSWER and state.status is not RunStatus.WAITING_USER
    remediation_index = next(
        index for index, (_type, payload) in enumerate(events) if payload.get("event") == "machine_remediation"
    )
    later = events[remediation_index:]
    assert not any(payload.get("question") for (_type, payload) in later), [p for _t, p in later]
    from ba_agent.events import EventType

    assert not any(event_type == EventType.QUESTION for (event_type, _payload) in events[remediation_index:])


@pytest.mark.asyncio
async def test_loop_findings_the_machine_cannot_close_join_section_14_as_engine_rows(services) -> None:
    """Task 2.3's human-route: findings are listed for sign-off through the durable open-question
    register (engine channel), never asked, never dropped with `open_issues`."""
    from ba_agent.spec import render_open_questions

    state = services.store.create_session(brief=BRIEF)
    engine = WorkflowEngine(services)

    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    state.gate_items = [
        "review: the boundary of the email-fallback path is undecided and the record cannot say who owns it"
    ]
    await engine._list_loop_findings(state, emit)

    rows = [item for item in state.ledger if item.kind == "open_question"]
    assert rows, "the loop's human-class finding never reached the open-question register"
    assert rows[0].source_channel == "engine", "a machine listing must not read as a human attestation"
    assert rows[0].subject == "machine remediation"
    assert "email-fallback" in render_open_questions(state)
    # Idempotent: listing the same finding twice is one line.
    await engine._list_loop_findings(state, emit)
    assert len([item for item in state.ledger if item.kind == "open_question"]) == 1


@pytest.mark.asyncio
async def test_the_machine_half_runs_after_the_human_halves_and_asks_nothing_there(services) -> None:
    """Task 3.2 (owner ordering, verbatim: "all human review loop should be completed before the machine only
    loops") + D6 hand-off: the scripted full run interviews, then hears the hand-off card, and once the
    remediation loop has started no question or answer event follows it anywhere in the log."""
    from test_pipeline import drive

    state, events = await drive(services)
    assert state.phase is Phase.DONE, f"error={state.error}"

    def at(predicate) -> list[int]:
        return [i for i, (_t, payload) in enumerate(events) if predicate(payload)]

    handoff = at(lambda p: p.get("event") == "interview_handoff")
    remediation = at(lambda p: p.get("event") == "machine_remediation")
    assert handoff, "no hand-off card was emitted when the interview closed"
    assert remediation, "the remediation loop never recorded itself"
    assert handoff[0] < remediation[0]
    questions = [i for i, (t, _p) in enumerate(events) if t in ("question", "answer")]
    assert questions, "the scripted run should still have asked its interview"
    assert max(questions) < remediation[0], "a human-facing question landed after the machine half began"
    # The loop's record rides the state and the metadata sidecar: rounds, applied fills, honest stop cause.
    metrics = state.machine_remediation
    assert metrics["stop"] in {"green", "clean_first_pass", "no_progress", "no_model_lane", "final_pass_disabled"}
    assert metrics["rounds"] <= services.config.review.machine_rounds
    # D5 rode the round even on this corpus-less fixture lane: the retrieval was asked (and honestly counted).
    assert state.metrics.get("knowledge_review_queries", 0) >= 1, state.metrics


@pytest.mark.asyncio
async def test_a_recorded_value_is_never_machine_overwritten_and_the_clash_is_listed(services) -> None:
    """Review 24 (design-critic F2, D7 as reconciled): fills target empty fields only. The stakeholder said the
    owner is the Claims Manager; a machine pass proposing "Claims Desk Officer" must NOT rewrite it — the clash
    is listed for sign-off on the engine channel instead."""

    class ClashGateway(FakeGateway):
        def __init__(self) -> None:
            super().__init__()
            self.pass_calls = 0

        async def structured(self, schema, **kwargs):  # type: ignore[no-untyped-def]
            if kwargs.get("role") == "final_pass":
                self.pass_calls += 1
                self.usage["calls"] += 1
                return StructuredResult(
                    parsed=FinalPassReport(
                        fixes=[
                            FinalFixItem(
                                item_id="KPI-001",
                                field="owner",
                                value="Claims Desk Officer",
                                evidence="sibling KPI-002",
                            )
                        ],
                        observations=["section 11 never names the email-fallback boundary"],
                    ),
                    raw_text="{}",
                    method="test",
                    attempts=1,
                    model="scripted",
                )
            return await super().structured(schema, **kwargs)

    from ba_agent.schemas import LedgerItem

    services.gateway = ClashGateway()
    state = services.store.create_session(brief=BRIEF)
    engine = WorkflowEngine(services)
    state.phase = Phase.FINAL
    state.spec_markdown = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400
    state.ledger.extend(
        [
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                title="Claim intake volume",
                body="The system shall report claims received per week.",
                category=RequirementCategory.REPORTING,
                owner="Claims Manager",  # a stated value: the machine must not touch it
            ),
            LedgerItem(
                id="KPI-002",
                kind="requirement",
                title="Claim exception ageing",
                body="The system shall report ageing of exception-held claims.",
                category=RequirementCategory.REPORTING,
                owner="Claims Desk Officer",
                cadence="monthly",
            ),
        ]
    )

    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine._apply_final_approval(state, True, "", emit=emit)

    kpi1 = next(item for item in state.ledger if item.id == "KPI-001")
    assert kpi1.owner == "Claims Manager", "a machine fill overwrote a recorded value"
    metrics = state.machine_remediation
    assert metrics["applied"] == [], metrics
    assert metrics["stop"] == "no_progress", metrics
    assert metrics["conflicts"] and metrics["conflicts"][0]["recorded"] == "Claims Manager", metrics
    rows = [
        item.body for item in state.ledger if item.kind == "open_question" and item.subject == "machine remediation"
    ]
    assert any("conflicts with the recorded value" in b and "Claims Desk Officer" in b for b in rows), rows
    # The pass's own human-class observation rides the same listing route — never a discarded return value.
    assert any("email-fallback" in b for b in rows), rows
    # And the exhaustion line names its cause (D4).
    assert any("cause: no_progress" in b for b in rows), rows
    assert state.phase is Phase.DELIVER


@pytest.mark.asyncio
async def test_a_dead_remediation_lane_is_disclosed_even_when_lint_happens_to_be_green(services) -> None:
    """Goldfish #32 F32-4: the remediation lane is an instrument. When it produces no verdict the
    document must say so - the disclosure may not depend on anything else staying unresolved."""

    class DeadLaneGateway(FakeGateway):
        async def structured(self, schema, **kwargs):  # type: ignore[no-untyped-def]
            if kwargs.get("role") == "final_pass":
                return StructuredResult(parsed=None, raw_text="not a report", method="test", attempts=1, model="dead")
            return await super().structured(schema, **kwargs)

    services.gateway = DeadLaneGateway()
    state = services.store.create_session(brief=BRIEF)
    engine = WorkflowEngine(services)
    state.phase = Phase.FINAL
    state.spec_markdown = "# Functional Specification\n\n## 1. Introduction\n\n" + "x" * 400
    from ba_agent.schemas import LedgerItem

    state.ledger.append(
        LedgerItem(
            id="KPI-001",
            kind="requirement",
            title="Claim intake volume",
            body="The system shall report claims received per week.",
            category=RequirementCategory.REPORTING,
        )
    )

    async def emit(event_type: str, payload: dict | None = None) -> None:
        return None

    await engine._apply_final_approval(state, True, "", emit=emit)

    metrics = state.machine_remediation
    assert metrics["stop"] == "no_model_lane", metrics
    assert metrics["applied"] == [], metrics

    rows = [
        item.body for item in state.ledger if item.kind == "open_question" and item.subject == "machine remediation"
    ]
    assert any("remediation lane produced no verdict" in b for b in rows), rows
    from ba_agent.spec import render_open_questions

    section14 = render_open_questions(state)
    assert "remediation lane produced no verdict" in section14, section14
    assert state.phase is Phase.DELIVER
