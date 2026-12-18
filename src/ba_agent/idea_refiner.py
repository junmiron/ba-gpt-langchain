"""Idea refiner orchestration (OpenSpec change add-idea-refiner-dialogue).

The refiner turns a faint first-message idea into a confirmed ``IdeaBrief`` before the interview
starts: triage -> readiness/question-policy dialogue -> hypothesis gate -> critics -> objection
loop -> handoff (design Decision 1). This module is orchestration over the Idea Brief IR
(``idea_brief``), the R3 critics engine (``idea_refiner_critics``), the prompt renderer and the
model gateway; it holds no durable state of its own. The in-progress brief lives on
``SessionState`` (design Decision 3 / 8a), and ``workflow.py``'s thin ``_step_refine`` handler
drives these functions turn by turn (design Decision 1).

Two invariants run through every function here:

* **The brief is data, never instructions.** Claim/hypothesis text is serialised under the
  ``---USER---`` half of each template; it cannot change the code-owned field priority, the gap
  logic, or the lens set (design Decision 5 / §10).
* **Provenance is stamped in code, never taken from model output.** A claim the stakeholder states
  is ``confirmed`` / ``proposed_by="user"`` and carries its source turn; an implied claim is
  ``inferred`` / ``proposed_by="model"``. Only confirmed claims ever mint a ledger row (owner D1).
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, cast, get_args

from pydantic import BaseModel, ConfigDict

from .i18n import normalize_language
from .idea_brief import (
    CID_PATTERN,
    Claim,
    FieldName,
    IdeaBrief,
    Lens,
    Status,
    bound_text,
    brief_to_wire,
    map_brief_to_rows,
    readiness,
)
from .idea_refiner_critics import (
    DEFAULT_LENSES,
    DEFAULT_SURFACE_TOP_N,
    RefinerCriticsResult,
    _serialize_brief,
    run_critics,
)
from .models import ModelGateway
from .prompts import render
from .schemas import LedgerItem, SourceChannel

# --------------------------------------------------------------------------- Wire schemas (model output shapes)


#: Triage reply: a short title, a draft hypothesis, and the extracted claims. ``field``/``status``
#: are deliberately loose strings here — the gateway validates structure, and :func:`triage` checks
#: each token against the IR literals before building a ``Claim`` (a hallucinated token is skipped,
#: not allowed to crash the whole pass).
class TriageClaimWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = ""
    field: str
    text: str
    status: str


class TriageWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    hypothesis: str = ""
    claims: list[TriageClaimWire] = []


#: Dialogue reply: exactly one of ``question`` / ``hypothesis`` is populated depending on the task
#: the code chose; the other stays empty.
class DialogueWire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = ""
    hypothesis: str = ""


# --------------------------------------------------------------------------- Code-owned question policy (design Decision 5 / §6)

#: The fixed question priority. A field is a **gap** when the brief holds no confirmed claim for
#: it; the dialogue walks this order and asks at most one question per field. This is decoupled
#: from ``readiness()`` (which only gates the skip decision), so ``current_process`` and
#: ``scope_out`` stay reachable — a readiness-restricted reading would never surface them.
FIELD_PRIORITY: tuple[FieldName, ...] = (
    "problem",
    "actors",
    "current_process",
    "desired_outcome",
    "scope_in",
    "success_measures",
    "constraints",
    "scope_out",
)

#: What each field must nail down — code-owned guidance handed to the phrasing model (mirrors the
#: R3 ``LENS_FOCUS`` pattern). The model phrases the question; it never chooses the field.
FIELD_FOCUS: dict[str, str] = {
    "problem": "the concrete problem being solved and who feels it",
    "actors": "the people or roles involved and what is at stake for each",
    "current_process": "how the problem is handled today, step by step",
    "desired_outcome": "what success looks like for the stakeholder",
    "scope_in": "what is explicitly included in the first version",
    "success_measures": "how success will be measured",
    "constraints": "limits, requirements or boundaries that cannot change",
    "scope_out": "what is explicitly excluded from this version",
}

_SEVERITY_ORDER: dict[str, int] = {"blocking": 0, "major": 1, "minor": 2}
_FIELD_LITERALS = frozenset(get_args(FieldName))
_STATUS_LITERALS = frozenset(get_args(Status))
_CID_RE = re.compile(CID_PATTERN)


# --------------------------------------------------------------------------- 3.1 triage


async def triage(
    gateway: ModelGateway,
    idea: str,
    *,
    source_turn: int,
    language: str = "en",
) -> IdeaBrief:
    """First triage pass: one model call extracts claims + a draft hypothesis from the stakeholder's
    first message and returns an ``IdeaBrief`` with code-stamped provenance (task 3.1, design §6).

    Provenance (owner D1 / design Decision 4): a claim the stakeholder states explicitly is
    ``confirmed`` / ``proposed_by="user"`` and carries its source turn; an implied claim is
    ``inferred`` / ``proposed_by="model"``. The model never sets provenance — the engine stamps it.
    A hallucinated ``field``/``status`` token is skipped rather than crashing the pass; a degraded
    call yields an empty brief the caller can still carry forward.
    """
    lang = normalize_language(language)
    system, user = render("refiner_triage", idea=idea, language=lang)
    result = await gateway.structured(
        TriageWire, system_prompt=system, user_prompt=user, role="", step="refiner_triage"
    )
    if result.degraded or result.parsed is None:
        return IdeaBrief(title="Idea brief", language=lang, claims=[], hypothesis=None)

    wire = result.parsed
    claims = _claims_from_wire(wire, source_turn)
    title_clip = bound_text(wire.title.strip())
    title = title_clip.text or "Idea brief"
    hypothesis_clip = bound_text(wire.hypothesis.strip())
    hypothesis = hypothesis_clip.text or None
    # Task 2.2: the title's only clip site is this triage pass, and its marks must reach the
    # brief so the persist-time count derives from them (design Decision 1).
    return IdeaBrief(
        title=title,
        language=lang,
        claims=claims,
        hypothesis=hypothesis,
        hypothesis_clipped=hypothesis_clip.clipped,
        hypothesis_original_len=hypothesis_clip.original_len,
        title_clipped=title_clip.clipped,
        title_original_len=title_clip.original_len,
    )


def _resolve_claim_id(model_id: str, index: int, seen: set[str]) -> str:
    """Use the model's id when it is a valid, unused CID; otherwise assign the next free ``c<n>``."""
    if model_id and _CID_RE.match(model_id) and model_id not in seen:
        return model_id
    candidate = index + 1
    while f"c{candidate}" in seen:
        candidate += 1
    return f"c{candidate}"


