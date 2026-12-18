"""Domain + LLM-output schemas.

Two families live here:

* **LLM output schemas** (``PlanResult``, ``QuestionDraft``, …) — deliberately shallow with rich
  field descriptions, because those descriptions *are* the prompt for local models.
* **Session state** (``SubjectState``, ``LedgerItem``, ``SessionState``) — authoritative business
  state. The workflow engine reads/writes these; models never hold state themselves.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from difflib import SequenceMatcher
from enum import Enum, StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from .i18n import (
    CLEAN_MARKDOWN_PREAMBLES,
    NFR_CATEGORY_ES,
    OPEN_GAP_MARKERS,
    STOPWORDS_ES,
    Language,
    fold_accents,
    normalize_language,
    unicode_words,
)


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _match_language_alias(text: str, aliases: dict[str, str], *, min_containment: int = 4) -> str | None:
    """Spanish/alias coercion shared by every lenient validator: exact folded match first, then
    longest-alias-first word-boundary containment (design D5: "exact-alias-before-longest-first").

    Word boundaries treat ``_`` as a word character, so the negation arm ``no_funcional`` never
    matches inside a bare ``funcional`` candidate and ``debe`` never matches inside ``deberia`` —
    the negation-before-affirmative ordering falls out of the boundary check, not of table order.
    Aliases are keyed by their folded form; ``min_containment`` keeps single short words
    ("base", "no") out of the containment pass so they only match exactly.
    """
    folded = fold_accents(" ".join(str(text or "").split()).lower())
    if not folded:
        return None
    if folded in aliases:
        return aliases[folded]
    for alias in sorted(aliases, key=len, reverse=True):
        if len(alias) < min_containment:
            continue
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", folded):
            return aliases[alias]
    return None


#: Spanish alias table for :func:`coerce_enum`, keyed by enum class. Populated right after the
#: enum definitions below — the classes do not exist yet at this point in the module, but the
#: lookup happens at call time, long after import finished.
_ENUM_ALIASES: dict[type[Enum], dict[str, str]] = {}


def coerce_enum(value: Any, enum_cls: type[Enum], default: Any) -> Any:
    """Local models emit ``'Non-Functional'`` / ``'non functional'`` / ``'MUST'`` — and in a Spanish
    session ``'No funcional'`` / ``'Debe tener'`` / ``'No tendrá'``.

    Normalise instead of failing the whole step; a wrong-but-valid enum is far cheaper than a retry.
    Order: exact canonical value, then exact Spanish alias, then longest-alias-first word-boundary
    containment (so ``no_funcional`` resolves before the bare ``funcional`` arm ever sees it), then
    the legacy English containment pass, then the default.
    """
    if isinstance(value, enum_cls):
        return value
    if isinstance(value, str):
        candidate = fold_accents(value.strip().lower()).replace("-", "_").replace(" ", "_")
        for item in enum_cls:
            if item.value == candidate:
                return item
        alias = _match_language_alias(candidate, _ENUM_ALIASES.get(enum_cls, {}))
        if alias is not None:
            try:
                return enum_cls(alias)
            except ValueError:  # pragma: no cover — the table below is pinned by a unit test
                pass
        for item in enum_cls:
            if item.value.replace("_", " ") in candidate or candidate in item.value:
                return item
    return default


def _normalise(text: str) -> str:
    """Matching key for near-duplicate checks: accent-folded, lowercased, punctuation-to-space.

    Folding first keeps accented Spanish words whole ("integración" -> one token "integracion");
    the old ASCII-only regex split them at every diacritic ("integraci n") and broke dedup.
    """
    return re.sub(r"[^a-z0-9 ]+", " ", fold_accents((text or "").lower())).strip()


def one_of(value: Any, allowed: tuple[str, ...], default: str, aliases: dict[str, str] | None = None) -> str:
    """Map a free-form model string onto a small set of literals.

    ``aliases`` (folded key -> literal) is consulted between the exact pass and the containment
    pass: exact alias first, then longest-first word-boundary containment (:func:`_match_language_alias`).
    """
    text = str(value or "").strip().lower()
    if not text:
        return default
    for option in allowed:
        if text == option:
            return option
    if aliases:
        alias = _match_language_alias(text, aliases)
        if alias is not None and alias in allowed:
            return alias
    for option in allowed:
        if option in text or text in option:
            return option
    return default


def match_canonical(value: Any, options: tuple[str, ...], default: str, aliases: dict[str, str] | None = None) -> str:
    """Map a model string onto a canonical option, ignoring case, spaces, hyphens and underscores.

    ``'High'`` -> ``'high'``, ``'sequence diagram'`` -> ``'sequenceDiagram'``. Unlike :func:`one_of` the canonical
    spelling (camelCase included) is returned. An option matches when its normalised form is contained in the
    model's string, so ``'Sequence Diagram (UML)'`` also resolves. Input and option keys are accent-folded
    first, so ``'Decisión'`` and ``'decisión'`` produce the same key. ``aliases`` (folded key -> option) is
    consulted between the exact pass and the containment pass.
    """
    key = re.sub(r"[^a-z]", "", fold_accents(str(value or "").lower()))
    if not key:
        return default
    keyed = {re.sub(r"[^a-z]", "", fold_accents(option.lower())): option for option in options}
    if key in keyed:
        return keyed[key]
    if aliases:
        alias = _match_language_alias(key, aliases)
        if alias is not None and alias in options:
            return alias
    for norm, option in keyed.items():
        if norm and norm in key:
            return option
    return default


#: Two ledger entries are duplicates only when both the character ratio and the word overlap clear this bar.
#: The ratio alone is not enough: "The system shall provide invoice export" and "...claim export" score 0.87.
NEAR_DUPLICATE_RATIO = 0.85


def _row_category(category: RequirementCategory | None) -> str:
    """One comparable spelling of a row's category.

    Uncategorised rows (a note recorded from chat has no category yet) compare equal to each other, so a stakeholder
    restating a requirement in conversation refines the existing row instead of adding a second one.
    """
    return category.value if category is not None else ""


def _is_near_duplicate(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    # A re-stated requirement whose text contains the existing one verbatim is a duplicate no matter how
    # much extra prose the model added, so containment is checked before the ratio.
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 20 and shorter in longer:
        return True
    if SequenceMatcher(None, a, b, autojunk=False).ratio() < NEAR_DUPLICATE_RATIO:
        return False
    words_a, words_b = set(a.split()), set(b.split())
    union = words_a | words_b
    return bool(union) and len(words_a & words_b) / len(union) >= NEAR_DUPLICATE_RATIO


#: Question boilerplate: words that carry no subject matter, so a paraphrase shares them with every
#: other question and inflates any overlap measure.
QUESTION_STOPWORDS = frozenset(
    {
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "for",
        "to",
        "in",
        "on",
        "at",
        "by",
        "as",
        "is",
        "are",
        "been",
        "its",
        "this",
        "that",
        "these",
        "those",
        "with",
        "without",
        "from",
        "into",
        "about",
        "also",
        "only",
        "more",
        "than",
        "any",
        "all",
        "our",
        "their",
        "there",
        "you",
        "your",
        "they",
        "them",
        "not",
        "yes",
        "will",
        "would",
        "should",
        "could",
        "does",
        "did",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "how",
        "when",
        "where",
        "because",
        "while",
        "during",
        "after",
        "before",
        "over",
        "under",
        "between",
        "within",
        "needs",
        "need",
        "want",
        "asked",
        "please",
        "mean",
        "have",
        "then",
    }
)


def _question_terms(text: str) -> set[str]:
    """Subject-matter words of a question, ignoring boilerplate and short tokens.

    Plurals are folded (`targets` == `target`) and thousands separators are removed (`1,200` == `1200`)
    so a rephrased question does not look like a different one just because of inflection. Words are
    accent-folded and read as Unicode tokens, so accented Spanish survives matching ("integración"
    stays one word); the Spanish stopword table keeps Spanish function words out of the comparison.
    """
    normalised = re.sub(r"(\d)[,.](\d{3})", r"\1\2", fold_accents((text or "").lower()))
    terms: set[str] = set()
    for word in unicode_words(normalised):
        word = fold_accents(word)
        if len(word) < 3 or word in QUESTION_STOPWORDS or word in STOPWORDS_ES:
            continue
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
            terms.add(word)
            # Spanish consonant-ending plurals add "es" ("integración" -> "integraciones"); the
            # s-stem of such a plural still ends in "e", so also record the es-stem — that is the
            # form the singular folds to, and matching on it is what lets an accented-shifting
            # plural meet its singular (design D5).
            if word.endswith("e"):
                terms.add(word[:-1])
        else:
            terms.add(word)
    return terms


def _term_weights(texts: Iterable[str]) -> dict[str, float] | None:
    """Inverse document frequency for the questions asked so far in one session.

    In a claims project the words "claim", "portal" and "payment" appear in nearly every
    question, so plain word overlap calls "which roles get portal access" and "does the portal
    replace email for claim submission" duplicates — they share the domain nouns and nothing
    else. Down-weighting terms by how often they already appear removes that noise, and the
    weighting is self-calibrating: it comes from the session, not from a hand-written list.
    """
    texts = [t for t in texts if t]
    if len(texts) < 4:
        return None
    document_frequency: Counter[str] = Counter()
    for text in texts:
        for term in _question_terms(text):
            document_frequency[term] += 1
    total = len(texts)
    return {term: 1.0 - count / total for term, count in document_frequency.items()}


def _similarity(a: str, b: str, weights: dict[str, float] | None) -> tuple[float, float]:
    """(weighted containment, weighted novelty) between two questions. (0, 1) if either is empty.

    Containment is how much of the *shorter* question's informative vocabulary the longer one
    already covers - a re-ask covers nearly all of it, a follow-up covers some. Novelty is the
    mirror image: how much each question adds that the other lacks.
    """
    terms_a, terms_b = _question_terms(a), _question_terms(b)
    if not terms_a or not terms_b:
        return 0.0, 1.0
    weight = (weights or {}).get
    shared = sum(max(0.05, weight(term, 1.0)) for term in terms_a & terms_b)
    total_a = sum(max(0.05, weight(term, 1.0)) for term in terms_a)
    total_b = sum(max(0.05, weight(term, 1.0)) for term in terms_b)
    containment = shared / min(total_a, total_b)
    novelty = min((total_a - shared) / total_a, (total_b - shared) / total_b)
    return containment, novelty


#: Tuned against 3,206 question pairs from 16 real interviews (scratch_e2e/dedup_eval.py).
#: Genuine re-asks score containment 0.60-0.92; genuinely different questions that merely share
#: domain vocabulary score containment 0.04-0.57. Containment is the primary signal because
#: Jaccard is inflated by "claim", "portal" and "payment", which recur in every question of a
#: claims project and carry no discriminating information.
QUESTION_DUPLICATE_CONTAINMENT = 0.60
QUESTION_DUPLICATE_NOVELTY = 0.40
QUESTION_DUPLICATE_RATIO = 0.45
#: Without a session corpus there is no way to tell a meaningful "claim" from background "claim",
#: so the unweighted fallback needs a much higher bar: only near-verbatim repeats survive it.
#: The engine always supplies the corpus; this is the conservative default.
QUESTION_DUPLICATE_CONTAINMENT_UNWEIGHTED = 0.80
QUESTION_DUPLICATE_NOVELTY_UNWEIGHTED = 0.30
QUESTION_DUPLICATE_MIN_OVERLAP = 4
#: Near-identical wording needs no second opinion.
QUESTION_DUPLICATE_EXACT_RATIO = 0.85
#: A short question re-asked at length scores a low character ratio even when every one of its
#: informative words reappears. When containment is near-total and novelty is negligible the ratio
#: floor is measuring the length difference, not a different question, so it is skipped.
QUESTION_DUPLICATE_SUBSET_CONTAINMENT = 0.70
QUESTION_DUPLICATE_SUBSET_NOVELTY = 0.30

_NFR_ES_BY_EN: dict[str, str] = dict(NFR_CATEGORY_ES)

#: Folded name (English *and* Spanish display form) -> folded canonical English title. Two names in
#: one group are the same NFR category, so an English question about "Availability" and a Spanish
#: question about "Disponibilidad" name the same entry, not disjoint ones (resolution C5).
_NFR_CANONICAL: dict[str, str] = {}
for _en_title, _es_title in NFR_CATEGORY_ES.items():
    _canonical = fold_accents(_en_title.lower())
    _NFR_CANONICAL[_canonical] = _canonical
    _NFR_CANONICAL[fold_accents(_es_title.lower())] = _canonical


def _canonical_subject_key(subject: str) -> str:
    """The canonical identity of a checklist subject: its folded English title when the subject
    (in either language) names a known NFR category, else its own folded form."""
    folded = fold_accents(subject.lower())
    return _NFR_CANONICAL.get(folded, folded)


def _subject_named(subject: str, folded_text: str) -> bool:
    """True when the subject — or its other-language alias — is word-named inside the question.

    ``folded_text`` is the already accent-folded question. Word-boundary matching keeps
    "Disponibilidad" from matching inside "indisponibilidad" and vice versa.
    """
    names = [subject]
    es_name = _NFR_ES_BY_EN.get(subject)
    if es_name:
        names.append(es_name)
    for name in names:
        folded_name = fold_accents(name.lower())
        if re.search(rf"(?<!\w){re.escape(folded_name)}(?!\w)", folded_text):
            return True
    return False


def question_is_duplicate(
    a: str, b: str, corpus: Iterable[str] | None = None, *, distinct_subjects: Iterable[str] | None = None
) -> bool:
    """True when two questions ask the same thing in different words.

    Three signals, all cheap and deterministic:
      * IDF-weighted containment — how much of the shorter question's *informative* vocabulary the
        longer one already covers, with words that recur across the session discounted.
      * Novelty — how much each question adds that the other lacks. A re-ask adds almost nothing;
        a legitimate follow-up does.
      * Character ratio — catches verbatim repeats that word-splitting would miss.

    A local model asked, as Q1 and Q2 of a real run:
        Q1: Will the portal replace email for claim submission and tracking only, or also
            replace manual review and payment steps?
        Q2: For scope, does the portal replace email for submission/tracking only, or also
            replace manual review and payment execution?
    The "do not repeat" instruction in the prompt did not prevent it; this guard does.

    `corpus` is the list of questions already in the session. Without it the weighting collapses
    to raw word counts and the thresholds tighten, so the guard errs toward letting a question
    through rather than suppressing it.

    `distinct_subjects` is the checklist-shaped-question exemption. A generated coverage question differs from its
    siblings by exactly one noun, and that noun is the entire ask: measured, a batch of ten category questions over
    ten untouched categories kept **one**, because "What has to hold for Availability in this system…" and "What has
    to hold for Backup in this system…" share ~93 % of their characters. When each text names one entry of
    `distinct_subjects` and they name *different* entries, they are not the same question however the word overlap
    reads. Subjects are compared through their canonical alias group (resolution C5): an English title and its
    Spanish display name are the same entry, two genuinely different categories stay disjoint. Naming the same
    entry, or neither, leaves the original signals in charge.
    """
    if not (a or "").strip() or not (b or "").strip():
        return False

    if distinct_subjects:
        subjects = [str(subject) for subject in distinct_subjects if str(subject).strip()]
        folded_a, folded_b = fold_accents(a.lower()), fold_accents(b.lower())
        left_named = {_canonical_subject_key(s) for s in subjects if _subject_named(s, folded_a)}
        right_named = {_canonical_subject_key(s) for s in subjects if _subject_named(s, folded_b)}
        if left_named and right_named and left_named.isdisjoint(right_named):
            return False

    left, right = a.lower().strip(), b.lower().strip()
    ratio = SequenceMatcher(None, left, right, autojunk=False).ratio()
    if ratio >= QUESTION_DUPLICATE_EXACT_RATIO:
        return True

    weights = _term_weights(corpus) if corpus is not None else None
    contain_limit = QUESTION_DUPLICATE_CONTAINMENT if weights else QUESTION_DUPLICATE_CONTAINMENT_UNWEIGHTED
    novel_limit = QUESTION_DUPLICATE_NOVELTY if weights else QUESTION_DUPLICATE_NOVELTY_UNWEIGHTED

    containment, novelty = _similarity(a, b, weights)
    overlap = len(_question_terms(a) & _question_terms(b))
    if overlap < QUESTION_DUPLICATE_MIN_OVERLAP or containment < contain_limit or novelty > novel_limit:
        return False
    if ratio >= QUESTION_DUPLICATE_RATIO:
        return True
    # Ratio fails only because one question is much longer than the other; total containment with
    # negligible novelty is still the same question.
    return containment >= QUESTION_DUPLICATE_SUBSET_CONTAINMENT and novelty <= QUESTION_DUPLICATE_SUBSET_NOVELTY


class _Strict(BaseModel):
    """Local models love adding stray keys; ignore them instead of failing the step."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


