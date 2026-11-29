import pytest

from ba_agent.models import StructuredResult
from ba_agent.schemas import AwaitKind, Phase, TurnAnalysis
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway


class FastTransitionGateway(FakeGateway):
    """Answers the coalesced turn call (CR-20): extraction AND the coverage judgement in one verdict.

    The scripted verdict has to be a `TurnAnalysis`, not the probe object the two-step design used:
    `analyze_turn` treats anything else as a failed call and fails open, which would quietly turn this
    latency test into a test of the fallback path.
    """

    async def structured(self, schema, **kwargs):
        if kwargs.get("step", "").startswith("turn:"):
            step = kwargs["step"]
            self.calls.append((kwargs.get("role", ""), step))
            self.usage["calls"] += 1
            self.routed.append((kwargs.get("role", ""), step, kwargs.get("model_override")))
            return StructuredResult(
                parsed=TurnAnalysis(
                    covered=True,
                    reason="enough detail",
                    facts=["Brokers submit claims and check their status."],
                    next_question="Which staff roles need access in the first release?",
                    next_rationale="Define the access roles for the next subject.",
                ),
                method="fake",
                attempts=1,
            )
        return await super().structured(schema, **kwargs)


@pytest.mark.asyncio
async def test_covered_answer_uses_probe_generated_next_question_without_another_call(config, services):
    config.interview.max_questions_per_subject = 2
    gateway = FastTransitionGateway()
    services.gateway = gateway
    services.knowledge.gateway = gateway
    state = services.store.create_session(brief="A claims portal for insurance brokers.")
    engine = WorkflowEngine(services)
    await engine.advance(state)
    assert state.awaiting is AwaitKind.ANSWER
    prior_question = state.current_question
    calls_before = len(gateway.calls)

    await engine.submit_answer(state, prior_question.id, answer="Brokers submit claims and check their status.")

    # CR-20 in one number: a covered answer costs exactly ONE model call now. The same verdict that
    # extracted the ledger rows also carried the next subject's question, so the engine does not
    # re-ask a generator for it either — where the two-step design spent two calls here, and three
    # before the next-subject hint was honoured at all.
    assert [(r, s) for r, s in gateway.calls[calls_before:]] == [("triage", f"turn:{prior_question.subject}")], (
        gateway.calls[calls_before:]
    )
    assert state.phase is Phase.INTERVIEW
    assert state.awaiting is AwaitKind.ANSWER
    assert state.current_question is not None
    assert state.current_question.subject != prior_question.subject
    assert state.current_question.text == "Which staff roles need access in the first release?"


class StandardDefaultGateway(FakeGateway):
    """An answer that leaves the choice open, plus the agent's own industry-standard proposal.

    `origin="standard"` is what `merge_triage` stamps on a draft the stakeholder never said. Until now nothing
    ever asked the stakeholder about such a proposal, so the census of `confirmed` rows in every live run was 0.
    """

    async def structured(self, schema, **kwargs):
        if kwargs.get("step", "").startswith("turn:"):
            self.calls.append((kwargs.get("role", ""), kwargs["step"]))
            self.usage["calls"] += 1
            self.routed.append((kwargs.get("role", ""), kwargs["step"], kwargs.get("model_override")))
            return StructuredResult(
                parsed=TurnAnalysis(
                    covered=True,
                    reason="the stakeholder defers the retention question to us",
                    facts=["The retention window is not decided yet."],
                    assumptions=[
                        {"assumption": "Nightly batch backup is the industry standard.", "origin": "standard"}
                    ],
                ),
                method="fake",
                attempts=1,
            )
        return await super().structured(schema, **kwargs)