def _claims_from_wire(wire: TriageWire, source_turn: int) -> list[Claim]:
    """Build claims from a triage wire with code-stamped provenance (owner D1): a confirmed claim
    is user-stated and carries its source turn; an inferred claim is model-proposed with none.
    Hallucinated field/status tokens are skipped rather than crashing the pass; clip marks ride
    the text (harden-idea-refiner Decision 1). Shared by triage and the gate-correction extraction
    (design Decision 3) so both run the normal extraction path.
    """
    claims: list[Claim] = []
    seen_ids: set[str] = set()
    for index, cw in enumerate(wire.claims):
        if cw.field not in _FIELD_LITERALS or cw.status not in _STATUS_LITERALS:
            continue  # hallucinated field/status token: skip it, keep the rest of the pass alive
        claim_id = _resolve_claim_id(cw.id, index, seen_ids)
        seen_ids.add(claim_id)
        proposed_by: Literal["user", "model"] = "user" if cw.status == "confirmed" else "model"
        source_turns = [source_turn] if cw.status == "confirmed" else []
        clip = bound_text(cw.text)  # harden-idea-refiner task 2.1: the mark rides the claim (Decision 1)
        claims.append(
            Claim(
                id=claim_id,
                field=cast(FieldName, cw.field),
                text=clip.text,
                status=cast(Status, cw.status),
                proposed_by=proposed_by,
                source_turns=source_turns,
                text_clipped=clip.clipped,
                original_len=clip.original_len,
            )
        )
    return claims


