"""The sign-off gate: a model may play the sponsor only when a session names the lane, never by default.

Why this exists (docs/baseline/10 §5.11, tasks.md 6.2): every end-to-end leg measured before this change was
signed off by the *driver* (`POST /approve`), so "reached done" said something about the harness, not about the
pipeline's own gate. The approver lane lets a leg be simulated end to end while the shipped product still
requires a human click — the invariant `tests/test_human_lane.py` pins.
"""

from __future__ import annotations

from typing import Any, Literal

import pytest

from ba_agent.events import Emitter
from ba_agent.models import StructuredResult
from ba_agent.prompt_context import PROMPT_CONTRACTS
from ba_agent.runtime import SessionManager
from ba_agent.schemas import ApprovalResult, AwaitKind, Phase, RunStatus
from ba_agent.workflow import WorkflowEngine
from conftest import FakeGateway

CHANGE_REQUEST = "Name the systems the portal has to talk to, and say who owns the claim status values."
BRIEF = "A portal for insurance brokers to submit and track claims."


class SponsorGateway(FakeGateway):
    """Simulated stakeholder *and* a sponsor that answers the approval prompt."""

    def __init__(
        self, *, decision: Literal["approve", "changes"] = "approve", notes: str = "", fail: bool = False
    ) -> None:
        super().__init__()
        self.approver_calls = 0
        self._decision = decision
        self._notes = notes
        self._fail = fail

    async def structured(self, schema, **kwargs):
        role = kwargs.get("role")
        if role in ("approver", "human"):
            # Mirrors conftest.FakeGateway's bookkeeping: the scripted roles below would never reach it.
            step = kwargs.get("step", "")
            self.calls.append((role, step))
            self.routed.append((role, step, kwargs.get("model_override")))
            self.prompts.append((role, step, kwargs.get("system_prompt", ""), kwargs.get("user_prompt", "")))
            self.usage["calls"] += 1
        if role == "approver":
            self.approver_calls += 1
            if self._fail:
                return StructuredResult(
                    parsed=None,
                    raw_text="{}",
                    method="test",
                    attempts=1,
                    model="fake-approver",
                    error="sponsor lane down",
                )
            return StructuredResult(
                parsed=ApprovalResult(decision=self._decision, notes=self._notes),
                raw_text="{}",
                method="test",
                attempts=1,
                model="fake-approver",
            )
        if role == "human":
            return StructuredResult(
                parsed=schema(answer="Staff use the app to track jobs; payments are out of scope."),
                raw_text="{}",
                method="test",
                attempts=1,
                model="fake-human",
            )
        return await super().structured(schema, **kwargs)


def _collector() -> tuple[list[tuple[str, dict[str, Any]]], Emitter]:
    """An emit callable plus the events it captured, for assertions on who decided what."""
    events: list[tuple[str, dict[str, Any]]] = []

    async def emit(event_type: str, payload: dict[str, Any] | None = None) -> None:
        events.append((str(event_type), payload or {}))

    return events, emit


def test_the_approver_lane_exists_and_ships_with_no_model(config, services) -> None:
    """A new lane, and a default that keeps the gate human — the shipped behaviour must not move."""
    assert config.roles["approver"].model is None
    manager = SessionManager(services)
    assert "approver" in manager.model_settings()["roles"]
    assert "approver" not in manager.model_settings()["overrides"]


def test_the_approver_contract_takes_the_brief_and_summary_but_no_corpus_block() -> None:
    """The sponsor judges the summary against the brief; reference wording must not reach it as a fact."""
    fields = PROMPT_CONTRACTS["approver"].model_fields
    assert {"project_name", "brief", "summary", "rejections_so_far"} <= set(fields)
    assert "knowledge_context" not in fields


@pytest.mark.asyncio
async def test_no_approver_model_still_parks_the_gate_for_a_real_sponsor(config, services) -> None:
    """Default config + a simulated stakeholder: the loop must stop at approval, not sign off on its own."""
    config.roles["human"].model = "fake-human"
    gateway = SponsorGateway()
    services.gateway = gateway
    state = services.store.create_session(brief="A portal for insurance brokers to submit and track claims.")
    _events, emit = _collector()

    await WorkflowEngine(services).advance(state, emit=emit)

    assert gateway.approver_calls == 0
    assert state.awaiting is AwaitKind.APPROVAL
    assert not state.approved_summary
    assert state.status is RunStatus.WAITING_USER


