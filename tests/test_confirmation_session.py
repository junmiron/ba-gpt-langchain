"""The confirmation pass: seeding, one-at-a-time asking, and the four stops.

Covers CUJ 1 and CUJ 4 of openspec change ``add-reviewer-confirmation-session`` (spec:
confirmation-session). The scenario the whole change exists for — reviewer-found gaps reaching the
customer after the interview budget is spent — is exercised end-to-end against the scripted
gateway: a spent interview ceiling forces review blockers into the register, and the confirmation
pass must then put them to the stakeholder one question per turn under its own budget.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from ba_agent.export import build_metadata
from ba_agent.schemas import AwaitKind, LedgerItem, Phase, RunStatus, SessionState
from ba_agent.spec import section_for_gap_text
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

BRIEF = "Portal for brokers to submit and track claims; email today."
ANSWER = "About 400 claims per month, mostly PDFs."


def _drive(engine: WorkflowEngine, state, events: list[tuple[str, dict]], limit: int = 80) -> None:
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


def _confirmation_questions(events: list[tuple[str, dict]]) -> list[dict]:
    by_id: dict[int, dict] = {}
    for t, p in events:
        if t.lower() == "question" and p.get("budget_class") == "confirmation":
            by_id.setdefault(p.get("id"), p)
    return list(by_id.values())


def _state_with_open_rows(engine: WorkflowEngine, texts: list[str]) -> SessionState:
    state = engine.services.store.create_session(brief=BRIEF)
    for index, text in enumerate(texts):
        state.ledger.append(LedgerItem(id=f"OPEN-{index + 1:03d}", kind="open_question", body=text, subject="review"))
    return state


def test_gaps_reach_the_customer_one_at_a_time_after_the_ceiling_is_spent(services, config):
    """CUJ 1: spent interview ceiling + unresolved blockers ⇒ confirmation questions per turn."""

    config.interview.max_total_questions = 2  # the ceiling is already spent before review can ask
    config.review.confirmation_session = True
    services.gateway = FakeGateway(critic_script=["needs_user"])
    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    events: list[tuple[str, dict]] = []
    _drive(engine, state, events)

    conf = state.confirmation
    assert conf is not None and conf.done, (
        f"a run whose review ends with open register rows and the switch on must run the pass; confirmation={conf}"
    )
    asked_events = _confirmation_questions(events)
    assert asked_events, "the pass seeded nothing — reviewer-found gaps never reached the customer"
    assert conf.asked == len(asked_events) == min(conf.seeded, conf.question_cap), (
        f"asked={conf.asked} events={len(asked_events)} seeded={conf.seeded} cap={conf.question_cap}"
    )
    # One at a time: every confirmation QUESTION event must be followed by its own ANSWER before
    # the next surfaces — never a bulk list.
    kinds = [t.lower() for t, _ in events]
    seen_answers = 0
    for index, (kind, payload) in enumerate(events):
        if "question" in kind and payload.get("budget_class") == "confirmation":
            following = kinds[index + 1 :]
            next_question = next((k for k in following if "question" in k), None)
            up_to = following[: following.index(next_question)] if next_question else following
            answers = sum(1 for k in up_to if "answer" in k)
            assert answers >= 1, f"confirmation question #{index} was asked before the previous one was answered"
            seen_answers += answers
    assert conf.close_cause in {
        "confirmation_complete",
        "confirmation_question_cap",
        "confirmation_deadline",
        "confirmation_cycle_cap",
        "confirmation_no_progress",
    }
    meta = build_metadata(state)
    assert meta["confirmation"] is not None and meta["confirmation"]["close_cause"] == conf.close_cause
    assert meta["questions_interview"] + meta["questions_confirmation"] == meta["questions_asked"], (
        "the interview/confirmation split must sum to the unchanged total"
    )
    assert meta["questions_confirmation"] == sum(1 for q in state.questions if q.budget_class == "confirmation"), (
        "the per-class split must count the queued questions of each class"
    )
    assert meta["questions_confirmation"] >= conf.asked, (
        "the pass may queue more questions than its cap surfaces; never fewer"
    )


def test_an_already_asked_row_is_not_seeded_again_and_siblings_survive(services, config):
    """Q3/dedup: exact-text dedup against asked questions; similar siblings both enter the queue."""

    config.review.confirmation_session = True
    engine = WorkflowEngine(services)
    texts = [
        "Q1: Which winter peak performance targets apply to the claims portal?",
        "Q2: Which winter peak availability targets apply to the claims portal?",
        "Q3: Which REST integration contract details are agreed?",
    ]
    state = _state_with_open_rows(engine, texts)
    engine._queue_question(  # the register row for texts[0] was already put to the stakeholder
        state,
        subject="review",
        text=texts[0],
        purpose="review",
        round=1,
    )

    async def go() -> bool:
        return await engine._enter_confirmation(state, _null_emit)

    entered = asyncio.run(go())
    assert entered
    assert state.confirmation is not None
    seeded = [q for q in state.questions if q.budget_class == "confirmation"]
    assert len(seeded) == 2, (
        f"expected the two never-asked siblings seeded, got {[q.text for q in seeded]} — "
        "the exact-dedup or the IDF guard is swallowing real questions"
    )
    assert state.confirmation is not None and state.confirmation.seeded == 3, (
        "seeded counts open register rows, asked-vs-not governs the queue"
    )
    assert [q.text for q in seeded] == texts[1:], "the queue must follow register order — seeded order is the ask order"


def test_a_confirmation_answer_marks_the_row_and_stays_in_review(services, config):
    """Decision 4: answers accumulate inside REVIEW — no per-answer full DRAFT re-entry."""

    config.review.confirmation_session = True
    engine = WorkflowEngine(services)
    text = "Which winter peak performance targets apply to the claims portal?"
    state = _state_with_open_rows(engine, [text])

    async def enter() -> bool:
        return await engine._enter_confirmation(state, _null_emit)

    assert asyncio.run(enter())
    question = next(q for q in state.questions if q.budget_class == "confirmation")
    question.emitted = True
    state.awaiting = AwaitKind.ANSWER
    state.status = RunStatus.WAITING_USER

    async def answer() -> None:
        await engine._record_answer(
            state,
            question.id,
            answer="200 concurrent brokers, p95 under 2s.",
            answer_source="human",
            emit=_null_emit,
        )

    asyncio.run(answer())
    assert state.confirmation is not None and state.confirmation.answered == 1
    row = next(item for item in state.ledger if item.kind == "open_question" and item.body == text)
    assert row.status == "answered", "an answered confirmation question must retire its register row"
    assert state.phase is Phase.INTAKE, (
        f"answer routing left phase={state.phase.value}; recording a confirmation answer must "
        "not advance or re-phase the session (deferred regeneration, decision 4)"
    )


def test_the_question_cap_stops_the_drain(services, config):
    config.review.confirmation_session = True
    config.review.confirmation_max_questions = 2
    engine = WorkflowEngine(services)
    state = _state_with_open_rows(
        engine,
        [f"Q{i}: Which unresolved item number {i} needs a decision?" for i in range(1, 5)],
    )

    async def go() -> None:
        assert await engine._enter_confirmation(state, _null_emit)
        conf = state.confirmation
        assert conf is not None
        conf.asked = conf.question_cap  # the cap is already at its bound
        await engine._step_confirmation(state, _null_emit)

    asyncio.run(go())
    assert state.confirmation is not None
    assert state.confirmation.close_cause == "confirmation_question_cap"


def test_the_deadline_stops_the_drain(services, config):
    config.review.confirmation_session = True
    engine = WorkflowEngine(services)
    state = _state_with_open_rows(engine, ["Q1: Which scope item needs the sponsor's decision?"])

    async def go() -> None:
        assert await engine._enter_confirmation(state, _null_emit)
        entered = datetime.now(UTC) - timedelta(minutes=config.review.confirmation_deadline_minutes + 1)
        assert state.confirmation is not None
        state.confirmation.entered_at = entered.isoformat(timespec="seconds")
        await engine._step_confirmation(state, _null_emit)

    asyncio.run(go())
    assert state.confirmation is not None
    assert state.confirmation.close_cause == "confirmation_deadline"


def test_a_fix_pass_closes_without_filling_cycles(services, config):
    """Cycle cap: touched sections with no fix cycle left close the pass stamped, never spin."""

    config.review.confirmation_session = True
    config.review.confirmation_max_draft_cycles = 1
    engine = WorkflowEngine(services)
    state = _state_with_open_rows(engine, ["Q1: Which glossary term needs a definition?"])

    async def go() -> None:
        assert await engine._enter_confirmation(state, _null_emit)
        conf = state.confirmation
        assert conf is not None
        conf.asked = conf.question_cap  # drain is done; only the fix budget is under test
        conf.touched_sections = ["glossary"]
        conf.fix_cycles = conf.cycle_cap  # the one allowed cycle is already spent
        conf.tbd_before += 5  # the spent cycle was productive, so this is the cap stop, not zero-progress
        await engine._step_confirmation(state, _null_emit)

    asyncio.run(go())
    assert state.confirmation is not None
    assert state.confirmation.close_cause == "confirmation_cycle_cap"


def test_a_cycle_that_closed_nothing_stops_the_pass(services, config):
    config.review.confirmation_session = True
    engine = WorkflowEngine(services)
    state = _state_with_open_rows(
        engine,
        ["Q1: Which integration contract detail is unconfirmed?", "Q2: Which NFR target is unconfirmed?"],
    )

    async def go() -> None:
        assert await engine._enter_confirmation(state, _null_emit)
        conf = state.confirmation
        assert conf is not None
        conf.fix_cycles = 1  # a remediation pass has already run
        conf.tbd_delta = 0  # and closed nothing
        await engine._step_confirmation(state, _null_emit)

    asyncio.run(go())
    assert state.confirmation is not None
    assert state.confirmation.close_cause == "confirmation_no_progress"


def test_answered_rows_vanish_from_open_questions_with_ids_on_the_rest(services):
    """FSD lifecycle delta: §14 lists unresolved rows only, each carrying its register id."""

    from ba_agent.spec import render_open_questions

    engine = WorkflowEngine(services)
    state = _state_with_open_rows(engine, ["Q1: Which volume figure applies?", "Q2: Which SLA applies?"])
    state.ledger[0].status = "answered"
    rendered = render_open_questions(state)
    assert "Which volume figure applies?" not in rendered, "an answered row must leave Open Questions & Gaps"
    assert "Which SLA applies?" in rendered
    assert f"{state.ledger[1].id}: {state.ledger[1].body}" in rendered, (
        "rendered items must carry the register id for traceability"
    )
    body_lines = [line for line in rendered.splitlines() if line.strip() and line.strip()[0].isdigit()]
    unresolved = sum(1 for e in state.ledger if e.kind == "open_question" and e.status != "answered")
    id_tagged = sum(1 for line in body_lines if "OPEN-" in line)
    assert id_tagged == unresolved, f"{id_tagged} id-tagged rendered items vs {unresolved} unresolved rows"


async def _null_emit(event_type, payload: dict | None = None) -> None:
    return None


def test_gap_prose_maps_to_the_section_remediation_can_regenerate():
    """Arm C defect, mapping half: register rows are written from prose, remediation names sections."""

    assert (
        section_for_gap_text("Coverage floor missed: non-functional requirements below the configured floor")
        == "non_functional_requirements"
    ), "'non-functional' must not be swallowed by the 'functional' pattern"
    assert (
        section_for_gap_text("Only 1 functional requirement was captured; the floor is 4.") == "functional_requirements"
    )
    assert section_for_gap_text("Which REST integration contract details are agreed?") == "integrations"
    assert section_for_gap_text("Which winter peak performance targets apply?") == "non_functional_requirements"
    assert section_for_gap_text("What does the sponsor mean by 'streamlined'?") == "", (
        "ambiguous prose maps to no section"
    )


def test_answer_analysis_subjects_map_to_their_sections():
    """Arm C' half of the defect: the analysis writer's subject is usually a section title."""

    from ba_agent.spec import section_id_for_title

    assert section_id_for_title("4. Non-Functional Requirements") == "non_functional_requirements"
    assert section_id_for_title("11. Integrations and External Systems") == "integrations"
    assert (
        section_id_for_title("Non-Functional Requirements (performance, security, compliance, availability)")
        == "non_functional_requirements"
    )
    assert section_id_for_title("Objectives & KPIs") == "", (
        "interview subjects are not template titles; prose must catch them"
    )
    assert section_for_gap_text("The chosen first outcome and resulting KPI are still unclear.") == "kpis", (
        "the analysis writer's fallback chain: subject title first, note prose second"
    )


def test_a_refused_review_blocker_keeps_the_section_it_named(services):
    """Arm C defect, plumbing half: the review call site holds issue.section_id — record it."""

    engine = WorkflowEngine(services)
    state = services.store.create_session(brief=BRIEF)
    recorded = engine._record_unasked_blockers(
        state, [("Q1: The KPI baseline for invoice turnaround is missing.", "kpis")]
    )
    assert recorded == ["Q1: The KPI baseline for invoice turnaround is missing."]
    row = next(item for item in state.ledger if item.kind == "open_question")
    assert row.target == "kpis", (
        f"row.target={row.target!r}; a blocker recorded without its section can never be remediated "
        "(the measured 40/40 target='' failure — arms_findings.md, arm C)"
    )


def test_an_answer_on_a_targeted_row_fires_the_single_remediation_pass(services, config):
    """The end-to-end point of the change: an answer must reach the spec, not only the register.

    Regression for arm C: seeded rows carried target='' so touched_sections stayed empty and the
    pass closed with fix_cycles=0 — honest bookkeeping, zero remediation. With the target plumbed,
    one answered row sends exactly the named section through one bounded regeneration pass.
    """

    config.review.confirmation_session = True
    engine = WorkflowEngine(services)
    text = "Which winter peak performance targets apply to the claims portal?"
    state = _state_with_open_rows(engine, [text])
    row = next(item for item in state.ledger if item.kind == "open_question")
    row.target = "non_functional_requirements"  # what the ceiling/coverage writers now guarantee

    events: list[tuple[str, dict]] = []

    async def emit(event_type, payload: dict | None = None) -> None:
        events.append((str(event_type), payload or {}))

    async def go() -> None:
        assert await engine._enter_confirmation(state, emit)
        question = next(q for q in state.questions if q.budget_class == "confirmation")
        question.emitted = True
        state.awaiting = AwaitKind.ANSWER
        state.status = RunStatus.WAITING_USER
        await engine._record_answer(
            state, question.id, answer="200 concurrent brokers, p95 under 2s.", answer_source="human", emit=emit
        )
        assert state.confirmation is not None
        assert state.confirmation.touched_sections == ["non_functional_requirements"], (
            "the answer routing must register the row's section — nothing else can trigger remediation"
        )
        await engine._step_confirmation(state, emit)

    asyncio.run(go())
    conf = state.confirmation
    assert conf is not None
    assert conf.fix_cycles == 1, f"fix_cycles={conf.fix_cycles} close={conf.close_cause!r} — answers must buy a pass"
    assert state.phase is Phase.DRAFT, f"remediation must send the named section through DRAFT, phase={state.phase}"
    fix_events = [p for _, p in events if p.get("status") == "confirmation_fix"]
    assert fix_events and fix_events[0]["sections"] == ["non_functional_requirements"], (
        f"expected one bounded pass over the answered section, got {fix_events}"
    )