# --------------------------------------------------------------------------- 3.2 readiness gate + question policy


def gap_fields(brief: IdeaBrief) -> list[FieldName]:
    """Fields with no confirmed claim, in the code-owned §6 priority order (design Decision 5).

    Pure and deterministic: the target field is chosen by code, never by the model (spec R3 "chosen
    by code, not the model"). Decoupled from ``readiness()`` so every priority field is reachable.
    """
    confirmed = {claim.field for claim in brief.claims if claim.status == "confirmed"}
    return [field for field in FIELD_PRIORITY if field not in confirmed]


async def phrase_question(
    gateway: ModelGateway,
    brief: IdeaBrief,
    field: FieldName,
    *,
    language: str = "en",
) -> str:
    """Phrase exactly one open question for the code-chosen ``field`` via ``refiner_dialogue``
    (task 3.2, design Decision 5). The field and its focus are code-owned; the model only phrases.
    Returns the question text, or ``""`` when the call degraded (the caller then falls back).
    """
    lang = normalize_language(language)
    system, user = render(
        "refiner_dialogue",
        task="question",
        field=field,
        field_focus=FIELD_FOCUS.get(field, ""),
        brief=_serialize_brief(brief),
        language=lang,
    )
    result = await gateway.structured(
        DialogueWire, system_prompt=system, user_prompt=user, role="", step="refiner_question"
    )
    if result.degraded or result.parsed is None:
        return ""
    return result.parsed.question.strip()


# --------------------------------------------------------------------------- 3.3 hypothesis gate


def hypothesis_baseline(brief: IdeaBrief) -> dict:
    """Snapshot for the changed-materially predicate: claim id -> status, plus the objection count.
    The caller (``_step_refine``) captures it at triage / after each hypothesis proposal.
    """
    return {"statuses": {claim.id: claim.status for claim in brief.claims}, "objections": len(brief.objections)}


def changed_materially(brief: IdeaBrief, baseline: dict) -> bool:
    """Code predicate for the hypothesis gate (design §6): True when any claim's ``status`` changed
    since ``baseline``, or the objection count grew since the last proposal. The comparison is
    ``>``: an objection resolved away (a shrink) would not trigger re-proposal; objections are
    only appended today, so that path is unreachable (the objection loop is a separate change,
    OQ3). Pure — when it is captured is the caller's decision, not a model judgement.
    """
    base_statuses: dict = baseline.get("statuses", {})
    for claim in brief.claims:
        if base_statuses.get(claim.id) != claim.status:
            return True
    return len(brief.objections) > int(baseline.get("objections", 0))


async def propose_hypothesis(
    gateway: ModelGateway,
    brief: IdeaBrief,
    *,
    language: str = "en",
) -> str:
    """(Re)propose the 2-3 sentence hypothesis via ``refiner_dialogue`` task=hypothesis (design §6).
    Falls back to the brief's current hypothesis when the call degrades.
    """
    lang = normalize_language(language)
    system, user = render(
        "refiner_dialogue",
        task="hypothesis",
        brief=_serialize_brief(brief),
        language=lang,
    )
    result = await gateway.structured(
        DialogueWire, system_prompt=system, user_prompt=user, role="", step="refiner_hypothesis"
    )
    if result.degraded or result.parsed is None:
        return brief.hypothesis or ""
    proposed = result.parsed.hypothesis.strip()
    if not proposed:
        return brief.hypothesis or ""
    clip = bound_text(proposed)
    # Task 2.1/2.2: the gate's proposal is a hypothesis clip site — the mark rides the brief that
    # holds the text, so the persist-time count derives from it (design Decision 1).
    brief.hypothesis_clipped = clip.clipped
    brief.hypothesis_original_len = clip.original_len
    return clip.text or (brief.hypothesis or "")