# --------------------------------------------------------------------------- enums


class Phase(StrEnum):
    INTAKE = "intake"
    #: Optional brainstorm-before-interview phase (change add-idea-refiner-dialogue, design Decision 1):
    #: triage -> readiness gate -> dialogue -> hypothesis gate -> critics -> objection loop -> handoff.
    #: Reached from INTAKE only when the refiner mode is on and the session is not a transcript;
    #: hands off to INTERVIEW.
    REFINE = "refine"
    PLAN = "plan"
    INTERVIEW = "interview"
    CLARIFY = "clarify"
    SUMMARY = "summary"
    APPROVAL = "approval"
    DRAFT = "draft"
    REVIEW = "review"
    DIAGRAM = "diagram"
    #: The single post-assembly gate (docs/designs/2026-11-30-post-leg-defect-fixes.md): derived-story
    #: confirm/discard, the final pass's fix register, and the blocker findings that hold delivery.
    FINAL = "final"
    DELIVER = "deliver"
    DONE = "done"


#: Phases where the engine legitimately hands control back to the human. Kept as documentation of the
#: contract rather than a runtime check: the authoritative signal is `SessionState.awaiting`, which is
#: narrower (it distinguishes "a question is on screen" from "an approval is pending").
AWAITING_USER_PHASES = {Phase.INTERVIEW, Phase.CLARIFY, Phase.APPROVAL, Phase.FINAL, Phase.REFINE}

#: The phase graph, as data (design D6, pattern 1). Until now a step could write any phase it liked:
#: `state.phase = ...` appears in eleven places, and a wrong edge only shows up later as a session parked in
#: a phase with no handler, or a step that ran twice because an answer bounced the phase back.
#: :meth:`WorkflowEngine._goto` consults this map; an edge that is not here is recorded on the run
#: (`metrics["illegal_transitions"]`) instead of being applied silently.
#:
#: A write of the phase the state is already in is a no-op in :meth:`WorkflowEngine._goto`, so the
#: map below lists only the moves that actually happen. Two are worth naming because they look like
#: bugs: REVIEW can re-enter itself through the question queue (an ask does not change the phase), and
#: DELIVER re-enters itself when a deliverable write fails and is retried.
ALLOWED_TRANSITIONS: dict[Phase, frozenset[Phase]] = {
    Phase.INTAKE: frozenset({Phase.INTERVIEW, Phase.CLARIFY, Phase.SUMMARY, Phase.REFINE}),
    Phase.REFINE: frozenset({Phase.INTERVIEW}),
    # The INTERVIEW->REFINE edge is additive (harden-idea-refiner task 5.2, design Decision 5): the
    # refine-anyway control re-enters the refiner while the auto-mode readiness notice is pending.
    # The edge is caller-enforced — the capture honors it only with the pending notice marker.
    Phase.INTERVIEW: frozenset({Phase.CLARIFY, Phase.SUMMARY, Phase.DRAFT, Phase.REFINE}),
    Phase.CLARIFY: frozenset({Phase.INTERVIEW, Phase.SUMMARY}),
    Phase.SUMMARY: frozenset({Phase.APPROVAL}),
    Phase.APPROVAL: frozenset({Phase.CLARIFY, Phase.DRAFT}),
    Phase.DRAFT: frozenset({Phase.REVIEW}),
    Phase.REVIEW: frozenset({Phase.DRAFT, Phase.DIAGRAM}),
    Phase.DIAGRAM: frozenset({Phase.FINAL, Phase.DELIVER}),
    Phase.FINAL: frozenset({Phase.DELIVER}),
    Phase.DELIVER: frozenset({Phase.DONE}),
    Phase.DONE: frozenset(),
    #: No handler is registered for PLAN (the phase is vestigial since the intake split); it stays in the
    #: enum so sessions written before that split still load.
    Phase.PLAN: frozenset({Phase.INTERVIEW}),
}


class AwaitKind(StrEnum):
    NONE = "none"
    ANSWER = "answer"  # a question is on screen
    APPROVAL = "approval"  # summary approval card
    FINISHED = "finished"  # nothing left to do


class RunStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    WAITING_USER = "waiting_user"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


class RequirementCategory(StrEnum):
    FUNCTIONAL = "functional"
    NON_FUNCTIONAL = "non_functional"
    INTEGRATION = "integration"
    DATA = "data"
    REPORTING = "reporting"


class Priority(StrEnum):
    MUST = "must"
    SHOULD = "should"
    COULD = "could"
    WONT = "wont"


