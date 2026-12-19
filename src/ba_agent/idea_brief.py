"""IdeaBrief IR: typed idea-brief records, list-with-ids wire schema, deterministic
converters, and strict JSON Schema export (change add-idea-brief-ir)."""

from __future__ import annotations

from typing import Annotated, Any, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .prototype_ir import strict_json_schema  # noqa: F401  (re-export; repo precedent: prototype_authoring.py)
from .schemas import LedgerItem, LedgerKind, RequirementOrigin, SourceChannel

# --------------------------------------------------------------------------- Primitives (design source §5 sketch)

CID_PATTERN = r"^c[0-9]{1,3}$"

#: ``Text`` caps every free-text IR field. Refiner dialogue replies and triage claim extractions
#: are unbounded user/model text: clip them with :func:`bound_text` before storing them in a
#: ``Text`` field, or pydantic validation fails the whole pass (the live refiner leg on 2026-12-18
#: errored on a 3000+ char stakeholder answer used raw as claim text).
CLAIM_TEXT_MAX = 400
Text = Annotated[str, StringConstraints(min_length=1, max_length=CLAIM_TEXT_MAX)]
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


class ClipResult(NamedTuple):
    """The bounded text plus its clip mark (harden-idea-refiner task 2.1). ``original_len`` is the
    pre-clip length and is set only when the text was actually clipped, so a persisted brief can
    carry a visible mark instead of silently truncating (owner Q5)."""

    text: str
    clipped: bool
    original_len: int | None


def bound_text(text: str) -> ClipResult:
    """Clip unbounded stakeholder/model text to the IR ``Text`` cap (``CLAIM_TEXT_MAX``) and return
    the bounded text plus its clip mark.

    A refiner question answer or a triage claim extraction can run past 400 chars; stored raw it
    fails ``Claim`` / ``ClaimWire`` / ``IdeaBriefWire`` validation and errors the session (the live
    refiner leg on 2026-12-18 did exactly that). Clip at a word boundary near the cap, keeping at
    least half the budget; the full reply stays in the transcript (session events), the IR holds the
    bounded claim plus a mark recording that clipping happened and the original length
    (owner Q5 — no silent truncation).
    """
    if len(text) <= CLAIM_TEXT_MAX:
        return ClipResult(text=text, clipped=False, original_len=None)
    cut = text[:CLAIM_TEXT_MAX]
    last_space = cut.rfind(" ")
    if last_space >= CLAIM_TEXT_MAX // 2:
        cut = cut[:last_space]
    return ClipResult(text=cut, clipped=True, original_len=len(text))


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
    # Clip mark (harden-idea-refiner task 2.2): set when ``text`` was clipped to the IR cap. The
    # invariant ties the two fields together so a mark can never misreport the clip.
    text_clipped: bool = False
    original_len: int | None = None

    @model_validator(mode="after")
    def confirmed_needs_source(self):
        if self.status == "confirmed" and not self.source_turns:
            raise ValueError("confirmed claim needs at least one source turn")
        return self

    @model_validator(mode="after")
    def clip_mark_consistent(self):
        if self.text_clipped:
            if self.original_len is None or self.original_len <= CLAIM_TEXT_MAX:
                raise ValueError("a clipped claim must record original_len > the text cap")
        elif self.original_len is not None:
            raise ValueError("an unclipped claim must not record an original length")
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
    # Clip marks (harden-idea-refiner task 2.2): the hypothesis and the title can each be clipped.
    hypothesis_clipped: bool = False
    hypothesis_original_len: int | None = None
    title_clipped: bool = False
    title_original_len: int | None = None
    # Hypothesis-gate baseline (harden-idea-refiner task 4.3, design Decision 4): the claim-status
    # + objection snapshot captured at triage and after each hypothesis proposal. The gate
    # re-proposes only when ``changed_materially`` says so; a missing baseline is a material
    # change. Dict shape: {"statuses": {claim_id: status}, "objections": int} — the wire carries
    # the strict-schema-friendly pair-list encoding (HypothesisBaselineWire).
    hypothesis_baseline: dict[str, Any] | None = None
    # The auto-mode readiness notice marker (harden-idea-refiner task 5.1, design Decision 5): the
    # turn at which the non-blocking notice was shown (the triage turn, 0 — no question is posed).
    # A set marker keeps a resumed session from re-notifying and marks the notice as pending for
    # refine-anyway re-entry; the re-entry handoff consumes it (one-shot). Default None: a
    # pre-change brief simply never noticed.
    readiness_notice_turn: int | None = None
    objections: list[Objection] = Field(default_factory=list)
    alternatives: list[Alternative] = Field(default_factory=list)

    @model_validator(mode="after")
    def clip_marks_consistent(self):
        if self.hypothesis_clipped:
            if self.hypothesis_original_len is None or self.hypothesis_original_len <= CLAIM_TEXT_MAX:
                raise ValueError("a clipped hypothesis must record hypothesis_original_len > the text cap")
        elif self.hypothesis_original_len is not None:
            raise ValueError("an unclipped hypothesis must not record an original length")
        if self.title_clipped:
            if self.title_original_len is None or self.title_original_len <= CLAIM_TEXT_MAX:
                raise ValueError("a clipped title must record title_original_len > the text cap")
        elif self.title_original_len is not None:
            raise ValueError("an unclipped title must not record an original length")
        return self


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
    text_clipped: bool = False
    original_len: int | None = None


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


class HypothesisBaselineWire(_StrictWireModel):
    """The claim-status + objection snapshot the hypothesis gate compares against (harden-idea-refiner
    task 4.3, design Decision 4). Statuses ride as ordered ``(claim id, status)`` pairs: the strict
    wire export forbids bare object nodes, so the dict shape ``idea_refiner.hypothesis_baseline()``
    speaks lives on the internal model and the converters translate at the wire boundary."""

    statuses: list[tuple[CID, Status]] = Field(default_factory=list)
    objections: int = 0