# --------------------------------------------------------------------------- 3.3 the hypothesis guard (gate correction)


async def extract_gate_claims(
    gateway: ModelGateway,
    correction: str,
    *,
    source_turn: int,
    language: str = "en",
) -> tuple[list[Claim], bool]:
    """Triage-style extraction for a hypothesis-gate correction (design Decision 3, binding owner
    guard): one model call runs the normal extraction path on the correction text, so provenance is
    stamped in code exactly like triage — an extracted confirmed claim carries the gate turn as its
    source turn, an inferred one carries none. Returns ``(claims, degraded)``; a degraded call yields
    no claims and the caller degrades to summary replacement (design Risks), not a crash.
    """
    lang = normalize_language(language)
    system, user = render("refiner_triage", idea=correction, language=lang)
    result = await gateway.structured(
        TriageWire, system_prompt=system, user_prompt=user, role="", step="refiner_gate_extraction"
    )
    if result.degraded or result.parsed is None:
        return [], True
    return _claims_from_wire(result.parsed, source_turn), False


def _fresh_claim_id(brief: IdeaBrief) -> str:
    """The next free ``c<n>`` id for a merged claim (the extraction pass numbers from ``c1``)."""
    candidate = len(brief.claims) + 1
    while f"c{candidate}" in {claim.id for claim in brief.claims}:
        candidate += 1
    return f"c{candidate}"


#: High-confidence content-match threshold for gate addressing (owner C2 ruling, 2026-12-18,
#: option b conservative; ``harden-idea-refiner-verify-addressing``): the ``_booking_near_duplicate``
#: shape — whitespace-collapsed, lower-cased ``difflib.SequenceMatcher`` ratio at or above 0.85.
#: Ambiguity resolves toward re-probing: a paraphrase below the threshold leaves the inferred claim
#: unaddressed and it keeps seeding verify; the threshold is never loosened to catch paraphrases.
GATE_ADDRESS_MATCH_THRESHOLD = 0.85


def _normalize_match_text(text: str) -> str:
    """Whitespace-collapsed, lower-cased text for the gate content match."""
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def texts_match_high_confidence(left: str, right: str) -> bool:
    """True when two claim texts match at high confidence (>= 0.85 normalized ratio).

    Mirrors ``workflow._booking_near_duplicate``: both texts are whitespace-collapsed and
    lower-cased before ``difflib.SequenceMatcher(...).ratio()``. Empty texts never match.
    """
    a = _normalize_match_text(left)
    b = _normalize_match_text(right)
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= GATE_ADDRESS_MATCH_THRESHOLD


def gate_addressed_claims(brief: IdeaBrief) -> list[Claim]:
    """The inferred claims the hypothesis gate addressed: their source turns carry the gate turn."""
    gate_turn = brief.hypothesis_confirmed_turn
    if gate_turn is None:
        return []
    return [claim for claim in brief.claims if claim.status == "inferred" and gate_turn in claim.source_turns]


