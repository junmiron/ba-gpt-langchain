"""Analysis roles: answer triage → ledger, gap analysis, stakeholder summary."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from ..context import (
    assumptions_lines,
    facts_lines,
    known_facts_lines,
    open_questions_lines,
    render_summary_markdown,
    requirements_rendered,
    risks_lines,
    transcript_lines,
)
from ..events import Emitter, EventType, null_emitter
from ..i18n import ROLE_STRINGS, STOPWORDS_ES, Language, fold_accents
from ..knowledge import chunk_text
from ..prompts import render
from ..schemas import (
    GapAnalysis,
    GapItem,
    LedgerItem,
    LedgerKind,
    ProbeDecision,
    SessionState,
    SourceChannel,
    SubjectSpec,
    SubjectState,
    SummaryDoc,
    TriageResult,
    TurnAnalysis,
)
from ..services import Services, session_model
from . import interview


def merge_triage(
    state: SessionState,
    result: TriageResult,
    *,
    subject_name: str,
    q_index: int | None,
    source_channel: SourceChannel = "human",
) -> list[LedgerItem]:
    """Deterministically fold a triage result into the ledger (dedup + ids). Returns the added items."""
    added: list[LedgerItem] = []

    for text in result.facts:
        clean = " ".join((text or "").split())
        if not clean or state.has_similar(clean):
            continue
        item = LedgerItem(
            id=state.mint_id("fact"),
            kind="fact",
            body=clean,
            subject=subject_name,
            source_q=q_index,
            source_channel=source_channel,
        )
        state.ledger.append(item)
        added.append(item)

    for draft in result.requirements:
        description = " ".join((draft.description or "").split())
        title = " ".join((draft.title or "").split())[:120]
        if not description and not title:
            continue
        body = description or title
        criteria = [" ".join(a.split()) for a in draft.acceptance_criteria if a and a.strip()]
        restated = state.find_similar(body, title, draft.category)
        if restated is not None:
            # Not a second ledger row, and not a discard either: the restatement refines the row it repeats.
            # `Broker claim submission` and `Broker claim submission with attachments` arrived as FR-004 and FR-011
            # from two subjects, and dropping the later one would have dropped the attachment criteria with it.
            restated.absorb(
                title=title or body[:60],
                acceptance=criteria,
                baseline=draft.baseline,
                owner=draft.owner,
                cadence=draft.cadence,
            )
            continue
        item = LedgerItem(
            id=state.new_requirement_id(draft.category),
            kind="requirement",
            title=title or body[:60],
            body=body,
            category=draft.category,
            priority=draft.priority,
            acceptance=criteria,
            baseline=" ".join((draft.baseline or "").split()),
            owner=" ".join((draft.owner or "").split()),
            cadence=" ".join((draft.cadence or "").split()),
            subject=subject_name,
            source_q=q_index,
            source_channel=source_channel,
            #: Task 5.1: whose words these are, recorded at the moment the answer is triaged. The document's Source
            #  cell (`_source_label`) and `claim_provenance` both read this; before now nothing wrote it, so every
            #  row in every live run censused as `said` (docs/baseline/09 §5, tasks 5.2).
            provenance=draft.origin,
        )
        state.ledger.append(item)
        added.append(item)

    for risk_draft in result.risks:
        clean = " ".join((risk_draft.risk or "").split())
        if not clean or state.has_similar(clean):
            continue
        item = LedgerItem(
            id=state.mint_id("risk"),
            kind="risk",
            body=clean,
            impact=" ".join((risk_draft.impact or "").split()),
            severity=risk_draft.severity,
            subject=subject_name,
            source_q=q_index,
            source_channel=source_channel,
            provenance=risk_draft.origin,
        )
        state.ledger.append(item)
        added.append(item)

    for constraint_draft in result.constraints:
        clean = " ".join((constraint_draft.constraint or "").split())
        if not clean or state.has_similar(clean):
            continue
        item = LedgerItem(
            id=state.mint_id("constraint"),
            kind="constraint",
            body=clean,
            impact=" ".join((constraint_draft.impact or "").split()),
            constraint_type=" ".join((constraint_draft.type or "").split()).title(),
            subject=subject_name,
            source_q=q_index,
            source_channel=source_channel,
            provenance=constraint_draft.origin,
        )
        state.ledger.append(item)
        added.append(item)

    grouped: tuple[tuple[LedgerKind, list[Any]], ...] = (
        ("assumption", result.assumptions),
        ("decision", result.decisions),
    )
    for kind, values in grouped:
        for entry in values:
            # `AssumptionDraft`/`DecisionDraft`, but a lenient validator may hand back the bare-string shape
            # when a small model answered that way; both shapes are accepted here so the row is never lost.
            if isinstance(entry, str):
                clean = " ".join(entry.split())
            elif kind == "assumption":
                clean = " ".join(entry.assumption.split())
            else:
                clean = " ".join(entry.decision.split())
            if not clean or state.has_similar(clean):
                continue
            item = LedgerItem(
                id=state.mint_id(kind),
                kind=kind,
                body=clean,
                subject=subject_name,
                source_q=q_index,
                source_channel=source_channel,
                provenance=getattr(entry, "origin", "said"),
            )
            state.ledger.append(item)
            added.append(item)

    # `coverage_note` deliberately writes no register row (design Pillar 4): the note is one model's sentence
    # about what is still unclear, produced once per answer. A live arm turned 16 answers into 236 open-question
    # rows with 45 exact duplicates that way (docs/baseline/09 §2 and the arms postmortem), and §14 of the
    # deliverable is supposed to list what the *checkers* could not close — the deterministic coverage floors
    # (`coverage_gap_lines`), the unasked review blockers, and the exhausted gap rounds. The note still earns
    # its place: the engine puts it on the subject that produced it, where the open-gap diagnostic reads it.
    return added


async def triage(
    services: Services,
    state: SessionState,
    subject_name: str,
    question_text: str,
    answer_text: str,
    *,
    question_id: int | None = None,
    source_channel: SourceChannel = "transcript",
    emit: Emitter = null_emitter,
) -> list[LedgerItem]:
    """Structure one input into the ledger, without judging coverage (see `analyze_turn` for that).

    `source_channel` defaults to `transcript` because the interview path now runs through `analyze_turn`;
    a caller that reuses this for an answered question should pass the channel it is really in.
    """
    existing_titles = [item.title for item in state.requirements()][-40:]
    system, user = render(
        "triage",
        subject=type("S", (), {"name": subject_name})(),
        question=question_text,
        answer=answer_text[:3500],
        existing_titles=existing_titles,
        language=state.language,
    )
    result = await services.gateway.structured(
        TriageResult,
        system_prompt=system,
        user_prompt=user,
        role="triage",
        emit=emit,
        step=f"triage:{subject_name}",
        model_override=session_model(state, "triage"),
    )
    parsed = result.parsed if isinstance(result.parsed, TriageResult) else None
    if parsed is None:
        await emit(
            EventType.WARNING,
            {
                "step": f"triage:{subject_name}",
                "role": "triage",
                "message": "answer could not be structured — stored verbatim as a fact so nothing is lost",
                "detail": (result.error or "")[:300],
            },
        )
        return _store_verbatim(state, subject_name, answer_text)

    added = merge_triage(state, parsed, subject_name=subject_name, q_index=question_id, source_channel=source_channel)
    if added:
        await emit(
            EventType.LEDGER,
            {
                "step": f"triage:{subject_name}",
                "role": "triage",
                "subject": subject_name,
                "added": [
                    {
                        "id": i.id,
                        "kind": i.kind,
                        "title": i.title,
                        "body": i.body[:180],
                        "provenance": i.provenance,
                        "source_channel": i.source_channel,
                    }
                    for i in added
                ],
            },
        )
    return added


def _store_verbatim(
    state: SessionState, subject_name: str, answer_text: str, *, source_channel: SourceChannel = "human"
) -> list[LedgerItem]:
    """Keep an answer the model could not structure, so a failed call loses nothing but the shape.

    Shared by the two extraction paths (`triage` for a transcript chunk, `analyze_turn` for an interview
    answer): the verbatim fact is the floor, and it is the same floor in both.
    """
    clean = " ".join((answer_text or "").split())[:900]
    if clean and not state.has_similar(clean):
        item = LedgerItem(
            id=state.mint_id("fact"), kind="fact", body=clean, subject=subject_name, source_channel=source_channel
        )
        state.ledger.append(item)
        return [item]
    return []


async def analyze_turn(
    services: Services,
    state: SessionState,
    subject_name: str,
    question_text: str,
    answer_text: str,
    *,
    question_id: int | None = None,
    source_channel: SourceChannel = "human",
    emit: Emitter = null_emitter,
) -> tuple[list[LedgerItem], ProbeDecision]:
    """Structure one answer AND decide whether the subject needs another question — in one model call.

    Both halves read the same payload: subject, question, answer, and the rows already gathered for that
    subject. Running them as two steps doubled the cheapest calls in the run (design Pillar 3, 10-30 per
    run), and the second one could contradict the first because neither saw the other's output.

    On failure the answer is kept verbatim and the subject counts as covered, matching what the coverage
    probe did when it could not answer: an unusable judgement must not spin the interview on one subject.
    """
    cfg = services.config.interview
    subject = next((s for s in state.subjects if s.name == subject_name), None)
    system, user = render(
        "turn",
        subject=subject or SubjectSpec(name=subject_name),
        question=question_text,
        answer=answer_text[:3500],
        existing_titles=[item.title for item in state.requirements()][-40:],
        subject_ledger=[item.as_line() for item in state.ledger if item.subject == subject_name][-12:],
        asked_count=(subject.asked if subject else 1),
        max_questions=cfg.max_questions_per_subject,
        next_subject=next((s.name for s in state.subjects if s.name != subject_name and not s.closed), ""),
        brief=state.seed[:2500],
        objective=state.plan.objective if state.plan else "",
        known_facts=known_facts_lines(state),
        previous_questions=interview.previous_questions(state),
        language=state.language,
    )
    result = await services.gateway.structured(
        TurnAnalysis,
        system_prompt=system,
        user_prompt=user,
        role="triage",
        emit=emit,
        step=f"turn:{subject_name}",
        model_override=session_model(state, "triage"),
    )
    parsed = result.parsed if isinstance(result.parsed, TurnAnalysis) else None
    if parsed is None:
        await emit(
            EventType.WARNING,
            {
                "step": f"turn:{subject_name}",
                "role": "triage",
                "message": "answer could not be structured (degraded) — stored verbatim as a fact, and the subject is treated as covered",
                "detail": (result.error or "")[:300],
            },
        )
        return (
            _store_verbatim(state, subject_name, answer_text, source_channel=source_channel),
            ProbeDecision(covered=True, reason="turn analysis unavailable — moving on"),
        )

    # CR-29: `source_q` pointed at the question COUNT at extraction time, not at the question being
    # answered — so a row traced to whatever number the interview had reached, and the traceability
    # appendix named a question that was not the one the fact came from.
    added = merge_triage(
        state, parsed.triage_result, subject_name=subject_name, q_index=question_id, source_channel=source_channel
    )
    # A judgement with no `reason` but a coverage note is the common local-model shape; carrying the note
    # across keeps the subject's own diagnostic ("Volume per month still unknown") instead of losing the one
    # sentence that says why the subject was left open.
    decision = parsed.decision
    if not (decision.reason or "").strip():
        decision = decision.model_copy(update={"reason": " ".join((parsed.coverage_note or "").split())})
    if added:
        await emit(
            EventType.LEDGER,
            {
                "step": f"turn:{subject_name}",
                "role": "triage",
                "subject": subject_name,
                "added": [
                    {
                        "id": i.id,
                        "kind": i.kind,
                        "title": i.title,
                        "body": i.body[:180],
                        "provenance": i.provenance,
                        "source_channel": i.source_channel,
                    }
                    for i in added
                ],
            },
        )
    return added, decision


async def ingest_transcript(
    services: Services, state: SessionState, *, emit: Emitter = null_emitter
) -> tuple[list[LedgerItem], list[str]]:
    """Seed the ledger from an uploaded elicitation transcript (Phase 3 parity with the AutoGen sibling).

    The transcript is chunked with the same structure-aware splitter the knowledge base uses, and each chunk
    goes through the *same* triage role as an interview answer — so transcript-derived requirements are shaped
    and deduped exactly like answered ones. Nothing is invented: if triage fails, the chunk is kept verbatim
    as a fact.

    Returns ``(added_items, chunks)``. The chunks come back because the engine needs them to decide which
    agenda subjects the transcript actually answered — counting ledger entries alone under-counts, since the
    dedup guard collapses several chunks that said the same thing.
    """
    cfg = services.config.interview
    text = (state.transcript or "").strip()
    if not text:
        return [], []

    chunks = chunk_text(text, chunk_size=cfg.transcript_chunk_chars, overlap=0, heading_aware=True)
    chunks = [c for c in chunks if c.strip()][: cfg.max_transcript_chunks]
    if not chunks:
        return [], []

    if len(chunks) == cfg.max_transcript_chunks:
        await emit(
            EventType.WARNING,
            {
                "step": "transcript",
                "message": f"transcript truncated to {cfg.max_transcript_chunks} chunks "
                f"({len(text)} characters) — the rest is not triaged",
            },
        )

    added: list[LedgerItem] = []
    for index, chunk in enumerate(chunks, start=1):
        items = await triage(
            services,
            state,
            subject_name="transcript",
            question_text=f"Transcript excerpt {index} of {len(chunks)}",
            answer_text=chunk,
            emit=emit,
        )
        added.extend(items)

    await emit(
        EventType.LEDGER,
        {
            "step": "transcript",
            "message": f"seeded {len(added)} ledger entr(ies) from the transcript "
            f"({len(chunks)} excerpt(s), {len(text)} characters)",
            "added": len(added),
        },
    )
    return added, chunks


_STOPWORDS = frozenset(
    {
        "the",
        "this",
        "that",
        "with",
        "from",
        "into",
        "about",
        "which",
        "there",
        "their",
        "they",
        "have",
        "been",
        "will",
        "would",
        "should",
        "must",
        "also",
        "such",
        "other",
        "more",
        "some",
        "system",
        "process",
        "current",
        "currently",
        "need",
        "needs",
        "require",
        "requires",
        "subject",
        "answer",
        "because",
        "however",
        "within",
        "without",
        "these",
        "those",
        "when",
        "what",
        "how",
        "why",
        "and",
        "for",
        "are",
        "was",
        "were",
        "has",
        "had",
        "does",
        "did",
        "any",
        "not",
        "but",
        "can",
        "could",
        "may",
        "might",
        "shall",
        "per",
        "via",
        "our",
        "you",
    }
)

#: The English list and :data:`ba_agent.i18n.STOPWORDS_ES` share no word, so filtering subject terms by the
#: union keeps every English term the English list keeps while also stripping Spanish function words
#: (design add-spanish-support §5).
_STOPWORDS_ALL = _STOPWORDS | frozenset(STOPWORDS_ES)


def subject_terms(subject: SubjectState) -> set[str]:
    """The distinctive words that identify what an agenda subject is actually about.

    Tokens are Unicode word characters of four or more, accent-folded, and filtered by the stopword union: an
    `es` subject name such as "Resumen del Producto" yields ``{"resumen", "producto"}``, and folding lets the
    same terms match accented transcript chunks in :func:`transcript_covered_subjects`.
    """
    text = f"{subject.name} {subject.why}".lower()
    tokens = (fold_accents(token) for token in re.findall(r"[^\W_]{4,}", text))
    return {token for token in tokens if token not in _STOPWORDS_ALL}


def transcript_covered_subjects(subjects: Sequence[SubjectState], chunks: Sequence[str], threshold: int) -> list[str]:
    """Subjects the transcript demonstrably addresses — evidence, not assumption.

    Evidence is counted as (excerpt x distinct subject term) pairs, with plural stemming, so one chunk that
    says "the product overview" scores 2 and a chunk that mentions nothing relevant scores 0. A subject stays
    open below `threshold`: a transcript that only talked about volumes must not silence the questions about
    scope.
    """
    covered: list[str] = []
    minimum = max(1, int(threshold))
    for subject in subjects:
        terms = subject_terms(subject)
        if not terms:
            continue
        hits = 0
        for chunk in chunks:
            # Folded like the subject terms, so an accented chunk ("producción") matches the folded term.
            lowered = fold_accents(chunk.lower())
            matched = {
                term
                for term in terms
                if term in lowered or (term.endswith("s") and len(term) > 4 and term[:-1] in lowered)
            }
            hits += len(matched)
        if hits >= minimum:
            covered.append(subject.name)
    return covered


async def gap_analysis(
    services: Services,
    state: SessionState,
    deterministic_gaps: list[str],
    *,
    nfr_categories: Sequence[str] | None = None,
    emit: Emitter = null_emitter,
) -> list[GapItem]:
    cfg = services.config.interview
    # WP4 (phase 3): the corpus is what tells the analyst which concerns a project of this kind has that this one
    # has not mentioned, so the block travels with the deterministic gaps. Phase 2 shipped this prompt without it
    # and a run with 3 requirements in the ledger passed as "100 % coverage" (docs/baseline/08 §3).
    gap_query = " ".join(
        [
            (state.plan.objective if state.plan else state.title),
            *deterministic_gaps,
            *[s.name for s in state.subjects if s.status != "covered"],
        ]
    )[:400]
    knowledge_block = await services.knowledge.answer_context(
        state,
        gap_query,
        kind="gaps",
        max_chars=services.config.knowledge.knowledge_block_chars_gaps,
    )
    #: Task 4.5: the round's candidate questions come from the generated checklist and the corpus's own question sets,
    #  minus everything already asked. They join the deterministic gaps because that list is both the analyst's seed
    #  set and the fallback when the model returns nothing — so a category the register never touched still reaches
    #  the stakeholder as a question instead of staying a line in a review report.
    candidates = interview.gap_candidate_questions(
        state,
        checklist=nfr_categories,
        corpus_lines=interview.corpus_question_lines(knowledge_block),
        limit=2 * max(3, int(cfg.max_gap_questions_per_round)),
    )
    deterministic_gaps = deterministic_gaps + [c for c in candidates if c not in deterministic_gaps]
    system, user = render(
        "gaps",
        project_name=(state.plan.project_name if state.plan else state.title),
        objective=(state.plan.objective if state.plan else ""),
        brief=state.seed[:2000],
        coverage_table="\n".join(f"- {s.name}: {s.status}" for s in state.subjects) or "(none)",
        deterministic_gaps=deterministic_gaps,
        requirements=requirements_rendered(state),
        facts=facts_lines(state),
        knowledge_context=knowledge_block,
        max_questions=cfg.max_gap_questions_per_round,
        language=state.language,
    )
    result = await services.gateway.structured(
        GapAnalysis,
        system_prompt=system,
        user_prompt=user,
        role="interview",
        emit=emit,
        step="gap_analysis",
        model_override=session_model(state, "interview"),
    )
    parsed = result.parsed if isinstance(result.parsed, GapAnalysis) else None
    if parsed is None:
        # Deterministic findings are still actionable questions — use them rather than inventing nothing.
        await emit(
            EventType.WARNING,
            {
                "step": "gap_analysis",
                "role": "interview",
                "message": "gap analysis unavailable — using the deterministic checker's gaps only (degraded)",
                "detail": (result.error or "")[:300],
            },
        )
        return _deterministic_items(
            deterministic_gaps, cfg.max_gap_questions_per_round, guarantee=candidates, language=state.language
        )

    gaps = [g for g in parsed.gaps if (g.question or "").strip()][: cfg.max_gap_questions_per_round]
    if not gaps and deterministic_gaps:
        # An analyst that answers "nothing is missing" has not cancelled what the checker measured. Before this, a
        # successful-but-empty answer dropped the deterministic list — including the coverage shortfalls and the
        # checklist categories task 4.5 put in it — and the clarify round went straight to SUMMARY without asking
        # about a single untouched category. A model may legitimately prefer its own gaps to the checker's, and it
        # still gets them: only an empty answer falls back.
        await emit(
            EventType.WARNING,
            {
                "step": "gap_analysis",
                "role": "interview",
                "message": "gap analysis proposed no gaps — using the deterministic checker's gaps only",
                "detail": f"{len(deterministic_gaps)} measured gap(s) would otherwise be dropped",
            },
        )
        return _deterministic_items(
            deterministic_gaps, cfg.max_gap_questions_per_round, guarantee=candidates, language=state.language
        )
    return gaps


def _deterministic_items(
    deterministic_gaps: list[str], limit: int, *, guarantee: Sequence[str] = (), language: Language = "en"
) -> list[GapItem]:
    """The checker's gaps as question items — the answer when the model gives the round nothing to ask.

    `guarantee` (task 4.5's candidates) gets a slot even though it sits at the tail of the list: the leading
    coverage lines are aggregates ("3 of 19 categories touched") and name nothing a stakeholder can answer, so a
    round that spends all its questions on them asks nothing actionable. The first finding keeps its place — with a
    limit of 1 the worst shortfall still wins.
    """
    chosen = list(deterministic_gaps[:limit])
    for wanted in guarantee:
        if wanted in chosen:
            continue
        if len(chosen) < limit:
            chosen.append(wanted)
            continue
        for slot in range(len(chosen) - 1, 0, -1):
            if chosen[slot] not in guarantee:
                chosen[slot] = wanted
                break
        break
    strings = ROLE_STRINGS[language]
    return [
        GapItem(subject=strings["clarification_subject"], question=gap, why=strings["checker_why"]) for gap in chosen
    ]


def deterministic_summary(state: SessionState) -> SummaryDoc:
    """Ledger projection used when the model cannot produce a summary — approval can still happen."""
    plan = state.plan
    requirements = state.requirements()
    # The role-word scan recognizes the Spanish spellings too: a Spanish transcript says "usuario",
    # not "user", and the fallback summary must still surface the stakeholder lines.
    stakeholders = [
        line
        for line in facts_lines(state)
        if re.search(r"\b(role|user|persona|team|admin|rol|usuario|equipo|administrador)\b", line.lower())
    ]
    return SummaryDoc(
        project_name=(plan.project_name if plan else state.title),
        objective=(plan.objective if plan else ""),
        background="\n".join(
            filter(
                None,
                [
                    (plan.summary if plan else state.seed[:400]),
                    *[
                        ROLE_STRINGS[state.language]["functional_requirement_line"].format(id=r.id, body=r.body)
                        for r in requirements
                        if r.category and r.category.value == "functional"
                    ][:12],
                ],
            )
        ),
        objectives=[(plan.objective if plan and plan.objective else "")][:1],
        stakeholders=stakeholders[:8],
        # Scope comes from explicit in-scope facts only. Stuffing functional requirement bodies here made the
        # scope-gap check pass on a degraded run even though the boundary was never discussed.
        scope_in=[],
        scope_out=[],
        key_requirements=[f"{r.id} {r.title or r.body}" for r in requirements[:12]],
        non_functional=[r.body for r in requirements if r.category and r.category.value == "non_functional"][:8],
        assumptions=assumptions_lines(state)[:8],
        open_questions=open_questions_lines(state)[:8],
    )


async def summarise(services: Services, state: SessionState, *, emit: Emitter = null_emitter) -> SummaryDoc:
    qa_rows = services.store.list_qa(state.session_id)
    system, user = render(
        "summary",
        project_name=(state.plan.project_name if state.plan else state.title),
        objective=(state.plan.objective if state.plan else ""),
        brief=state.seed[:2000],
        requirements=requirements_rendered(state),
        facts=facts_lines(state) + assumptions_lines(state),
        risks=risks_lines(state),
        transcript=transcript_lines(qa_rows, limit=40, language=state.language),
        language=state.language,
    )
    result = await services.gateway.structured(
        SummaryDoc,
        system_prompt=system,
        user_prompt=user,
        role="summary",
        emit=emit,
        step="summary",
        model_override=session_model(state, "summary"),
    )
    summary = result.parsed if isinstance(result.parsed, SummaryDoc) else None
    if summary is None or not (summary.key_requirements or summary.background):
        await emit(
            EventType.WARNING,
            {
                "step": "summary",
                "role": "summary",
                "message": "model summary unavailable — generated one directly from the requirements ledger",
                "detail": (result.error or "")[:300],
            },
        )
        return deterministic_summary(state)

    if not summary.project_name:
        summary.project_name = state.plan.project_name if state.plan else state.title
    return summary


__all__ = ["deterministic_summary", "gap_analysis", "merge_triage", "render_summary_markdown", "summarise", "triage"]