SubjectStatus = Literal["pending", "asking", "done", "skipped", "covered"]
LedgerKind = Literal["fact", "requirement", "risk", "assumption", "decision", "constraint", "open_question"]
#: Which channel put a row in the ledger (`LedgerItem.source_channel`). Named so the writers pass a value
#: mypy can check against the model instead of a bare `str`.
SourceChannel = Literal["human", "simulated", "transcript", "brief", "engine"]
#: Identifier prefix per ledger kind. Requirement rows take their prefix from the category instead
#: (FR / NFR / INT / DAT / KPI) — see :meth:`SessionState.new_requirement_id`.
ID_PREFIX_BY_KIND: dict[str, str] = {
    "fact": "FACT",
    "risk": "RISK",
    "assumption": "ASSUMPTION",
    "decision": "DECISION",
    "constraint": "CONSTRAINT",
    "open_question": "OPEN",
    #: Generated stories mint from this register; writer-written stories are model-invented strings and never
    #: mint from it (the design keeps them distinct, see docs/designs/2026-11-30-story-generation.md).
    "story": "US",
}
#: The risk register states severity as a word, not a numeric score (High | Medium | Low).
RiskSeverity = Literal["High", "Medium", "Low"]
QuestionKind = Literal["open", "closed", "confirm"]
#: ``refine`` carries a refiner-dialogue question (change add-idea-refiner-dialogue, design Decision 11):
#: it stays in REFINE, updates claims with the answering turn, and bypasses the per-answer interview triage.
QuestionPurpose = Literal["agenda", "gap", "review", "refine"]

# --------------------------------------------------------------------------- Spanish enum aliases

#: ``coerce_enum`` alias tables, folded keys -> canonical enum value. Negation arms are written
#: so the word-boundary check in :func:`_match_language_alias` keeps them apart from their
#: affirmative counterparts (``no_funcional`` vs ``funcional``, ``no_tendra`` vs ``debe``).
_ENUM_ALIASES.update(
    {
        RequirementCategory: {
            "no_funcional": "non_functional",
            "no_funcional_requisito": "non_functional",
            "requisito_no_funcional": "non_functional",
            "funcional": "functional",
            "requisito_funcional": "functional",
            "integracion": "integration",
            "datos": "data",
            "dato": "data",
            "gestion_de_datos": "data",
            "reportes": "reporting",
            "reporte": "reporting",
            "kpi": "reporting",
            "kpis": "reporting",
            "metrica": "reporting",
            "metricas": "reporting",
        },
        Priority: {
            "must": "must",
            "must_have": "must",
            "debe": "must",
            "debe_tener": "must",
            "obligatorio": "must",
            "obligatoria": "must",
            "imprescindible": "must",
            "should": "should",
            "should_have": "should",
            "deberia": "should",
            "deberia_tener": "should",
            "deseable": "should",
            "could": "could",
            "could_have": "could",
            "podria": "could",
            "podria_tener": "could",
            "opcional": "could",
            "wont": "wont",
            "wont_have": "wont",
            "no_tendra": "wont",
            "no_se_incluira": "wont",
            "no_incluira": "wont",
            "no_se_incluye": "wont",
            "fuera_de_alcance_v1": "wont",
        },
    }
)


# --------------------------------------------------------------------------- LLM: planning


class SubjectSpec(_Strict):
    name: str = Field(description="Short subject title, e.g. 'Scope In and Out'.")
    why: str = Field(default="", description="One sentence on why this subject matters for THIS project.")
    priority: Literal["high", "medium", "low"] = "medium"

    @field_validator("priority", mode="before")
    @classmethod
    def _lenient_priority(cls, value: Any) -> str:
        # Keys are in the stripped form ``match_canonical`` compares against.
        return match_canonical(value, ("high", "medium", "low"), "medium", _PRIORITY_ALIASES)


#: Spanish priority labels (folded, stripped of non-letters the way :func:`match_canonical` does).
_PRIORITY_ALIASES: dict[str, str] = {
    "alta": "high",
    "alto": "high",
    "prioridadalta": "high",
    "media": "medium",
    "medio": "medium",
    "prioridadmedia": "medium",
    "baja": "low",
    "bajo": "low",
    "prioridadbaja": "low",
}


class PlanResult(_Strict):
    """Output of the intake/planning step."""

    project_name: str = Field(description="Short human-readable project name inferred from the brief.")
    objective: str = Field(default="", description="One-sentence statement of what the project must achieve.")
    sponsor: str = Field(
        default="",
        description="Who commissions and signs off the specification (role or org), as stated in the brief.",
    )
    related_area: str = Field(
        default="",
        description="Short list of the systems/areas this project touches (e.g. 'billing, mobile apps, POS').",
    )
    summary: str = Field(default="", description="2-4 sentence restatement of the brief in BA language.")
    subjects: list[SubjectSpec] = Field(
        default_factory=list,
        description="Ordered interview subjects to cover. 5-8 items, most important first.",
    )
    known_facts: list[str] = Field(
        default_factory=list,
        description="Facts already stated in the brief — do NOT ask the user about these again.",
    )
    assumptions: list[str] = Field(default_factory=list, description="Reasonable assumptions to state in the spec.")


# --------------------------------------------------------------------------- LLM: interview


class QuestionDraft(_Strict):
    question: str = Field(description="Exactly one concise question for the stakeholder. No preamble.")
    rationale: str = Field(default="", description="Why this question is needed (shown as helper text).")
    kind: Literal["open", "closed", "confirm"] = "open"

    @field_validator("kind", mode="before")
    @classmethod
    def _lenient_kind(cls, value: Any) -> str:
        return one_of(value, ("open", "closed", "confirm"), "open", _QUESTION_KIND_ALIASES)

    options: list[str] = Field(
        default_factory=list,
        description="For closed questions, 2-5 short answer choices the user can click. Empty for open ones.",
    )


#: Spanish question-kind labels (folded keys; the matcher folds the input before lookup).
_QUESTION_KIND_ALIASES: dict[str, str] = {
    "abierta": "open",
    "abierto": "open",
    "abiertas": "open",
    "cerrada": "closed",
    "cerrado": "closed",
    "cerradas": "closed",
    "confirmar": "confirm",
    "confirmacion": "confirm",
    "es si o no": "closed",
    "si o no": "closed",
}


class ProbeDecision(_Strict):
    """After an answer: is this subject covered, or do we need one follow-up?

    Deliberately flat (``follow_up_question`` rather than a nested object): small local models handle
    flat schemas dramatically better, and this step runs once per answer.
    """

    covered: bool = Field(description="True when enough was gathered about this subject to move on.")
    reason: str = Field(default="", description="Short justification.")
    follow_up_question: str = Field(default="", description="One follow-up question, only when covered is false.")
    follow_up_rationale: str = ""
    next_question: str = Field(default="", description="When covered, one question for the next subject if provided.")
    next_rationale: str = ""

    @property
    def follow_up(self) -> QuestionDraft | None:
        text = (self.follow_up_question or "").strip()
        if not text or self.covered:
            return None
        return QuestionDraft(question=text, rationale=self.follow_up_rationale)


#: Where a claim came from. `RequirementDraft.origin`, `RiskDraft.origin` and `ConstraintDraft.origin` (the producers)
#: and `LedgerItem.provenance` (the record the document and `claim_provenance` read) share this type so the two
#: cannot drift into different vocabularies.
RequirementOrigin = Literal["said", "confirmed", "standard"]

#: Why `origin` sits on five draft types rather than one: `spec._CLAIM_KINDS` — the kinds the run census asks each
#: reader to accept as fact — is constraint / assumption / decision / risk, and requirements are not in it. An
#: `origin` field only on `RequirementDraft` would therefore have left `claims_by_provenance` exactly as it was in
#: the two live runs that failed task 5.2: 61/61 and 90/90 rows `said`. Assumption and decision drafts joined the
#: field later (CR-33) because they are the two claim kinds that most often arrive as bare strings, and a string
#: carries no accountability at all.
ORIGIN_FIELD_DESCRIPTION = (
    "said | confirmed | standard — 'said': the stakeholder's own words. 'confirmed': the requirement was put to them "
    "by the interviewer's question and they agreed to it. 'standard': a convention, policy or industry standard "
    "quoted in the interview material, not something their situation produced."
)


def _coerce_origin(value: object) -> RequirementOrigin:
    """Map what a small model actually writes in this field onto the three buckets the census reads.

    Accent-folded before matching, so a Spanish session's ``'norma'`` / ``'está confirmado'`` /
    ``'buena práctica'`` land in the same buckets as their English spellings. Short tokens
    (``sí``) use word boundaries — containment would fire inside ``también`` / ``así``.
    """
    text = " ".join(str(value or "").split()).lower()
    if not text:
        return "said"
    folded = fold_accents(text)
    if any(
        word in folded
        for word in (
            "standard",
            "convention",
            "policy",
            "regulator",
            "industry",
            "best practice",
            "estandar",
            "norma",
            "politica",
            "regulador",
            "industria",
            "buena practica",
        )
    ):
        return "standard"
    if any(
        word in folded
        for word in ("confirm", "agreed", "approved", "yes", "accepted", "acuerdo", "aprobado", "aceptado")
    ):
        return "confirmed"
    if re.search(r"(?<!\w)(si|ok)(?!\w)", folded):
        return "confirmed"
    return "said"


class RiskDraft(_Strict):
    """A risk as the reference deliverable records it: the risk, its consequence, and how bad it is."""

    risk: str = Field(description="The risk itself, one clause.")
    impact: str = Field(default="", description="What goes wrong operationally or financially if it happens.")
    severity: RiskSeverity = Field(default="Medium", description="High | Medium | Low.")
    origin: RequirementOrigin = Field(default="said", description=ORIGIN_FIELD_DESCRIPTION)

    @field_validator("origin", mode="before")
    @classmethod
    def _lenient_origin(cls, value: Any) -> RequirementOrigin:
        return _coerce_origin(value)

    @field_validator("severity", mode="before")
    @classmethod
    def _lenient_severity(cls, value: Any) -> RiskSeverity:
        text = fold_accents(" ".join(str(value or "").split()).lower())
        if (
            text.startswith("high")
            or "critical" in text
            or "severe" in text
            or text.startswith(("alta", "alto"))
            or "critica" in text
            or "critico" in text
            or "grave" in text
            or "severa" in text
        ):
            return "High"
        if text.startswith("low") or "minor" in text or text.startswith(("baja", "bajo")) or "menor" in text:
            return "Low"
        return "Medium"