@pytest.mark.asyncio
async def test_a_proposed_default_is_put_to_the_stakeholder(config, services):
    """Pillar 4's propose-and-confirm elicitation, both ends, in one run.

    The producer is the turn that proposed the default; the consumer is the answer that either makes it the
    stakeholder's own word or leaves it a convention the agent chose. Provenance is the artifact a sponsor reads,
    so an accepted default that still censuses as `standard` is a lie about who decided.
    """
    config.interview.max_questions_per_subject = 3
    gateway = StandardDefaultGateway()
    services.gateway = gateway
    services.knowledge.gateway = gateway
    state = services.store.create_session(brief="A claims portal for insurance brokers.")
    engine = WorkflowEngine(services)
    await engine.advance(state)
    question = state.current_question

    await engine.submit_answer(state, question.id, answer="The retention window is not decided yet.")

    confirm = [item for item in state.questions if item.kind == "confirm"]
    assert len(confirm) == 1, "an undecided answer with a proposed standard must raise one confirm question"
    proposed = next(item for item in state.ledger if item.provenance == "standard")
    assert proposed.id in confirm[0].confirm_ids

    await engine.submit_answer(state, confirm[0].id, answer="Accept the nightly batch backup as the standard.")

    assert proposed.provenance == "confirmed"
    # The stakeholder's own words are untouched by an acceptance that was only ever about the agent's default.
    assert all(
        item.provenance == "said" for item in state.ledger if item.kind == "assumption" and item.id != proposed.id
    )
    assert len([item for item in state.questions if item.kind == "confirm"]) == 1


@pytest.mark.asyncio
async def test_a_gap_round_proposal_reaches_the_confirm_question(config, services):
    """The elicitation loop has to fire where proposals actually arrive.

    Measured on the delivered live leg: all three `provenance="standard"` rows came out of one **gap** question,
    so a producer wired only into the agenda path would census 0 `confirmed` rows forever.
    """
    from ba_agent.events import null_emitter
    from ba_agent.schemas import LedgerItem, QuestionState, SubjectState

    state = services.store.create_session(brief="A claims portal for insurance brokers.")
    state.subjects = [SubjectState(name="Recovery after portal failure", status="asking", asked=1)]
    question = QuestionState(
        id=1,
        subject="Recovery after portal failure",
        text="What must be recoverable after a portal failure?",
        purpose="gap",
        emitted=True,
    )
    state.questions = [question]
    proposed = LedgerItem(
        id="NFR-001", kind="requirement", body="Nightly batch backup is the standard.", provenance="standard"
    )
    state.ledger = [proposed]

    engine = WorkflowEngine(services)
    asked = await engine._propose_confirm(state, question, [proposed], emit=null_emitter)
    assert asked is not None, "a gap-round proposal must be put to the stakeholder"
    assert asked.kind == "confirm" and asked.purpose == "gap"
    assert asked.confirm_ids == ["NFR-001"]
    assert await engine._propose_confirm(state, question, [proposed], emit=null_emitter) is None  # one per run


@pytest.mark.asyncio
async def test_every_subject_with_a_proposal_gets_its_own_confirm_question(config, services):
    """The confirm cap is per subject; a session-wide cap made `confirmed` unreachable for every subject but one.

    Measured on a delivered leg: 18 questions, 572 ledger rows, 2 `confirmed` rows, and zero refusals by the
    stakeholder. The bucket was empty by construction, not by answer.
    """
    from ba_agent.events import null_emitter
    from ba_agent.schemas import LedgerItem, QuestionState, SubjectState

    state = services.store.create_session(brief="A claims portal for insurance brokers.")
    first_subject = SubjectState(name="Recovery after portal failure", status="asking", asked=1)
    second_subject = SubjectState(name="Claim retention", status="asking", asked=1)
    state.subjects = [first_subject, second_subject]
    q1 = QuestionState(id=1, subject=first_subject.name, text="What must be recoverable?", purpose="gap", emitted=True)
    q2 = QuestionState(id=2, subject=second_subject.name, text="How long are claims kept?", purpose="gap", emitted=True)
    state.questions = [q1, q2]
    proposal_a = LedgerItem(id="NFR-001", kind="requirement", body="Nightly batch backup.", provenance="standard")
    proposal_b = LedgerItem(
        id="NFR-002", kind="requirement", body="Retention mirrors the policy system.", provenance="standard"
    )
    state.ledger = [proposal_a, proposal_b]

    engine = WorkflowEngine(services)
    first = await engine._propose_confirm(state, q1, [proposal_a], emit=null_emitter)
    second = await engine._propose_confirm(state, q2, [proposal_b], emit=null_emitter)
    assert first is not None and second is not None, "two subjects, two confirm questions"
    assert second.confirm_ids == ["NFR-002"]
    #: A subject is still asked about its own defaults once, not repeatedly.
    assert await engine._propose_confirm(state, q1, [proposal_a], emit=null_emitter) is None
