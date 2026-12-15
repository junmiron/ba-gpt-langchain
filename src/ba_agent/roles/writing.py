"""Writing roles: one section at a time, plus the use-case and glossary specialists.

v1 asked for the entire FSD in a single generation — which is exactly what small local models are bad at (they
truncate, skip sections and invent ids). Here each call writes ~250 words with the ledger as its only source of
truth, and the assembler (:mod:`ba_agent.spec`) owns document structure.
"""

from __future__ import annotations

import re

from ..context import (
    assumptions_lines,
    facts_lines,
    ledger_digest,
    open_questions_lines,
    render_summary_markdown,
    requirements_rendered,
    risks_lines,
)
from ..events import Emitter, EventType, null_emitter
from ..i18n import ASSEMBLY_CHROME_ES, SECTION_ES
from ..prompts import render
from ..schemas import SessionState, clean_markdown
from ..services import Services, session_model
from ..spec import SectionSpec, ensure_notation_rows, glossary_to_table, outline_text


def _summary_block(state: SessionState) -> str:
    rendered = render_summary_markdown(state.summary, language=state.language).strip()
    if rendered:
        return rendered[:4000]
    return "(no approved summary — work directly from the ledger)"


async def write_section(
    services: Services,
    state: SessionState,
    section: SectionSpec,
    *,
    extra_instructions: str = "",
    emit: Emitter = null_emitter,
) -> str:
    # An `es` session writes Spanish display headings, so the model sees the Spanish section spec and the
    # heading strip below recognises both spellings (design add-spanish-support §5, D5: state-derived
    # language). An `en` session keeps the template's English spec byte-identically — the es override must
    # never reach an English drafting prompt (fix-es-spec-language-leak task 4.1).
    es_title, es_guidance = SECTION_ES.get(section.id, ("", "")) if state.language == "es" else ("", "")
    system, user = render(
        "section",
        section={
            "id": section.id,
            "title": es_title or section.title,
            "guidance": es_guidance or section.guidance,
        },
        project_name=(state.plan.project_name if state.plan else state.title),
        objective=(state.plan.objective if state.plan else ""),
        summary_block=_summary_block(state),
        requirements=requirements_rendered(state),
        facts=facts_lines(state) + assumptions_lines(state),
        risks=risks_lines(state),
        open_questions=open_questions_lines(state),
        outline=outline_text(section.id),
        knowledge_context=await services.knowledge.context_block(f"{section.title} {state.seed[:200]}", max_chars=1600),
        target_words=section.target_words,
        extra_instructions=extra_instructions,
        language=state.language,
    )
    result = await services.gateway.stream_text(
        system_prompt=system,
        user_prompt=user,
        role="writer",
        emit=emit,
        step=f"write:{section.id}",
        model_override=session_model(state, "writer"),
    )
    markdown = clean_markdown(result.text)

    if not markdown or len(markdown) < 60:
        await emit(
            EventType.WARNING,
            {
                "step": f"write:{section.id}",
                "role": "writer",
                "message": f"'{section.title}' came back empty — writing a placeholder instead of failing the run",
                "detail": (result.error or "")[:300],
            },
        )
        return ""

    # A model that ignores "no heading" would break the assembler's numbering. An `es` session answers with
    # the Spanish display title, so both spellings are stripped.
    headings = [section.title]
    if es_title and es_title != section.title:
        headings.append(es_title)
    pattern = "|".join(re.escape(heading) for heading in headings)
    markdown = re.sub(rf"^\s*#{{1,4}}\s*(?:{pattern})\s*\n+", "", markdown, flags=re.I)
    return markdown.strip()


async def write_use_cases(services: Services, state: SessionState, *, emit: Emitter = null_emitter) -> str:
    stakeholders = []
    summary = state.summary
    if summary and summary.stakeholders:
        stakeholders = list(summary.stakeholders)
    else:
        stakeholders = [
            line
            for line in facts_lines(state)
            if re.search(r"\b(role|user|persona|team|admin|analyst)\b", line.lower())
        ][:8]

    scope_in = list(summary.scope_in) if summary else []
    scope_out = list(summary.scope_out) if summary else []
    process_context = (
        "\n".join(
            filter(
                None,
                [
                    ("In scope: " + "; ".join(scope_in[:8])) if scope_in else "",
                    ("Out of scope: " + "; ".join(scope_out[:8])) if scope_out else "",
                ],
            )
        )
        or "(scope not explicitly captured — derive it from the requirements)"
    )

    system, user = render(
        "use_cases",
        project_name=(state.plan.project_name if state.plan else state.title),
        objective=(state.plan.objective if state.plan else ""),
        stakeholders=stakeholders,
        requirements=requirements_rendered(state),
        process_context=process_context,
        max_use_cases=max(
            1, min(len([i for i in state.requirements() if i.category and i.category.value == "functional"]), 12)
        ),
        language=state.language,
    )
    result = await services.gateway.stream_text(
        system_prompt=system,
        user_prompt=user,
        role="use_cases",
        emit=emit,
        step="write:use_cases",
        model_override=session_model(state, "use_cases"),
    )
    markdown = clean_markdown(result.text)
    if "UC-" not in markdown and markdown:
        # The es fallback heading lives in ASSEMBLY_CHROME_ES (fix-es-spec-language-leak); an es session
        # without UC ids gets the Spanish heading, every other session the English one byte-identically.
        fallback_heading = ASSEMBLY_CHROME_ES["uc.fallback_heading"] if state.language == "es" else "### Use Cases"
        markdown = f"{fallback_heading}\n\n" + markdown
    return markdown


async def write_glossary(services: Services, state: SessionState, corpus: str, *, emit: Emitter = null_emitter) -> str:
    system, user = render(
        "glossary",
        project_name=(state.plan.project_name if state.plan else state.title),
        corpus=corpus[:7000],
        language=state.language,
    )
    result = await services.gateway.stream_text(
        system_prompt=system,
        user_prompt=user,
        role="glossary",
        emit=emit,
        step="write:glossary",
        model_override=session_model(state, "glossary"),
    )
    # The reference deliverable keeps its glossary as a `| Term | Definition |` table. Bullets, plain lists and
    # whatever table the writer produced all normalise to that shape, group headings preserved.
    #: The glossary is the one section where the code knows the document's own vocabulary better than the writer
    #: does: every id family in it comes from the ledger, and the control words decide whether a row is a commitment.
    return ensure_notation_rows(glossary_to_table(clean_markdown(result.text)), state)


def glossary_corpus(state: SessionState) -> str:
    """Everything the glossary may define terms from, cheapest-first."""
    parts = [state.spec_markdown[:4000], ledger_digest(state, limit=60)]
    if state.summary:
        parts.append(render_summary_markdown(state.summary, language=state.language)[:1500])
    return "\n\n".join(p for p in parts if p and p.strip())
