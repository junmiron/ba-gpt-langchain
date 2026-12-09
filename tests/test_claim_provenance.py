"""Task 5.1: provenance is assigned where the answer is triaged, not guessed afterwards.

``LedgerItem.provenance`` has existed since phase 1 and is read in three places — the Source cell
(``spec._source_label``), the ungrounded-claim lint (``spec.py`` "a claim that names no origin is a commitment nobody
agreed to") and the run census ``claim_provenance`` — and was **assigned nowhere**. Two live runs proved it:
``ba-20261124-221602-a0a6be`` censused 61/61 rows and ``ba-20261124-223458-449791`` 90/90 rows as ``"said"``, 0
``confirmed``, 0 ``standard`` (``docs/baseline/09`` §5, recorded as task 5.2 failing). The fix is on the item schema
the extractor already fills, because triage is the only moment that can tell whose words these are; a post-hoc
string-similarity pass against the corpus was rejected as unfalsifiable padding (design decision 3).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ba_agent.models import TextResult
from ba_agent.roles.analysis import merge_triage
from ba_agent.schemas import (
    AssumptionDraft,
    ConstraintDraft,
    DecisionDraft,
    LedgerItem,
    QuestionState,
    RequirementCategory,
    RequirementDraft,
    RiskDraft,
    SessionState,
    TriageResult,
)
from ba_agent.spec import claim_provenance, lint_spec, render_traceability
from conftest import FakeGateway


class WitnessGateway(FakeGateway):
    """Plays the simulated stakeholder so a witness answer reaches triage instead of stalling the lane.

    `FakeGateway` refuses unscripted roles on purpose (a role nobody scripted is a role a test should not be
    quietly skipping); the witness is the one role the provenance path needs an answer from.

    The witness lane answers in prose (CR-20), so the script sits on `stream_text`: a script on the structured
    path would never be reached and the test would be asserting on an answer nobody gave.
    """

    async def stream_text(self, *, role: str = "", **kw):  # type: ignore[no-untyped-def]
        if role == "human":
            self.prompts.append(("human", kw.get("step", ""), kw.get("system_prompt", ""), kw.get("user_prompt", "")))
            return TextResult(text="Yes — nightly off-site backup, that is how we do it.", model="scripted-witness")
        return await super().stream_text(role=role, **kw)


REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "ba_agent"


def _state(session_id: str = "s-provenance") -> SessionState:
    return SessionState(session_id=session_id, title="Ledger pilot", brief="Rent portal.")


def _triage(state: SessionState, *drafts: RequirementDraft) -> list[LedgerItem]:
    return merge_triage(
        state,
        TriageResult(requirements=list(drafts)),
        subject_name="Payments",
        q_index=3,
    )


def test_the_stakeholder_s_own_words_land_as_said_and_a_convention_as_standard():
    state = _state()
    added = _triage(
        state,
        RequirementDraft(
            title="Charge posts only after written approval",
            description="The system shall hold a corrected charge until a supervisor approves it in writing.",
        ),
        RequirementDraft(
            title="Nightly off-site backup of the ledger",
            description="The system shall back up the tenant ledger to off-site storage every night.",
            origin="standard",
        ),
        RequirementDraft(
            title="Monthly statement email",
            description="The system shall email the tenant a monthly statement.",
            origin="confirmed",
        ),
    )

    by_title = {item.title: item.provenance for item in added}
    assert by_title == {
        "Charge posts only after written approval": "said",
        "Nightly off-site backup of the ledger": "standard",
        "Monthly statement email": "confirmed",
    }, by_title
    assert all(item.source_q == 3 for item in added), "origin does not replace the question reference"


def test_the_census_stops_reading_every_claim_as_said():
    """`_CLAIM_KINDS` is constraint/assumption/decision/risk, so that is where the census can move.

    A requirement-only `origin` would have left `claims_by_provenance` exactly as the two failed live runs reported
    it (61/61 and 90/90 `said`), which is why the field sits on the risk and constraint drafts as well.
    """
    state = _state()
    merge_triage(
        state,
        TriageResult(
            requirements=[
                RequirementDraft(title="Own words", description="The system shall do the thing the tenant asked for.")
            ],
            risks=[
                RiskDraft(
                    risk="Nightly backup runs into the payment window",
                    impact="Charges post a day late",
                    origin="standard",
                )
            ],
            constraints=[
                ConstraintDraft(
                    constraint="No cloud services outside the EU",
                    impact="Rules out the hosted queue",
                    origin="confirmed",
                )
            ],
        ),
        subject_name="Payments",
        q_index=3,
    )

    census = claim_provenance(state)
    assert census["claims_by_provenance"] == {"said": 0, "confirmed": 1, "standard": 1}, census
    requirement = next(item for item in state.ledger if item.kind == "requirement")
    assert requirement.provenance == "said", "the requirement register carries origin too, outside the claim census"


def test_small_models_answer_origin_in_prose_and_the_bucket_survives():
    """Weaker models do not answer enum fields with enum values; the validator maps the words they do use."""

    def origin_of(value: str) -> str:
        return RequirementDraft.model_validate({"title": "t", "description": "d", "origin": value}).origin

    assert origin_of("industry standard") == "standard"
    assert origin_of("Company policy") == "standard"
    assert origin_of("user confirmed this") == "confirmed"
    assert origin_of("") == "said"
    assert origin_of("probably") == "said", "an unclear answer stays the conservative bucket: the stakeholder's words"
    assert RequirementDraft(title="t", description="d").origin == "said"
    assert RiskDraft.model_validate({"risk": "r", "origin": "standard practice"}).origin == "standard", (
        "the claim kinds the census reads need the same leniency"
    )
    assert ConstraintDraft.model_validate({"constraint": "c", "origin": "regulatory requirement"}).origin == "standard"


def test_an_inferred_assumption_is_not_counted_as_the_stakeholder_s_words():
    """The other half of CR-33: only requirement/risk/constraint drafts carried `origin`, so every
    `assumption`/`decision` row fell to the `said` default and the census reported the agent's inferences as the
    sponsor's commitments (113/113 in the corpus-on arm, docs/baseline/09 §5)."""

    state = _state("s-assumption-origin")
    merge_triage(
        state,
        TriageResult(
            assumptions=[AssumptionDraft(assumption="Nightly backups run on the existing host", origin="standard")],
            decisions=[DecisionDraft(decision="A correction needs written approval before it posts")],
        ),
        subject_name="Payments",
        q_index=1,
        source_channel="transcript",
    )
    rows = [(item.kind, item.provenance) for item in state.ledger if item.kind in ("assumption", "decision")]
    assert rows == [("assumption", "standard"), ("decision", "said")], rows
    # The two stamps are independent and both must survive: `provenance` says whose words these are, `source_channel`
    # says which lane carried them. `merge_triage`'s own default is `human`, so the channel only appears when the
    # caller states it - which is what the interview and rehearsal lanes now do.
    assert all(item.source_channel == "transcript" for item in state.ledger), (
        f"a claim row lost its channel: {[(item.id, item.source_channel) for item in state.ledger]}"
    )