class IdeaBriefWire(_StrictWireModel):
    title: Text
    language: str = "en"
    claims: list[ClaimWire] = Field(default_factory=list)
    hypothesis: Text | None = None
    hypothesis_confirmed_turn: int | None = None
    hypothesis_clipped: bool = False
    hypothesis_original_len: int | None = None
    title_clipped: bool = False
    title_original_len: int | None = None
    hypothesis_baseline: HypothesisBaselineWire | None = None
    readiness_notice_turn: int | None = None
    objections: list[ObjectionWire] = Field(default_factory=list)
    alternatives: list[AlternativeWire] = Field(default_factory=list)


# --------------------------------------------------------------------------- Converters


def _baseline_to_wire(baseline: dict[str, Any] | None) -> HypothesisBaselineWire | None:
    """Translate the internal baseline dict into the pair-list wire encoding (None passes through)."""
    if baseline is None:
        return None
    statuses = baseline.get("statuses") or {}
    return HypothesisBaselineWire(
        statuses=[(claim_id, status) for claim_id, status in statuses.items()],
        objections=int(baseline.get("objections") or 0),
    )


def _baseline_from_wire(baseline: HypothesisBaselineWire | None) -> dict[str, Any] | None:
    """Translate the pair-list wire encoding back into the internal baseline dict."""
    if baseline is None:
        return None
    return {
        "statuses": dict(baseline.statuses),
        "objections": baseline.objections,
    }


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
                text_clipped=c.text_clipped,
                original_len=c.original_len,
            )
            for c in wire.claims
        ],
        hypothesis=wire.hypothesis,
        hypothesis_confirmed_turn=wire.hypothesis_confirmed_turn,
        hypothesis_clipped=wire.hypothesis_clipped,
        hypothesis_original_len=wire.hypothesis_original_len,
        title_clipped=wire.title_clipped,
        title_original_len=wire.title_original_len,
        hypothesis_baseline=_baseline_from_wire(wire.hypothesis_baseline),
        readiness_notice_turn=wire.readiness_notice_turn,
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
                text_clipped=c.text_clipped,
                original_len=c.original_len,
            )
            for c in brief.claims
        ],
        hypothesis=brief.hypothesis,
        hypothesis_confirmed_turn=brief.hypothesis_confirmed_turn,
        hypothesis_clipped=brief.hypothesis_clipped,
        hypothesis_original_len=brief.hypothesis_original_len,
        title_clipped=brief.title_clipped,
        title_original_len=brief.title_original_len,
        hypothesis_baseline=_baseline_to_wire(brief.hypothesis_baseline),
        readiness_notice_turn=brief.readiness_notice_turn,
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


# --------------------------------------------------------------------------- Ledger mapping — owner D1 (design Decisions 5, 6)

#: Field -> ledger kind for confirmed claims (design Decision 6 / D1-table). Fields not
#: listed here (desired_outcome, success_measures, scope_in, scope_out) are interview
#: seeds and mint no row; inferred and unknown claims never mint regardless of field.
FIELD_TO_KIND: dict[str, LedgerKind] = {
    "problem": "fact",
    "actors": "fact",
    "current_process": "fact",
    "constraints": "constraint",
    "risks": "risk",
    "assumptions": "assumption",
}


def map_brief_to_rows(brief: IdeaBrief, *, source_channel: SourceChannel = "human") -> list[LedgerItem]:
    """Map a brief to booking-ready ledger-row drafts (design Decisions 5, 6; owner D1).

    Drafts carry no ledger id (``id=""``); issuance stays with the session register at
    booking (``SessionState.mint_id``), keeping per-kind numbering gapless. ``title`` and
    ``category`` stay at their schema defaults (``""`` / ``None`` — the refiner never mints
    requirements). Only confirmed claims mint, by the Decision 6 table (problem, actors,
    current_process -> fact; constraints -> constraint; risks -> risk; assumptions ->
    assumption); seed fields (desired_outcome, success_measures, scope_in, scope_out) mint
    nothing, and inferred or unknown claims never mint. A clipped confirmed claim (option B,
    owner ruling 2026-12-18) never mints a row: it joins the handoff's verify subjects instead.
    Unknown required fields mint one
    open_question draft per ``readiness()`` missing entry (the compound
    ``success_measures|constraints`` names both fields in one draft). Provenance follows
    the claim proposer (Decision 4): user -> ``said``, model -> ``confirmed``; open-question
    drafts keep the schema-default ``said`` (no proposer exists). ``source_channel`` is
    stamped by the call site (default ``human``), never taken from model output.
    """
    rows: list[LedgerItem] = []
    for claim in brief.claims:
        if claim.status != "confirmed":
            continue  # inferred and unknown claims never mint
        if claim.text_clipped:
            continue  # option B (owner ruling 2026-12-18): a clipped confirmed claim never mints
        kind = FIELD_TO_KIND.get(claim.field)
        if kind is None:
            continue  # seed field: desired_outcome, success_measures, scope_in, scope_out
        provenance: RequirementOrigin = "said" if claim.proposed_by == "user" else "confirmed"
        rows.append(
            LedgerItem(
                id="",
                kind=kind,
                body=claim.text,
                provenance=provenance,
                source_channel=source_channel,
            )
        )
    for entry in readiness(brief)["missing"]:
        rows.append(
            LedgerItem(
                id="",
                kind="open_question",
                body=entry,
                source_channel=source_channel,
            )
        )
    return rows
