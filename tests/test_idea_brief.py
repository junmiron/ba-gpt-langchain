"""Tests for the IdeaBrief IR: construction rules, strict wire schema, deterministic conversion."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from ba_agent.idea_brief import (
    Alternative,
    Claim,
    ClaimWire,
    FieldName,
    IdeaBrief,
    IdeaBriefWire,
    Objection,
    brief_to_wire,
    lint_idea_brief,
    readiness,
    strict_json_schema,
    wire_to_brief,
)


def _iter_schema_objects(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            found.append(node)
        for v in node.values():
            found.extend(_iter_schema_objects(v))
    elif isinstance(node, list):
        for item in node:
            found.extend(_iter_schema_objects(item))
    return found


def _sample_brief() -> IdeaBrief:
    """A small synthetic brief: one claim per status/proposer shape, one objection, one alternative."""
    return IdeaBrief(
        title="Night-market bakery cart",
        language="en",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="Evenings near the station have no affordable late-night food.",
                status="confirmed",
                proposed_by="user",
                source_turns=[1, 2],
            ),
            Claim(
                id="c2",
                field="actors",
                text="The owner runs the cart with one part-time baker.",
                status="confirmed",
                proposed_by="model",
                source_turns=[3],
            ),
            Claim(
                id="c3",
                field="current_process",
                text="Orders currently arrive by phone and get lost.",
                status="inferred",
                proposed_by="model",
            ),
        ],
        hypothesis="A small bakery cart at the night market, run by the owner and one baker.",
        hypothesis_confirmed_turn=4,
        objections=[
            Objection(
                lens="scope",
                claim_ids=["c1"],
                objection="One cart may not cover the whole evening rush.",
                counter_argument="A single well-stocked cart is the cheapest way to test demand.",
                question_for_user="Should the first season run one cart or two?",
                severity="major",
            ),
        ],
        alternatives=[
            Alternative(
                option="A fixed bakery shop instead of a cart",
                rejected_because="Rent before any demand is proven.",
                source_turns=[5],
            ),
        ],
    )


# --- Task 1.1: construction-time rules (spec scenarios) ---


def test_confirmed_claim_without_grounding_turns_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Claim(id="c1", field="problem", text="x", status="confirmed", source_turns=[])
    assert "confirmed claim needs at least one source turn" in str(exc_info.value)


def test_inferred_claim_without_turns_is_allowed() -> None:
    claim = Claim(id="c1", field="problem", text="x", status="inferred", source_turns=[])
    assert claim.status == "inferred"
    assert claim.proposed_by == "user"  # Decision 4 default


def test_oversized_text_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Claim(id="c1", field="problem", text="x" * 401, status="unknown")


def test_empty_text_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Claim(id="c1", field="problem", text="", status="unknown")


@pytest.mark.parametrize("bad_id", ["", "c", "c1234", "x1", "C1", "c1 "])
def test_malformed_claim_id_is_rejected(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        Claim(id=bad_id, field="problem", text="x", status="unknown")


@pytest.mark.parametrize("good_id", ["c1", "c9", "c123", "c999"])
def test_wellformed_claim_id_is_accepted(good_id: str) -> None:
    claim = Claim(id=good_id, field="problem", text="x", status="unknown")
    assert claim.id == good_id


def test_alternative_without_user_turns_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Alternative(option="x", rejected_because="y", source_turns=[])


def test_alternative_missing_turns_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Alternative.model_validate({"option": "x", "rejected_because": "y"})


def test_objection_without_claim_ids_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Objection(
            lens="scope",
            claim_ids=[],
            objection="x",
            counter_argument="y",
            question_for_user="z",
            severity="minor",
        )


def test_brief_defaults() -> None:
    brief = IdeaBrief(title="x")
    assert brief.language == "en"
    assert brief.claims == []
    assert brief.hypothesis is None
    assert brief.hypothesis_confirmed_turn is None
    assert brief.objections == []
    assert brief.alternatives == []


# --- Task 1.2: wire schema, strict export, deterministic conversion ---


def test_exported_schema_meets_strict_decoding() -> None:
    schema = strict_json_schema(IdeaBriefWire)
    objects = _iter_schema_objects(schema)
    assert objects, "exported schema contains no object nodes"
    for obj in objects:
        assert obj.get("additionalProperties") is False
        props = obj.get("properties")
        assert isinstance(props, dict) and props
        assert set(obj.get("required", [])) == set(props.keys())


def test_wire_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        ClaimWire.model_validate({"id": "c1", "field": "problem", "text": "x", "status": "unknown", "surprise": 1})


def test_wire_round_trip_preserves_records() -> None:
    original = _sample_brief()
    wire = brief_to_wire(original)
    wire_restored = IdeaBriefWire.model_validate(wire.model_dump(mode="json"))
    restored = wire_to_brief(wire_restored)
    assert restored == original
    assert [(c.id, c.status, c.proposed_by, tuple(c.source_turns)) for c in restored.claims] == [
        (c.id, c.status, c.proposed_by, tuple(c.source_turns)) for c in original.claims
    ]


def test_wire_to_brief_enforces_confirmed_validator() -> None:
    wire = IdeaBriefWire(
        title="t",
        claims=[ClaimWire(id="c1", field="problem", text="x", status="confirmed", source_turns=[])],
    )
    with pytest.raises(ValidationError):
        wire_to_brief(wire)


# --- Task 2.1: deterministic readiness (spec scenarios) ---


def _confirmed_claim(claim_id: str, field: FieldName, turn: int) -> Claim:
    return Claim(id=claim_id, field=field, text=f"{field} claim", status="confirmed", source_turns=[turn])


def test_ready_brief_reports_empty_missing() -> None:
    brief = IdeaBrief(
        title="Ready brief",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "desired_outcome", 3),
            _confirmed_claim("c4", "scope_in", 4),
            _confirmed_claim("c5", "success_measures", 5),
        ],
    )
    assert readiness(brief) == {"missing": [], "ready": True}


def test_constraints_alone_satisfies_the_compound_entry() -> None:
    brief = IdeaBrief(
        title="Ready via constraints",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "desired_outcome", 3),
            _confirmed_claim("c4", "scope_in", 4),
            _confirmed_claim("c5", "constraints", 5),
        ],
    )
    assert readiness(brief)["ready"] is True


def test_inferred_claims_do_not_make_a_field_ready() -> None:
    brief = IdeaBrief(
        title="Inferred problem only",
        claims=[
            Claim(id="c1", field="problem", text="guessed", status="inferred"),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "desired_outcome", 3),
            _confirmed_claim("c4", "scope_in", 4),
            _confirmed_claim("c5", "success_measures", 5),
        ],
    )
    result = readiness(brief)
    assert result["ready"] is False
    assert "problem" in result["missing"]


def test_compound_measure_or_constraint_entry() -> None:
    brief = IdeaBrief(
        title="No measure or constraint",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "desired_outcome", 3),
            _confirmed_claim("c4", "scope_in", 4),
        ],
    )
    result = readiness(brief)
    assert result["ready"] is False
    assert result["missing"] == ["success_measures|constraints"]


# --- Task 2.2: cross-record lint (spec scenarios) ---


def test_lint_clean_for_valid_brief() -> None:
    assert lint_idea_brief(_sample_brief()) == []


def test_dangling_objection_citation() -> None:
    brief = IdeaBrief(
        title="Dangling citation",
        claims=[_confirmed_claim("c1", "problem", 1)],
        objections=[
            Objection(
                lens="scope",
                claim_ids=["c1", "c99"],
                objection="one cart may not cover the rush",
                counter_argument="a single cart is the cheapest test",
                question_for_user="one cart or two?",
                severity="minor",
            )
        ],
    )
    findings = lint_idea_brief(brief)
    dangling = [f for f in findings if f.code == "dangling_objection_citation"]
    assert len(dangling) == 1
    assert "c99" in dangling[0].message
    assert "objection 0" in dangling[0].message


def test_duplicate_claim_ids() -> None:
    brief = IdeaBrief(
        title="Duplicate ids",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c1", "actors", 2),
        ],
    )
    findings = lint_idea_brief(brief)
    dupes = [f for f in findings if f.code == "duplicate_claim_id"]
    assert len(dupes) == 1
    assert "c1" in dupes[0].message
