"""Idea-refiner critics: fresh-context business lenses challenge a draft IdeaBrief.

One model call per lens (need, value, scope, constraints, adoption by default; ideal_outcome only
when explicitly included), each seeing **only** the brief's claims and hypothesis — never the
dialogue. Flattery is filtered by a deterministic per-language lint; survivors are merged, ranked by
severity and then lens diversity, and the top few are surfaced while the rest stay in the brief.
Calls are sequential (owner D3) and carry per-lens telemetry for the RS2 measurement. The engine is
unused by the product workflow until R4 wires it (change add-idea-refiner-critics).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from .i18n import normalize_language
from .idea_brief import IdeaBrief, Lens, Objection, ObjectionWire
from .models import ModelGateway
from .prompts import render

# --------------------------------------------------------------------------- Lens taxonomy (task 1.1)

#: The question each lens presses, keyed by the closed ``Lens`` enumeration (source-design §7,
#: reproduced in design.md Decision 2). A closed enumerated set: exhaustive over the six literals,
#: pinned by task 1.1, covered by the §14.6 BA review before any flip.
LENS_FOCUS: dict[Lens, str] = {
    "need": "Does this need new software at all? Could a process change, existing tool or manual step solve most of it?",
    "value": "What changes for whom, and how will anyone know it worked? Is the effort proportionate?",
    "scope": "What is the smallest useful first version? What is unstated or unbounded?",
    "constraints": "Which rules, systems, data, budget or deadline limits are missing or conflicting?",
    "adoption": "Who must change how they work? Who owns it after go-live?",
    "ideal_outcome": "What trade-off is being accepted as unavoidable? What would the ideal result look like without it?",
}

#: The default lens set. ``ideal_outcome`` is critiqued only when explicitly included (spec req 1).
DEFAULT_LENSES: tuple[Lens, ...] = ("need", "value", "scope", "constraints", "adoption")

# --------------------------------------------------------------------------- Tunables (design Open Questions)
# All four are parameters pinned in tests, not spec changes (design.md Open Questions).

#: Decision 3: the cap is enforced code-side after parse (truncate, not reject — spec.md:37-40).
MAX_OBJECTIONS_PER_LENS = 3
#: Decision 5: surface the top N (the spec pins "the top two to three"; default 3).
DEFAULT_SURFACE_TOP_N = 3
#: Decision 4: how many times a flagged lens is re-run before a persistently-flagged objection is
#: surfaced with a warning instead of dropped or looped.
REGENERATION_RETRY_CAP = 2
#: Decision 5: the case-folded token-overlap ratio at/above which two objections count as duplicates.
DEDUP_SIMILARITY_THRESHOLD = 0.6

# --------------------------------------------------------------------------- Banned-word lint (tasks 3.1, 3.2)

#: English list — source-design §7 (illustrative there: "for example"); open to the §14.6 BA review.
BANNED_WORDS_EN: tuple[str, ...] = (
    "brilliant",
    "great",
    "smart",
    "perfect",
    "excellent",
    "spot-on",
    "seamless",
    "robust",
    "effortlessly",
    "obviously",
)

#: Spanish list — **proposed in this change** (source-design §7 / §12 risk 8 deferred it to "when
#: Spanish support lands," and Spanish has landed). Marked as a proposal pending the §14.6 BA review
#: (design Decision 4; owner R3-14 default (a)).
BANNED_WORDS_ES: tuple[str, ...] = (
    "brillante",
    "genial",
    "inteligente",
    "perfecto",
    "excelente",
    "clavado",
    "impecable",
    "robusto",
    "sin esfuerzo",
    "obviamente",
)

_SEVERITY_ORDER = {"blocking": 0, "major": 1, "minor": 2}


# --------------------------------------------------------------------------- Wire schema + records (task 2.1)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CritiqueWire(_StrictModel):
    """One lens call's output: a list of the IR's ``ObjectionWire``.

    The three-Objection cap is **not** enforced here (``ObjectionWire`` has no length cap,
    ``idea_brief.py:96-102``); the engine truncates code-side after parse (Decision 3, spec
    "Output is capped at three objections per lens" — truncation, not rejection).
    """

    objections: list[ObjectionWire] = Field(default_factory=list)


class LensTelemetry(BaseModel):
    """Per-lens measurement for RS2 (Decision 6): identity + cost + failure state.

    ``tokens_in``/``tokens_out`` are derived from before/after ``gateway.usage`` delta snapshots
    around each sequential call (``StructuredResult`` carries no token fields, ``models.py:67-75``).
    They aggregate across a lens's regeneration re-runs. Per-lens attribution is safe **only because
    D3 keeps the calls sequential**; any future concurrency change must revisit this mechanism.
    """

    lens: Lens
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    method: str = ""
    attempts: int = 0
    degraded: bool = False
    #: Decision 4: how many times this lens was re-run because the lint kept flagging it.
    regenerations: int = 0
    #: Decision 4: True when the lens was still flagged at the retry cap; the objection is surfaced
    #: with this warning rather than dropped silently.
    flagged_warning: bool = False


class RefinerCriticsResult(BaseModel):
    """What :func:`run_critics` returns (Decision 5 output contract).

    ``surfaced`` and ``remainder`` partition the accepted Objections; all of them are also appended
    to ``brief.objections`` so the IR's lint backstop runs over the full set. Presentation of the
    remainder is left to R4. No IR field or ledger mechanism is added.
    """

    surfaced: list[Objection] = Field(default_factory=list)
    remainder: list[Objection] = Field(default_factory=list)
    telemetry: list[LensTelemetry] = Field(default_factory=list)


# --------------------------------------------------------------------------- Brief serialisation (Decision 2)


def _serialize_brief(brief: IdeaBrief) -> str:
    """Render the brief as the claim fields a lens needs (id, field, text, status) + the hypothesis.

    Never dialogue turns: ``IdeaBrief`` carries no transcript, and only these fields reach the prompt
    (spec req 1: the call sees the brief, not the dialogue).
    """
    lines: list[str] = [f"Title: {brief.title}"]
    lines.append(f"Hypothesis: {brief.hypothesis}" if brief.hypothesis else "Hypothesis: (none)")
    lines.append("Claims:")
    if brief.claims:
        for claim in brief.claims:
            lines.append(f"- [{claim.id}] ({claim.field}, {claim.status}): {claim.text}")
    else:
        lines.append("- (none)")
    return "\n".join(lines)


# --------------------------------------------------------------------------- Banned-word matching (Decision 4)


def _banned_terms(language: str) -> tuple[str, ...]:
    return BANNED_WORDS_ES if language == "es" else BANNED_WORDS_EN


def _objection_text(objection: Objection) -> str:
    """The Objection's text fields, joined: the three the lint scans (Decision 4)."""
    return " ".join([objection.objection, objection.counter_argument, objection.question_for_user])


