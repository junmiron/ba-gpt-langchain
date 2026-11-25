"""Interview roles: planning the agenda, asking the next question, judging coverage."""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..context import coverage_table, known_facts_lines
from ..events import Emitter, EventType, null_emitter
from ..prompts import render
from ..schemas import PlanResult, ProbeDecision, QuestionDraft, SessionState, SubjectSpec, question_is_duplicate
from ..services import Services, session_model
from ..spec import nfr_category_census

#: Kept from v1's ``interviewer_agent`` prompt — the 8-subject agenda was its best idea. If the model cannot
#: produce a plan (small quantised model, offline, schema failure) we still run a competent interview.
DEFAULT_SUBJECTS: tuple[str, ...] = (
    "Product Overview",
    "Objectives & KPIs",
    "Scope In and Out",
    "Users, Roles & Personas",
    "Business Processes",
    "Data & Integrations",
    "Non-Functional Requirements",
    "Constraints, Assumptions & Risks",
)


def _fallback_plan(state: SessionState) -> PlanResult:
    return PlanResult(
        project_name=state.title or "Untitled project",
        objective=(state.seed.strip().splitlines() or [""])[0][:200],
        summary=state.seed.strip()[:600],
        subjects=[
            SubjectSpec(name=name, why="Standard elicitation agenda.", priority="high" if index < 4 else "medium")
            for index, name in enumerate(DEFAULT_SUBJECTS)
        ],
        known_facts=[],
        assumptions=[],
    )


async def make_plan(services: Services, state: SessionState, *, emit: Emitter = null_emitter) -> PlanResult:
    cfg = services.config.interview
    knowledge_query = f"{state.seed[:400]}\nfunctional specification interview subjects"
    knowledge_context = await services.knowledge.context_block(knowledge_query, max_chars=2200)

    system, user = render(
        "plan",
        brief=state.seed,
        knowledge_context=knowledge_context,
        max_subjects_min=min(cfg.min_subjects, cfg.max_subjects),
        max_subjects=cfg.max_subjects,
        prior_lessons=[row["text"] for row in services.store.list_lessons(limit=8)],
    )
    result = await services.gateway.structured(
        PlanResult,
        system_prompt=system,
        user_prompt=user,
        role="plan",
        emit=emit,
        step="plan",
        model_override=session_model(state, "plan"),
    )

    plan = result.parsed if isinstance(result.parsed, PlanResult) else None
    if plan is None or not plan.subjects:
        await emit(
            EventType.WARNING,
            {
                "step": "plan",
                "role": "plan",
                "message": "could not build a tailored interview plan — falling back to the standard BA agenda",
                "detail": (result.error or "")[:300],
            },
        )
        return _fallback_plan(state)

    # Clamp the agenda to configured bounds, drop blanks and duplicates.
    cleaned: list[SubjectSpec] = []
    seen: set[str] = set()
    for subject in plan.subjects:
        name = " ".join((subject.name or "").split())[:80]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        cleaned.append(subject)
    cleaned = cleaned[: cfg.max_subjects]
    # Top a thin agenda up to the configured floor using the standard BA agenda, so a vague brief still gets a
    # competent interview. The floor comes from config — no magic number overriding an explicit min_subjects.
    target = min(cfg.min_subjects, cfg.max_subjects)
    for name in DEFAULT_SUBJECTS:
        if len(cleaned) >= target:
            break
        if name.lower() not in seen:
            cleaned.append(SubjectSpec(name=name, why="Standard elicitation agenda.", priority="medium"))
            seen.add(name.lower())
    plan.subjects = cleaned
    return plan


#: How many previously asked questions the question prompt is allowed to carry.
QUESTION_WINDOW = 14


