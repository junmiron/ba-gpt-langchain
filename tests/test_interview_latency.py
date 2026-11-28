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