def test_assumption_and_decision_drafts_still_load_the_string_shape():
    """Small models answer `"assumptions": ["Payment execution"]`; the row is worth keeping even when the
    accountability label is missing, so the validator wraps the string instead of rejecting it."""

    loaded = TriageResult.model_validate({"assumptions": ["Payment execution"], "decisions": ["Keep SQLite"]})
    assert [item.assumption for item in loaded.assumptions] == ["Payment execution"]
    assert [item.decision for item in loaded.decisions] == ["Keep SQLite"]
    assert loaded.assumptions[0].origin == "said", "a wrapped string sits on the conservative default, not invented"
    assert AssumptionDraft.model_validate({"assumption": "rpo of 4 hours"}).origin == "said"
    assert DecisionDraft.model_validate({"decision": "d", "origin": "industry standard"}).origin == "standard"


def test_a_standard_requirement_is_labelled_in_the_table_the_sponsor_signs():
    """The reason the field exists: an unlabelled standard reads to a sponsor as their own commitment."""
    state = _state()
    _triage(
        state,
        RequirementDraft(
            title="Nightly off-site backup of the ledger",
            description="The system shall back up the tenant ledger to off-site storage every night.",
            origin="standard",
            category=RequirementCategory.NON_FUNCTIONAL,
        ),
    )

    table = render_traceability(state)
    assert "standard practice, not stakeholder-stated" in table, table
    assert "Q3" in table, table