def previous_questions(state: SessionState, limit: int = QUESTION_WINDOW) -> list[str]:
    """The anti-repetition list for the next question.

    Two things the naive version got wrong. Building it as `[unresolved] + [all]` put every open
    question in the prompt *twice*, and the `[-limit:]` window then cut the open questions off the
    head once the interview exceeded *limit* — precisely the questions a follow-up is most likely to
    re-ask. Open questions are de-duplicated and kept ahead of the window budget; answered questions
    fill the remainder from the most recent backwards.
    """
    seen: set[str] = set()
    open_ones: list[str] = []
    answered: list[str] = []
    for question in state.questions:
        key = " ".join(question.text.split()).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        (answered if question.resolved else open_ones).append(question.text)

    budget = max(0, limit - len(open_ones))
    return (open_ones + answered[-budget:])[:limit]


#: One gap round asks `interview.max_gap_questions_per_round`; proposing much more is noise for the analyst and
#: burns retrieval tokens on questions the round cannot spend.
GAP_CANDIDATE_LIMIT = 6
_QUESTION_STARTERS = (
    "what",
    "how",
    "who",
    "which",
    "when",
    "where",
    "why",
    "can",
    "could",
    "do",
    "does",
    "is",
    "are",
    "have",
    "has",
    "should",
    "would",
    "tell",
    "list",
    "describe",
    "name",
)


#: The stem of every checklist-category ask, named because the tests and any later measurement have to recognise
#: the question the engine asked without copying the whole sentence. `category_question` is the only producer.
CATEGORY_QUESTION_PHRASE = "What has to hold for"


def category_question(category: str) -> str:
    """The question a quality-attribute category with no requirement behind it deserves.

    Phrased for a stakeholder, not for the writer: the ask is the requirement *and* the evidence, because a coverage
    floor met by an unmeasurable NFR is the failure `docs/baseline/09` §2 measured.
    """
    return (
        f"{CATEGORY_QUESTION_PHRASE} {category} in this system, who decides when it is good enough, "
        f"and how would we know we are meeting it?"
    )


def corpus_question_lines(text: str, *, limit: int = 8) -> list[str]:
    """Question-shaped lines from retrieved corpus text.

    The pinned corpus is largely question lists ("11 Effective Questions…", "Business Analyst questions for functional
    requirements interviews"), so its own wording is available for the gap round instead of the analyst inventing a
    generic ask. One line, no markdown bullets, no fragments under 15 characters.
    """
    out: list[str] = []
    for match in re.findall(r"[^\n?]{15,240}\?", text or ""):
        line = " ".join(match.split()).lstrip("-*0123456789.) \t")
        if line.lower().split(" ", 1)[0].rstrip(":") in _QUESTION_STARTERS:
            out.append(line)
        if len(out) >= limit:
            break
    return out


def gap_candidate_questions(
    state: SessionState,
    *,
    checklist: Sequence[str] | None = None,
    corpus_lines: Sequence[str] = (),
    limit: int = GAP_CANDIDATE_LIMIT,
) -> list[str]:
    """Candidate gap-round questions: the checklist's untouched categories and the corpus's own questions, minus
    everything the interview already asked (task 4.5).

    Two failure modes this covers, both measured: without the checklist the analyst re-asks the subjects it already
    likes (the phase-3 pair asked about scope five times and never asked about availability once), and without the
    corpus it re-words its own generic ask each round. `previous_questions` is the same anti-repetition list the
    interview prompt uses, and the duplicate test is `question_is_duplicate` — the guard that caught a real model
    re-asking Q1 as Q2 in spite of being told not to.
    """
    asked = [text for text in previous_questions(state, limit=max(1, len(state.questions))) if text.strip()]
    touched, untouched = nfr_category_census(state, checklist=checklist)
    #: The names the duplicate guard is allowed to treat as different asks (see `question_is_duplicate`).
    universe = touched + untouched
    candidates = [category_question(category) for category in untouched] + [
        line.strip() for line in corpus_lines if line.strip()
    ]

    out: list[str] = []
    for text in candidates:
        if any(question_is_duplicate(text, prior, asked, distinct_subjects=universe) for prior in asked + out):
            continue
        out.append(text)
        if len(out) >= limit:
            break
    return out


