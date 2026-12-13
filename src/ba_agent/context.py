"""Prompt context builders — the only way roles see session state.

Centralised on purpose: every step gets a *small, purpose-built* slice of state instead of the whole transcript
(v1 replayed everything through a shared ChromaDB memory). That keeps prompts inside a local model's window and
makes each step reproducible.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .i18n import CONTEXT_STRINGS, SECTION_ES, SUMMARY_HEADINGS, Language
from .schemas import SessionState, SummaryDoc


def coverage_table(state: SessionState) -> str:
    # Chrome localizes; subject names and status tokens are ledger content (design D3).
    strings = CONTEXT_STRINGS[state.language]
    if not state.subjects:
        return strings["no_subjects"]
    lines = []
    for subject in state.subjects:
        note = f" — {subject.notes}" if subject.notes else ""
        asked = strings["questions_asked"].format(count=subject.asked)
        lines.append(f"- {subject.name}: {subject.status} ({asked}){note}")
    return "\n".join(lines)


def requirements_rendered(state: SessionState, *, limit: int = 60) -> list[str]:
    """Every register row, prose only while the row count fits the budget.

    The old implementation sliced `[-limit:]`, so once a ledger passed 60 rows the *earliest* requirements —
    `FR-001`, the ones the traceability matrix and the diagrams anchor on — silently vanished from the writer and
    diagrammer prompts while nothing reported it (CR-31). Losing a body is cheaper than losing an id: past the
    limit the row keeps its identifier, category and title, and every row still appears.
    """
    rows = state.requirements()
    compact_first = len(rows) > limit
    acceptance_label = CONTEXT_STRINGS[state.language]["acceptance_label"]
    lines: list[str] = []
    for item in rows:
        category = item.category.value if item.category else "functional"
        priority = item.priority.value if item.priority else "-"
        head = f"- {item.id} [{category}/{priority}] {item.title}"
        if compact_first:
            lines.append(head)
            continue
        acceptance = f" | {acceptance_label} {'; '.join(item.acceptance)}" if item.acceptance else ""
        body = re.sub(r"\s+", " ", item.body or "").strip()
        lines.append(f"{head}: {body}{acceptance}")
    return lines


def _lines_for(state: SessionState, kinds: tuple[str, ...], *, limit: int = 60) -> list[str]:
    out: list[str] = []
    for item in state.ledger:
        if item.kind not in kinds:
            continue
        text = re.sub(r"\s+", " ", (item.body or item.title or "").strip())
        if text and text not in out:
            out.append(text)
    return out[-limit:]


def facts_lines(state: SessionState) -> list[str]:
    return _lines_for(state, ("fact", "decision"))


def risks_lines(state: SessionState) -> list[str]:
    return _lines_for(state, ("risk",))


def assumptions_lines(state: SessionState) -> list[str]:
    return _lines_for(state, ("assumption",))


def open_questions_lines(state: SessionState) -> list[str]:
    lines = _lines_for(state, ("open_question",))
    if state.summary:
        lines.extend(q for q in state.summary.open_questions if q not in lines)
    return lines[:30]


def answered_pairs(state: SessionState, limit: int = 8) -> list[dict[str, str]]:
    """The last answered question/answer pairs, oldest first, for the stakeholder persona.

    Consistency across an interview is the failure mode a persona alone cannot fix: asked "how many claims a
    month" at question 3 and again at question 19, a model without the history gives a different number and
    both become ledger rows. Eight pairs is the window the reference simulator uses (TFM_BA_GPT
    `HumanSimulator`), and answers are truncated because the persona only needs the shape of what was said.
    """
    pairs = [
        {"question": " ".join(q.text.split())[:300], "answer": " ".join((q.answer or "").split())[:400]}
        for q in state.questions
        if q.answer
    ]
    return pairs[-limit:]


def known_facts_lines(state: SessionState) -> list[str]:
    facts = list(state.plan.known_facts) if state.plan else []
    facts.extend(_lines_for(state, ("fact", "decision"), limit=25))
    unique: list[str] = []
    for fact in facts:
        text = re.sub(r"\s+", " ", (fact or "").strip())
        if text and text.lower() not in {u.lower() for u in unique}:
            unique.append(text)
    return unique[:40]


def ledger_digest(state: SessionState, *, limit: int = 120) -> str:
    """Compact full-ledger view for steps that need everything (critic, diagrammer)."""
    lines = [item.as_line() for item in state.ledger[-limit:]]
    return "\n".join(lines) if lines else CONTEXT_STRINGS[state.language]["empty_ledger"]


# --------------------------------------------------------------------------- summary rendering


def render_summary_markdown(summary: SummaryDoc | None, *, language: Language = "en") -> str:
    """Deterministic markdown from the structured summary — used by UI, approval card and deliverable.

    `language` selects the heading language from :data:`SUMMARY_HEADINGS`; the recorded content
    itself is never translated (design D3 — the summary mirrors what the stakeholder said).
    """
    if not summary:
        return ""
    headings = SUMMARY_HEADINGS[language]

    def block(title: str, items: Iterable[str]) -> list[str]:
        values = [re.sub(r"\s+", " ", (i or "").strip()) for i in items if (i or "").strip()]
        if not values:
            return []
        return [f"### {title}", "", *[f"- {value}" for value in values], ""]

    parts = [("# " + headings["title"]).format(project_name=summary.project_name).strip(), ""]
    if summary.objective:
        parts += [f"> **{headings['objective_label']}** {summary.objective}", ""]
    if summary.background:
        parts += ["### " + headings["background"], "", summary.background.strip(), ""]
    parts += block(headings["objectives"], summary.objectives)
    parts += block(headings["stakeholders"], summary.stakeholders)
    parts += block(headings["scope_in"], summary.scope_in)
    parts += block(headings["scope_out"], summary.scope_out)
    parts += block(headings["key_requirements"], summary.key_requirements)
    parts += block(headings["non_functional"], summary.non_functional)
    parts += block(headings["assumptions"], summary.assumptions)
    parts += block(headings["open_questions"], summary.open_questions)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parts)).strip() + "\n"


# --------------------------------------------------------------------------- transcript / excerpts


def transcript_lines(qa_rows: list[dict], *, limit: int = 40, language: Language = "en") -> list[str]:
    strings = CONTEXT_STRINGS[language]
    lines = []
    for row in qa_rows[-limit:]:
        subject = row.get("subject") or ""
        question = re.sub(r"\s+", " ", (row.get("question") or "").strip())
        if row.get("na"):
            answer_text = strings["not_applicable"]
        elif row.get("skipped"):
            answer_text = strings["skipped"]
        elif row.get("answer") is None:
            continue  # unanswered question, nothing to show the model
        else:
            answer_text = re.sub(r"\s+", " ", str(row.get("answer")).strip())
        lines.append(f"Q{row.get('q_index')} [{subject}] {question} → {answer_text}")
    return lines


def spec_excerpt(state: SessionState, max_chars: int = 6000) -> str:
    """Trimmed document for diagram/critic prompts.

    It used to carry only §1-§4, which is why the diagrammer invented actors: the personas (§5), the use cases
    the lanes walk through (§8) and the external systems (§11) are where the real participants live, and a
    swimlane summary built without them read `TBD` for every actor (CR-28).
    """
    preferred = [
        "introduction",
        "scope",
        "functional_requirements",
        "roles_personas",
        "non_functional_requirements",
        "use_cases",
        "integrations",
    ]
    chunks: list[str] = []
    used = 0
    for section_id in preferred:
        body = (state.sections.get(section_id) or "").strip()
        if not body:
            continue
        heading = _heading_for(section_id, state)
        piece = f"{heading}\n{body}"
        remaining = max_chars - used
        if remaining <= 200:
            break
        if len(piece) > remaining:
            piece = piece[:remaining].rsplit("\n", 1)[0] + "\n…"
        chunks.append(piece)
        used += len(piece)
    return "\n\n".join(chunks).strip()


def _heading_for(section_id: str, state: SessionState) -> str:
    from .spec import SECTION_BY_ID

    section = SECTION_BY_ID.get(section_id)
    if not section or not section.title:
        return ""
    title = section.title
    if state.language == "es":
        # The Spanish display title from the catalog wins; SPEC_TEMPLATE stays the English source.
        es_entry = SECTION_ES.get(section_id)
        if es_entry and es_entry[0]:
            title = es_entry[0]
    return f"## {title}"