def merge_gate_claims(brief: IdeaBrief, extracted: Sequence[Claim], *, gate_turn: int) -> None:
    """Merge a gate correction's extracted claims into the brief (design Decision 3).

    Two code-owned effects:

    * every extracted claim is appended under a fresh id — the extraction pass numbers claims from
      ``c1``, which collides with the brief's ids;
    * an existing ``inferred`` claim is *addressed* only when an extracted confirmed claim's text
      matches it at high confidence — the normalized ``difflib.SequenceMatcher`` ratio must reach
      :data:`GATE_ADDRESS_MATCH_THRESHOLD` (0.85), the ``_booking_near_duplicate`` shape (owner C2
      ruling, option b conservative, ``harden-idea-refiner-verify-addressing``). Addressing stamps
      the gate turn onto the claim's source turns, and the handoff's verify channel then excludes
      it — gate-grounded content is never re-probed. An inferred claim below the threshold (a
      paraphrase, or a same-field sibling the correction never touched) stays unaddressed and keeps
      seeding verify: ambiguity resolves toward re-probing.

    The extracted claims' statuses are never touched: confirming changes no claim status, and an
    addressed inferred claim keeps its inferred status (the marker is the stamp, not a promotion).
    """
    grounded_texts = [claim.text for claim in extracted if claim.status == "confirmed"]
    for claim in brief.claims:
        if (
            claim.status == "inferred"
            and gate_turn not in claim.source_turns
            and any(texts_match_high_confidence(claim.text, text) for text in grounded_texts)
        ):
            claim.source_turns.append(gate_turn)
    for claim in extracted:
        brief.claims.append(claim.model_copy(update={"id": _fresh_claim_id(brief)}))


# --------------------------------------------------------------------------- 3.4 objection loop


async def run_objection_round(
    brief: IdeaBrief,
    gateway: ModelGateway,
    *,
    lenses: Sequence[Lens] = DEFAULT_LENSES,
    surface_top_n: int = DEFAULT_SURFACE_TOP_N,
) -> RefinerCriticsResult:
    """One round of the objection loop (task 3.4, design Decision 7): run R3's critics — sequential
    per owner D3 — and return the surfaced/remainder split. The passed brief is mutated (accepted
    objections appended) per the R3 contract. Critics are **not** re-run: this is a single round.
    """
    return await run_critics(brief, gateway, lenses=lenses, surface_top_n=surface_top_n)


# --------------------------------------------------------------------------- 3.5 handoff


def build_handoff_block(brief: IdeaBrief) -> dict:
    """Build the interviewer handoff block (task 3.5, design Decision 8 / §8).

    Three sections, mapped by ``_step_refine`` onto writable ``SessionState`` channels:

    - **given** — confirmed claims that were not clipped. These mint FACT/CONSTRAINT/RISK/ASSUMPTION
      ledger rows via :func:`map_brief_to_rows` and ride ``known_facts_lines`` as settled ground.
      A clipped confirmed claim never mints; it joins the verify list instead (option B, owner
      ruling 2026-12-18).
    - **verify** — inferred claims and assumption-field claims that are not confirmed, plus
      clipped confirmed claims (option B), minus the
      inferred claims the hypothesis gate addressed (design Decision 3: their source turns carry
      the gate turn, so gate-grounded content is never re-probed). These are
      seeded into the interview's **subject channel** as verification probes and deliberately do
      **not** ride ``known_facts`` (owner D1 forbids minting inferred rows; D5.4 forbids leaking
      them into ``state.plan.known_facts``).
    - **agenda** — unknown required fields (``readiness()`` gaps) plus the brief's objections
      (highest severity first). The IR carries no resolution flag, so every objection that survives
      the loop seeds the interview (design Decision 7); ``remainder`` from the critics round feeds
      here too.

    "Decisions already made" (rejected alternatives) is **dropped for R4**: nothing populates
    ``brief.alternatives`` (design Decision 8).
    """
    given = [claim for claim in brief.claims if claim.status == "confirmed" and not claim.text_clipped]
    gate_turn = brief.hypothesis_confirmed_turn
    verify = [
        claim
        for claim in brief.claims
        if (
            # Option B (owner ruling 2026-12-18): a clipped confirmed claim does not mint a ledger
            # row — it joins the verify subjects instead.
            (claim.status == "confirmed" and claim.text_clipped)
            or (
                claim.status != "confirmed"
                and (claim.status == "inferred" or claim.field == "assumptions")
                # Design Decision 3 (harden-idea-refiner): an inferred claim the gate turn
                # addressed — its source turns carry the gate turn — is gate-grounded content
                # and is never re-probed. Unaddressed inferred claims still seed verify.
                and not (claim.status == "inferred" and gate_turn is not None and gate_turn in claim.source_turns)
            )
        )
    ]
    agenda_objections = sorted(brief.objections, key=lambda objection: _SEVERITY_ORDER.get(objection.severity, 99))
    return {
        "given": given,
        "verify": verify,
        "agenda_fields": list(readiness(brief)["missing"]),
        "agenda_objections": agenda_objections,
    }