async def next_question(
    services: Services, state: SessionState, subject_name: str, *, emit: Emitter = null_emitter
) -> QuestionDraft | None:
    subject = next((s for s in state.subjects if s.name == subject_name), None)
    if subject is None:
        return None

    asked = previous_questions(state)
    knowledge_query = " ".join(
        filter(
            None,
            [
                (state.plan.objective if state.plan else ""),
                subject.name,
                " ".join(known_facts_lines(state)[:6]),
            ],
        )
    )[:500]
    knowledge_context = await services.knowledge.context_block(knowledge_query, max_chars=1800)

    system, user = render(
        "question",
        project_name=(state.plan.project_name if state.plan else state.title),
        objective=(state.plan.objective if state.plan else ""),
        brief=state.seed[:2500],
        subject=subject,
        coverage_table=coverage_table(state),
        known_facts=known_facts_lines(state),
        previous_questions=asked,
        asked_count=subject.asked,
        max_questions=services.config.interview.max_questions_per_subject,
        knowledge_context=knowledge_context,
    )
    result = await services.gateway.structured(
        QuestionDraft,
        system_prompt=system,
        user_prompt=user,
        role="interview",
        emit=emit,
        step=f"question:{subject.name}",
        model_override=session_model(state, "interview"),
    )
    draft = result.parsed if isinstance(result.parsed, QuestionDraft) else None
    if draft is None or not draft.question.strip():
        await emit(
            EventType.WARNING,
            {
                "step": f"question:{subject.name}",
                "role": "interview",
                "message": "no question generated — marking the subject as covered instead of stalling",
                "detail": (result.error or "")[:300],
            },
        )
        return None

    # Guard against a model that ignores "one question" and sends a paragraph.
    text = " ".join(draft.question.split())
    if len(text) > 420:
        text = text[:417].rstrip() + "…"
    draft.question = text
    return draft


async def probe_coverage(
    services: Services,
    state: SessionState,
    subject_name: str,
    question_text: str,
    answer_text: str,
    *,
    emit: Emitter = null_emitter,
) -> ProbeDecision:
    """Decide whether to follow up. On any failure we treat the subject as covered — never stall the interview."""
    subject = next((s for s in state.subjects if s.name == subject_name), None)
    max_questions = services.config.interview.max_questions_per_subject
    if subject is not None and subject.asked >= max_questions:
        return ProbeDecision(covered=True, reason="question budget for this subject exhausted")

    subject_ledger = [item.as_line() for item in state.ledger if item.subject == subject_name][-12:]
    next_subject = next((s.name for s in state.subjects if s.name != subject_name and not s.closed), "")
    system, user = render(
        "probe",
        subject=subject or SubjectSpec(name=subject_name),
        question=question_text,
        answer=answer_text[:3000],
        subject_ledger=subject_ledger,
        asked_count=(subject.asked if subject else 1),
        max_questions=max_questions,
        next_subject=next_subject,
        brief=state.seed[:2500],
        objective=state.plan.objective if state.plan else "",
        known_facts=known_facts_lines(state),
        previous_questions=previous_questions(state),
    )
    result = await services.gateway.structured(
        ProbeDecision,
        system_prompt=system,
        user_prompt=user,
        role="interview",
        emit=emit,
        step=f"probe:{subject_name}",
        model_override=session_model(state, "interview"),
    )
    decision = result.parsed if isinstance(result.parsed, ProbeDecision) else None
    if decision is None:
        await emit(
            EventType.WARNING,
            {
                "step": f"probe:{subject_name}",
                "role": "interview",
                "message": "coverage probe unavailable — treating the subject as covered and moving on (degraded)",
                "detail": (result.error or "")[:300],
            },
        )
        return ProbeDecision(covered=True, reason="coverage probe unavailable — moving on")
    return decision