class ConstraintDraft(_Strict):
    """A boundary the solution must respect, with the kind of boundary it is."""

    constraint: str = Field(description="The constraint itself (budget, deadline, mandate, technology).")
    type: str = Field(default="", description="Budget | Timeline | Regulatory | Technical | Resource | Operational.")
    impact: str = Field(default="", description="What the constraint forces or forbids in v1.")
    origin: RequirementOrigin = Field(default="said", description=ORIGIN_FIELD_DESCRIPTION)

    @field_validator("origin", mode="before")
    @classmethod
    def _lenient_origin(cls, value: Any) -> RequirementOrigin:
        return _coerce_origin(value)


class AssumptionDraft(_Strict):
    """A working assumption, with who is accountable for it.

    Assumptions and decisions used to arrive as bare strings, so every `assumption`/`decision` row in
    every live run censused as `provenance="said"`: a default the agent inferred read as a commitment the
    stakeholder made (docs/baseline/09 §5, CR-33 — only the requirement/risk/constraint drafts carried
    `origin`). A weaker model may still answer with a bare string, and the field validator below keeps
    that shape loading rather than dropping the row.
    """

    assumption: str = Field(description="The assumption itself, one clause.")
    origin: RequirementOrigin = Field(default="said", description=ORIGIN_FIELD_DESCRIPTION)

    @field_validator("origin", mode="before")
    @classmethod
    def _lenient_origin(cls, value: Any) -> RequirementOrigin:
        return _coerce_origin(value)

    @field_validator("assumption", mode="before")
    @classmethod
    def _fold_string(cls, value: Any) -> str:
        return " ".join(str(value or "").split())


class DecisionDraft(_Strict):
    """An explicit choice about the project, with who made it (same reasoning as `AssumptionDraft`)."""

    decision: str = Field(
        description="The choice, one clause — what was picked and, where the answer states it, what was ruled out."
    )
    origin: RequirementOrigin = Field(default="said", description=ORIGIN_FIELD_DESCRIPTION)

    @field_validator("origin", mode="before")
    @classmethod
    def _lenient_origin(cls, value: Any) -> RequirementOrigin:
        return _coerce_origin(value)

    @field_validator("decision", mode="before")
    @classmethod
    def _fold_string(cls, value: Any) -> str:
        return " ".join(str(value or "").split())