def test_a_said_requirement_gains_no_marker():
    state = _state()
    _triage(state, RequirementDraft(title="Own words", description="The system shall print the tenant statement."))

    table = render_traceability(state)
    assert "standard practice" not in table and "agent-proposed" not in table, table


def test_the_triage_prompt_asks_for_the_distinction():
    """A field no prompt mentions is a field that stays at its default — which is how 5.2 failed."""
    from ba_agent.prompts import render

    system, user = render(
        "triage",
        subject=type("S", (), {"name": "Payments"})(),
        question="Should a corrected charge need written approval?",
        answer="Yes, and the ledger must be backed up every night.",
        existing_titles=["Written approval before a correction posts"],
    )
    card = system + "\n" + user
    for word in ("said", "confirmed", "standard"):
        assert word in card, f"`origin` offers {word} in the schema; the prompt never names it"
    assert "origin" in card, "the JSON the prompt asks for must include the key the schema reads"
    assert "Never invent requirements" in system, "the new field must not become a licence to invent"


def test_provenance_is_actually_assigned_somewhere():
    """The verify clause of task 5.1, kept as a test: `grep -rn "provenance=" src/ba_agent/` is not empty.

    Every consumer of the field survived three phases without a single producer; a run censused 90/90 rows as `said`
    and nothing in the suite noticed. This test is the cheapest thing that makes that state impossible to re-enter.
    """
    writers = [
        path.relative_to(REPO).as_posix()
        for path in sorted(SRC.rglob("*.py"))
        if "provenance=" in path.read_text(encoding="utf-8")
    ]
    assert writers, "no producer assigns provenance: the census will read every row as `said` again"


def test_extraction_prompt_does_not_claim_a_reference_block_the_witness_never_saw():
    """A3.1: the witness lane is retrieval-free (D4). The dead `witness_knowledge_chars` marker was
    retired; extraction prompts must not claim reference conventions were shown unless a real lane supplies them.
    """
    from ba_agent.prompts import render

    plain = render(
        "triage",
        subject=type("S", (), {"name": "Payments"})(),
        question="How many claims arrive a month?",
        answer="About 300.",
        existing_titles=[],
    )
    card = plain[0] + "\n" + plain[1]
    assert "Reference conventions were in front" not in card
    assert "witness_knowledge_chars" not in card


