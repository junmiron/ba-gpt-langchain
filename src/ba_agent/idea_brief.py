"""IdeaBrief IR: typed idea-brief records, list-with-ids wire schema, deterministic
converters, and strict JSON Schema export (change add-idea-brief-ir)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .prototype_ir import strict_json_schema  # noqa: F401  (re-export; repo precedent: prototype_authoring.py)

# --------------------------------------------------------------------------- Primitives (design source §5 sketch)

CID_PATTERN = r"^c[0-9]{1,3}$"

Text = Annotated[str, StringConstraints(min_length=1, max_length=400)]
CID = Annotated[str, StringConstraints(pattern=CID_PATTERN)]

Status = Literal["confirmed", "inferred", "unknown"]
FieldName = Literal[
    "problem",
    "actors",
    "current_process",
    "desired_outcome",
    "success_measures",
    "scope_in",
    "scope_out",
    "constraints",
    "assumptions",
    "risks",
]
Lens = Literal["need", "value", "scope", "constraints", "adoption", "ideal_outcome"]

# --------------------------------------------------------------------------- Internal records (design source §5 sketch + owner D1)


class Claim(BaseModel):
    id: CID
    field: FieldName
    text: Text
    status: Status
    # D1 / design Decision 4: origin of confirmed claims; a model suggestion starts as
    # `inferred` and becomes `confirmed` only with a user-approval turn in source_turns.
    proposed_by: Literal["user", "model"] = "user"
    source_turns: list[int] = Field(default_factory=list)  # user turn numbers; required when confirmed

    @model_validator(mode="after")
    def confirmed_needs_source(self):
        if self.status == "confirmed" and not self.source_turns:
            raise ValueError("confirmed claim needs at least one source turn")
        return self


class Objection(BaseModel):
    lens: Lens
    claim_ids: list[CID] = Field(min_length=1)
    objection: Text
    counter_argument: Text  # strongest case against the idea as stated
    question_for_user: Text
    severity: Literal["blocking", "major", "minor"]


class Alternative(BaseModel):
    option: Text
    rejected_because: Text
    source_turns: list[int] = Field(min_length=1)  # rejected by the user, not by the model


class IdeaBrief(BaseModel):
    title: Text
    language: str = "en"
    claims: list[Claim] = Field(default_factory=list)
    hypothesis: Text | None = None  # the 2-3 sentence summary the user confirmed
    hypothesis_confirmed_turn: int | None = None
    objections: list[Objection] = Field(default_factory=list)
    alternatives: list[Alternative] = Field(default_factory=list)


# --------------------------------------------------------------------------- Model-Facing Wire Schemas (lists with ids)


class _StrictWireModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClaimWire(_StrictWireModel):
    id: CID
    field: FieldName
    text: Text
    status: Status
    proposed_by: Literal["user", "model"] = "user"
    source_turns: list[int] = Field(default_factory=list)


class ObjectionWire(_StrictWireModel):
    lens: Lens
    claim_ids: list[CID] = Field(min_length=1)
    objection: Text
    counter_argument: Text
    question_for_user: Text
    severity: Literal["blocking", "major", "minor"]


class AlternativeWire(_StrictWireModel):
    option: Text
    rejected_because: Text
    source_turns: list[int] = Field(min_length=1)


class IdeaBriefWire(_StrictWireModel):
    title: Text
    language: str = "en"
    claims: list[ClaimWire] = Field(default_factory=list)
    hypothesis: Text | None = None
    hypothesis_confirmed_turn: int | None = None
    objections: list[ObjectionWire] = Field(default_factory=list)
    alternatives: list[AlternativeWire] = Field(default_factory=list)


# --------------------------------------------------------------------------- Converters


def wire_to_brief(wire: IdeaBriefWire) -> IdeaBrief:
    """Convert list-with-id ``IdeaBriefWire`` into internal ``IdeaBrief``."""
    return IdeaBrief(
        title=wire.title,
        language=wire.language,
        claims=[
            Claim(
                id=c.id,
                field=c.field,
                text=c.text,
                status=c.status,
                proposed_by=c.proposed_by,
                source_turns=list(c.source_turns),
            )
            for c in wire.claims
        ],
        hypothesis=wire.hypothesis,
        hypothesis_confirmed_turn=wire.hypothesis_confirmed_turn,
        objections=[
            Objection(
                lens=o.lens,
                claim_ids=list(o.claim_ids),
                objection=o.objection,
                counter_argument=o.counter_argument,
                question_for_user=o.question_for_user,
                severity=o.severity,
            )
            for o in wire.objections
        ],
        alternatives=[
            Alternative(
                option=a.option,
                rejected_because=a.rejected_because,
                source_turns=list(a.source_turns),
            )
            for a in wire.alternatives
        ],
    )


def brief_to_wire(brief: IdeaBrief) -> IdeaBriefWire:
    """Convert internal ``IdeaBrief`` into the list-with-id wire schema."""
    return IdeaBriefWire(
        title=brief.title,
        language=brief.language,
        claims=[
            ClaimWire(
                id=c.id,
                field=c.field,
                text=c.text,
                status=c.status,
                proposed_by=c.proposed_by,
                source_turns=list(c.source_turns),
            )
            for c in brief.claims
        ],
        hypothesis=brief.hypothesis,
        hypothesis_confirmed_turn=brief.hypothesis_confirmed_turn,
        objections=[
            ObjectionWire(
                lens=o.lens,
                claim_ids=list(o.claim_ids),
                objection=o.objection,
                counter_argument=o.counter_argument,
                question_for_user=o.question_for_user,
                severity=o.severity,
            )
            for o in brief.objections
        ],
        alternatives=[
            AlternativeWire(
                option=a.option,
                rejected_because=a.rejected_because,
                source_turns=list(a.source_turns),
            )
            for a in brief.alternatives
        ],
    )


# --------------------------------------------------------------------------- Readiness (design source §5; design Decision 6)

REQUIRED_FIELDS = ("problem", "actors", "desired_outcome", "scope_in")
COMPOUND_MEASURE_OR_CONSTRAINT = "success_measures|constraints"


def readiness(brief: IdeaBrief) -> dict:
    """Deterministic readiness gate — no model call (design source §5, Decision 6).

    A field counts as ready only when it carries at least one ``confirmed`` claim;
    ``inferred`` and ``unknown`` never count. ``success_measures`` and ``constraints``
    form one compound entry, ready when either carries a confirmed claim. Returns
    ``{"missing": [...], "ready": bool}``; the compound missing entry is the literal
    string ``"success_measures|constraints"``.
    """
    confirmed = {c.field for c in brief.claims if c.status == "confirmed"}
    missing = [f for f in REQUIRED_FIELDS if f not in confirmed]
    if not ({"success_measures", "constraints"} & confirmed):
        missing.append(COMPOUND_MEASURE_OR_CONSTRAINT)
    return {"missing": missing, "ready": not missing}


# --------------------------------------------------------------------------- Cross-record lint (design Decision 3)


class LintFinding(BaseModel):
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"


def lint_idea_brief(brief: IdeaBrief) -> list[LintFinding]:
    """Deterministic cross-record lint that single-record validators cannot see.

    Two rules (design source §5 "Rules enforced in code", Decision 3): claim ids are
    unique within the brief, and every objection cites only claim ids that exist in
    the brief (a critic cannot invent a target). An empty list means lint-clean.
    """
    findings: list[LintFinding] = []
    counts: dict[str, int] = {}
    for claim in brief.claims:
        counts[claim.id] = counts.get(claim.id, 0) + 1
    for claim_id, count in counts.items():
        if count > 1:
            findings.append(
                LintFinding(
                    code="duplicate_claim_id",
                    message=(f"claim id {claim_id!r} appears {count} times; claim ids must be unique within the brief"),
                )
            )
    known_ids = set(counts)
    for idx, objection in enumerate(brief.objections):
        for cited in objection.claim_ids:
            if cited not in known_ids:
                findings.append(
                    LintFinding(
                        code="dangling_objection_citation",
                        message=(
                            f"objection {idx} (lens {objection.lens!r}) cites claim id "
                            f"{cited!r} which does not exist in the brief"
                        ),
                    )
                )
    return findings
