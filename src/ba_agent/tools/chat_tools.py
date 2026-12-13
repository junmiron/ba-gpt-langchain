"""Tools for the interactive chat channel (see :mod:`ba_agent.agent_loop`).

Each tool is deliberately read-mostly; the two mutating tools go through ``ChatContext.mutate`` so they take the
per-session lock and cannot race with a workflow step that is running at the same time.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from ..i18n import CATEGORY_LABELS, NFR_CATEGORY_ES, STOPWORDS_ES, fold_accents
from ..retriever import document_citation
from ..schemas import LedgerItem, LedgerKind, RequirementCategory, SessionState
from .sandbox import Sandbox


@dataclass
class ChatContext:
    session_id: str
    get_state: Callable[[], SessionState]
    #: ``await mutate(fn)`` runs ``fn(state) -> str`` under the session lock and persists the result.
    mutate: Callable[[Callable[[SessionState], str]], Awaitable[str]]
    knowledge: Any
    sandbox: Sandbox
    #: ``langchain-core`` Runnable over the same index (Phase 1.1); falls back to ``knowledge`` if unset.
    retriever: Any = None
    store: Any = None


#: Category words a chat model will plausibly write for a requirement row.
_REQUIREMENT_CATEGORIES = {
    "functional": RequirementCategory.FUNCTIONAL,
    "nonfunctional": RequirementCategory.NON_FUNCTIONAL,
    "non_functional": RequirementCategory.NON_FUNCTIONAL,
    "non-functional": RequirementCategory.NON_FUNCTIONAL,
    "integration": RequirementCategory.INTEGRATION,
    "integrations": RequirementCategory.INTEGRATION,
    "data": RequirementCategory.DATA,
    "reporting": RequirementCategory.REPORTING,
    "report": RequirementCategory.REPORTING,
}


def _requirement_category(word: str) -> RequirementCategory:
    """Map a chat model's category word onto the enum; anything unknown reads as functional.

    A requirement row with no category is a row no register prints: section 3's capability tables take functional
    rows, section 4's quality tables take non-functional and data rows, section 11 takes integration rows. The row
    still reaches Appendix A, so the document carries an id it never uses — the traceability lint reports it every
    time a stakeholder note is recorded from chat without a category.

    Spanish category words resolve through :func:`resolve_category_filter` (the folded
    ``CATEGORY_LABELS`` table plus the noun forms a model writes); anything still unknown
    reads as functional, exactly as before.
    """
    key = str(word or "").strip().lower().replace(" ", "_")
    resolved = _REQUIREMENT_CATEGORIES.get(key)
    if resolved is not None:
        return resolved
    return resolve_category_filter(word) or RequirementCategory.FUNCTIONAL


def _folded_key(word: str) -> str:
    """The matching key of a chat-model word: accent-folded, lowercase, separators normalised.

    ``fold_accents`` makes the match accent-insensitive in both directions ("integración"
    folds to "integracion", so an accented subject name matches unaccented input and vice
    versa); hyphens and underscores become single spaces, so "no-funcional", "no_funcional"
    and "no funcional" are one key.
    """
    folded = fold_accents(str(word or "").strip().lower())
    return " ".join(folded.replace("-", " ").replace("_", " ").split())


#: Words stripped from a category filter phrase: the noun a model prepends to the category
#: itself ("requisitos no funcionales" names the non-functional category, not a register).
#: Spanish-only, so an English filter phrase keeps matching exactly as it did before.
_CATEGORY_NOISE_WORDS = frozenset({"requisito", "requisitos"})


def _category_key(word: str) -> str:
    """The filter key of a category word: folded, with the requirement noun removed."""
    tokens = [token for token in _folded_key(word).split() if token not in _CATEGORY_NOISE_WORDS]
    return " ".join(tokens)


#: (canonical value text, enum member) pairs in register order — one source for the alias
#: tables below, so a future category needs no edit here.
_CANONICAL_CATEGORY_VALUES: tuple[tuple[str, RequirementCategory], ...] = (
    ("functional", RequirementCategory.FUNCTIONAL),
    ("non_functional", RequirementCategory.NON_FUNCTIONAL),
    ("integration", RequirementCategory.INTEGRATION),
    ("data", RequirementCategory.DATA),
    ("reporting", RequirementCategory.REPORTING),
)

#: Folded key -> canonical member. The English side is the canonical values themselves —
#: all the old exact-value filter ever matched. The Spanish side derives from
#: ``CATEGORY_LABELS`` (one catalog source for both languages) plus the singular/plural
#: noun forms a chat model writes ("dato", "reporte", "requisitos no funcionales").
_CATEGORY_FILTER_ALIASES: dict[str, RequirementCategory] = {
    **{_category_key(text): member for text, member in _CANONICAL_CATEGORY_VALUES},
    **{_category_key(CATEGORY_LABELS["es"][text]): member for text, member in _CANONICAL_CATEGORY_VALUES},
    "funcionales": RequirementCategory.FUNCTIONAL,
    "no funcionales": RequirementCategory.NON_FUNCTIONAL,
    "integraciones": RequirementCategory.INTEGRATION,
    "dato": RequirementCategory.DATA,
    "reporte": RequirementCategory.REPORTING,
}


def resolve_category_filter(word: str) -> RequirementCategory | None:
    """The canonical category a filter word names, or ``None`` when nothing matches.

    Accepts the canonical values themselves, the Spanish display labels from
    ``CATEGORY_LABELS`` (accent-folded, so "integración" matches "integracion"), and the
    singular/plural forms a chat model writes ("dato", "reporte", "requisitos no
    funcionales"). ``None`` means unknown: callers keep their historical answer for it.
    """
    key = _category_key(word)
    return _CATEGORY_FILTER_ALIASES.get(key) if key else None


#: Spanish kind words a chat model plausibly writes for a ledger row, folded onto the
#: canonical ``LedgerKind`` tokens. Identifiers and enum tokens stay canonical (design
#: D1); only the model-facing input is aliased, and every key here is a Spanish word,
#: so English kinds behave exactly as before.
_KIND_ALIASES_ES: dict[str, str] = {
    "hecho": "fact",
    "requisito": "requirement",
    "requisitos": "requirement",
    "riesgo": "risk",
    "riesgos": "risk",
    "restriccion": "constraint",
    "supuesto": "assumption",
    "supuestos": "assumption",
    "decision": "decision",
    "pregunta abierta": "open_question",
    "preguntas abiertas": "open_question",
}

#: Bare Spanish category words used as a kind name: they name a categorised requirement
#: row, so the register id carries its canonical prefix (FR-/NFR-/INT-/DAT-/KPI- per
#: ``SessionState.new_requirement_id``). Spanish-only keys — the English canonical
#: category values stay invalid as a ``kind`` exactly as before.
_KIND_CATEGORY_ALIASES_ES: dict[str, RequirementCategory] = {
    "funcional": RequirementCategory.FUNCTIONAL,
    "funcionales": RequirementCategory.FUNCTIONAL,
    "no funcional": RequirementCategory.NON_FUNCTIONAL,
    "no funcionales": RequirementCategory.NON_FUNCTIONAL,
    "integracion": RequirementCategory.INTEGRATION,
    "integraciones": RequirementCategory.INTEGRATION,
    "dato": RequirementCategory.DATA,
    "datos": RequirementCategory.DATA,
    "reporte": RequirementCategory.REPORTING,
    "reportes": RequirementCategory.REPORTING,
}

#: Folded Spanish names of the NFR quality categories (``NFR_CATEGORY_ES`` values): a
#: requirement qualifier naming one of them is a non-functional requirement.
_NFR_ES_QUALIFIERS = frozenset(_folded_key(name) for name in NFR_CATEGORY_ES.values() if str(name).strip())


def _resolve_kind_alias(word: str) -> tuple[str, RequirementCategory | None] | None:
    """(canonical kind, category qualifier or None) for a Spanish kind word, else None.

    ``requisito`` is the requirement kind; a category qualifier riding along
    ("requisito no funcional") or a bare category word ("integración", "dato", "reporte")
    names a categorised requirement row. The qualifier resolves through
    :func:`resolve_category_filter`, and an NFR quality-category name ("requisito
    disponibilidad") reads as non-functional.
    """
    key = _folded_key(word)
    if not key:
        return None
    if key in _KIND_ALIASES_ES:
        return _KIND_ALIASES_ES[key], None
    if key.startswith(("requisito ", "requisitos ")):
        qualifier = key.split(" ", 1)[1]
        category = resolve_category_filter(qualifier)
        if category is None and _folded_key(qualifier) in _NFR_ES_QUALIFIERS:
            category = RequirementCategory.NON_FUNCTIONAL
        return ("requirement", category) if category else None
    category = _KIND_CATEGORY_ALIASES_ES.get(key)
    return ("requirement", category) if category else None


def _subject_match_terms(text: str) -> set[str]:
    """The distinctive folded words of a subject name or chat needle.

    The same recipe as ``roles/analysis.py``'s ``subject_terms``: 4+ letter tokens,
    accent-folded, Spanish stopwords excluded — so "Resumen del Producto" yields
    {"resumen", "producto"} and an accented needle matches an unaccented subject name
    (or the other way round) on distinctive words, not just on substrings.
    """
    tokens = (fold_accents(token) for token in re.findall(r"[^\W_]{4,}", str(text or "").lower()))
    return {token for token in tokens if token not in STOPWORDS_ES}


def build_chat_tools(ctx: ChatContext) -> list[Any]:
    @tool
    async def get_session_state() -> str:
        """Return the current workflow phase, subject coverage and counters for this session."""
        state = ctx.get_state()
        lines = [
            f"Project: {state.plan.project_name if state.plan else state.title}",
            f"Phase: {state.phase.value} | status: {state.status.value} | awaiting: {state.awaiting.value}",
            f"Questions asked: {len(state.questions)} | requirements: {len(state.requirements())}"
            f" | ledger entries: {len(state.ledger)}",
            f"Review rounds used: {state.review_rounds} | gap rounds: {state.gap_round}",
            "Subjects:",
        ]
        for subject in state.subjects:
            lines.append(f"  - {subject.name}: {subject.status} (asked {subject.asked})")
        pending = state.current_question
        if pending is not None:
            lines.append(f"Pending question #{pending.id} [{pending.subject}]: {pending.text}")
        return "\n".join(lines)

    @tool
    async def list_requirements(category: str = "") -> str:
        """List captured requirements. Optional category filter: functional, non_functional, integration, data, reporting. Spanish aliases are accepted too (funcional, no funcional, integración, datos, reportes)."""
        state = ctx.get_state()
        raw = (category or "").strip().lower()
        wanted = resolve_category_filter(raw)
        if raw and wanted is None:
            # Unknown category token: the historical answer, verbatim — an unresolvable
            # filter matched nothing before the alias table existed and still matches nothing.
            return f"No requirements captured yet for category '{raw}'."
        items = [i for i in state.requirements() if not wanted or (i.category and i.category.value == wanted.value)]
        if not items:
            return "No requirements captured yet" + (f" for category '{wanted.value}'." if wanted else ".")
        lines = []
        for item in items:
            acceptance = f"; acceptance: {' | '.join(item.acceptance)}" if item.acceptance else "; acceptance: MISSING"
            lines.append(
                f"- {item.id} [{item.category.value if item.category else 'n/a'}/{item.priority.value if item.priority else '-'}] "
                f"{item.title}: {item.body}{acceptance}"
            )
        return "\n".join(lines)

    @tool
    async def search_knowledge(query: str, max_results: int = 4) -> str:
        """Search the indexed knowledge base (uploaded documents and reference websites)."""
        limit = max(1, min(int(max_results or 4), 8))
        retriever = ctx.retriever or ctx.knowledge
        documents = await retriever.ainvoke(query)
        documents = list(documents)[:limit]
        if not documents:
            return "No relevant material in the knowledge base."
        return "\n\n---\n\n".join(document_citation(document) for document in documents)

    @tool
    async def read_artifact(name: str) -> str:
        """Read a generated artefact by file name, e.g. 'functional_specification.md' or 'process_diagram.mmd'."""
        # `name` comes from a model, so it must be a bare file name. `Path(...).name` strips any directory
        # component: without it, "../other_session/spec.md" resolves inside the allowed outputs root and
        # leaks another session's artefacts — the sandbox only checks roots, not which session owns the file.
        safe_name = Path(str(name or "")).name
        if not safe_name or safe_name in {".", ".."}:
            available = ", ".join(a["name"] for a in _artifacts(ctx)) or "none yet"
            return f"Invalid artefact name '{name}'. Available artefacts: {available}"
        try:
            return ctx.sandbox.read_text(f"{ctx.session_id}/{safe_name}", max_chars=12_000)
        except Exception as exc:  # noqa: BLE001 — report, don't crash the loop
            available = ", ".join(a["name"] for a in _artifacts(ctx)) or "none yet"
            return f"Could not read '{safe_name}' ({exc}). Available artefacts: {available}"

    @tool
    async def add_ledger_note(kind: str, title: str, body: str, category: str = "functional") -> str:
        """Record something the stakeholder just decided.

        kind: fact | requirement | risk | constraint | assumption | decision. When kind is requirement, also pass
        category: functional | non_functional | integration | data | reporting — a requirement with no category is
        printed nowhere but the appendix. Spanish words are accepted for both: hecho, requisito, riesgo,
        restriccion, supuesto, decision, pregunta abierta; "requisito no funcional", "integración", "dato" or
        "reporte" as the kind name a categorised requirement row directly.
        """
        allowed: dict[str, LedgerKind] = {
            "fact": "fact",
            "requirement": "requirement",
            "risk": "risk",
            "constraint": "constraint",
            "assumption": "assumption",
            "decision": "decision",
            "open_question": "open_question",
        }
        normalised = (kind or "fact").strip().lower()
        resolved_category: RequirementCategory | None = None
        if normalised not in allowed:
            alias = _resolve_kind_alias(kind)
            if alias is None:
                return f"Invalid kind '{kind}'. Use one of: {', '.join(sorted(allowed))}."
            normalised, resolved_category = alias

        def apply(state: SessionState) -> str:
            if normalised == "requirement":
                row_category = resolved_category or _requirement_category(category)
                restated = state.find_similar(body.strip(), title.strip(), row_category)
                if restated is not None:
                    restated.absorb(title=title.strip())
                    return (
                        f"Refined {restated.id} ({restated.title or restated.body[:60]}) — this note restates a "
                        "requirement already in the ledger, so it did not become a second row."
                    )
            else:
                row_category = None
            item_id = (
                state.new_requirement_id(row_category)
                if normalised == "requirement"
                else state.mint_id(allowed[normalised])
            )
            state.ledger.append(
                LedgerItem(
                    id=item_id,
                    kind=allowed[normalised],
                    title=title.strip(),
                    body=body.strip(),
                    category=row_category,
                    subject="chat",
                )
            )
            return f"Recorded {item_id} ({normalised}): {title.strip() or body.strip()[:60]}"

        return await ctx.mutate(apply)

    @tool
    async def skip_subject(name: str) -> str:
        """Mark an interview subject as not applicable when the stakeholder says it does not apply to them."""

        def apply(state: SessionState) -> str:
            # Accent-folded in both directions, plus a distinctive-word overlap check on
            # top of the substring match: "marca datos como no aplicables" still finds the
            # "Datos e Integraciones" subject, accented or not.
            needle = _folded_key(name)
            needle_terms = _subject_match_terms(name)
            for subject in state.subjects:
                hay = _folded_key(subject.name)
                matched = bool(needle) and (needle in hay or hay in needle)
                if not matched and needle_terms and needle_terms & _subject_match_terms(subject.name):
                    matched = True
                if matched:
                    if subject.closed:
                        return f"'{subject.name}' is already {subject.status}."
                    subject.status = "skipped"
                    subject.notes = "marked not applicable via chat"
                    return f"Marked '{subject.name}' as skipped."
            known = ", ".join(s.name for s in state.subjects) or "none planned yet"
            return f"No subject matching '{name}'. Planned subjects: {known}"

        return await ctx.mutate(apply)

    return [get_session_state, list_requirements, search_knowledge, read_artifact, add_ledger_note, skip_subject]


def _artifacts(ctx: ChatContext) -> list[dict[str, Any]]:
    return ctx.store.list_artifacts(ctx.session_id) if ctx.store else []
