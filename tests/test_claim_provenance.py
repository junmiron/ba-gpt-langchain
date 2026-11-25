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

from ba_agent.models import StructuredResult
from ba_agent.roles.analysis import merge_triage
from ba_agent.schemas import (
    ConstraintDraft,
    LedgerItem,
    QuestionState,
    RequirementCategory,
    RequirementDraft,
    RiskDraft,
    SessionState,
    StakeholderAnswer,
    TriageResult,
)
from ba_agent.spec import claim_provenance, render_traceability
from conftest import FakeGateway


class WitnessGateway(FakeGateway):
    """Plays the simulated stakeholder so a witness answer reaches triage instead of stalling the lane.

    `FakeGateway` refuses unscripted roles on purpose (a role nobody scripted is a role a test should not be
    quietly skipping); the witness is the one role the provenance path needs an answer from.
    """

    async def structured(self, schema, **kw):  # type: ignore[no-untyped-def]
        if kw.get("role") == "human":
            self.prompts.append(("human", kw.get("step", ""), kw.get("system_prompt", ""), kw.get("user_prompt", "")))
            return StructuredResult(
                parsed=StakeholderAnswer(answer="Yes — nightly off-site backup, that is how we do it."),
                raw_text="",
                method="scripted",
                attempts=1,
            )
        return await super().structured(schema, **kw)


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


def test_the_triage_prompt_says_which_answers_had_conventions_in_front_of_them():
    """Task 5.2: the extractor can only label a convention if the fact that it was shown is in front of it.

    `claim_provenance` read every row of every live run as `said` (docs/baseline/09 section 5, repeated by the two
    plumbing legs in docs/baseline/10 section 5). The reason is not that the model refuses the field: nothing in the
    triage input distinguishes a claim the stakeholder produced from a convention the witness was handed. The engine
    records the size of the retrieved block on the question at answer time, and this block turns it into a rule the
    extractor can apply.
    """
    from ba_agent.prompts import render

    shown = render(
        "triage",
        subject=type("S", (), {"name": "Payments"})(),
        question="Should the ledger be backed up nightly?",
        answer="Yes, that sounds right.",
        existing_titles=[],
        witness_knowledge_chars=1234,
    )
    card = shown[0] + "\n" + shown[1]
    assert "1234 characters" in card, card
    assert "NOT `said`" in card, "the block has to rule the default out, not merely mention standards"
    assert "standard" in card and "confirmed" in card

    plain = render(
        "triage",
        subject=type("S", (), {"name": "Payments"})(),
        question="How many claims arrive a month?",
        answer="About 300.",
        existing_titles=[],
        witness_knowledge_chars=0,
    )
    assert "Reference conventions were in front" not in plain[1], (
        "a prompt that claims a reference library the witness never saw is the lie this change prevents"
    )


async def test_the_witness_records_the_conventions_it_was_shown(services) -> None:
    """The marker is recorded by the engine and reaches the extractor in the same breath (design decision 3).

    `_simulate_stakeholder_answer` is where the retrieved block is built for the witness, so it is the only place the
    fact that a block existed can be captured truthfully. A later string-similarity pass over the answer against the
    corpus would label whatever it liked and could never be falsified. This drives the real chain — witness block,
    question, triage prompt — and reads the prompt the gateway was actually handed.
    """
    from ba_agent.events import null_emitter
    from ba_agent.models import StructuredResult
    from ba_agent.workflow import WorkflowEngine

    class WitnessGateway(FakeGateway):
        """Plays the simulated stakeholder so a witness answer reaches triage instead of stalling the lane."""

        async def structured(self, schema, **kw):  # type: ignore[no-untyped-def]
            if kw.get("role") == "human":
                self.prompts.append(
                    ("human", kw.get("step", ""), kw.get("system_prompt", ""), kw.get("user_prompt", ""))
                )
                return StructuredResult(
                    parsed=StakeholderAnswer(answer="Yes — nightly off-site backup, that is how we do it."),
                    raw_text="",
                    method="scripted",
                    attempts=1,
                )
            return await super().structured(schema, **kw)

    services.gateway = WitnessGateway()
    state = SessionState(session_id="s-witness-origin", title="Ledger pilot", brief="Rent portal.")
    engine = WorkflowEngine(services)
    q = QuestionState(
        id=1, subject="Billing", text="What has to hold for written approval of a posted charge?", emitted=True
    )
    state.questions.append(q)
    assert state.current_question is q, "the harness is not driving the question it thinks it is"
    await engine._simulate_stakeholder_answer(state, emit=null_emitter)
    assert q.knowledge_chars > 0, "the witness was given a corpus and the question still records nothing"

    triage_prompt = next(user for role, _step, _system, user in services.gateway.prompts if role == "triage")
    assert f"was shown {q.knowledge_chars} characters" in triage_prompt, (
        "the extractor never learns a convention was in front of the answer, so the row stays `said`"
    )


async def test_a_question_answered_without_a_corpus_gets_no_marker(services) -> None:
    """The negative half, on a session that never indexed anything.

    Kept separate from the positive test on purpose: the `services` fixture is a fresh database per test, and
    retrieving for the first question in this same session would have left a real index behind for the second — which
    is exactly how a check like this quietly stops checking anything.
    """
    from ba_agent.events import null_emitter
    from ba_agent.workflow import WorkflowEngine

    services.gateway = WitnessGateway()
    services.config.knowledge.corpus_manifest = "corpus/not-installed.json"
    state = SessionState(session_id="s-no-corpus-origin", title="Ledger pilot", brief="Rent portal.")
    engine = WorkflowEngine(services)
    q = QuestionState(id=1, subject="Billing", text="What has to hold here with no corpus at all?", emitted=True)
    state.questions.append(q)
    await engine._simulate_stakeholder_answer(state, emit=null_emitter)
    assert q.knowledge_chars == 0, (
        f"the marker claims {q.knowledge_chars} characters of conventions for a session with no index"
    )