class TriageResult(_Strict):
    """Structured extraction from one Q&A pair."""

    facts: list[str] = Field(default_factory=list, description="Concrete facts stated by the user.")
    requirements: list[RequirementDraft] = Field(default_factory=list)
    risks: list[RiskDraft] = Field(default_factory=list)
    constraints: list[ConstraintDraft] = Field(
        default_factory=list, description="Boundaries the solution must respect (budget, deadline, mandate)."
    )
    assumptions: list[AssumptionDraft] = Field(
        default_factory=list, description="Working assumptions that must be validated before delivery."
    )
    decisions: list[DecisionDraft] = Field(default_factory=list, description="Explicit choices made about the project.")
    coverage_note: str = Field(default="", description="One line on what is still unclear after this answer.")

    @field_validator("assumptions", mode="before")
    @classmethod
    def _lenient_assumptions(cls, value: Any) -> Any:
        # The string shape is what small models answer with; wrap it so the row survives even when the
        # accountability label is missing.
        if not isinstance(value, list):
            return value
        return [{"assumption": item} if isinstance(item, str) else item for item in value]

    @field_validator("decisions", mode="before")
    @classmethod
    def _lenient_decisions(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [{"decision": item} if isinstance(item, str) else item for item in value]

    @field_validator("risks", mode="before")
    @classmethod
    def _lenient_risks(cls, value: Any) -> Any:
        # Weaker models keep answering risks as bare strings; the register needs impact and severity, so wrap
        # rather than discard the entry.
        if isinstance(value, str):
            return [{"risk": value}]
        if isinstance(value, list):
            return [{"risk": item} if isinstance(item, str) else item for item in value]
        return value

    @field_validator("constraints", mode="before")
    @classmethod
    def _lenient_constraints(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [{"constraint": value}]
        if isinstance(value, list):
            return [{"constraint": item} if isinstance(item, str) else item for item in value]
        return value


class RequirementDraft(_Strict):
    title: str = Field(description="Short requirement title (max ~10 words).")
    description: str = Field(description="The requirement itself, in 'The system shall ...' style.")
    category: RequirementCategory = RequirementCategory.FUNCTIONAL
    priority: Priority = Priority.SHOULD
    acceptance_criteria: list[str] = Field(default_factory=list, description="Testable acceptance statements.")
    #: A metric the deliverable cannot check after go-live is one with no baseline to compare against, no
    #: name accountable for reporting it, and no rhythm for reporting it. Section 10 has a column for each,
    #: and until now nothing in the schema could carry a value into those columns, so the renderer printed
    #: `TBD` in all three even when the stakeholder had answered (leg C asked and captured "baseline 0 portal
    #: submissions; owner: claims-desk manager; cadence: daily portal intake" and shipped 24 `TBD`s).
    #: Empty means the answer did not say - which is what the gap gate then reports.
    baseline: str = Field(
        default="",
        description='For a metric: the current value or state it improves on ("0 portal submissions today"). Empty if not stated.',
    )
    owner: str = Field(
        default="",
        description='For a metric: who is accountable for reporting it ("claims-desk manager"). Empty if not stated.',
    )
    cadence: str = Field(
        default="", description='For a metric: how often it is reported ("daily", "monthly"). Empty if not stated.'
    )
    #: Where the requirement came from. Declared on the item schema — not inferred afterwards from string similarity
    #: against the corpus, which would be unfalsifiable padding (design decision 3) — because triage is the moment
    #: the answer is in front of us and the only moment that can tell whose words these are.
    origin: RequirementOrigin = Field(default="said", description=ORIGIN_FIELD_DESCRIPTION)

    @field_validator("category", mode="before")
    @classmethod
    def _lenient_category(cls, value: Any) -> RequirementCategory:
        return coerce_enum(value, RequirementCategory, RequirementCategory.FUNCTIONAL)

    @field_validator("origin", mode="before")
    @classmethod
    def _lenient_origin(cls, value: Any) -> RequirementOrigin:
        return _coerce_origin(value)

    @field_validator("priority", mode="before")
    @classmethod
    def _lenient_priority(cls, value: Any) -> Priority:
        return coerce_enum(value, Priority, Priority.SHOULD)

    @field_validator("acceptance_criteria", mode="before")
    @classmethod
    def _listify(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [value] if value.strip() else []
        return value


# --------------------------------------------------------------------------- LLM: gaps / summary


class GapItem(_Strict):
    subject: str = Field(description="Subject the missing information belongs to.")
    question: str = Field(description="A single question that would close this gap.")
    why: str = Field(default="", description="What breaks in the spec if we do not ask.")


class GapAnalysis(_Strict):
    gaps: list[GapItem] = Field(
        default_factory=list, description="At most 3 questions, highest impact first. Empty when nothing is missing."
    )


class SummaryDoc(_Strict):
    """Structured summary; markdown is rendered deterministically from these fields."""

    project_name: str = ""
    objective: str = ""
    background: str = Field(default="", description="2-4 sentences of context.")
    objectives: list[str] = Field(default_factory=list)
    stakeholders: list[str] = Field(default_factory=list, description="Roles/personas with a short need each.")
    scope_in: list[str] = Field(default_factory=list)
    scope_out: list[str] = Field(default_factory=list)
    key_requirements: list[str] = Field(default_factory=list, description="The 6-12 most important requirements.")
    non_functional: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class ApprovalResult(_Strict):
    decision: Literal["approve", "changes"]
    notes: str = ""

    @field_validator("decision", mode="before")
    @classmethod
    def _lenient_decision(cls, value: Any) -> Any:
        """Coerce a free-form approval answer onto the two literals (design D5).

        Negation is read before affirmation ("no estoy de acuerdo" is a rejection, not an
        approval), exact aliases beat containment, and anything unrecognisable lands on
        "changes" — the conservative arm, because silently approving on a misread is the
        one error a signature must not carry. Empty input passes through so the required
        field still fails validation loudly.
        """
        raw = " ".join(str(value or "").split())
        if not raw:
            return raw
        folded = fold_accents(raw.lower())
        if re.match(r"^no\b", folded) or "no estoy" in folded or "no acepto" in folded or "no apruebo" in folded:
            return "changes"
        if folded in _APPROVE_ALIASES:
            return "approve"
        if folded in _CHANGES_ALIASES:
            return "changes"
        alias = _match_language_alias(folded, {**_APPROVE_ALIASES, **_CHANGES_ALIASES}, min_containment=5)
        return alias if alias is not None else "changes"


#: Approval-answer aliases (folded keys). Short tokens ("no", "si", "ok") are exact-match only.
_APPROVE_ALIASES: dict[str, str] = {
    "approve": "approve",
    "aprobar": "approve",
    "aprueba": "approve",
    "apruebo": "approve",
    "aprobado": "approve",
    "aprobada": "approve",
    "acepto": "approve",
    "de acuerdo": "approve",
    "ok": "approve",
    "yes": "approve",
    "si": "approve",
    "confirmo": "approve",
    "accepted": "approve",
    "agreed": "approve",
}
_CHANGES_ALIASES: dict[str, str] = {
    "changes": "changes",
    "change": "changes",
    "cambios": "changes",
    "cambio": "changes",
    "cambiar": "changes",
    "modificar": "changes",
    "modificaciones": "changes",
    "rechazar": "changes",
    "rechazado": "changes",
    "reject": "changes",
    "rejected": "changes",
    "no": "changes",
    "revise": "changes",
    "revisar": "changes",
}


# --------------------------------------------------------------------------- LLM: spec writing


class Issue(_Strict):
    section_id: str = Field(default="", description="Section id the issue belongs to (empty for document-wide).")

    @field_validator("section_id", mode="before")
    @classmethod
    def _canonical_section_id(cls, value: Any) -> str:
        """Map what the critic wrote ("Roles & Personas", "5", "section 11") onto a canonical section id.

        The critic knows sections by prose name. Every consumer downstream — the internal-fix branch that
        pops the section for re-drafting, the row-target routing, the UI's section badge — matches on the id,
        so an unnormalised value silently means "no section" and the blocker is never fixed. Measured: a whole
        review round reported blockers whose `section_id` matched nothing.

        ``spec`` is imported lazily: it imports this module, so a module-level import would be circular.
        """
        text = str(value or "").strip()
        if not text:
            return ""
        try:
            from .spec import section_id_for_title
        except ImportError:  # pragma: - a partial module import during startup; keep the raw value
            return text
        return section_id_for_title(text) or text

    @field_validator("kind", mode="before")
    @classmethod
    def _lenient_kind(cls, value: Any) -> str:
        text = fold_accents(str(value or "").strip().lower())
        if (
            text.startswith("u")
            or "stakeholder" in text
            or "user" in text
            or "interlocutor" in text
            or "patrocinador" in text
        ):
            return "user"
        return "internal"

    kind: Literal["internal", "user"] = Field(
        default="internal",
        description="'internal' = the writer can fix it alone; 'user' = only the stakeholder can answer it.",
    )

    #: Who can close this issue without a person being asked (task 2.2, change
    #: `machine-review-loop-and-swimlane-attribution`): `machine` = a register field the record already
    #: evidences (owner/cadence/baseline readable from sibling rows); `human` = an undecided position only
    #: the stakeholder can take. The default `""` — and every payload written before the field — behaves
    #: exactly as today: nobody classified it. `Issue.kind` and its coercion above stay untouched; this is
    #: triage the post-gate machine passes and §14 listings ride — it never gates anything by itself.
    resolvable: Literal["machine", "human", ""] = Field(default="", description="machine | human | '' (unclassified)")

    @field_validator("resolvable", mode="before")
    @classmethod
    def _lenient_resolvable(cls, value: Any) -> str:
        text = fold_accents(str(value or "").strip().lower())
        if text.startswith(("mach", "maquina")) or text in {
            "auto",
            "writer",
            "fix",
            "fixable",
            "automatico",
            "automatica",
            "escritor",
        }:
            return "machine"
        if text.startswith("hum") or text in {
            "user",
            "stakeholder",
            "ask",
            "humano",
            "usuario",
            "interlocutor",
            "persona",
        }:
            return "human"
        return ""

    severity: Literal["blocker", "warning"] = "warning"

    @field_validator("severity", mode="before")
    @classmethod
    def _lenient_severity(cls, value: Any) -> str:
        text = fold_accents(str(value or "").strip().lower())
        return (
            "blocker"
            if text.startswith(("b", "crit", "high", "maje", "grav", "alta", "mayor", "bloque"))
            else "warning"
        )

    description: str = ""
    fix_hint: str = Field(default="", description="For internal issues: what to change.")
    question_for_user: str = Field(default="", description="For user issues: the exact question to ask.")
    #: Who raised it. Lint findings are machine diagnostics; they must not be shown to a stakeholder verbatim.
    source: Literal["critic", "lint"] = "critic"

    @field_validator("source", mode="before")
    @classmethod
    def _lenient_source(cls, value: Any) -> Any:
        # #32 F32-6: this field was a strict Literal failure mode - a model writing source="ai"
        # failed validation of the WHOLE verdict and threw the critic's work into the degraded
        # fallback. review.critique re-stamps model issues server-side anyway (4.8a), so a bad
        # value is noise, not a crash: coerce, never reject.
        return value if value in ("critic", "lint") else "critic"


class CriticVerdict(_Strict):
    #: ``complete`` | ``auto_fixable`` | ``needs_user`` — normalised (and re-derived) in :meth:`_reconcile_status`.
    status: str = "complete"
    summary: str = ""
    issues: list[Issue] = Field(default_factory=list)
    #: True when the verdict is the deterministic fallback because NO critic rung produced a parsed verdict —
    #: the recorded leg's shape (calls 0 / failures 3). The workflow turns it into an explicit gate item
    #: instead of letting a fully-failed review read as a clean "complete" (docs/designs/2026-11-30-post-leg-
    #: defect-fixes.md, M12). F31-6/task 4.1: EXCLUDED from the JSON schema the model is shown — it is our
    #: post-parse marker, and advertising it invites a critic rung to forge its own degraded verdict.
    degraded: bool = False

    @classmethod
    def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict:
        schema = super().model_json_schema(*args, **kwargs)
        schema.get("properties", {}).pop("degraded", None)
        for definition in schema.get("$defs", {}).values():
            definition.get("properties", {}).pop("degraded", None)
        required = schema.get("required")
        if isinstance(required, list) and "degraded" in required:
            required.remove("degraded")
        return schema

    @field_validator("status", mode="before")
    @classmethod
    def _lenient_status(cls, value: Any) -> str:
        text = fold_accents(str(value or "").strip().lower()).replace(" ", "_")
        if ("need" in text or "necesita" in text or "requiere" in text) and (
            "user" in text
            or "stakeholder" in text
            or "info" in text
            or "usuario" in text
            or "interlocutor" in text
            or "informacion" in text
        ):
            return "needs_user"
        if (
            "auto" in text
            or "fix" in text
            or "writer" in text
            or "automatico" in text
            or "arreglo" in text
            or "escritor" in text
            or "correccion" in text
            or "corregir" in text
        ):
            return "auto_fixable"
        if "complet" in text:
            return "complete"
        return one_of(text, ("complete", "auto_fixable", "needs_user"), "")

    @model_validator(mode="after")
    def _reconcile_status(self) -> CriticVerdict:
        """Trust the issues over the label: 'complete' + blockers means it is not complete."""
        blockers = [i for i in self.issues if i.severity == "blocker"]
        derived = "complete"
        if any(i.kind == "user" for i in blockers):
            derived = "needs_user"
        elif blockers:
            derived = "auto_fixable"
        if self.status not in ("complete", "auto_fixable", "needs_user") or (
            self.status == "complete" and derived != "complete"
        ):
            self.status = derived
        return self


class FinalFixItem(_Strict):
    """One ledger field the final pass proposes to fill, with the evidence that makes the value safe.

    Only fields the ledger already owns are writable (`baseline`, `owner`, `cadence`): the pass reads the
    document and proposes values the interview already contains, it never rewrites a requirement or invents
    a commitment (docs/designs/2026-11-30-post-leg-defect-fixes.md, R5).
    """

    item_id: str = Field(default="", description="The ledger row id the value belongs to (e.g. KPI-003).")
    field: str = Field(
        default="",
        description="Which field: baseline, owner or cadence on a ledger row; sponsor, "
        "related_area or project_name with item_id PLAN on the front matter.",
    )
    value: str = Field(default="", description="The proposed value, quoted from the document.")
    evidence: str = Field(default="", description="Where in the document / interview the value comes from.")
    reason: str = Field(default="", description="Why the field is wrong or empty as printed.")

    @field_validator("field", mode="before")
    @classmethod
    def _lenient_field(cls, value: Any) -> Any:
        """Coerce a free-form field label onto the canonical register tokens.

        A Spanish final pass may name the column in Spanish ("línea base", "responsable"); the
        gate matches on the canonical English token, so an unnormalised label silently means
        "no fix applied". Exact alias first, then longest-first containment; unknown labels
        pass through untouched (the gate ignores them, as today).
        """
        raw = " ".join(str(value or "").split())
        if not raw:
            return raw
        folded = fold_accents(raw.lower())
        if folded in _FINAL_FIELD_ALIASES:
            return _FINAL_FIELD_ALIASES[folded]
        alias = _match_language_alias(folded, _FINAL_FIELD_ALIASES)
        return alias if alias is not None else raw


#: Final-pass field aliases (folded keys -> canonical token). The canonical tokens themselves are
#: keys too, so an English label round-trips through the exact pass unchanged.
_FINAL_FIELD_ALIASES: dict[str, str] = {
    "baseline": "baseline",
    "linea base": "baseline",
    "base": "baseline",
    "punto de partida": "baseline",
    "valor inicial": "baseline",
    "situacion actual": "baseline",
    "owner": "owner",
    "responsable": "owner",
    "dueno": "owner",
    "propietario": "owner",
    "accountable": "owner",
    "cadence": "cadence",
    "frecuencia": "cadence",
    "cadencia": "cadence",
    "periodicidad": "cadence",
    "rapidez de reporte": "cadence",
    "sponsor": "sponsor",
    "patrocinador": "sponsor",
    "related_area": "related_area",
    "area relacionada": "related_area",
    "areas": "related_area",
    "project_name": "project_name",
    "nombre del proyecto": "project_name",
    "nombre": "project_name",
    "proyecto": "project_name",
}


class FinalPassReport(_Strict):
    """The read-only final pass: a fix register and observations, never a mutation."""

    fixes: list[FinalFixItem] = Field(default_factory=list)
    observations: list[str] = Field(
        default_factory=list, description="Defects the pass cannot fix itself, one line each, for the gate."
    )


class TurnAnalysis(_Strict):
    """One model call answering two questions about one stakeholder reply.

    *what does this add to the ledger* (`TriageResult`) and *is this subject covered yet*
    (`ProbeDecision`). The two used to be separate calls with the same payload in front of them — subject,
    question, answer, and the rows already gathered for that subject — so a run spent two structured-output
    ladders on every agenda answer (design Pillar 3: 10-30 calls per run, on the cheapest roles in the pipeline).
    Flat rather than nested, like `ProbeDecision`: the local models this project targets handle a flat
    schema markedly better, and both halves of the verdict are needed at the same moment.
    """

    # extraction (the ledger half)
    facts: list[str] = Field(default_factory=list, description="Concrete facts stated by the user.")
    requirements: list[RequirementDraft] = Field(default_factory=list)
    risks: list[RiskDraft] = Field(default_factory=list)
    constraints: list[ConstraintDraft] = Field(
        default_factory=list, description="Boundaries the solution must respect (budget, deadline, mandate)."
    )
    assumptions: list[AssumptionDraft] = Field(
        default_factory=list, description="Working assumptions that must be validated before delivery."
    )
    decisions: list[DecisionDraft] = Field(default_factory=list, description="Explicit choices made about the project.")
    coverage_note: str = Field(default="", description="One line on what is still unclear after this answer.")

    @field_validator("assumptions", mode="before")
    @classmethod
    def _lenient_assumptions(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [{"assumption": item} if isinstance(item, str) else item for item in value]

    @field_validator("decisions", mode="before")
    @classmethod
    def _lenient_decisions(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [{"decision": item} if isinstance(item, str) else item for item in value]

    # coverage (the interview half)
    covered: bool = Field(default=True, description="True when enough was gathered about this subject to move on.")
    reason: str = Field(default="", description="Short justification.")
    follow_up_question: str = Field(default="", description="One follow-up question, only when covered is false.")
    follow_up_rationale: str = ""
    next_question: str = Field(default="", description="When covered, one question for the next subject if provided.")
    next_rationale: str = ""

    @field_validator("risks", mode="before")
    @classmethod
    def _lenient_risks(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [{"risk": value}]
        if isinstance(value, list):
            return [{"risk": item} if isinstance(item, str) else item for item in value]
        return value

    @field_validator("constraints", mode="before")
    @classmethod
    def _lenient_constraints(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [{"constraint": value}]
        if isinstance(value, list):
            return [{"constraint": item} if isinstance(item, str) else item for item in value]
        return value

    @property
    def triage_result(self) -> TriageResult:
        """The ledger half, in the shape `merge_triage` already understands."""
        return TriageResult(
            facts=self.facts,
            requirements=self.requirements,
            risks=self.risks,
            constraints=self.constraints,
            assumptions=self.assumptions,
            decisions=self.decisions,
            coverage_note=self.coverage_note,
        )

    @property
    def decision(self) -> ProbeDecision:
        """The coverage half, in the shape the engine's routing reads."""
        return ProbeDecision(
            covered=self.covered,
            reason=self.reason,
            follow_up_question=self.follow_up_question,
            follow_up_rationale=self.follow_up_rationale,
            next_question=self.next_question,
            next_rationale=self.next_rationale,
        )

    @property
    def follow_up(self) -> QuestionDraft | None:
        text = (self.follow_up_question or "").strip()
        if not text or self.covered:
            return None
        return QuestionDraft(question=text, rationale=self.follow_up_rationale)


# --------------------------------------------------------------------------- LLM: diagrams


class StepLink(_Strict):
    """One model-emitted claim: a diagram step (the Mermaid node's id) maps to a ledger row id.

    The claim is stored on the diagram record and never shipped as fact: verification happens at assembly
    time against the shipped code and the register, and an unverifiable link is dropped and counted, never
    rendered as verified (see docs/designs/2026-11-30-swimlane-node-row-link.md).
    """

    step_ref: str = ""
    row_id: str = ""


class DiagramDraft(_Strict):
    title: str = ""
    diagram_type: Literal[
        "flowchart",
        "sequenceDiagram",
        "stateDiagram",
        "classDiagram",
        "process",
        "c4_context",
        "c4_container",
        "c4_component",
    ] = "flowchart"
    code: str = Field(description="Mermaid body only (no ``` fences), starting with the diagram keyword.")
    notes: str = ""
    links: list[StepLink] = Field(
        default_factory=list,
        description="Optional map of diagram steps to ledger row ids — the claim that a node in this flow is the action a register row records. May be empty; it is verified in code at assembly.",
    )

    @field_validator("diagram_type", mode="before")
    @classmethod
    def _lenient_diagram_type(cls, value: Any) -> str:
        return match_canonical(
            value,
            (
                "flowchart",
                "sequenceDiagram",
                "stateDiagram",
                "classDiagram",
                "process",
                "c4_context",
                "c4_container",
                "c4_component",
            ),
            "flowchart",
            _DIAGRAM_TYPE_ALIASES,
        )


#: Spanish diagram-type labels, in the letter-stripped form :func:`match_canonical` compares
#: against ("diagrama de secuencia" -> "diagramadecesuencia"; the digit in "c4" is stripped too).
_DIAGRAM_TYPE_ALIASES: dict[str, str] = {
    "flujo": "flowchart",
    "diagramadeflujo": "flowchart",
    "secuencia": "sequenceDiagram",
    "diagramadesecuencia": "sequenceDiagram",
    "estado": "stateDiagram",
    "diagramadeestado": "stateDiagram",
    "clases": "classDiagram",
    "diagramadeclases": "classDiagram",
    "proceso": "process",
    "procesos": "process",
    "contexto": "c4_context",
    "diagramadecontexto": "c4_context",
    "contenedor": "c4_container",
    "diagramadecontenedor": "c4_container",
    "componente": "c4_component",
    "componentes": "c4_component",
    "diagramadecomponentes": "c4_component",
}


class DiagramSet(_Strict):
    diagrams: list[DiagramDraft] = Field(default_factory=list)


class MermaidReviewResult(_Strict):
    approved: bool
    summary: str = ""
    issues: list[str] = Field(default_factory=list, description="Concrete syntax/logic problems.")
    revised_code: str = Field(default="", description="Full corrected Mermaid code when you can fix it yourself.")


# --------------------------------------------------------------------------- session state

OPEN_GAP_MARKER = OPEN_GAP_MARKERS[0]
"""Marks a subject the interview pressed without an answer ever becoming a ledger row.

The engine writes it (`workflow._after_agenda_answer`) and `spec.subject_open_gaps` reads it back into
`metadata.json`, so a thin register can be traced to the subjects that caused it instead of being reported as a
bare count. The phrasing is the artifact: `docs/baseline/09` §2 measured 16 questions producing 9
requirement-family rows while every subject still read `done`.

:data:`OPEN_GAP_MARKERS` (from :mod:`ba_agent.i18n`) is the language-paired tuple — index 0 is the
English marker this constant keeps for existing readers, index 1 the Spanish one a Spanish session
writes; `spec.subject_open_gaps` recognises both.
"""


def open_gap_note(answers: int, *, language: Language = "en") -> str:
    """The note for a subject whose answers have produced no ledger row.

    The Spanish form is written for Spanish sessions and read back through
    :data:`OPEN_GAP_MARKERS`, so a thin register stays traceable in the document's language.
    """
    if language == "es":
        return (
            f"{OPEN_GAP_MARKERS[1]} {answers} {'respuesta' if answers == 1 else 'respuestas'}, sin fila en el registro"
        )
    return f"{OPEN_GAP_MARKER} {answers} {'answer' if answers == 1 else 'answers'}, no ledger row"


class SubjectState(BaseModel):
    name: str
    why: str = ""
    priority: Literal["high", "medium", "low"] = "medium"
    status: SubjectStatus = "pending"
    asked: int = 0
    notes: str = ""

    @property
    def closed(self) -> bool:
        """A subject is finished when it has an answer, was skipped, or was answered by a transcript."""
        return self.status in ("done", "skipped", "covered")


class LedgerItem(BaseModel):
    """One entry of the requirements ledger — the single source of truth for gathered knowledge."""

    id: str
    kind: LedgerKind = "fact"
    title: str = ""
    body: str = ""
    category: RequirementCategory | None = None
    priority: Priority | None = None
    acceptance: list[str] = Field(default_factory=list)
    #: A metric's three checkable columns (baseline / accountable owner / reporting cadence), captured at
    #: triage. `""` is the honest value for an answer that never said, and the lint gate counts those. Old
    #: ledgers written before the fields load unchanged.
    baseline: str = ""
    owner: str = ""
    cadence: str = ""
    subject: str = ""
    #: Which channel put this row in the ledger. Stamped in code from the question that produced it
    #: (`QuestionState.answer_source`), not asked of a model: `provenance` says *whose words* a row is
    #: (`said`/`confirmed`/`standard`) while this says *who was speaking at all* — a rehearsal answer is
    #: not a signed commitment, and a reviewer reading a simulated row should be able to see that from
    #: the row itself. `engine` covers rows the code wrote (coverage shortfalls, unasked blockers).
    #: Defaults to `human` so ledgers written before the field load and read unchanged.
    source_channel: SourceChannel = "human"
    severity: RiskSeverity | None = None
    impact: str = Field(default="", description="Consequence of a risk, or what a constraint forces.")
    constraint_type: str = Field(default="", description="Budget | Timeline | Regulatory | Technical | ...")
    source_q: int | None = None
    #: Who is accountable for the row. ``said`` = a stakeholder stated it (default, and the truth for every row
    #: gathered today); ``confirmed`` = the agent proposed it and a stakeholder agreed; ``standard`` = industry
    #: practice the stakeholder never mentioned. The deliverable labels the last two, because an unlabelled
    #: standard reads to a sponsor as their own commitment.
    provenance: RequirementOrigin = "said"
    #: Register lifecycle. Only ``open_question`` rows are driven through it: a question raised against the
    #: row makes it ``asked``, a confirmed answer makes it ``answered`` and stops it rendering in
    #: Open Questions & Gaps. The ``open`` default means ledgers written before the field load unchanged.
    #: (The post-draft confirmation pass that also drove these states was retired — design D3, option A.)
    status: Literal["open", "asked", "answered"] = "open"
    #: Best-effort fill target captured at write time — the section id whose body holds this gap. A
    #: row with no target cannot select a re-draft, which is why the writer-side gap helper refuses
    #: to mint an untargeted row and why the review loop reads `dirty_sections` rather than this
    #: field alone. Rows written before the field carry ``""`` and are judged closed on the
    #: canonical TBD delta instead of on a target (design.md, legacy-row rule).
    target: str = ""
    created_at: str = Field(default_factory=utcnow)

    def absorb(
        self,
        *,
        title: str = "",
        acceptance: Sequence[str] = (),
        baseline: str = "",
        owner: str = "",
        cadence: str = "",
    ) -> None:
        """Fold a restatement of this row into it, instead of letting the ledger grow a second row.

        A later interview subject re-states a requirement it has already covered — `Policy number validation on
        claim open via REST` against `Policy number validation on claim open`, from two different subjects — and the
        useful part of the restatement is its title and its acceptance criteria. The body stays as first captured:
        it is the sentence the requirement was written from, and a longer paraphrase is not automatically the more
        accurate one.
        """
        incoming, current = _normalise(title), _normalise(self.title)
        if len(incoming) >= 12 and len(incoming) > len(current) and current and current in incoming:
            self.title = title
        for criterion in acceptance:
            clean = " ".join((criterion or "").split())
            if not clean:
                continue
            needle = _normalise(clean)
            if any(_is_near_duplicate(needle, _normalise(existing)) for existing in self.acceptance):
                continue
            self.acceptance.append(clean)
        #: A restatement that names a baseline, an owner or a cadence the first capture missed is the second
        #: chance to fill a metric column - the usual shape, since the metric is agreed first and its numbers
        #: and ownership surface a subject later. Only an empty column is filled: nobody restates a value to
        #: contradict it, and a silent overwrite of a stated number would be worse than a stale one.
        for field_name, incoming_value in (("baseline", baseline), ("owner", owner), ("cadence", cadence)):
            clean_value = " ".join((incoming_value or "").split())
            if clean_value and not getattr(self, field_name):
                setattr(self, field_name, clean_value)

    def as_line(self) -> str:
        prefix = {
            "requirement": self.id,
            "fact": "FACT",
            "risk": "RISK",
            "assumption": "ASSUMPTION",
            "decision": "DECISION",
            "constraint": "CONSTRAINT",
            "open_question": "OPEN",
        }.get(self.kind, "-")
        head = f"{prefix}: {self.title or self.body[:60]}"
        tail = f" — {self.body}" if self.title and self.body else ""
        return head + tail


class QuestionState(BaseModel):
    id: int
    subject: str
    text: str
    rationale: str = ""
    kind: Literal["open", "closed", "confirm"] = "open"
    options: list[str] = Field(default_factory=list)
    #: what the question is for — decides where control returns after the answer.
    purpose: QuestionPurpose = "agenda"
    round: int = 0  # 0 = agenda interview, ≥1 = clarification/review round
    #: True once the question has been put in front of the stakeholder (a QUESTION event was emitted).
    #: Queued questions are created before they are asked, so this distinguishes "pending" from "queued".
    emitted: bool = False
    answer: str | None = None
    answer_source: Literal["human", "simulated"] = "human"
    #: Ledger row ids this question puts to the stakeholder (`kind="confirm"`). The answer is a judgement about
    #: those rows, not new material to triage: accepting one restamps `provenance="confirmed"`, deferring leaves
    #: it at `standard`. Without the ids there is nothing to restamp, so the answer falls back to normal triage.
    confirm_ids: list[str] = Field(default_factory=list)
    skipped: bool = False
    not_applicable: bool = False
    asked_at: str = Field(default_factory=utcnow)
    answered_at: str | None = None

    @property
    def resolved(self) -> bool:
        # `not_applicable` is a complete answer: without it the queue keeps handing the same question back
        # forever (the human clicked "N/A", the engine called it unanswered) and the run stalls inside
        # one phase until the step budget ends.
        return self.answer is not None or self.skipped or self.not_applicable


class ArtifactRef(BaseModel):
    name: str
    kind: str = "file"
    path: str = ""
    url: str = ""
    bytes: int = 0
    sha256: str = ""
    created_at: str = Field(default_factory=utcnow)


class GeneratedStory(BaseModel):
    """A story derived from the requirement register at assembly time — never sponsor-captured prose.

    Mints US-NNN ids from the persistent counter (`mint_id("story")`), is stored on the state so replay is
    byte-stable, and carries provenance="standard" with a source FR id so the sponsor can re-open the row it
    derived from. The writer's own stories are never marked this way and never mint from the US register.
    """

    id: str = ""
    story: str = ""
    source_fr: str = ""
    role: str = ""
    provenance: Literal["standard"] = "standard"


class SessionState(BaseModel):
    """Everything needed to resume a run. Persisted as JSON in SQLite after every step."""

    session_id: str
    title: str = ""
    #: BCP-47-ish language code for the session's user-facing output ("en" | "es"). Set at session
    #: creation and immutable afterwards; every rendering, elicitation and QA surface reads it from
    #: here. Lenient on load: a missing or unknown value coerces to "en" (design D2), so states
    #: written before the field — and hand-edited legacy rows — keep loading with SCHEMA_VERSION 4.
    language: Language = "en"
    brief: str = ""
    phase: Phase = Phase.INTAKE
    status: RunStatus = RunStatus.IDLE
    awaiting: AwaitKind = AwaitKind.NONE
    error: str | None = None

    # refiner (optional REFINE phase; change add-idea-refiner-dialogue, design Decision 8a)
    #: The in-progress IdeaBrief during REFINE, stored as its ``model_dump()`` dict — not an
    #: ``IdeaBrief`` because schemas.py cannot import idea_brief (idea_brief imports schemas: cycle);
    #: the refiner module validates/re-dumps it. Checkpointed each step; round-trips through
    #: save/resume. None until triage runs; a resumed session reads its brief back from here.
    idea_brief: dict[str, Any] | None = None

    # planning
    plan: PlanResult | None = None
    subjects: list[SubjectState] = Field(default_factory=list)

    # interview
    questions: list[QuestionState] = Field(default_factory=list)
    question_seq: int = 0
    gap_round: int = 0
    ledger: list[LedgerItem] = Field(default_factory=list)
    #: Deprecated. Identifiers now come from :attr:`id_seq` through :meth:`mint_id`; the field stays so
    #: states written before the change still load.
    requirement_seq: int = 0
    #: Per-kind identifier counters. ``{"FR": 12, "NFR": 4, "FACT": 60}`` — one sequence per register, so a
    #: fact captured after sixty rows cannot consume the next functional requirement's number.
    id_seq: dict[str, int] = Field(default_factory=dict)
    #: True once the counters have been raised past the identifiers a loaded state already carries.
    ids_synced: bool = False

    # documents
    summary: SummaryDoc | None = None
    approved_summary: bool = False
    approval_notes: str = ""
    summary_rejections: int = 0
    sections: dict[str, str] = Field(default_factory=dict)
    spec_markdown: str = ""
    review_rounds: int = 0
    #: Sections the critic (or a stakeholder answer) marked for re-drafting. This, and not a prose hint,
    #: is what selects a section for regeneration: the hint is advice for the writer, and treating its
    #: presence as a trigger re-drafted every hinted section on every round (1,562 s in one review phase).
    dirty_sections: list[str] = Field(default_factory=list)
    #: Open issues consumed by a draft cycle. Kept until the draft has used them, then cleared, so a
    #: finished round cannot keep triggering re-drafts of sections that are already clean.
    open_issues: list[Issue] = Field(default_factory=list)
    lint_report: list[str] = Field(default_factory=list)

    # diagrams
    diagrams: list[dict[str, Any]] = Field(default_factory=list)
    mermaid_code: str = ""
    diagram_review: dict[str, Any] | None = None

    @field_validator("diagrams")
    @classmethod
    def _diagrams_are_json_safe(cls, diagrams: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Reject binary payloads in diagram dicts.

        The whole state is persisted as JSON (`state_json`), so a `bytes` value here does not fail at the
        point it is set — it fails later, inside `save_state`, and the run stalls with a serialization error
        that is far from its cause. Rendered images belong on disk; the dict carries `png_path`.
        """
        for index, diagram in enumerate(diagrams):
            for key, value in diagram.items():
                if isinstance(value, (bytes, bytearray)):
                    raise ValueError(
                        f"diagram {index} field {key!r} holds {len(value)} raw bytes; "
                        "write the file and store its path instead"
                    )
        return diagrams

    @field_validator("language", mode="before")
    @classmethod
    def _lenient_language(cls, value: Any) -> Language:
        """Unknown or missing languages coerce to English rather than failing the load (design D2)."""
        return normalize_language(value)

    artifacts: list[ArtifactRef] = Field(default_factory=list)
    #: Stories derived from the requirement register at assembly time, for functional requirements the writer's
    #: drafts do not provably cover. Stored (not re-minted at render time) so a replay renders byte-identically.
    generated_stories: list[GeneratedStory] = Field(default_factory=list)
    # -- the final gate (docs/designs/2026-11-30-post-leg-defect-fixes.md) ------------------------------
    #: Items a degraded pass must not ship silently, as booked by the workflow (prose markers, exact
    #: strings in _step_review / _step_final: the critic-failure marker and "final: pass not run — ..."),
    #: or a final-pass observation. Each must be resolved or explicitly acknowledged at the gate.
    gate_items: list[str] = Field(default_factory=list)
    #: Blocker-finding lines the sponsor explicitly acknowledged at the gate — the only way past a blocker
    #: the run cannot resolve. Recorded in metadata.json so a signature never hides an open finding.
    gate_acknowledgements: list[str] = Field(default_factory=list)
    #: Story id -> "confirmed" | "discarded", decided at the gate. Empty = the gate has not run.
    story_decisions: dict[str, str] = Field(default_factory=dict)
    #: Final-pass fix ids the sponsor applied (ledger fields written from the register).
    applied_fixes: list[str] = Field(default_factory=list)
    #: The post-gate machine-only remediation loop's record: rounds spent, fills applied (each with its
    #: evidence), and the honest stop cause — `green`, `no_progress`, `machine_rounds=N`, `no_model_lane`
    #: or `final_pass_disabled`. Never "the human stopped answering" (design D4).
    machine_remediation: dict[str, Any] = Field(default_factory=dict)
    #: The fix register as the final pass returned it, stable across gate re-presentations.
    final_fixes: list[dict[str, Any]] = Field(default_factory=list)
    #: The derived story rows presented at the gate, stable across re-presentations.
    final_stories: list[dict[str, Any]] = Field(default_factory=list)
    #: How many times the gate has been presented; it holds delivery until blockers are resolved or
    #: acknowledged, so this counts presentations, not a budget to run out of.
    final_gate_rounds: int = 0
    #: Aggregate counters plus a `by_phase` breakdown. `Any` because the breakdown is a dict of
    #: dicts; every scalar key is still a float.
    metrics: dict[str, Any] = Field(default_factory=dict)
    model_overrides: dict[str, str] = Field(default_factory=dict)
    #: An elicitation transcript (meeting notes, a prior interview, a discovery call log). When present the
    # engine seeds the ledger from it and the interview only asks about what the transcript left open.
    transcript: str = ""
    transcript_source: str = ""
    created_at: str = Field(default_factory=utcnow)
    updated_at: str = Field(default_factory=utcnow)

    # -- derived helpers ----------------------------------------------------

    def next_subject(self) -> SubjectState | None:
        for subject in self.subjects:
            if not subject.closed:
                return subject
        return None

    @property
    def current_question(self) -> QuestionState | None:
        """The question the stakeholder is looking at: the oldest one asked but not yet answered.

        Oldest-first matters because a step can queue follow-ups *before* asking them; returning the newest
        unresolved question would hide the one actually on screen behind questions that have not been asked
        yet.
        """
        for question in self.questions:
            if question.emitted and not question.resolved:
                return question
        return None

    @property
    def unasked_questions(self) -> list[QuestionState]:
        """Queued questions that exist but have never been put in front of the stakeholder."""
        return [q for q in self.questions if not q.emitted and not q.resolved]

    @property
    def seed(self) -> str:
        """What the run is working from: the brief, or a digest of the transcript when there is no brief.

        Roles read this instead of ``brief`` so a transcript-only session behaves like a briefed one
        everywhere (planning, gap analysis, writing) without duplicating the elicitation text.
        """
        brief = (self.brief or "").strip()
        if brief:
            return brief
        text = (self.transcript or "").strip()
        if not text:
            return ""
        lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
        return " ".join(lines[:12])[:1500]

    def requirements(self) -> list[LedgerItem]:
        return [i for i in self.ledger if i.kind == "requirement"]

    def _sync_id_counters(self) -> None:
        """Raise every per-kind counter past the identifiers already present in the ledger.

        Old states carry ids allocated from ``len(ledger) + 1`` (see :meth:`mint_id`), so their numbers sit
        outside the per-kind sequence. Without this, a fresh mint can collide with a legacy id.
        """
        if self.ids_synced:
            return
        for item in self.ledger:
            match = re.fullmatch(r"([A-Z]+)-(\d+)", item.id or "")
            if match:
                prefix, number = match.group(1), int(match.group(2))
                self.id_seq[prefix] = max(self.id_seq.get(prefix, 0), number)
        self.ids_synced = True

    def mint_id(self, kind: str) -> str:
        """Allocate the next identifier of one kind. The single owner of every ledger id.

        Six call sites used to allocate from ``len(state.ledger) + 1``, which couples unrelated kinds to the
        size of the ledger: after 60 rows a fact became ``FACT-61`` while a requirement minted in the same pass
        took a low number from a different sequence. Run #9 shipped ``FR-002`` beside ``KPI-032`` on that bug.
        Per-kind counters keep each register gapless.
        """
        key = getattr(kind, "value", kind)
        if key == "requirement":
            # Requirements carry a category-specific register (FR/NFR/INT/DAT/KPI); an uncategorised requirement
            # falls back to REQ rather than inventing a "REQUIREMENT" register nobody reads.
            return self.new_requirement_id()
        prefix = ID_PREFIX_BY_KIND.get(key)
        if prefix is None:
            raise ValueError(f"no identifier prefix for ledger kind {key!r}")
        return self._allocate(prefix)

    def _allocate(self, prefix: str) -> str:
        """Take the next number of one register. Ids are never renumbered afterwards, because they are already
        quoted in drafted prose, use-case labels, diagram labels and the traceability appendix."""
        self._sync_id_counters()
        number = self.id_seq.get(prefix, 0) + 1
        self.id_seq[prefix] = number
        return f"{prefix}-{number:03d}"

    def new_requirement_id(self, category: RequirementCategory | None = None) -> str:
        """Stable, traceable ids (FR-001 / NFR-001 / INT-001 …), one counter per register."""
        prefix_by_category = {
            RequirementCategory.FUNCTIONAL: "FR",
            RequirementCategory.NON_FUNCTIONAL: "NFR",
            RequirementCategory.INTEGRATION: "INT",
            RequirementCategory.DATA: "DAT",
            RequirementCategory.REPORTING: "KPI",  # section 10's metrics register: KPI-001, KPI-002 …
        }
        prefix = "REQ" if category is None else prefix_by_category.get(category, "REQ")
        return self._allocate(prefix)

    def find_similar(
        self, text: str, title: str = "", category: RequirementCategory | None = None
    ) -> LedgerItem | None:
        """Cheap near-duplicate guard so repeated answers do not bloat the ledger.

        `title` and `category` sharpen the guard for requirement rows. A later interview subject re-states a row it
        has already covered — the live ledger gained `Policy number validation on claim open` and
        `Policy number validation on claim open via REST` as `INT-014` and `INT-021`, from two different subjects —
        and the two bodies differ enough (one says *validate against the REST API*, the other *call the system over
        REST*) that body comparison alone lets the pair through. Within one category, near-identical titles are one
        requirement. Across categories the body rule stands: a rate limit recorded as an integration constraint and
        again as a non-functional target belongs in both registers.
        """
        needle = _normalise(text)
        key = _normalise(title)
        if len(needle) < 12 and len(key) < 12:
            return None
        for item in self.ledger:
            existing_body = _normalise(item.body or item.title)
            if len(existing_body) >= 12 and (
                _is_near_duplicate(needle, existing_body) or (key and _is_near_duplicate(key, existing_body))
            ):
                return item
            if key and item.kind == "requirement" and _row_category(category) == _row_category(item.category):
                existing_title = _normalise(item.title)
                if len(existing_title) >= 12 and _is_near_duplicate(key, existing_title):
                    return item
        return None

    def has_similar(self, text: str, title: str = "", category: RequirementCategory | None = None) -> bool:
        return self.find_similar(text, title, category) is not None

    def touch(self) -> None:
        self.updated_at = utcnow()


class QAPair(BaseModel):
    session_id: str
    q_index: int
    subject: str
    question: str
    answer: str | None = None
    skipped: bool = False
    not_applicable: bool = False
    rationale: str = ""
    purpose: str = "agenda"
    round: int = 0
    created_at: str = Field(default_factory=utcnow)

    def to_jsonl(self) -> dict[str, Any]:
        return self.model_dump()


# --------------------------------------------------------------------------- consistency review
# Slice-1 shared contract (OpenSpec change ``add-consistency-check-review``, design D10). These
# models are persisted inside ``consistency_reports.report_json`` and referenced by the additive
# ``consistency`` block on the ``version`` event; they are NOT ``SessionState`` fields — the
# capability adds zero state-machine surface (zero new fields, await kinds, event types).


class ConsistencyStatement(BaseModel):
    """One side of a finding: where the compared text lives, and what it says.

    ``anchor`` is the most stable identifier available — a ledger item id, a register row key, or
    a heading span; ``section_id`` is the template section the text sits in when known.
    """

    section_id: str = ""
    anchor: str = ""
    text: str = ""
    version_sha256: str | None = None


class ConsistencyFinding(BaseModel):
    """One deterministic consistency signal carried by a report.

    ``kind`` is a tolerant string, not an enum: slice-1 producers emit ``section_changed``,
    ``ledger_field_conflict`` and ``duplicate_agreement`` only (design D10 — nine kinds with no
    producers is speculative). The reserved values (``numeric_conflict``, ``date_conflict``,
    ``enum_conflict``, ``owner_conflict``, ``baseline_conflict``, ``semantic_contradiction``,
    ``missing_trace``) are emitted only when a producer lands, and unknown values load
    unchanged so an old report stays readable after a kind is added. ``duplicate_agreement``
    is an overlap signal and is never auto-promoted to a contradiction.
    """

    id: str
    kind: str
    severity: Literal["blocker", "warning", "info"] = "info"
    audience: Literal["user", "internal"] = "user"
    statement_a: ConsistencyStatement | None = None
    statement_b: ConsistencyStatement | None = None
    detector: str = ""
    source_mode: Literal["interview", "final_gate", "post_edit", "deep_review"] = "post_edit"
    status: Literal["open", "acknowledged", "resolved", "superseded"] = "open"
    detected_at: str = Field(default_factory=utcnow)
    resolved_at: str | None = None


class ConsistencySectionDiff(BaseModel):
    """One section's entry in a changed-sections report.

    ``cover_date_only`` marks title-page volatility (the cover date and the status line, design
    D9): such sections stay listed but are excluded from the headline ``changed_count`` — the
    bytes honestly differ, the content does not.
    """

    section_id: str
    title: str = ""
    change_kind: Literal["added", "removed", "modified", "unchanged", "unknown"] = "unchanged"
    before_sha256: str | None = None
    after_sha256: str | None = None
    cover_date_only: bool = False


class ChangedSectionsReport(BaseModel):
    """The change-impact report a post-update rebuild persists with its deliver row.

    ``report_id`` is the canonical identity ``sha256(report_schema_version | mode | base_seq |
    base_sha256 | target_seq | target_sha256)`` — recomputation for an unchanged triple is an
    insert-or-ignore no-op (design D6); it stays ``None`` for a report whose target seq does not
    exist yet — the Mode 2 final-gate advisory persists with a target seq (OpenSpec change
    ``add-mode2-final-gate-advisory``, design D3). ``base`` is ``{row_seq, sha256, boundary, kind,
    version_label}`` or ``None`` when degraded; ``target`` is ``{seq, sha256, source,
    version_label}``. Findings persist inside ``report_json`` together with this model.
    """

    report_schema_version: int = 1
    report_id: str | None = None
    mode: str = "post_edit"
    base: dict[str, Any] | None = None
    target: dict[str, Any] | None = None
    seal_ref: dict[str, Any] | None = None
    degraded: bool = False
    status: Literal["complete", "incomplete", "degraded"] = "complete"
    incomplete_reason: str | None = None
    sections: list[ConsistencySectionDiff] = Field(default_factory=list)
    changed_section_ids: list[str] = Field(default_factory=list)
    changed_count: int = 0
    findings: list[ConsistencyFinding] = Field(default_factory=list)
    created_at: str = Field(default_factory=utcnow)

    @computed_field  # type: ignore[prop-decorator]  # pydantic's supported stacking; mypy's plugin is not enabled
    @property
    def complete(self) -> bool:
        """Derived (design contract): true only when ``status == "complete"``."""
        return self.status == "complete"


# --------------------------------------------------------------------------- helpers

#: Accent-tolerant character classes for the preamble regex. Keys cover both the plain and the
#: accented spelling, so a phrase stored with accents ("aquí tienes") still matches the unaccented
#: spelling models drop in prose ("Aqui tienes") and vice versa.
_ES_ACCENT_CLASS: dict[str, str] = {
    "a": "[aá]",
    "á": "[aá]",
    "e": "[eé]",
    "é": "[eé]",
    "i": "[ií]",
    "í": "[ií]",
    "o": "[oó]",
    "ó": "[oó]",
    "u": "[uú]",
    "ú": "[uú]",
    "n": "[nñ]",
    "ñ": "[nñ]",
}


def _es_preamble_pattern() -> str:
    """Expand the Spanish preamble phrases from :data:`CLEAN_MARKDOWN_PREAMBLES` into one regex.

    Each accented vowel gains its accented sibling as a character class and spaces become ``\\s+``,
    so "aquí tienes" also matches "AQUI TIENES" and "aqui tienes" — models drop accents in prose.
    """
    alternatives: list[str] = []
    for phrase in CLEAN_MARKDOWN_PREAMBLES["es"]:
        parts: list[str] = []
        for char in phrase:
            if char == " ":
                parts.append(r"\s+")
            elif char in _ES_ACCENT_CLASS:
                parts.append(_ES_ACCENT_CLASS[char])
            else:
                parts.append(re.escape(char))
        alternatives.append("".join(parts))
    return "|".join(alternatives)


_ES_PREAMBLE_RE = re.compile(rf"^({_es_preamble_pattern()})[^\n]{{0,60}}:?\s*\n+", re.I)


def clean_markdown(text: str) -> str:
    """Strip code fences / stray role prefixes a local model may wrap around real content.

        Also unwraps the JSON envelope some models insist on (``{"section_id": ..., "markdown": ...}``)
    even when asked for plain Markdown — but only when the whole reply is such an object, so a section
    that merely *quotes* a JSON sample is left alone.
    """
    if not text:
        return ""
    cleaned = text.strip()
    fence = re.match(r"^```[a-zA-Z]*\s*\n(?P<body>.*)\n?```\s*$", cleaned, re.S)
    if fence:
        cleaned = fence.group("body").strip()
    cleaned = re.sub(r"^(Here (is|are)[^\n]{0,60}):\s*\n+", "", cleaned, flags=re.I)
    # Spanish sessions: the writer wraps content in "Aquí tienes la sección:" style filler
    # (resolution C6). The English line above is untouched; Spanish filler never appears in
    # English output, so the strip runs unconditionally.
    cleaned = _ES_PREAMBLE_RE.sub("", cleaned)
    if cleaned.startswith("{"):
        from .jsonx import extract_json  # local import: jsonx is leaf-level, keep schemas import-light

        data = extract_json(cleaned)
        if isinstance(data, dict):
            for key in ("markdown", "body"):
                value = data.get(key)
                if isinstance(value, str) and len(value.strip()) >= 20:
                    return clean_markdown(value).strip()
    return cleaned


TriageResult.model_rebuild()
