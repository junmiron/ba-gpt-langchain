"""Task 2.3 of `ground-interview-questions-and-coverage`: the gap-round ask budget, tested behaviourally.

The budgets were raised on 2026-11-24 — `interview.max_gap_questions_per_round` 3 -> 5 and
`interview.max_questions_per_subject` 2 -> 3, with the absolute ceiling `max_total_questions: 40` untouched
(10 subjects x 3 + 2 gap rounds x 5 = 40). `tests/test_config_audit.py` pins the two numbers and that arithmetic,
and `tests/test_question_queue.py` and `tests/test_interview_boundaries.py` pin the ceiling and the closure of
open subjects when a budget runs out. What was never tested is the claim the raise exists for, so the task box
stayed open on purpose:

* a gap round keeps asking **after the per-subject first-pass allowance is spent** — the spent subject must not be
  the end of the elicitation;
* the raised round allowance (5) actually buys more distinct asks than the old one (3);
* the absolute ceiling still stops the loop, and the asks it refuses are not silently lost.

All three are offline: `FakeGateway` answers, and when the analyst returns nothing the product falls back to the
deterministic checker's gaps (`roles/analysis.py:_deterministic_items`), which for this brief yields exactly five —
enough for the 5-vs-3 comparison to be about the allowance and not about supply.
"""

from __future__ import annotations

from ba_agent.schemas import AwaitKind, Phase, RunStatus
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "We need a claims portal for insurance brokers. Today intake is email."
ANSWER = "About 400 claims a month, mostly PDFs; the adjuster team is three people."


def _budgets(services, *, per_subject: int, subjects: int, gap_rounds: int, gap_round_size: int, ceiling: int):
    cfg = services.config.interview
    cfg.max_questions_per_subject = per_subject
    cfg.min_subjects = subjects
    cfg.max_subjects = subjects
    cfg.max_gap_rounds = gap_rounds
    cfg.max_gap_questions_per_round = gap_round_size
    cfg.max_total_questions = ceiling
    services.gateway = FakeGateway()
    return services


async def _drive_to_completion(services, *, limit: int = 24) -> tuple[object, list[tuple[str, dict]]]:
    """Run the pipeline as a stakeholder would: answer, approve, advance, until it ends or parks."""
    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((str(event_type), payload or {}))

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
    return state, events


def _by_purpose(state, purpose: str) -> list:
    return [q for q in state.questions if q.purpose == purpose]


async def test_a_spent_subject_does_not_end_the_asking(services):
    """One subject, one agenda question each: the interview allowance is exhausted immediately, and the gap
    round still asks — which is what `max_questions_per_subject` used to be confused for a hard stop."""
    services = _budgets(services, per_subject=1, subjects=1, gap_rounds=2, gap_round_size=5, ceiling=40)
    state, _ = await _drive_to_completion(services)

    agenda = _by_purpose(state, "agenda")
    gaps = _by_purpose(state, "gap")
    assert agenda, "the agenda interview never asked, so the premise of the test is not met"
    assert len(agenda) <= 1 * services.config.interview.max_questions_per_subject, (
        f"{len(agenda)} agenda asks for 1 subject with a 1-question allowance"
    )
    assert gaps, (
        f"the subject spent its allowance and nothing else was asked; questions recorded: "
        f"{[(q.purpose, q.round, q.text[:40]) for q in state.questions]}"
    )
    assert state.gap_round >= 1, "a gap ask was recorded without a gap round being counted"
    assert all(q.round >= 1 for q in gaps), [q.round for q in gaps]


async def test_the_gap_round_spends_the_raised_allowance_not_the_old_one(services):
    """Same session, same fixture, two settings: 5 buys more distinct gap asks than 3 did."""
    asked = {}
    for cap in (3, 5):
        services = _budgets(services, per_subject=1, subjects=1, gap_rounds=2, gap_round_size=cap, ceiling=40)
        state, _ = await _drive_to_completion(services)
        gaps = _by_purpose(state, "gap")
        asked[cap] = gaps
        assert len(gaps) <= cap, f"{len(gaps)} gap asks in one round with a {cap}-question allowance"

    assert len(asked[5]) > len(asked[3]), (
        f"the raise from 3 to 5 changed nothing: {len(asked[3])} vs {len(asked[5])} gap asks"
    )
    texts = [q.text for q in asked[5]]
    assert len(set(texts)) == len(texts), "the extra allowance bought re-asks, not more coverage"


async def test_the_total_ceiling_still_stops_the_gap_loop(services):
    """The ceiling is one ceiling for all purposes: a 5-ask round cannot spend past it, and what it cannot
    spend has to land somewhere the sponsor will read, not vanish."""
    per_subject, subjects, ceiling = 1, 1, 3
    services = _budgets(
        services, per_subject=per_subject, subjects=subjects, gap_rounds=2, gap_round_size=5, ceiling=ceiling
    )
    state, events = await _drive_to_completion(services)

    assert len(state.questions) <= ceiling, (
        f"{len(state.questions)} questions recorded against a ceiling of {ceiling}: "
        f"{[(q.purpose, q.round) for q in state.questions]}"
    )
    refused = [p for kind, p in events if kind == "warning" and "budget" in str(p.get("message", "")).lower()]
    assert refused, "the ceiling bit and the run said nothing about it"
    recorded_gaps = [entry.body for entry in state.ledger if entry.kind == "open_question"]
    assert recorded_gaps, "gaps the ceiling could not ask were dropped instead of recorded as open questions"
    assert state.phase is not Phase.CLARIFY, "the run is still looping in clarify after the ceiling was hit"
