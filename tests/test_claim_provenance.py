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

from ba_agent.roles.analysis import merge_triage
from ba_agent.schemas import (
    ConstraintDraft,
    LedgerItem,
    RequirementCategory,
    RequirementDraft,
    RiskDraft,
    SessionState,
    TriageResult,
)
from ba_agent.spec import claim_provenance, render_traceability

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