def _banned_hits(text: str, language: str) -> list[str]:
    """Case-insensitive whole-word hits of the per-language banned list in ``text``.

    Whole-word boundaries stop substring false positives ("inteligente" does not match
    "inteligentemente"); ``re.IGNORECASE`` plus Python's Unicode word boundaries handle Spanish
    accented forms and case ("Excelente" matches "excelente").
    """
    hits: list[str] = []
    for term in _banned_terms(language):
        if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
            hits.append(term)
    return hits


def _flagged_terms(objections: list[Objection], language: str) -> list[str]:
    """Distinct banned terms found across ``objections``, in first-seen order."""
    terms: list[str] = []
    for objection in objections:
        for term in _banned_hits(_objection_text(objection), language):
            if term not in terms:
                terms.append(term)
    return terms


def _avoid_instruction(terms: list[str]) -> str:
    """The code-side instruction a regeneration re-run appends (Decision 4: "append an instruction
    to avoid the flagged words"). Appended to the rendered system prompt, not a template variable —
    the template stays at its four pinned variables.
    """
    quoted = ", ".join(f"'{term}'" for term in terms)
    return f"Avoid using these words in your objections: {quoted}. Rephrase without them."


# --------------------------------------------------------------------------- Merge / rank / surface (Decision 5)