async def test_a_simulated_answer_is_stamped_with_the_channel_that_produced_it(services) -> None:
    """Design D4 (option B): the stakeholder lane answers as a persona, with no corpus block in front of it.

    The `witness_knowledge_chars` marker stays in the extraction prompt (a transcript or a future RAG-backed
    witness can still hand conventions to an answer), but the simulated stakeholder is no longer that witness:
    the persona is what makes thin answers concrete (docs/baseline/08 §3), and removing the block is what makes
    "corpus wording cannot enter the ledger as a stakeholder fact" true by construction rather than by label.
    What identifies a rehearsal answer is now `LedgerItem.source_channel`, stamped in code.
    """
    from ba_agent.events import null_emitter
    from ba_agent.workflow import WorkflowEngine

    class WitnessGateway(FakeGateway):
        """Plays the simulated stakeholder so a witness answer reaches triage instead of stalling the lane."""

        async def stream_text(self, *, role: str = "", **kw):  # type: ignore[no-untyped-def]
            if role == "human":
                self.prompts.append(
                    ("human", kw.get("step", ""), kw.get("system_prompt", ""), kw.get("user_prompt", ""))
                )
                return TextResult(text="Yes — nightly off-site backup, that is how we do it.", model="scripted-witness")
            return await super().stream_text(role=role, **kw)

    services.gateway = WitnessGateway()
    state = SessionState(session_id="s-witness-origin", title="Ledger pilot", brief="Rent portal.")
    engine = WorkflowEngine(services)
    q = QuestionState(
        id=1, subject="Billing", text="What has to hold for written approval of a posted charge?", emitted=True
    )
    state.questions.append(q)
    assert state.current_question is q, "the harness is not driving the question it thinks it is"
    await engine._simulate_stakeholder_answer(state, emit=null_emitter)
    assert not hasattr(q, "knowledge_chars"), "dead witness marker should be retired from QuestionState"

    human_prompts = [(system, user) for role, _step, system, user in services.gateway.prompts if role == "human"]
    assert human_prompts, "the persona call was never made, so nothing here was actually answered"
    card = "\n".join(human_prompts[0])
    assert "reference library" not in card.lower(), "the persona prompt claims a corpus it is not given"
    assert "written approval of a posted charge" in card, "the persona was not put the question on screen"

    rows = [item for item in state.ledger if item.kind in ("fact", "requirement")]
    assert rows, "the witness answer produced no ledger row at all"
    channels = [(item.id, item.source_channel) for item in rows]
    assert all(item.source_channel == "simulated" for item in rows), (
        f"a rehearsal answer reached the ledger looking like the sponsor's own words: {channels}"
    )


async def test_a_session_with_an_index_still_gives_the_persona_no_block(services) -> None:
    """The negative half, and now the stronger one: with a corpus actually indexed, the lane still gets nothing.

    The old version of this check compared two retrieval states; with the block removed from the lane entirely,
    the only honest form is "even when retrieval would have answered, the persona is not asked".
    """
    from ba_agent.events import null_emitter
    from ba_agent.workflow import WorkflowEngine

    services.gateway = WitnessGateway()
    state = SessionState(session_id="s-indexed-origin", title="Ledger pilot", brief="Rent portal.")
    engine = WorkflowEngine(services)
    q = QuestionState(id=1, subject="Billing", text="What has to hold here with a corpus indexed?", emitted=True)
    state.questions.append(q)
    await engine._simulate_stakeholder_answer(state, emit=null_emitter)
    assert not hasattr(q, "knowledge_chars"), "dead witness marker should be retired from QuestionState"
    assert state.metrics.get("knowledge_witness_queries", 0) == 0, (
        "the stakeholder lane retrieved for the witness, which design D4 puts out of the lane"
    )


def test_claim_provenance_reports_class_and_channel_split():
    """A1: class totals preserved; per-channel split exposes who stood behind each label."""
    state = _state("s-channel-split")
    # human said
    merge_triage(
        state,
        TriageResult(
            requirements=[RequirementDraft(title="Human req", description="Tenant said this.", origin="said")],
        ),
        subject_name="S",
        q_index=1,
        source_channel="human",
    )
    # simulated standard (model self-label)
    merge_triage(
        state,
        TriageResult(
            risks=[RiskDraft(risk="Sim risk", impact="bad", origin="standard")],
        ),
        subject_name="S",
        q_index=2,
        source_channel="simulated",
    )
    # human confirmed
    merge_triage(
        state,
        TriageResult(
            constraints=[ConstraintDraft(constraint="Human confirmed constraint", impact="limits", origin="confirmed")],
        ),
        subject_name="S",
        q_index=3,
        source_channel="human",
    )

    census = claim_provenance(state)
    assert census["claims_by_provenance"] == {"said": 0, "confirmed": 1, "standard": 1}
    # claim kinds only: requirement is not in _CLAIM_KINDS
    assert census["claims_total"] == 2
    assert census["claims_by_provenance_channel"]["confirmed"] == {"human": 1}
    assert census["claims_by_provenance_channel"]["standard"] == {"simulated": 1}
    assert census["claims_dominant_channel"]["standard"] == "simulated"
    assert census["claims_self_labelled"] is False  # confirmed row has human channel


