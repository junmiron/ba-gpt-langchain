"""CUJ 2: with ``review.confirmation_session: false`` nothing about a run changes.

openspec change ``add-reviewer-confirmation-session``. The switch ships off until the
pre-registered decision rules run on measured arms, so an ordinary run must behave exactly as
before: no ``ConfirmationState`` block, no confirmation-class question, register rows all still
``open``, and the exported run record carries only defaults for the new fields. The store is the
server's question surface (the SSE/WS path forwards engine payloads verbatim), so the persisted
QUESTION payloads prove the wire shape without a live server.
"""

from __future__ import annotations

import asyncio

from ba_agent.export import build_metadata
from ba_agent.schemas import AwaitKind, Phase, RunStatus, SessionState
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "Portal for brokers to submit and track claims; email today."


def _drive_off(services) -> tuple[WorkflowEngine, SessionState, list[tuple[str, dict]]]:
    services.gateway = FakeGateway(critic_script=["needs_user"])
    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    events: list[tuple[str, dict]] = []

    async def emit(event_type, payload: dict | None = None) -> None:
        events.append((str(event_type), payload or {}))
        # Same sink as the server's runtime wrapper (runtime.py emit → store.log_event):
        # the engine payload rides to the wire verbatim, so this proves the wire shape.
        services.store.log_event(state.session_id, event_type, payload or {})

    async def go() -> None:
        for _ in range(80):
            if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
                break
            if state.awaiting is AwaitKind.ANSWER:
                question = state.current_question
                if question is None:
                    break
                await engine.submit_answer(state, question.id, answer="About 400 claims per month.", emit=emit)
            elif state.awaiting is AwaitKind.APPROVAL:
                await engine.set_approval(state, True, "", emit=emit)
            else:
                await engine.advance(state, emit=emit)

    asyncio.run(go())
    return engine, state, events


def test_switch_off_run_produces_no_confirmation_artifacts(services, config):
    config.review.confirmation_session = False
    _, state, events = _drive_off(services)

    assert state.confirmation is None, "the confirmation pass must not run with the switch off"
    assert [q for q in state.questions if q.budget_class == "confirmation"] == []
    assert all(item.status == "open" for item in state.ledger if item.kind == "open_question"), (
        "with the switch off no code path may retire a register row"
    )
    assert not [
        p for t, p in events if t.lower() == "review" and str(p.get("status", "")).startswith("confirmation_")
    ], "confirmation_* review events leaked into a switch-off run"

    meta = build_metadata(state)
    assert meta["confirmation"] is None
    assert meta["questions_confirmation"] == 0
    assert meta["questions_interview"] == meta["questions_asked"], (
        "every question of a switch-off run must account to the interview class"
    )


def test_switch_off_question_payloads_carry_the_interview_class(services, config):
    """The widened wire rides through store→server untouched, defaulting to 'interview'."""

    config.review.confirmation_session = False
    _, state, events = _drive_off(services)

    surfaced = [p for t, p in events if t.lower() == "question"]
    assert surfaced, "drive produced no questions at all — the fixture changed shape"
    assert all(p.get("budget_class") == "interview" for p in surfaced)
    persisted = services.store.get_events(state.session_id)
    persisted_questions = [e for e in persisted if str(e["type"]).lower() == "question"]
    assert persisted_questions, "engine QUESTION events did not reach the event store"
    assert all((e.get("payload") or {}).get("budget_class") == "interview" for e in persisted_questions)