def _tokens(objection: Objection) -> set[str]:
    return set(re.findall(r"\w+", _objection_text(objection).casefold()))


def _token_overlap(a: Objection, b: Objection) -> float:
    """Case-folded Dice coefficient over the objection text tokens (Decision 5 secondary signal)."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return 2 * len(ta & tb) / (len(ta) + len(tb))


def _is_duplicate(a: Objection, b: Objection, threshold: float) -> bool:
    """Overlapping claim ids (primary signal) OR wording similarity at/over the threshold (secondary)."""
    if set(a.claim_ids) & set(b.claim_ids):
        return True
    return _token_overlap(a, b) >= threshold


def _dedup(objections: list[Objection], threshold: float) -> list[Objection]:
    """Group duplicates, keep the highest-severity representative of each group (Decision 5).

    Greedy single pass: an objection joins the first group it duplicates any member of; the group's
    representative is its highest-severity member (stable among equals). Merged-away copies are
    collapsed into their highest-severity representative (their fields are NOT merged into it; the
    non-representative members are subsumed) — the spec requires duplicates "merged into one before
    ranking," not silently dropped.
    """
    groups: list[list[Objection]] = []
    for objection in objections:
        placed = False
        for group in groups:
            if any(_is_duplicate(objection, member, threshold) for member in group):
                group.append(objection)
                placed = True
                break
        if not placed:
            groups.append([objection])
    return [min(group, key=lambda o: _SEVERITY_ORDER[o.severity]) for group in groups]


def _rank(objections: list[Objection], lens_order: dict[Lens, int]) -> list[Objection]:
    """Rank by severity, then lens diversity: greedy round-robin across lenses (Decision 5).

    Each pick takes the highest-severity remaining Objection from the lens with the fewest surfaced
    so far; ties break by the lens's position in the configured lens set (deterministic).
    """
    by_lens: dict[Lens, list[Objection]] = {}
    for objection in objections:
        by_lens.setdefault(objection.lens, []).append(objection)
    for bucket in by_lens.values():
        bucket.sort(key=lambda o: _SEVERITY_ORDER[o.severity])
    surfaced_counts: dict[Lens, int] = dict.fromkeys(by_lens, 0)
    remaining = {lens: list(bucket) for lens, bucket in by_lens.items()}
    ranked: list[Objection] = []
    while any(remaining[lens] for lens in remaining):
        active = [lens for lens in remaining if remaining[lens]]
        target = min(active, key=lambda lens: (surfaced_counts[lens], lens_order.get(lens, 1_000)))
        ranked.append(remaining[target].pop(0))
        surfaced_counts[target] += 1
    return ranked


def _surface(ranked: list[Objection], top_n: int) -> tuple[list[Objection], list[Objection]]:
    return ranked[:top_n], ranked[top_n:]


# --------------------------------------------------------------------------- Per-lens execution (Decisions 3, 4, 6)


async def _run_lens(
    lens: Lens,
    brief: IdeaBrief,
    gateway: ModelGateway,
    language: str,
    serialized_brief: str,
    retry_cap: int,
) -> tuple[list[Objection], LensTelemetry]:
    """Run one lens: call, validate citations, cap, lint, and regenerate while flagged.

    Failure semantics (Decision 6): a degraded or unparsed lens contributes zero Objections, is
    recorded ``degraded=True``, and does not abort the remaining lenses.
    """
    focus = LENS_FOCUS[lens]
    avoid = ""
    latency = tokens_in = tokens_out = attempts = 0
    regenerations = 0
    degraded = False
    method = ""
    flagged_warning = False
    objections: list[Objection] = []
    known_ids = {claim.id for claim in brief.claims}

    while True:
        system, user = render("refiner_critics", lens=lens, lens_focus=focus, language=language, brief=serialized_brief)
        if avoid:
            system = f"{system}\n\n{avoid}"
        # Decision 6 telemetry: delta-snapshot the aggregate usage around each sequential call.
        before = dict(gateway.usage)
        result = await gateway.structured(
            CritiqueWire,
            system_prompt=system,
            user_prompt=user,
            role="",
            step=f"refiner_{lens}",
        )
        after = dict(gateway.usage)
        latency += result.latency_ms
        tokens_in += int(after.get("tokens_in", 0) - before.get("tokens_in", 0))
        tokens_out += int(after.get("tokens_out", 0) - before.get("tokens_out", 0))
        attempts += result.attempts
        method = result.method
        if result.degraded or result.parsed is None:
            degraded = True
            objections = []
            break
        capped = result.parsed.objections[:MAX_OBJECTIONS_PER_LENS]
        validated: list[Objection] = []
        for wire_objection in capped:
            # Decision 3 / spec: a citation of a claim id absent from the brief is rejected and must
            # not enter the brief. The lens identity is code-owned (Decision 8), so the engine — not
            # the model — attributes the Objection to the lens that ran.
            if not set(wire_objection.claim_ids) <= known_ids:
                continue
            validated.append(
                Objection(
                    lens=lens,
                    claim_ids=list(wire_objection.claim_ids),
                    objection=wire_objection.objection,
                    counter_argument=wire_objection.counter_argument,
                    question_for_user=wire_objection.question_for_user,
                    severity=wire_objection.severity,
                )
            )
        objections = validated
        terms = _flagged_terms(objections, language)
        if not terms:
            break
        if regenerations >= retry_cap:
            flagged_warning = True
            break
        regenerations += 1
        avoid = _avoid_instruction(terms)

    telemetry = LensTelemetry(
        lens=lens,
        latency_ms=latency,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        method=method,
        attempts=attempts,
        degraded=degraded,
        regenerations=regenerations,
        flagged_warning=flagged_warning,
    )
    return objections, telemetry


# --------------------------------------------------------------------------- Public entry point


async def run_critics(
    brief: IdeaBrief,
    gateway: ModelGateway,
    *,
    lenses: Sequence[Lens] = DEFAULT_LENSES,
    surface_top_n: int = DEFAULT_SURFACE_TOP_N,
    regeneration_retry_cap: int = REGENERATION_RETRY_CAP,
    similarity_threshold: float = DEDUP_SIMILARITY_THRESHOLD,
) -> RefinerCriticsResult:
    """Critique ``brief`` through the configured lenses and return the surfaced/remainder split.

    Sequential (owner D3): lenses run one at a time, never in parallel. Every accepted Objection is
    appended to ``brief.objections`` (Decision 5 output contract — the passed brief is mutated so the
    IR's lint backstop covers the full set); the surfaced and remainder lists are returned for the
    caller (R4) to present. ``ideal_outcome`` runs only when it appears in ``lenses``.
    """
    # Normalize once so the banned-list lint and the template's render branch agree: IdeaBrief.language
    # is a bare str, so a non-canonical Spanish tag ("es-MX", "ES", "spanish") must still route the es
    # list (the render path normalises via _LanguageContract; the lint must not compare the raw value).
    language = normalize_language(brief.language)
    serialized = _serialize_brief(brief)
    lens_order = {lens: index for index, lens in enumerate(lenses)}
    all_objections: list[Objection] = []
    telemetry: list[LensTelemetry] = []
    for lens in lenses:  # sequential, never parallel (owner D3)
        objections, tele = await _run_lens(lens, brief, gateway, language, serialized, regeneration_retry_cap)
        all_objections.extend(objections)
        telemetry.append(tele)
    merged = _dedup(all_objections, similarity_threshold)
    ranked = _rank(merged, lens_order)
    surfaced, remainder = _surface(ranked, surface_top_n)
    brief.objections.extend(merged)  # Decision 5: all accepted stay in the brief (lint backstop)
    return RefinerCriticsResult(surfaced=surfaced, remainder=remainder, telemetry=telemetry)
