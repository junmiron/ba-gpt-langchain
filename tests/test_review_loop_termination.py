"""Review must stop iterating when it can no longer change anything.

A live arm of the coverage-floors work died on its deadline with the review phase still running. Reading the
session's own event log instead of the driver's gave the shape: review took 1,562 s against 46 s of interview,
`review question budget (4) reached` was logged about thirty times, and the register ended with 236 open-question
rows — 45 of them exact duplicates — from a session that asked four questions.

The mechanism was in the code, not the model. When the question ceiling refused a review blocker, the step rolled
`review_rounds` back (correct: a refused ask is not a round the stakeholder was asked) and returned. Nothing had
changed, so the next pass re-critiqued the same document, got the same verdict, and recorded the same blockers
again — forever, one model call per pass.
"""

from __future__ import annotations

import asyncio
from collections import Counter

from ba_agent.schemas import AwaitKind, Phase, RunStatus
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "Portal for brokers to submit and track claims; email today."
ANSWER = "About 400 claims per month, mostly PDFs."


def _drive(engine: WorkflowEngine, state, events: list[tuple[str, dict]], limit: int = 24) -> None:
    """Answer/approve as a stakeholder would, advancing until done, error, or the budget runs out."""

    async def emit(event_type, payload: dict | None = None) -> None:
        events.append((str(event_type), payload or {}))

    async def go() -> None:
        for _ in range(limit):
            if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
                break
            if state.awaiting is AwaitKind.ANSWER:
                question = state.current_question
                if question is None:
                    break
                await engine.submit_answer(state, question.id, answer=ANSWER, emit=emit)
            elif state.awaiting is AwaitKind.APPROVAL:
                await engine.set_approval(state, True, "", emit=emit)
            else:
                await engine.advance(state, emit=emit)

    asyncio.run(go())


def _warnings(events: list[tuple[str, dict]]) -> list[str]:
    return [str(p.get("message", "")) for t, p in events if "warning" in t.lower()]


def test_a_spent_question_ceiling_closes_review_instead_of_looping(services):
    """With no question slots left and no internal fix, review ships rather than re-critiquing."""

    cfg = services.config
    cfg.interview.max_total_questions = 2
    # A huge round budget is what made the spin reachable: the rollback meant `budget_left` never turned false.
    cfg.review.max_review_rounds = 50
    services.gateway = FakeGateway(critic_script=["needs_user"])
    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    events: list[tuple[str, dict]] = []
    _drive(engine, state, events)

    critic_calls = sum(1 for role, _step, _model in services.gateway.routed if role == "critic")
    assert state.phase is Phase.DONE, (
        f"run never finished: phase={state.phase.value} status={state.status.value} after {critic_calls} "
        "critic calls — a review that cannot ask or fix must ship with its blockers in the register"
    )
    # Bounded is enough: the round budget is the only legitimate reason to re-critique. The defect was a loop
    # outside that budget, so the count cannot exceed it plus the one closing pass.
    assert critic_calls <= cfg.review.max_review_rounds + 2, (
        f"the critic ran {critic_calls} times with a round budget of {cfg.review.max_review_rounds}: a pass "
        "that asked nothing and recorded nothing must close the review, not repeat it"
    )
    assert state.review_rounds <= cfg.review.max_review_rounds
    assert any("question ceiling" in m for m in _warnings(events)), (
        "closing review because the question ceiling is spent has to be visible in the event log"
    )
    bodies = [item.body for item in state.ledger if item.kind == "open_question"]
    dupes = {body: n for body, n in Counter(bodies).items() if n > 1}
    assert not dupes, f"the register repeats {len(dupes)} question(s) across passes: {list(dupes.items())[:3]}"


def test_the_same_blocker_is_recorded_once_however_many_passes_find_it(services):
    """The register is a set of unanswered questions, not a per-pass log."""

    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    # (text, section_id) pairs — the review call site hands the blocker's section to the register
    # so the confirmation pass knows what to regenerate (arm C measured 40/40 rows with target='').
    texts = [
        ("Only 1 functional requirement was captured.", "functional_requirements"),
        ("Metrics written with no identifiers.", ""),
    ]

    first = engine._record_unasked_blockers(state, texts)
    second = engine._record_unasked_blockers(state, texts)

    assert len(first) == 2, f"both blockers should be recorded on the pass that finds them, got {first}"
    assert second == [], f"a repeat pass must add nothing, got {second}"
    rows = [item for item in state.ledger if item.kind == "open_question"]
    assert len(rows) == 2, f"{len(rows)} open-question rows for two blockers — the register is duplicating"
    assert rows[0].target == "functional_requirements", (
        f"the blocker's section must survive into the register row, got target={rows[0].target!r}"
    )
    dupes = [body for body, n in Counter(item.body for item in rows).items() if n > 1]
    assert not dupes, f"duplicate register rows: {dupes}"


def test_a_blocker_already_put_to_the_stakeholder_is_not_written_down_again(services):
    """Asking a blocker and recording it are two outcomes of one issue, not two entries."""

    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    asked = engine._queue_question(
        state,
        subject="Non-functional requirements",
        text="How many claims per month?",
        rationale="volume",
        purpose="review",
        round=1,
    )
    assert asked is not None

    recorded = engine._record_unasked_blockers(state, [(asked.text, "non_functional_requirements")])
    assert recorded == [], "a question the stakeholder was asked must not also appear as an unanswered one"