@pytest.mark.asyncio
async def test_an_approver_model_signs_off_with_no_human_click(config, services) -> None:
    """With the lane named, the run goes through the real gate to done with no POST /approve."""
    config.roles["human"].model = "fake-human"
    config.roles["approver"].model = "fake-approver"
    config.interview.max_questions_per_subject = 1
    gateway = SponsorGateway()
    services.gateway = services.knowledge.gateway = gateway
    state = services.store.create_session(brief="A portal for insurance brokers to submit and track claims.")
    events, emit = _collector()

    await WorkflowEngine(services).advance(state, emit=emit)

    assert gateway.approver_calls >= 1
    assert any(role == "approver" and step == "approval:simulated" for role, step, _ov in gateway.routed)
    assert state.approved_summary
    assert state.status is RunStatus.DONE
    approvals = [payload for kind, payload in events if kind == "approval" and "approved" in payload]
    assert approvals and approvals[-1]["source"] == "simulated"
    # The sponsor saw the summary it was asked to sign, and the brief it has to match.
    prompt = next(user for role, _step, _system, user in gateway.prompts if role == "approver")
    assert "Project brief:" in prompt and "Requirements summary" in prompt
    assert "A portal for insurance brokers" in prompt


@pytest.mark.asyncio
async def test_a_session_override_selects_the_lane_without_touching_config(config, services) -> None:
    """Per-session `model_overrides["approver"]` is what the harness uses; config stays untouched."""
    config.roles["human"].model = "fake-human"
    gateway = SponsorGateway()
    services.gateway = services.knowledge.gateway = gateway
    state = services.store.create_session(brief="A portal for brokers.")
    state.model_overrides = {"approver": "fake-approver"}
    _events, emit = _collector()

    await WorkflowEngine(services).advance(state, emit=emit)

    assert gateway.approver_calls >= 1
    assert config.roles["approver"].model is None
    assert state.approved_summary and state.status is RunStatus.DONE


@pytest.mark.asyncio
async def test_a_persistent_change_request_burns_the_review_ceiling_then_ships(config, services) -> None:
    """A sponsor that keeps refusing behaves like the human who did: ceiling, notes to the ledger, document moves.

    Pinned because the measurement legs count a `done` run and a "changes"-happy approver lane still produces
    one — the APPROVAL events, not the phase, are what say the document was never signed off by a human: the
    summary rejections stay in the ledger, and the only approval is the modelled sponsor's simulated decision
    at the post-assembly gate (confirm/apply/acknowledge, recorded in the event and in `metadata.final_gate`).
    """
    config.roles["human"].model = "fake-human"
    config.roles["approver"].model = "fake-approver"
    config.interview.max_questions_per_subject = 1
    gateway = SponsorGateway(decision="changes", notes=CHANGE_REQUEST)
    services.gateway = services.knowledge.gateway = gateway
    state = services.store.create_session(brief=BRIEF)
    events, emit = _collector()

    await WorkflowEngine(services).advance(state, emit=emit)

    ceiling = config.interview.max_summary_rejections
    assert gateway.approver_calls == ceiling
    assert state.summary_rejections == ceiling
    assert not state.approved_summary
    assert state.phase is Phase.DONE
    assert any(CHANGE_REQUEST in item.body for item in state.ledger if item.kind == "decision")
    approvals = [payload for kind, payload in events if kind == "approval" and "approved" in payload]
    rejections = [payload for payload in approvals if payload.get("phase") != "final"]
    gate = [payload for payload in approvals if payload.get("phase") == "final"]
    assert len(rejections) == ceiling
    assert all(payload["approved"] is False and payload["source"] == "simulated" for payload in rejections)
    # The modelled sponsor cannot ask a human, so it resolves the gate with the register's own proposal —
    # and the record says so: one simulated gate approval, no human anywhere in the sign-off chain.
    assert len(gate) == 1, approvals
    assert gate[0]["approved"] is True and gate[0]["source"] == "simulated"


@pytest.mark.asyncio
async def test_a_failing_approver_lane_never_fakes_a_signoff(config, services) -> None:
    """A dead sponsor lane stops the run at the gate; it may not wave the document through."""
    config.roles["human"].model = "fake-human"
    config.roles["approver"].model = "fake-approver"
    config.interview.max_questions_per_subject = 1
    gateway = SponsorGateway(fail=True)
    services.gateway = services.knowledge.gateway = gateway
    state = services.store.create_session(brief="A portal for insurance brokers to submit and track claims.")
    _events, emit = _collector()

    await WorkflowEngine(services).advance(state, emit=emit)

    assert gateway.approver_calls >= 1
    assert not state.approved_summary
    assert state.awaiting is AwaitKind.APPROVAL
    assert state.status is RunStatus.WAITING_USER
    assert any("no usable decision" in str(payload.get("message", "")) for _kind, payload in _events)
