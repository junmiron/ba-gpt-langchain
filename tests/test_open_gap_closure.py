"""Task 4.1/4.2: an answer that lands nowhere must not close the subject.

Measured on the phase-3 arms (`docs/baseline/09` §2): 16 questions produced 9 requirement-family rows, and every
subject still ended up `done`. The loop closed a subject as soon as it had spent its two questions, whether or not
those answers yielded a single ledger row — so the run recorded a finished interview while the register stayed thin,
and nothing in the bundle said which subjects had been pressed for nothing.

These tests drive `submit_answer` (the same entry point `runtime.py:343` uses) with the triage step scripted, so the
closure rule is tested rather than the model:

* an answer that yields no row leaves the subject open and carries the gap marker;
* an answer that yields a row closes it;
* a restatement that only refines an existing row counts as landed (it is not "nothing");
* the last question of a subject records the gap and still closes, so the interview cannot spin.

Task 4.2's half asserts the same gaps surface in `spec_stats`, beside the claim-provenance census.
"""

from __future__ import annotations

import pytest

from ba_agent.roles import analysis
from ba_agent.schemas import LedgerItem, ProbeDecision, QuestionState, RequirementCategory, SubjectState, utcnow
from ba_agent.spec import spec_stats
from ba_agent.workflow import WorkflowEngine

BRIEF = "We need a portal for insurance brokers to submit and track claims. Today everything is email."


async def _noop_triage(services, state, subject_name, question_text, answer_text, *, emit=None, **_kw):
    """Triage runs and decides the answer contains nothing worth a row."""
    return []


def _turn_of(triage_stub, *, covered: bool = True, reason: str = "on topic"):
    """Adapt a triage-shaped stub to the coalesced turn call (CR-20: one call, two answers).

    The stub decides what the ledger gains; the coverage half is stated here because these tests are about
    what an answer leaves open, not about the probe's judgement.
    """

    async def _impl(services, state, subject_name, question_text, answer_text, **_kw):
        added = await triage_stub(services, state, subject_name, question_text, answer_text)
        return added, ProbeDecision(covered=covered, reason=reason)

    return _impl


def _state_with_open_subject(services):
    state = services.store.create_session(brief=BRIEF)
    state.subjects = [SubjectState(name="Objectives & KPIs", priority="high")]
    state.questions = [
        QuestionState(
            id=1,
            subject="Objectives & KPIs",
            text="What has to improve for this to count as a success?",
            emitted=True,
            asked_at=utcnow(),
        )
    ]
    return state


async def _emit_none(*_args, **_kwargs) -> None:
    return None


@pytest.mark.asyncio
async def test_an_answer_that_yields_no_ledger_row_leaves_the_subject_open(services, monkeypatch):
    monkeypatch.setattr(analysis, "analyze_turn", _turn_of(_noop_triage))

    engine = WorkflowEngine(services)
    state = _state_with_open_subject(services)

    await engine.submit_answer(state, 1, answer="Somewhere around 200 claims a month.", emit=_emit_none)

    subject = state.subjects[0]
    assert subject.asked == 1
    assert not subject.closed, f"a subject that produced nothing was closed: {subject.status}"
    assert subject.status in ("pending", "asking"), subject.status
    assert subject.notes.startswith("open gap: 1 answer"), subject.notes
    assert "no ledger row" in subject.notes
    # `submit_answer` keeps advancing after routing, so "not closed" is only useful if the loop really pressed it.
    pressed = [q for q in state.questions if q.subject == "Objectives & KPIs"]
    assert len(pressed) == 2, [(q.id, q.text[:40]) for q in pressed]
    assert pressed[1].purpose == "agenda"


@pytest.mark.asyncio
async def test_an_answer_that_yields_a_row_closes_the_subject(services, monkeypatch):
    async def _landing_triage(services_, state, subject_name, question_text, answer_text, *, emit=None, **_kw):
        item = LedgerItem(
            id=state.mint_id("fact"), kind="fact", body="~200 claims a month", subject=subject_name, source_q=1
        )
        state.ledger.append(item)
        return [item]

    monkeypatch.setattr(analysis, "analyze_turn", _turn_of(_landing_triage))

    engine = WorkflowEngine(services)
    state = _state_with_open_subject(services)

    await engine.submit_answer(state, 1, answer="Somewhere around 200 claims a month.", emit=_emit_none)

    assert state.ledger and state.ledger[0].source_q == 1
    assert state.subjects[0].status == "done"
    assert "open gap" not in state.subjects[0].notes


@pytest.mark.asyncio
async def test_a_restatement_that_only_refines_an_existing_row_counts_as_landed(services, monkeypatch):
    """`merge_triage` folds a restatement into the row it repeats, so no new row appears. That is not "nothing":
    counting only new rows would call a genuine refinement an open gap."""
    engine = WorkflowEngine(services)
    state = _state_with_open_subject(services)
    existing = LedgerItem(
        id="FR-001",
        kind="requirement",
        title="Claim intake",
        body="Brokers submit claims through the portal.",
        category=RequirementCategory.FUNCTIONAL,
        subject="Objectives & KPIs",
        source_q=1,
        acceptance=["A broker can submit a claim"],
    )
    state.ledger.append(existing)

    async def _absorbing_triage(services_, state_, subject_name, question_text, answer_text, *, emit=None, **_kw):
        state_.ledger[0].absorb(title="Claim intake with attachments", acceptance=["A broker can attach evidence"])
        return []

    monkeypatch.setattr(analysis, "analyze_turn", _turn_of(_absorbing_triage))

    await engine.submit_answer(state, 1, answer="And they can attach the policy scan.", emit=_emit_none)

    requirements = [item for item in state.ledger if item.kind == "requirement"]
    assert len(requirements) == 1, "the restatement must not duplicate the requirement row"
    assert len(requirements[0].acceptance) == 2
    assert state.subjects[0].status == "done", "an answer that refined a row is not an empty answer"


@pytest.mark.asyncio
async def test_the_last_question_of_a_subject_records_the_gap_and_closes(services, monkeypatch):
    """No spin: the marker survives, and the interview cannot re-ask past the per-subject budget."""
    monkeypatch.setattr(analysis, "analyze_turn", _turn_of(_noop_triage))

    engine = WorkflowEngine(services)
    state = _state_with_open_subject(services)
    cap = services.config.interview.max_questions_per_subject
    state.subjects[0].asked = cap - 1

    await engine.submit_answer(state, 1, answer="Not sure, ask me later.", emit=_emit_none)

    subject = state.subjects[0]
    assert subject.asked == cap
    assert subject.closed, "the subject would be pressed again past its budget"
    assert subject.notes.startswith("open gap:"), subject.notes
    assert state.next_subject() is None


@pytest.mark.asyncio
async def test_the_open_gap_list_reaches_spec_stats(services, monkeypatch):
    monkeypatch.setattr(analysis, "analyze_turn", _turn_of(_noop_triage))

    engine = WorkflowEngine(services)
    state = _state_with_open_subject(services)
    await engine.submit_answer(state, 1, answer="Not sure.", emit=_emit_none)

    stats = spec_stats(state)
    assert stats["open_gaps_total"] == 1, stats
    gap = stats["open_gaps"][0]
    assert gap["subject"] == "Objectives & KPIs"
    assert gap["answers"] == 1
    assert "no ledger row" in gap["notes"]
    # The point of 4.2: the gap list sits beside the provenance census in the same machine-readable block.
    assert "claims_by_provenance" in stats
