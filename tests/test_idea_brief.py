"""Tests for the IdeaBrief IR: construction rules, strict wire schema, deterministic conversion."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent / "golden"))
from idea_briefs import GOLDEN_IDEA_BRIEF_CASES, load_golden_idea_brief

from ba_agent.idea_brief import (
    CLAIM_TEXT_MAX,
    FIELD_TO_KIND,
    Alternative,
    Claim,
    ClaimWire,
    ClipResult,
    FieldName,
    IdeaBrief,
    IdeaBriefWire,
    Objection,
    bound_text,
    brief_to_wire,
    lint_idea_brief,
    map_brief_to_rows,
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


# --- Task 3.1: ledger mapping (spec scenarios) ---


def test_fact_fields_mint_fact_drafts() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "current_process", 3),
        ],
    )
    rows = map_brief_to_rows(brief)
    fact_bodies = {r.body for r in rows if r.kind == "fact"}
    assert fact_bodies == {"problem claim", "actors claim", "current_process claim"}


def test_constraint_risk_assumption_fields_mint_their_kinds() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            _confirmed_claim("c1", "constraints", 1),
            _confirmed_claim("c2", "risks", 2),
            _confirmed_claim("c3", "assumptions", 3),
        ],
    )
    rows = map_brief_to_rows(brief)
    kinds = {r.kind: r.body for r in rows if r.kind in ("constraint", "risk", "assumption")}
    assert kinds == {"constraint": "constraints claim", "risk": "risks claim", "assumption": "assumptions claim"}


def test_inferred_claims_never_mint() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            Claim(id="c1", field="problem", text="guessed", status="inferred"),
            Claim(id="c2", field="constraints", text="guessed", status="inferred"),
        ],
    )
    rows = map_brief_to_rows(brief)
    assert not [r for r in rows if r.kind in ("fact", "constraint", "risk", "assumption")]
    assert rows and all(r.kind == "open_question" for r in rows)


def test_unknown_required_fields_mint_open_question_drafts() -> None:
    brief = IdeaBrief(title="Mapping", claims=[_confirmed_claim("c1", "problem", 1)])
    rows = map_brief_to_rows(brief)
    bodies = {r.body for r in rows if r.kind == "open_question"}
    assert "problem" not in bodies
    assert {"actors", "desired_outcome", "scope_in", "success_measures|constraints"} <= bodies


def test_compound_missing_mints_exactly_one_draft_naming_both() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            _confirmed_claim("c2", "actors", 2),
            _confirmed_claim("c3", "desired_outcome", 3),
            _confirmed_claim("c4", "scope_in", 4),
        ],
    )
    rows = map_brief_to_rows(brief)
    compound = [
        r for r in rows if r.kind == "open_question" and "success_measures" in r.body and "constraints" in r.body
    ]
    assert len(compound) == 1
    assert compound[0].body == "success_measures|constraints"


def test_a_clipped_confirmed_claim_does_not_mint() -> None:
    """Task 3.1 (option B, owner ruling 2026-12-18): a clipped confirmed claim never mints a
    ledger row."""
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="clipped problem claim",
                status="confirmed",
                source_turns=[1],
                text_clipped=True,
                original_len=520,
            )
        ],
    )
    rows = map_brief_to_rows(brief)
    assert not [r for r in rows if r.kind == "fact"]


def test_requirement_shaped_fields_stay_seeds() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            _confirmed_claim("c1", "desired_outcome", 1),
            _confirmed_claim("c2", "success_measures", 2),
            _confirmed_claim("c3", "scope_in", 3),
            _confirmed_claim("c4", "scope_out", 4),
        ],
    )
    rows = map_brief_to_rows(brief)
    bodies = {r.body for r in rows}
    for text in ("desired_outcome claim", "success_measures claim", "scope_in claim", "scope_out claim"):
        assert text not in bodies


def test_drafts_carry_no_ledger_id() -> None:
    brief = IdeaBrief(title="Mapping", claims=[_confirmed_claim("c1", "problem", 1)])
    rows = map_brief_to_rows(brief)
    assert rows
    assert all(r.id == "" for r in rows)


# --- Task 3.2: provenance and source-channel stamps (spec scenarios) ---


def test_user_proposed_claim_maps_to_said() -> None:
    brief = IdeaBrief(title="Mapping", claims=[_confirmed_claim("c1", "problem", 1)])  # proposed_by defaults to user
    fact = [r for r in map_brief_to_rows(brief) if r.kind == "fact"]
    assert len(fact) == 1
    assert fact[0].provenance == "said"


def test_model_proposed_approved_claim_maps_to_confirmed() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[Claim(id="c1", field="problem", text="p", status="confirmed", proposed_by="model", source_turns=[1])],
    )
    fact = [r for r in map_brief_to_rows(brief) if r.kind == "fact"]
    assert len(fact) == 1
    assert fact[0].provenance == "confirmed"


def test_standard_provenance_is_never_minted() -> None:
    brief = IdeaBrief(
        title="Mapping",
        claims=[
            _confirmed_claim("c1", "problem", 1),
            Claim(id="c2", field="constraints", text="c", status="confirmed", proposed_by="model", source_turns=[2]),
        ],
    )
    rows = map_brief_to_rows(brief)
    assert rows
    assert all(r.provenance != "standard" for r in rows)


def test_evaluation_runs_stamp_simulated() -> None:
    brief = IdeaBrief(title="Mapping", claims=[_confirmed_claim("c1", "problem", 1)])
    rows = map_brief_to_rows(brief, source_channel="simulated")
    assert rows
    assert all(r.source_channel == "simulated" for r in rows)


def test_default_stamp_is_human() -> None:
    brief = IdeaBrief(title="Mapping", claims=[_confirmed_claim("c1", "problem", 1)])
    rows = map_brief_to_rows(brief)
    assert rows
    assert all(r.source_channel == "human" for r in rows)


# --- Task 4.1: golden briefs load, lint clean, readiness shape, D1 mapping ---


def test_golden_briefs_load_and_lint_clean() -> None:
    for name in sorted(GOLDEN_IDEA_BRIEF_CASES):
        brief = load_golden_idea_brief(name)
        assert lint_idea_brief(brief) == [], f"{name} did not lint clean"


def test_clear_brief_is_ready() -> None:
    brief = load_golden_idea_brief("clear_01")
    assert readiness(brief) == {"missing": [], "ready": True}


def test_faint_brief_is_not_ready() -> None:
    brief = load_golden_idea_brief("faint_03")
    result = readiness(brief)
    assert result["ready"] is False
    assert result["missing"]  # non-empty: faint carries no confirmed required field


def test_vague_brief_readiness_is_fixture_pinned() -> None:
    # Pinned against the vague fixture's own claims: only `problem` is confirmed, so
    # actors/desired_outcome/scope_in are missing plus the compound measure-or-constraint.
    brief = load_golden_idea_brief("vague_02")
    assert readiness(brief) == {
        "missing": ["actors", "desired_outcome", "scope_in", "success_measures|constraints"],
        "ready": False,
    }


def test_golden_brief_mapping_mints_d1_kinds_and_carries_text() -> None:
    for name in sorted(GOLDEN_IDEA_BRIEF_CASES):
        brief = load_golden_idea_brief(name)
        rows = map_brief_to_rows(brief)
        # every confirmed claim with a mintable field yields a row of its D1 kind with its text
        for claim in brief.claims:
            if claim.status == "confirmed" and claim.field in FIELD_TO_KIND:
                matches = [r for r in rows if r.kind == FIELD_TO_KIND[claim.field] and r.body == claim.text]
                assert matches, f"{name}: no {FIELD_TO_KIND[claim.field]} row for confirmed {claim.field}"
        # open_question drafts name exactly the readiness-missing fields
        assert {r.body for r in rows if r.kind == "open_question"} == set(readiness(brief)["missing"])


def test_clear_brief_mapping_kind_counts() -> None:
    # clear: problem/actors/current_process -> fact, constraints -> constraint, risks -> risk,
    # assumptions -> assumption; seed fields mint nothing; no open_question (all required ready).
    rows = map_brief_to_rows(load_golden_idea_brief("clear_01"))
    assert sorted(r.kind for r in rows) == ["assumption", "constraint", "fact", "fact", "fact", "risk"]


# --- Task 4.2: determinism (double conversion / readiness / mapping) + language round-trip ---


def _mapping_dump(rows: list) -> list[dict[str, Any]]:
    # created_at is a wall-clock stamp (LedgerItem default), not a mapping decision; exclude it.
    return [r.model_dump(exclude={"created_at"}) for r in rows]


def test_golden_briefs_are_deterministic() -> None:
    for name in sorted(GOLDEN_IDEA_BRIEF_CASES):
        wire1 = IdeaBriefWire.model_validate(GOLDEN_IDEA_BRIEF_CASES[name])
        brief1 = wire_to_brief(wire1)
        wire2 = brief_to_wire(brief1)
        brief2 = wire_to_brief(wire2)
        assert wire2.model_dump() == wire1.model_dump(), f"{name}: wire round-trip drifted"
        assert brief2 == brief1, f"{name}: internal round-trip drifted"
        assert readiness(brief1) == readiness(brief2), f"{name}: readiness drifted"
        dumped1 = _mapping_dump(map_brief_to_rows(brief1))
        dumped2 = _mapping_dump(map_brief_to_rows(brief2))
        assert dumped1 == dumped2, f"{name}: mapping drifted"


def test_language_round_trip_carries_language() -> None:
    brief = IdeaBrief(title="T", language="es", claims=[_confirmed_claim("c1", "problem", 1)])
    wire = brief_to_wire(brief)
    assert wire.language == "es"
    assert wire_to_brief(wire).language == "es"


# --- harden-idea-refiner group 2: clip marks (spec scenarios) ---


def test_bound_text_returns_the_bounded_text_plus_its_mark() -> None:
    # Task 2.1: the clip helper returns the bounded text plus the mark; the cap stays 400 and a
    # clipped text records original_len > cap (the invariant the wire invariants pin).
    clipped = bound_text("word " * 200)
    assert clipped.clipped is True
    assert clipped.original_len == 1000
    assert len(clipped.text) <= CLAIM_TEXT_MAX
    whole = bound_text("short enough")
    assert whole == ClipResult(text="short enough", clipped=False, original_len=None)


def test_a_clipped_claim_carries_its_mark() -> None:
    claim = Claim(
        id="c1",
        field="problem",
        text="x" * 399,
        status="confirmed",
        source_turns=[1],
        text_clipped=True,
        original_len=CLAIM_TEXT_MAX + 100,
    )
    assert claim.text_clipped is True
    assert claim.original_len == CLAIM_TEXT_MAX + 100
    assert len(claim.text) <= CLAIM_TEXT_MAX


@pytest.mark.parametrize(
    "mark",
    [
        {"text_clipped": True},  # clipped without an original length
        {"text_clipped": True, "original_len": CLAIM_TEXT_MAX},  # not beyond the cap
        {"text_clipped": True, "original_len": 10},  # not beyond the cap
        {"text_clipped": False, "original_len": 500},  # unclipped must not record a length
    ],
)
def test_claim_mark_invariants_reject_misreports(mark: dict) -> None:
    with pytest.raises(ValidationError):
        Claim(id="c1", field="problem", text="x", status="confirmed", source_turns=[1], **mark)


def test_a_clipped_hypothesis_carries_its_mark() -> None:
    brief = IdeaBrief(title="T", hypothesis="h" * 200, hypothesis_clipped=True, hypothesis_original_len=900)
    assert brief.hypothesis_clipped is True
    assert brief.hypothesis_original_len == 900


def test_a_clipped_title_carries_its_mark() -> None:
    brief = IdeaBrief(title="t" * 200, title_clipped=True, title_original_len=800)
    assert brief.title_clipped is True
    assert brief.title_original_len == 800


@pytest.mark.parametrize(
    "mark",
    [
        {"hypothesis_clipped": True},  # clipped without an original length
        {"hypothesis_clipped": True, "hypothesis_original_len": CLAIM_TEXT_MAX},  # not beyond the cap
        {"hypothesis_clipped": False, "hypothesis_original_len": 900},  # unclipped must not record
        {"title_clipped": True},  # clipped without an original length
        {"title_clipped": True, "title_original_len": CLAIM_TEXT_MAX},  # not beyond the cap
        {"title_clipped": False, "title_original_len": 900},  # unclipped must not record
    ],
)
def test_brief_mark_invariants_reject_misreports(mark: dict) -> None:
    with pytest.raises(ValidationError):
        IdeaBrief(title="T", hypothesis="h", **mark)


def test_the_mark_survives_a_wire_round_trip() -> None:
    # Spec scenario "The mark survives a wire round-trip" (task 2.3): the converters carry every
    # mark field identically through the strict wire schema.
    brief = IdeaBrief(
        title="Clipped title",
        claims=[
            Claim(
                id="c1",
                field="problem",
                text="x" * 399,
                status="confirmed",
                source_turns=[1],
                text_clipped=True,
                original_len=500,
            )
        ],
        hypothesis="Clipped hypothesis.",
        hypothesis_confirmed_turn=2,
        hypothesis_clipped=True,
        hypothesis_original_len=600,
        title_clipped=True,
        title_original_len=700,
    )
    restored = wire_to_brief(IdeaBriefWire.model_validate(brief_to_wire(brief).model_dump(mode="json")))
    assert restored == brief
    assert restored.claims[0].text_clipped is True
    assert restored.claims[0].original_len == 500
    assert restored.hypothesis_clipped is True
    assert restored.hypothesis_original_len == 600
    assert restored.title_clipped is True
    assert restored.title_original_len == 700


def test_a_pre_change_brief_loads_without_clip_marks() -> None:
    # Spec scenario "A brief without clip marks still loads" (task 2.3 load shim): a dict written
    # before the mark fields existed loads with the flag false and no original length — pydantic
    # fills the missing keys from the wire field defaults (design Decision 1).
    legacy = {
        "title": "Legacy brief",
        "language": "en",
        "claims": [
            {
                "id": "c1",
                "field": "problem",
                "text": "Legacy claim.",
                "status": "confirmed",
                "proposed_by": "user",
                "source_turns": [1],
            }
        ],
        "hypothesis": None,
        "hypothesis_confirmed_turn": None,
        "objections": [],
        "alternatives": [],
    }
    wire = IdeaBriefWire.model_validate(legacy)
    brief = wire_to_brief(wire)
    assert brief.claims[0].text_clipped is False
    assert brief.claims[0].original_len is None
    assert brief.hypothesis_clipped is False
    assert brief.hypothesis_original_len is None
    assert brief.title_clipped is False
    assert brief.title_original_len is None
    # the golden fixtures are pre-change dicts and load through the same path
    for name in sorted(GOLDEN_IDEA_BRIEF_CASES):
        assert load_golden_idea_brief(name).title_clipped is False


def test_a_pre_change_brief_loads_without_the_refiner_markers() -> None:
    # Load-shim discipline (harden-idea-refiner tasks 5.1/4.3): a dict written before
    # hypothesis_baseline / readiness_notice_turn existed loads with both None — pydantic fills the
    # missing keys from the wire field defaults — and the marker rides a round trip once stamped.
    legacy = {
        "title": "Legacy brief",
        "hypothesis": "Brokers want one place to submit claims.",
        "claims": [],
        "objections": [],
    }
    brief = wire_to_brief(IdeaBriefWire.model_validate(legacy))
    assert brief.hypothesis_baseline is None
    assert brief.readiness_notice_turn is None
    brief.readiness_notice_turn = 0
    brief.hypothesis_baseline = {"statuses": {}, "objections": 0}
    reloaded = wire_to_brief(IdeaBriefWire.model_validate(brief_to_wire(brief).model_dump(mode="json")))
    assert reloaded.readiness_notice_turn == 0
    assert reloaded.hypothesis_baseline == {"statuses": {}, "objections": 0}


def test_mark_fields_ride_the_strict_schema() -> None:
    # Task 2.3: the mark fields ride the strict schema — every property required, no additional
    # properties (the contract test_exported_schema_meets_strict_decoding pins globally).
    schema = strict_json_schema(IdeaBriefWire)
    objects = _iter_schema_objects(schema)
    claim_nodes = [o for o in objects if "text_clipped" in o.get("properties", {})]
    assert claim_nodes, "the claim wire schema must carry the clip-mark fields"
    for node in claim_nodes:
        assert {"text_clipped", "original_len"} <= set(node.get("required", []))
    brief_nodes = [o for o in objects if "hypothesis_clipped" in o.get("properties", {})]
    assert brief_nodes, "the brief wire schema must carry the hypothesis/title clip-mark fields"
    for node in brief_nodes:
        assert {"hypothesis_clipped", "hypothesis_original_len", "title_clipped", "title_original_len"} <= set(
            node.get("required", [])
        )