def test_model_self_labels_do_not_count_as_grounded():
    """A2: saturation case - model-channel non-said rows are ungrounded, not grounded."""
    state = _state("s-self-label")
    merge_triage(
        state,
        TriageResult(
            risks=[
                RiskDraft(risk="R1", impact="i", origin="standard"),
                RiskDraft(risk="R2", impact="i", origin="standard"),
            ],
            constraints=[ConstraintDraft(constraint="C1", impact="i", origin="confirmed")],
        ),
        subject_name="S",
        q_index=1,
        source_channel="simulated",
    )

    census = claim_provenance(state)
    assert census["claims_total"] == 3
    assert census["claims_by_provenance"] == {"said": 0, "confirmed": 1, "standard": 2}
    # All model-channel: none grounded, despite having non-said labels.
    assert census["claims_grounded"] == 0
    assert census["claims_ungrounded"] == 3
    assert census["claims_self_labelled"] is True

    findings = {f.code: f for f in lint_spec(state) if f.code == "ungrounded_claims"}
    assert "ungrounded_claims" in findings
    msg = findings["ungrounded_claims"].message
    assert "RISK-" in msg or "CONSTRAINT-" in msg


def test_human_confirmed_non_said_is_grounded_but_simulated_is_not():
    state = _state("s-mixed-ground")
    # human-channel confirmed -> grounded
    state.ledger.append(
        LedgerItem(
            id="DECISION-001",
            kind="decision",
            body="Human confirmed this.",
            subject="S",
            source_q=1,
            source_channel="human",
            provenance="confirmed",
        )
    )
    # simulated-channel standard -> ungrounded (self-label)
    state.ledger.append(
        LedgerItem(
            id="DECISION-002",
            kind="decision",
            body="Model inferred standard.",
            subject="S",
            source_q=2,
            source_channel="simulated",
            provenance="standard",
        )
    )
    census = claim_provenance(state)
    assert census["claims_total"] == 2
    assert census["claims_grounded"] == 1
    assert census["claims_ungrounded"] == 1
    assert census["claims_self_labelled"] is False


@pytest.mark.asyncio
async def test_triage_event_log_carries_origin_and_channel(services):
    """A2.1: origin assigned at extraction is recoverable from event log without a re-run."""
    from ba_agent.roles.analysis import triage
    from ba_agent.schemas import RequirementDraft, SessionState, TriageResult

    state = SessionState(session_id="s-origin-event", title="t", brief="b")
    events = []

    async def emit(kind, payload=None):
        events.append((kind, payload or {}))

    # script gateway to return a standard-origin draft
    from ba_agent.models import StructuredResult

    orig_structured = services.gateway.structured

    async def scripted(schema, **kw):
        if kw.get("role") == "triage" and kw.get("step") == "triage:Payments":
            parsed = TriageResult(
                requirements=[
                    RequirementDraft(title="Nightly backup", description="Back up nightly.", origin="standard")
                ]
            )
            return StructuredResult(parsed=parsed, raw_text="", method="scripted", attempts=1)
        return await orig_structured(schema, **kw)

    services.gateway.structured = scripted
    added = await triage(
        services,
        state,
        "Payments",
        "How is backup handled?",
        "We follow industry standard nightly backup.",
        question_id=1,
        source_channel="simulated",
        emit=emit,
    )
    assert added and added[0].provenance == "standard"
    ledger_events = [p for k, p in events if k == "ledger"]
    assert ledger_events, events
    row = ledger_events[0]["added"][0]
    assert row["provenance"] == "standard"
    assert row["source_channel"] == "simulated"
    assert row["id"] == added[0].id