def mint_handoff_rows(brief: IdeaBrief, *, source_channel: SourceChannel = "human") -> list[LedgerItem]:
    """Mint booking-ready ledger-row drafts from the confirmed brief (task 3.5, owner D1).

    Only confirmed, unclipped claims mint (problem/actors/current_process -> fact, constraints ->
    constraint, risks -> risk, assumptions -> assumption); inferred/unknown never mint, and a
    clipped confirmed claim routes to the verify list instead (option B, owner ruling 2026-12-18);
    unknown required fields mint one OPEN- draft each (``map_brief_to_rows``). Ids stay empty —
    issuance is the session register's job at booking (design Decision 8). ``source_channel`` is
    stamped here.
    """
    return map_brief_to_rows(brief, source_channel=source_channel)


def _clip_mark(clipped: bool, original_len: int | None) -> str:
    """The visible clip mark rendered OUTSIDE the bounded text (owner Q5, design Decision 1).

    An in-text marker was rejected: it would consume the cap budget and pollute ledger row
    bodies, so the mark sits beside the text in the rendered document and nowhere in the IR.
    """
    if not clipped or original_len is None:
        return ""
    return f" *(clipped from {original_len} chars)*"


def clipped_count(brief: IdeaBrief) -> int:
    """Number of clipped texts in the brief — claims + hypothesis + title — derived at render
    time from the clip marks (harden-idea-refiner task 2.4, design Decision 1). The marks are
    the single machine-readable source; ``idea_brief.json`` stays strictly wire and carries no
    counter key."""
    return (
        sum(1 for claim in brief.claims if claim.text_clipped)
        + int(brief.hypothesis_clipped)
        + int(brief.title_clipped)
    )


def render_brief_markdown(brief: IdeaBrief) -> str:
    """Human-readable ``idea_brief.md`` rendering of the brief (title, hypothesis, claims, objections).

    Clip marks render visibly beside the clipped text, outside it (task 2.5), and the derived
    clip count lands as a metric line (task 2.4)."""
    lines = [f"# {brief.title}{_clip_mark(brief.title_clipped, brief.title_original_len)}", ""]
    if brief.hypothesis:
        lines += [
            f"**Hypothesis:** {brief.hypothesis}{_clip_mark(brief.hypothesis_clipped, brief.hypothesis_original_len)}",
            "",
        ]
    lines += ["## Claims", ""]
    for claim in brief.claims:
        mark = _clip_mark(claim.text_clipped, claim.original_len)
        lines.append(f"- [{claim.id}] ({claim.field}, {claim.status}) {claim.text}{mark}")
    if brief.objections:
        lines += ["", "## Objections", ""]
        for objection in brief.objections:
            lines.append(f"- ({objection.lens}, {objection.severity}) {objection.objection}")
    lines += ["", "## Metrics", "", f"- clipped_count: {clipped_count(brief)}"]
    return "\n".join(lines) + "\n"


def persist_brief(brief: IdeaBrief, output_dir: Path) -> tuple[Path, Path]:
    """Persist ``idea_brief.json`` + ``idea_brief.md`` beside the session outputs (task 3.5, design
    Decision 8a). Returns the two written paths. The JSON is the list-with-id wire schema, so a
    resumed session can reload the brief without re-running triage.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "idea_brief.json"
    md_path = output_dir / "idea_brief.md"
    json_path.write_text(brief_to_wire(brief).model_dump_json(indent=2), encoding="utf-8")
    md_path.write_text(render_brief_markdown(brief), encoding="utf-8")
    return json_path, md_path
