"""The Functional Specification Document: template, deterministic assembly and completeness linter.

Two deliberate choices:

* **Some sections are generated in code** (title page, traceability table, open questions). They are pure
  projections of the ledger — asking a model to render them wastes tokens and invites invented ids.
* **Completeness is checked in code before any LLM critic runs.** v1 asked a model whether the document was
  complete and regex-matched ``READY``/``NEEDS_INFO``; here structure, counts and traceability are verified
  deterministically, and the critic only adds judgement on top.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol, TypedDict

import yaml

from .c4_ir import C4Diagram, element_link_verdicts
from .i18n import (
    ASSEMBLY_CHROME_ES,
    ASSEMBLY_STRINGS,
    CATEGORY_LABELS,
    COVER_AUTHORS,
    COVER_LABELS,
    COVERAGE_LABELS_LOCALE,
    GAP_REGISTRY,
    MOSCOW_LABELS,
    NFR_NEEDLES_ES,
    NFR_TOPICS_ES,
    NO_CATEGORY_LEFT,
    OPEN_GAP_MARKERS,
    RENDERER_STRINGS,
    SECTION_ES,
    SEVERITY_LABELS,
    STATUS_LABELS,
    SUMMARY_HEADINGS,
    Language,
    and_join,
    fold_accents,
    normalize_language,
)
from .mermaid_utils import unwrap_label
from .process_ir import (
    ProcessDiagram,
    derived_process_steps,
)
from .process_ir import (
    step_link_verdicts as ir_step_link_verdicts,
)
from .sanitize import (
    ensure_table_separators,
    register_id_header_rows,
    separator_first_tables,
    table_headers_without_separator,
)
from .schemas import (
    GeneratedStory,
    LedgerItem,
    Phase,
    Priority,
    RequirementCategory,
    SessionState,
    question_is_duplicate,
)

SectionKind = Literal["llm", "use_cases", "glossary", "static"]


@dataclass(frozen=True)
class SectionSpec:
    id: str
    title: str
    guidance: str
    kind: SectionKind = "llm"
    required: bool = True
    target_words: int = 260
    min_chars: int = 180
    #: ``###`` headings in this section get ``N.M`` numbers. Off where the headings are the entries
    #: themselves (use cases keyed by UC-id, glossary term groups, stories keyed by role).
    numbered: bool = True


SPEC_TEMPLATE: tuple[SectionSpec, ...] = (
    SectionSpec(id="title", title="", guidance="", kind="static", required=False),
    SectionSpec(
        id="introduction",
        title="1. Introduction",
        guidance="Purpose of the document, project background, business objectives and success measures.",
        target_words=220,
        min_chars=200,
    ),
    SectionSpec(
        id="scope",
        title="2. Scope",
        guidance="Four sub-headings, in this order: ### In Scope and ### Out of Scope (what the project takes on and "
        "what it explicitly does not, with boundaries against adjacent systems), ### Platforms and Systems (the "
        "applications, devices and channels the product touches) and ### Key Business Objectives (the outcomes the "
        "sponsor signs off against). Explain the boundaries and why they sit there; the lists themselves are filled "
        "from the approved summary, so do not invent systems or objectives the stakeholder never named.",
        target_words=260,
        min_chars=200,
    ),
    SectionSpec(
        id="functional_requirements",
        title="3. Functional Requirements",
        guidance="Frame the section in a short paragraph per capability group and name the groups with ### "
        "sub-headings — a capability the product provides (`Claim Submission and Attachments`), never the "
        "interview topic that gathered the requirement (`Scope In/Out`, `Specification Review`) and never another "
        "section's title. Cite each requirement by its ledger id inside the paragraph that discusses it "
        "(`Brokers shall submit claims (FR-001)`): the | ID | Requirement | Priority | tables are generated per "
        "capability from those citations, so a row your draft never names falls outside every subsection.",
        target_words=420,
        min_chars=400,
    ),
    SectionSpec(
        id="non_functional_requirements",
        title="4. Non-Functional Requirements",
        guidance="Write the five subsections — Availability and Reliability, Security and Compliance, Performance "
        "and Capacity, Usability, Maintainability and Integration Lifecycle. One table per subsection "
        "(| Requirement | Target |) whose Target column states a measurable threshold and how it will be "
        "verified; do not write an ID column, because the assembler gives each row its register id (section 10 "
        "states the same rule for KPIs, and a row with no id reads to a sponsor as a commitment nobody owns). "
        "Where a target is not yet verified, state the requirement only as far as the ledger supports it and leave "
        "the gap to section 14 — never write the word TBD here.",
        target_words=260,
        min_chars=220,
    ),
    SectionSpec(
        id="roles_personas",
        title="5. User Roles & Personas",
        guidance="One ### <Role> Persona sub-heading per role from the approved summary, each with a **Persona:** "
        "line, a **Capabilities:** list and a **Permissions:** list — what the role may change and what it must not. "
        "The closing Role Summary Table is generated from the ledger, so do not restate it as your own table.",
        target_words=220,
        min_chars=180,
    ),
    SectionSpec(
        id="assumptions_constraints",
        title="6. Assumptions & Constraints",
        guidance="Four sub-headings: ### Assumptions (working assumptions that must be validated, each with how it "
        "will be checked); ### Constraints (each with its type — budget, timeline, regulatory, technical, resource — "
        "and what it forces or forbids); ### Dependencies (systems, teams and data the delivery relies on, with the "
        "owner of each); and ### Risks and Mitigations (each risk with its consequence and a High/Medium/Low "
        "severity). The constraints table and the risk register are generated from the ledger, so explain rather "
        "than restate them.",
        target_words=320,
        min_chars=220,
    ),
    SectionSpec(
        id="process_flow",
        title="7. End-to-End Process Flow and Process Diagram",
        guidance="",
        kind="static",
        min_chars=40,
        required=False,
    ),
    SectionSpec(
        id="use_cases",
        title="8. Use Cases and User Stories",
        guidance=(
            "Use cases UC-01…UC-NN, each with its acceptance criteria. Then list the user stories as "
            "`US-01 — As a <role>, I want <goal>, so that <benefit>. Acceptance criteria: …` — section 9 publishes "
            "them grouped by role, so do not write a `### User Stories` heading here; the assembler drops it."
        ),
        kind="use_cases",
        numbered=False,
        target_words=700,
        min_chars=500,
    ),
    SectionSpec(
        id="user_stories",
        title="9. User Stories by Role",
        guidance="",
        kind="static",
        numbered=False,
        min_chars=40,
        required=False,
    ),
    SectionSpec(
        id="kpis",
        title="10. KPIs, Success Metrics, and Reporting Cadence",
        guidance="One table of measurable success metrics: Metric | Baseline | Target | How measured | Reported by "
        "| Cadence. Do not write an ID column and do not put FR-/NFR-/INT- ids where a metric belongs — the "
        "assembler gives each metric its own KPI- id and lists the requirement ids it traces to. The metric "
        "table is the one table whose id and Traces-to columns the assembler owns: the shared 'reuse "
        "requirement ids exactly' rule does not apply inside it (review finding M14). A metric with no number "
        "yet belongs in section 14, not in a placeholder here.",
        target_words=260,
        min_chars=200,
    ),
    SectionSpec(
        id="integrations",
        title="11. Integrations and External Systems",
        guidance="Every external system the product touches, keyed to the ledger ids (INT-001 …): system, direction "
        "of data flow, mechanism/protocol, owner, and what happens when it is unavailable. Do not write an "
        "Integration Summary or Integration Dependencies subsection — the assembler closes the section with both, "
        "after every system.",
        target_words=260,
        min_chars=200,
    ),
    SectionSpec(
        id="acceptance_summary",
        title="12. Acceptance Criteria Summary",
        guidance="",
        kind="static",
        min_chars=60,
        required=False,
    ),
    SectionSpec(
        id="glossary",
        title="13. Glossary",
        guidance="Project-specific terms and acronyms.",
        kind="glossary",
        numbered=False,
        target_words=260,
        min_chars=180,
    ),
    SectionSpec(id="open_questions", title="14. Open Questions & Gaps", guidance="", kind="static", min_chars=40),
    SectionSpec(
        id="traceability",
        title="Appendix A — Requirements Traceability",
        guidance="",
        kind="static",
        required=False,
        min_chars=60,
    ),
)

LLM_SECTIONS = [s for s in SPEC_TEMPLATE if s.kind == "llm"]
SECTION_BY_ID = {s.id: s for s in SPEC_TEMPLATE}


def _session_language(state: SessionState, override: Language | None = None) -> Language:
    """The language a state-taking generator renders in.

    An explicit ``override`` wins; otherwise the session's own ``language`` field is read, leniently
    coerced so a legacy row recorded before the field existed stays English (``normalize_language``
    maps anything unknown to ``"en"``). This is the single point every state-taking generator derives
    ``lang`` from, so assembly, linting and the renderers can never disagree about the language.
    """
    return normalize_language(override if override is not None else getattr(state, "language", None))


def _section_heading(section_id: str, lang: Language) -> str:
    """The localized ``## N. Title`` heading for a section id.

    ``SPEC_TEMPLATE`` stays the single English source of truth (resolution C2); the Spanish title comes
    from ``i18n.SECTION_ES`` at render time. A section whose English title is empty (the title page)
    stays empty in both languages, so callers never emit a bare ``##``.
    """
    if lang == "es":
        title, _guidance = SECTION_ES.get(section_id, ("", ""))
        if title:
            return title
    section = SECTION_BY_ID.get(section_id)
    return section.title if section else section_id


def section_title(section_id: str, default: str = "Specification review", *, language: Language = "en") -> str:
    section = SECTION_BY_ID.get(section_id)
    if language == "es":
        title, _guidance = SECTION_ES.get(section_id, ("", ""))
        if title:
            return title
    return section.title if section and section.title else default


def section_id_for_title(title: str, *, language: Language = "en") -> str:
    """The section whose title matches (casefolded, whitespace-normalized, accent-folded); '' when none does.

    Ledger writers (analysis of an answer) know only the question's subject, which is usually a
    section title. The confirmation pass can only regenerate a section named by ``row.target``,
    so a row written from a titled subject must carry that id (arm C': the 8 questions the pass
    actually asked were analysis-written rows with ``target=''`` and the pass closed with
    fix_cycles=0 — arms_findings.md). Template titles carry ordinal prefixes ("4. Non-Functional
    Requirements"); both the full and the prefix-stripped form match.

    Accent folding makes the match locale-safe: ``fold_accents`` is a no-op on ASCII English, so the
    ``"en"`` path is byte-identical to the pre-i18n behaviour, while a Spanish session also matches the
    ``SECTION_ES`` titles (and, defensively, the English ones, since a subject can be written in either).
    """
    t = fold_accents(" ".join(title.split()).casefold())
    if not t:
        return ""
    for section in SPEC_TEMPLATE:
        forms = [section.title]
        if language == "es":
            es_title, _guidance = SECTION_ES.get(section.id, ("", ""))
            if es_title:
                forms.append(es_title)
        for raw in forms:
            full = fold_accents(" ".join(raw.split()).casefold())
            if not full:  # the document-title section is untitled — never a subject match
                continue
            core = re.sub(r"^\d+\.\s+", "", full)
            if t in (full, core) or t.startswith(core + " "):
                return section.id
    return ""


_GAP_SECTION_PATTERNS: tuple[tuple[str, str], ...] = (
    # ordered: "non-functional" must be tested before "functional" (substring containment)
    ("non-functional", "non_functional_requirements"),
    ("non functional", "non_functional_requirements"),
    ("nfr", "non_functional_requirements"),
    ("performance", "non_functional_requirements"),
    ("security", "non_functional_requirements"),
    ("reliability", "non_functional_requirements"),
    ("usability", "non_functional_requirements"),
    ("functional requirement", "functional_requirements"),
    ("integration", "integrations"),
    ("kpi", "kpis"),
    ("metric", "kpis"),
    ("role", "roles_personas"),
    ("persona", "roles_personas"),
    ("glossary", "glossary"),
    ("terminology", "glossary"),
    ("user stor", "user_stories"),
    ("use case", "use_cases"),
    ("scope", "scope"),
    ("assumption", "assumptions_constraints"),
    ("constraint", "assumptions_constraints"),
    ("acceptance", "acceptance_summary"),
)


def section_for_gap_text(text: str) -> str:
    """Best-effort section id for a prose gap line (coverage floors / deterministic gaps / notes).

    The open-question register feeds the confirmation session, whose remediation pass can only
    regenerate a section named by ``row.target``. The coverage, clarify and answer-analysis writers
    know the domain only in prose, so this maps their wording to a section id — '' when genuinely
    ambiguous. Measured live: 40/40 register rows carried ``target=''``, so the remediation pass
    could never fire and confirmation answers never reached the spec text (arms_findings.md).
    """
    low = text.lower()
    for needle, section in _GAP_SECTION_PATTERNS:
        if needle in low:
            return section
    return ""


def outline_text(current_id: str | None = None, *, language: Language = "en") -> str:
    lines = []
    for section in SPEC_TEMPLATE:
        marker = "  ← you are writing this one" if section.id == current_id else ""
        title = _section_heading(section.id, language)
        lines.append(f"- {title or '(title page)'}{marker}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- deterministic sections


def document_version(state: SessionState) -> str:
    """The version stamp on every renderer. Review rounds only move when the critic runs, so a re-run of the
    same session bumps the version in Markdown, HTML and PDF together."""
    return f"1.{state.review_rounds}"


def document_status(state: SessionState, *, delivering: bool = False, language: Language | None = None) -> str:
    """A cover-page status a human can read: the phase enum value ("deliver") is an internal detail.

    ``delivering`` is passed by whoever writes the bundle: :meth:`workflow._step_deliver` only flips
    ``state.phase`` to ``DONE`` *after* the artifacts are written, so a finished PDF stamped itself
    "Draft — awaiting approval" and ``metadata.json`` recorded ``"phase": "deliver"`` (CR-11). The flags are
    set at write time rather than moving the ``DONE`` assignment earlier, so a crash mid-write still leaves the
    session honestly in ``DELIVER``.
    """
    labels = STATUS_LABELS[_session_language(state, language)]
    if state.phase is Phase.DONE or delivering:
        return labels["approved_draft"] if state.approved_summary else labels["draft_for_review"]
    if state.approved_summary:
        return labels["approved_drafting"]
    return labels["draft_awaiting"]


#: Shown when the brief never named the field; the deliverable footer explains what TBD means.
TBD = "TBD"

#: A row with no acceptance criteria is still owed words: `_missing_` is an internal marker, and a live run
#: printed it five times in the traceability matrix, where the reviewer is being asked to sign the row off.
MISSING_ACCEPTANCE = f"{TBD} — no acceptance criteria captured for this row"

#: Sections the assembler can rebuild from the ledger with no drafted prose at all. Flagging every undrafted
#: section would drown the reviewer; these are the ones where a reader cannot tell generated rows from
#: authored ones, so they are the ones that must carry the label.
#: The kinds the deliverable asks a reader to accept as fact. Each one must name its origin, because an
#: unsourced claim in a specification is a commitment nobody agreed to.
_CLAIM_KINDS = ("constraint", "assumption", "decision", "risk")

_AUTO_FILLABLE_SECTIONS = (
    "process_flow",
    "user_stories",
    "functional_requirements",
    "non_functional_requirements",
    "integrations",
    "kpis",
)


def cover_fields(
    state: SessionState,
    version: str | None = None,
    *,
    delivering: bool = False,
    language: Language | None = None,
) -> list[tuple[str, str]]:
    """The title-page metadata as an ordered label/value list — one source for Markdown, HTML and PDF.

    ``Sponsor`` and ``Related Area`` come from the intake plan; when the brief did not name them they are
    rendered as ``TBD`` rather than dropped, so the reviewer sees the gap instead of a missing row.
    ``delivering`` carries the same meaning as in :func:`document_status`: the bundle is being written from
    inside ``_step_deliver``, where ``state.phase`` has not flipped to ``DONE`` yet. Labels and the author
    name come from ``i18n`` so Markdown, HTML and PDF agree on them in either language (design D7).
    """
    lang = _session_language(state, language)
    labels = COVER_LABELS[lang]
    plan = state.plan
    return [
        (labels["version"], version or document_version(state)),
        (labels["date"], date.today().isoformat()),
        (labels["status"], document_status(state, delivering=delivering, language=lang)),
        (labels["author"], COVER_AUTHORS[lang]),
        (labels["sponsor"], (plan.sponsor if plan else "") or TBD),
        (labels["related_area"], (plan.related_area if plan else "") or TBD),
    ]


def render_title(state: SessionState, version: str | None = None, *, language: Language | None = None) -> str:
    lang = _session_language(state, language)
    plan = state.plan
    name = (plan.project_name if plan and plan.project_name else state.title) or "Untitled project"
    objective = (plan.objective if plan else "") or ""
    rows = [
        f"# {name}",
        "",
        f"## {RENDERER_STRINGS[lang]['cover_kind']}",
        "",
        "| | |",
        "|---|---|",
    ]
    rows += [f"| **{label}** | {value} |" for label, value in cover_fields(state, version, language=lang)]
    rows.append("")
    if objective:
        rows += [f"> **{SUMMARY_HEADINGS[lang]['objective_label']}** {objective}", ""]
    return "\n".join(rows)


#: A coverage-shortfall row is written mid-run and printed at delivery, and the register it counts keeps growing in
#: between. A live leg's section 14 stated "We captured 22 functional requirements; the target is 25" and "1
#: reporting (KPI) requirements; the target is 5" while the same document printed 39 functional ids and 12 KPI rows:
#: the deliverable a sponsor signs claimed to be short of targets it met. The floor rides inside the sentence, so the
#: count is re-derived here instead of trusted from the moment the row was written.
_FULL_SHORTFALL_RE = re.compile(
    r"^We captured \d+ (?P<label>.+?); the target is (?P<floor>\d+)\. Which (?P=label) are still missing\?$"
)
_CATEGORY_CENSUS_RE = re.compile(
    r"^Quality-attribute categories still untouched: (?P<names>.+) — the target is (?P<floor>\d+) "
    r"categories and the ledger touches (?P<have>\d+)\.$"
)

#: The fixed-sentence gap texts deterministic_gaps() can raise, as named constants so the render-time
#: recount and the generator can never drift apart (openspec: fix-live-leg-instrument-defects 4.3).
_BOUNDARY_GAP_TEXT = "The boundary of the project (what is in and out of scope) is still undefined."
_NO_NFR_TARGETS_TEXT = "No non-functional targets (performance, security, availability) were captured."
_NO_DECISIONS_TEXT = "No explicit design decisions recorded yet — which options were ruled out matters to delivery."
_FUNCTIONAL_FLOOR_RE = re.compile(
    r"^Only \d+ functional requirement\(s\) captured \(expected at least (?P<floor>\d+)\)"
)
_QUALITY_UNTOUCHED_RE = re.compile(r"^These quality attributes are untouched: (?P<names>.+)\.$")


def _recount_gap_line(state: SessionState, text: str) -> str:
    """Rewrite a stored coverage-gap sentence against the ledger as it now stands; empty when the gap has closed.

    The category row keeps the names the run wrote - the checklist it was measured against is not stored on the
    session, and a stand-in taxonomy would name a different set - and updates only its count.
    """
    lang = _session_language(state)
    registry = GAP_REGISTRY[lang]
    labels = COVERAGE_LABELS_LOCALE[lang]
    shortfall_re = registry["full_shortfall"].regex
    if shortfall_re is not None:
        shortfall = shortfall_re.match(text)
        if shortfall:
            label = shortfall.group("label")
            kind = next((key for key, value in labels.items() if value == label), "")
            if kind:
                have = coverage_counts(state).get(kind, -1)
                floor = int(shortfall.group("floor"))
                if have < 0 or have >= floor:
                    return ""
                return registry["full_shortfall"].template.format(have=have, label=label, floor=floor)
    census_re = registry["category_census"].regex
    if census_re is not None:
        census = census_re.match(text)
        if census:
            touched, _untouched = nfr_category_census(state, language=lang)
            floor = int(census.group("floor"))
            if len(touched) >= floor:
                return ""
            return registry["category_census"].template.format(
                names=census.group("names"), floor=floor, have=len(touched)
            )
    # The same predicates that RAISED the gap line, re-evaluated at render time (ruling 7.3: if the
    # information exists, the register must stop showing it as missing - ba-20261204-060703 shipped
    # OPEN-002 "boundary still undefined" while Q24 had answered the boundary 26 minutes earlier).
    # Fixed-sentence gaps carry regex=None in GAP_REGISTRY and are compared by identity against the
    # current language's template, so generator and recount read one table (design D1).
    if text == registry["boundary"].template:
        return "" if (state.summary and state.summary.scope_in) else text
    if text == registry["no_nfr_targets"].template:
        if any(req.category and req.category.value == "non_functional" for req in state.requirements()):
            return ""
        return text
    if text == registry["no_decisions"].template:
        return "" if any(entry.kind == "decision" for entry in state.ledger) else text
    floor_re = registry["functional_floor"].regex
    if floor_re is not None:
        floor_match = floor_re.match(text)
        if floor_match:
            have = sum(1 for req in state.requirements() if req.category and req.category.value == "functional")
            floor = int(floor_match.group("floor"))
            if have >= floor:
                return ""
            return registry["functional_floor"].template.format(n=have, floor=floor)
    untouched_re = registry["quality_untouched"].regex
    if untouched_re is not None:
        untouched = untouched_re.match(text)
        if untouched:
            joined = " ".join((entry.body + " " + entry.title) for entry in state.ledger)
            missing = sorted(set(NFR_TOPICS) - nfr_topics_mentioned(joined, language=lang))
            if len(missing) < NFR_UNCOVERED_THRESHOLD:
                return ""
            return registry["quality_untouched"].template.format(names=", ".join(missing))
    return text


#: A line that carries a register id prefix ("OPEN-012: ...") - a booked row, rendered verbatim.
_BOOKED_LINE_RE = re.compile(r"^[A-Z]{2,5}-\d+:\s")


def render_open_questions(state: SessionState) -> str:
    items: list[str] = []
    for entry in state.ledger:
        if entry.kind == "open_question" and entry.status != "answered":
            body = (entry.body or entry.title or "").strip()
            # The register id rides into the document so an item is traceable to the row (and the
            # question about it) — openspec: confirmation-session, FSD lifecycle delta.
            body = _recount_gap_line(state, body)
            if body:
                items.append(f"{entry.id}: {body}")
    for issue in state.open_issues:
        if issue.kind == "user" and issue.question_for_user:
            items.append(issue.question_for_user)
    if state.summary:
        items.extend(state.summary.open_questions)

    # R6 (openspec: fix-deliverable-table-integrity): booked register lines are NEVER
    # fuzzy-collapsed at render. The collapse dropped OPEN-009/012/020 from the shipped section
    # 14 of ba-20261204-181552-1ee5a4 even though the lines cite different ids - content loss at
    # presentation time. Dedupe belongs at booking; here the unstructured lists (raised issues,
    # the analyst's own summary questions) still fold against everything kept, and verbatim
    # repeats of a booked line fold into the booked line.
    unique: list[str] = []
    for item in items:  # source order kept; booked lines and free lists interleave as before
        text = re.sub(r"\s+", " ", (item or "").strip())
        if not text:
            continue
        if _BOOKED_LINE_RE.match(text):
            # Booked lines render always, EXCEPT an exact verbatim repeat booked under a second
            # id (prefix stripped) - the earlier booking already carries the content.
            body = _BOOKED_LINE_RE.sub("", text, count=1)
            if body in {_BOOKED_LINE_RE.sub("", u, count=1) for u in unique if _BOOKED_LINE_RE.match(u)}:
                continue
            unique.append(text)
            continue
        # The same gap arrives three ways in a real session: as a logged open question, as an
        # unanswered raised issue, and in the analyst's own list. Case folding catches verbatim
        # repeats; question_is_duplicate catches the re-asked ones, which are the common case and
        # read as two gaps to the sponsor.
        if any(question_is_duplicate(text, kept, unique) for kept in unique):
            continue
        unique.append(text)
    block = _generated_story_block(state)
    if not unique:
        none_note = _es_text(_session_language(state), "open_questions.none") or (
            "No open questions. All elicited subjects were answered during the interview."
        )
        return block + ("\n" + none_note if block else none_note)
    return block + "\n".join(f"{index}. {text}" for index, text in enumerate(unique, start=1))


def render_traceability(state: SessionState, *, language: Language | None = None) -> str:
    lang = _session_language(state, language)
    requirements = state.requirements()
    if not requirements:
        return _es_text(lang, "traceability.none") or "_No requirements captured._"
    header = (
        # design-pinned: add-spanish-support design.md L135 (Appendix A header)
        "| ID | Requisito | Categoría | Prioridad | Criterios de aceptación | Pregunta de origen |"
        if lang == "es"
        else "| ID | Requirement | Category | Priority | Acceptance criteria | Source question |"
    )
    rows = [header, "|---|---|---|---|---|---|"]
    for item in requirements:
        acceptance = (
            "; ".join(item.acceptance)
            if item.acceptance
            else (_es_text(lang, "tables.missing_acceptance") or MISSING_ACCEPTANCE)
        )
        source = f"Q{item.source_q}" if item.source_q else "—"
        #: Task 5.1: the row a stakeholder never said has to say so in the table the sponsor signs. The constraints
        #  table has labelled provenance since phase 1; the requirement register — where almost every commitment
        #  actually lives — printed `Q7` for a standard practice and for the stakeholder's own words alike.
        source += _provenance_suffix(item, language=lang)
        category = item.category.value if item.category else "—"
        priority = item.priority.value if item.priority else "—"
        if lang == "es":
            # design-pinned: add-spanish-support design.md L131-132 (MoSCoW + category display labels)
            category = CATEGORY_LABELS["es"].get(category, category)
            priority = MOSCOW_LABELS["es"].get(priority, priority)
        rows.append(
            f"| {item.id} | {_cell(_register_row_text(item), None)} | "
            f"{category} | {priority} | {_cell(acceptance, None)} | {source} |"
        )
    return "\n".join(rows)


def _register_row_text(item: LedgerItem) -> str:
    """A register row's own words, without the id the ID column already prints.

    The mint used to save `NFR-006: Retain claim records...` as the row's title, so the traceability table printed the
    id twice and the register read like prose riddled with identifiers. New rows are saved clean; this unwraps the
    ones recorded before, without rewriting a signed session's history.
    """
    text = item.title or item.body or ""
    cited = _CITED_ID_IN_TEXT_RE.match(text.strip())
    if cited and cited.group(1) == item.id:
        return cited.group(2).strip() or text
    return text


def _cell(text: str, limit: int | None = 160) -> str:
    """One table cell: whitespace-normalized, escaped, optionally length-bounded.

    R7 (openspec fix-register-cell-truncation): every REGISTER table passes ``limit=None`` -
    requirement/traceability/constraint/risk/story/KPI cells carry the sponsor-signed record,
    and cutting it mid-word with '...' was silent content loss (302 lines in
    ba-20261204-210952-2b9ac6). The 160 default stays ONLY for bounded grid/summary shapes:
    permission-matrix role headers (24) and its legend-cited action column, swimlane stage/
    status cells, state-transition tables, platform chips (90), KPI-fill grouping labels (90),
    the glossary (80/400) and decision rows (60/70).
    """
    clean = re.sub(r"\s+", " ", (text or "").strip()).replace("|", "\\|")
    if limit is None:
        return clean
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


# --------------------------------------------------------------------------- deterministic subsections


def render_platforms(state: SessionState, *, language: Language | None = None) -> str:
    """The ``Platforms and Systems`` subsection of Scope: every system the ledger already names.

    Deterministic because these are exactly the integration/data requirements the interview captured — a model
    restating them tends to invent products the stakeholder never mentioned.
    """
    lang = _session_language(state, language)
    named: list[str] = []
    for item in state.ledger:
        category = item.category.value if item.category else ""
        if item.kind == "requirement" and category in {"integration", "data"}:
            label = _cell(item.title or item.body, 90)
            if label and label not in named:
                named.append(label)
    if not named:
        return _es_text(lang, "platforms.tbd") or (
            "TBD — no platforms or external systems were named during the interview. Confirm the applications, "
            "devices and channels this product touches; they drive section 11."
        )
    bullets = [name if name.endswith((".", ":", ";")) else f"{name}." for name in named]
    return f"{_es_text(lang, 'solution.includes') or 'The solution includes:'}\n\n" + "\n".join(
        f"- {bullet}" for bullet in bullets
    )


#: Section 2's subsection spine, in the reference document's order.
_SECTION2_SUBSECTIONS: tuple[tuple[str, str], ...] = (
    ("In Scope", "in_scope"),
    ("Out of Scope", "out_of_scope"),
    ("Won't Have", "wont_have"),
    ("Platforms and Systems", "platforms"),
    ("Key Business Objectives", "objectives"),
)

#: Words identifying a drafted section-2 subsection. ``out_of_scope`` is tested before ``in_scope`` because
#: "in scope" is a substring of "out of scope" — the order decides which heading a drafted block lands under.
#: The es spellings join each bucket (fix-es-spec-language-leak task 3.1) so a drafted es heading merges into
#: the ledger-driven Spanish set instead of shipping beside it as a leftover. Accented and plain spellings
#: both appear because heading text arrives un-folded.
_SECTION2_MATCH: dict[str, tuple[str, ...]] = {
    "out_of_scope": (
        "out of scope",
        "out-of-scope",
        "not in scope",
        "excluded",
        "non-goal",
        "non goal",
        "fuera del alcance",
    ),
    # Matched before `in_scope` on purpose: a Won't-Have heading also contains "not", and the MoSCoW label
    # is the narrower claim. `_scope_key` returns the first bucket whose words hit, so order is the rule.
    "wont_have": (
        "won't have",
        "wont have",
        "out of the question",
        "explicitly not",
        "will not build",
        "no tendrá",
        "no tendra",
    ),
    "in_scope": ("in scope", "in-scope", "included", "scope", "dentro del alcance"),
    "platforms": ("platform", "system", "channel", "plataforma", "sistemas"),
    "objectives": ("objective", "goal", "outcome", "business case", "objetivo"),
}


def _wont_have_table(state: SessionState, *, language: Language | None = None) -> str:
    """The ``Won't Have`` subsection of §2.2: the MoSCoW rows that say what the project will not build.

    A requirement captured with ``priority=wont`` used to disappear: §3.1's Must/Should/Could tables list what
    is being built, so an excluded capability appeared nowhere in the deliverable, and a sponsor reading
    silence could sign off on a scope they never agreed to. The reference document lists the exclusions
    explicitly, as a table, under their own heading — ids stay ledger-owned so a reviewer can trace the row.
    """
    lang = _session_language(state, language)
    rows = [item for item in state.requirements() if item.priority is not None and str(item.priority.value) == "wont"]
    if not rows:
        # Not a gap note: with no Won't-Have row the scope decision itself is that nothing was excluded, so
        # it is stated as a fact rather than as a placeholder the reader would have to chase.
        if lang == "es":
            # design-pinned: add-spanish-support design.md L131 (MoSCoW labels inside the placeholder sentence)
            moscow = MOSCOW_LABELS["es"]
            return (
                f"_No se ha clasificado nada como {moscow['wont']} — todo requisito capturado es "
                f"{moscow['must']}, {moscow['should']} o {moscow['could']}._"
            )
        return "_Nothing has been classified Won't Have — every captured requirement is Must, Should or Could._"
    header = (
        # design-pinned: add-spanish-support design.md L135 (§2.3 wont-have table header)
        "| ID | Requisito | Motivo registrado |" if lang == "es" else "| ID | Requirement | Reason recorded |"
    )
    lines = [header, "| --- | --- | --- |"]
    for item in rows:
        reason = item.impact or (item.acceptance[0] if item.acceptance else "")
        lines.append(
            f"| {item.id} | {_cell(item.title or item.body, 60)} | {_cell(reason or (_es_text(lang, 'wont.no_reason') or 'no reason was recorded'), 70)} |"
        )
    return "\n".join(lines)


def _bullets(lines: Iterable[str]) -> str:
    cleaned = [" ".join(str(line).split()) for line in lines if str(line).strip()]
    return "\n".join(f"- {line}" for line in cleaned)


def _scope_fills(state: SessionState, *, language: Language | None = None) -> dict[str, str]:
    """Each section-2 subsection's content when the writer did not supply it.

    The approved summary is the evidence here — it is the stakeholder's own in/out/objective list, already agreed
    in the summary gate — so filling from it adds no invention. With nothing to fill from, the subsection states
    the gap rather than disappearing.
    """
    lang = _session_language(state, language)
    summary = state.summary
    plan = state.plan

    scope_in = list(summary.scope_in) if summary else []
    if not scope_in:
        # Section 3's capability groups are the same boundary seen from the requirement side.
        scope_in = sorted(_capability_groups(state))
    scope_out = list(summary.scope_out) if summary else []
    objectives = list(summary.objectives) if summary else []
    if not objectives and plan and (plan.objective or "").strip():
        objectives = [plan.objective]

    in_tbd = (
        _es_text(lang, "scope.in_tbd")
        or f"{TBD}: no in-scope items were confirmed — state what this project takes on before sign-off."
    )
    out_tbd = _es_text(lang, "scope.out_tbd") or (
        f"{TBD}: nothing has been declared out of scope — name the adjacent systems and capabilities this "
        "project will not take on."
    )
    objectives_tbd = _es_text(lang, "scope.objectives_tbd") or (
        f"{TBD}: no business objectives were confirmed — the sponsor must state the outcome this "
        "specification is measured against."
    )
    return {
        "in_scope": _bullets(scope_in) if scope_in else f"_{in_tbd}_",
        "out_of_scope": _bullets(scope_out) if scope_out else f"_{out_tbd}_",
        "platforms": render_platforms(state, language=lang),
        "wont_have": _wont_have_table(state, language=lang),
        "objectives": _bullets(objectives) if objectives else f"_{objectives_tbd}_",
    }


def _scope_key(heading: str) -> str | None:
    for key, needles in _SECTION2_MATCH.items():
        if any(needle in heading.lower() for needle in needles):
            return key
    return None


def scope_subsections_filled(state: SessionState) -> list[str]:
    """Which canonical section-2 subsections carry no drafted content, so the assembler supplied them."""
    _intro, blocks = _split_h3_blocks(state.sections.get("scope", ""))
    drafted = {key for heading, text in blocks if text.strip() for key in [_scope_key(heading)] if key}
    return [title for title, key in _SECTION2_SUBSECTIONS if key not in drafted]


def ensure_scope_subsections(body: str, state: SessionState) -> str:
    """Give section 2 its five canonical subsections, in the reference document's order.

    A drafted block survives under the canonical heading its words identify; the rest are filled from the approved
    summary. Scope is the section a sponsor reads first and a reviewer signs off on — a run whose writer skipped
    "Out of Scope" must still show that nothing was excluded, in words, rather than omit the heading.
    """
    intro, blocks = _split_h3_blocks(body)
    lang = _session_language(state)
    fill = _scope_fills(state, language=lang)
    by_key: dict[str, str] = {}
    leftovers: list[tuple[str, str]] = []
    for heading, text in blocks:
        key = _scope_key(heading)
        if key and key not in by_key and text.strip():
            by_key[key] = text
        elif key and lang == "es" and text.strip():
            # An es session folds a second drafted block that claims a canonical bucket (fix-es-spec-language-
            # leak task 3.1): the ledger-driven Spanish set ships once; the extra content joins it instead of
            # shipping beside it as a duplicate heading. En keeps the first-wins leftover behaviour byte-for-byte.
            by_key[key] = f"{by_key[key]}\n\n{text}"
        else:
            leftovers.append((heading, text))

    out: list[str] = [intro, ""] if intro else []
    for title, key in _SECTION2_SUBSECTIONS:
        title_es = _es_text(lang, f"scope.{key}") or title
        out += [f"### {title_es}", "", by_key.get(key) or fill[key], ""]
    for heading, text in leftovers:  # written content is relocated, never dropped
        out += [f"### {heading}", "", text, ""]
    return "\n".join(out).strip()


def _role_key(label: str) -> str:
    """One role, however the summary happens to spell it: case, punctuation, accents and a trailing plural fold together.

    The live run's approved summary carried both ``Managers`` and ``Manager``, so section 5 printed a persona for
    each and section 9 split one role's stories across two tables. Only the trailing plural of the whole label is
    folded, so ``Sales manager`` and ``Sales managers`` join while ``Business analysis`` stays itself.

    Accent folding (task 4.2) makes the key locale-safe: ``Bróker`` and ``Broker`` fold to the same key, so a
    Spanish story's role still joins its English-spelled persona. ``fold_accents`` is a no-op on ASCII, so the
    English key is byte-identical to before.
    """
    folded = fold_accents(label.strip()).lower()
    return " ".join(_role_word(word) for word in re.sub(r"[^a-z0-9]+", " ", folded).split())


def _role_word(word: str) -> str:
    """One word with its trailing plural folded, so ``managers`` and ``manager`` are the same token."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith(("ss", "us", "is", "as")):
        return word[:-1]
    return word


def _role_variants(role: str) -> list[str]:
    """Every spelling a search for this role should answer to — the label and its plural neighbours.

    Symmetric by construction: ``Manager`` and ``Managers`` produce the same set, so evidence recorded under one
    spelling is found whichever spelling the section chose to print.
    """
    key = _role_key(role)
    return sorted({role.strip().lower(), key, key + "s"} - {""})


def _persona_needs(state: SessionState) -> dict[str, str]:
    """Folded role key -> the need the approved summary records for it (``Role — need`` lines).

    Keyed by the fold so a role spelled two ways in the summary still contributes one need.
    """
    needs: dict[str, str] = {}
    for entry in state.summary.stakeholders if state.summary else []:
        text = " ".join(str(entry).split())
        match = _STAKEHOLDER_ROLE_RE.match(text)
        label = ((match.group(1) if match else text) or "").strip(" .,;")[:40].strip()
        if not label:
            continue
        label = label[:1].upper() + label[1:]
        need = text[match.end(1) :].strip() if match else ""
        need = need.strip(" -—–:|()")
        key = _role_key(label)
        if key not in needs or (not needs[key] and need):
            needs[key] = need
    return needs


def _role_capabilities(state: SessionState, role: str) -> list[str]:
    """Requirement lines that belong to one role — by subject first, then by an explicit mention."""
    variants = _role_variants(role)
    out: list[str] = []
    for item in state.requirements():
        if not (item.category and item.category.value == "functional"):
            continue
        subject = " ".join((item.subject or "").split()).lower()
        text = f"{item.title} {item.body}".lower()
        if any(needle in subject or needle in text for needle in variants) or (
            subject and any(subject in needle for needle in variants)
        ):
            label = _cell(item.body or item.title, None)
            if label and label not in out:
                out.append(label)
    return out


def _role_permissions(state: SessionState, role: str) -> list[str]:
    """Boundaries the interview already recorded for a role — decisions, constraints, assumptions naming it."""
    variants = _role_variants(role)
    out: list[str] = []
    for item in state.ledger:
        if item.kind not in {"decision", "constraint", "assumption"}:
            continue
        text = (item.body or item.title or "").strip()
        normalised = " ".join(text.split()).lower()
        if any(needle in normalised for needle in variants) and text not in out:
            out.append(_cell(text, None))
    return out


#: Section 5's closing subsection — the roll-up the reference ends the personas with.
_ROLE_SUMMARY_HEADING = "Role Summary Table"
_ROLE_SUMMARY_HEADER = "| Role | Primary Responsibility | Access Scope | Key Actions |"

# design-pinned: add-spanish-support design.md L135 (§5 role summary table header)
_ROLE_SUMMARY_HEADER_ES = "| Rol | Responsabilidad principal | Alcance de acceso | Acciones clave |"


def _role_summary_table(state: SessionState, roles: list[str], *, language: Language | None = None) -> str:
    lang = _session_language(state, language)
    needs = _persona_needs(state)
    header = _ROLE_SUMMARY_HEADER_ES if lang == "es" else _ROLE_SUMMARY_HEADER
    lines = [header, "|---|---|---|---|"]
    for role in roles:
        capabilities = _role_capabilities(state, role)
        actions = "; ".join(c.rstrip(".") for c in capabilities[:3]) if capabilities else TBD
        access = "; ".join(_role_permissions(state, role)[:2]) if _role_permissions(state, role) else TBD
        lines.append(
            f"| {_cell(role, None)} | {_cell(needs.get(_role_key(role)) or TBD, None)} "
            f"| {_cell(access, None)} | {_cell(actions, None)} |"
        )
    return "\n".join(lines)


def _role_matches_heading(role: str, heading: str) -> bool:
    """Whether a drafted section 5 block belongs to this role.

    Words are compared with the trailing plural folded: the live run drafted a block headed `Manager` while the
    approved summary called the same group `Managers`, the two word sets did not intersect, and the drafted block
    was relocated as an unclaimed leftover — a second persona for one role.
    """
    role_words = {_role_word(w) for w in re.findall(r"[a-z]+", role.lower()) if len(w) > 2}
    heading_words = {_role_word(w) for w in re.findall(r"[a-z]+", heading.lower()) if len(w) > 2}
    return bool(role_words & heading_words) and "summary" not in heading_words


def _story_roles(state: SessionState) -> list[str]:
    """Roles named inside the user stories ("As a shop clerk, …") — the fallback when no summary exists."""
    roles: list[str] = []
    for raw in (state.sections.get("use_cases") or "").splitlines():
        story = _USER_STORY_RE.match(raw.strip())
        if not story:
            continue
        match = _STORY_ROLE_RE.search(story.group(2))
        role = (match.group(1).strip() if match else "").strip()
        role = role[:1].upper() + role[1:]
        if role and _role_key(role) not in {_role_key(existing) for existing in roles}:
            roles.append(role)
    return roles


def role_personas_filled(state: SessionState) -> list[str]:
    """Which role personas the assembler had to write because section 5 drafted nothing for them."""
    roles = _stakeholder_roles(state) or _story_roles(state)
    if not roles:
        return []
    _intro, blocks = _split_h3_blocks(state.sections.get("roles_personas", ""))
    drafted = {
        role for role in roles if any(text.strip() and _role_matches_heading(role, heading) for heading, text in blocks)
    }
    return [role for role in roles if role not in drafted]


#: §5's matrix heading. It sits beside the role summary table because both answer "who may do what", and a
#: reviewer signs off on the grid, not on a list of twenty-two bullets under one persona.
_PERMISSION_MATRIX_HEADING = "Permission Matrix"

#: A live arm put 22 permission bullets under one persona. Read as prose it is a wall; read as a grid it is a
#: policy the sponsor can check row by row, so a persona keeps its boundary sentence and the first few bullets,
#: and everything the ledger names goes into the matrix below.
_PERSONA_PERMISSION_PREVIEW = 3


def _compact_action(label: str, limit: int = 80) -> str:
    """One line for a matrix cell: the first natural clause if it fits, else a word-boundary cut.

    The defect review found that whole requirement sentences were printed as matrix actions, truncated to 60
    characters mid-word. An action a sponsor scans at three columns should read as an action: short enough to
    see who does it, longer enough to tell one from its neighbours. The full wording rides in the footnote.
    """
    text = " ".join((label or "").split()).rstrip(".")
    if len(text) <= limit:
        return text
    first_clause, sep, _rest = text.partition(";")
    if sep and 0 < len(first_clause) <= limit:
        return first_clause
    cut = text[:limit].rsplit(" ", 1)[0].rstrip()
    return (cut + " …") if cut else text[:limit].rstrip() + "…"


def _role_capability_entries(state: SessionState, role: str) -> list[dict]:
    """Functional-requirement lines belonging to one role, with the register ids behind each."""
    variants = _role_variants(role)
    out: list[dict] = []
    for item in state.requirements():
        if not (item.category and item.category.value == "functional"):
            continue
        subject = " ".join((item.subject or "").split()).lower()
        text = f"{item.title} {item.body}".lower()
        if any(needle in subject or needle in text for needle in variants) or (
            subject and any(subject in needle for needle in variants)
        ):
            label = " ".join((item.body or item.title or "").split())
            if label:
                out.append({"label": label, "ids": [item.id], "kind": "capability"})
    return out


def _role_permission_entries(state: SessionState, role: str) -> list[dict]:
    """Decision/constraint/assumption boundary lines belonging to one role, with the ledger ids behind each."""
    variants = _role_variants(role)
    out: list[dict] = []
    for item in state.ledger:
        if item.kind not in {"decision", "constraint", "assumption"}:
            continue
        text = (item.body or item.title or "").strip()
        normalised = " ".join(text.split()).lower()
        if any(needle in normalised for needle in variants) and text:
            out.append({"label": text, "ids": [item.id], "kind": "permission"})
    return out


def _role_evidence(state: SessionState, role: str) -> list[dict]:
    """Every capability/permission line the matrix uses, deduplicated by label, ids accumulated in discovery order."""
    merged: dict[str, dict] = {}
    for entry in (*_role_capability_entries(state, role), *_role_permission_entries(state, role)):
        label = entry["label"]
        if label not in merged:
            merged[label] = {"label": label, "ids": [], "kind": entry["kind"]}
        for register_id in entry["ids"]:
            if register_id not in merged[label]["ids"]:
                merged[label]["ids"].append(register_id)
    return list(merged.values())


def _role_permission_matrix(state: SessionState, roles: Sequence[str], *, language: Language | None = None) -> str:
    """The action/role permission matrix: one row per action the ledger names, one column per approved role.

    The roles are the approved summary's list, and an action earns a row only because some role's capabilities
    or permissions name it (`_role_capabilities` / `_role_permissions`), so nothing here is invented. A cell
    holds a dash when the ledger records no permission for that pairing: that is missing evidence, not a
    prohibition, and the note under the table says so — an empty cell a reader takes as "may not" is a
    fabricated access rule, which is the opposite of what the register is for.

    Each action cell carries a compact, word-boundary label with one numbered marker; the footnote below the
    table carries the full ledger wording and every register id behind it, so a sponsor can check any cell
    against the register — the matrix never prints an action whose evidence cannot be re-opened.
    """
    lang = _session_language(state, language)
    actions: list[str] = []
    labels: dict[str, str] = {}
    note_ids: dict[str, list[str]] = {}
    per_role: dict[str, set[str]] = {}
    for role in roles:
        owned: set[str] = set()
        for entry in _role_evidence(state, role):
            # The key is folded so "May view only." and "may view only" are one row; the label keeps the
            # ledger's own wording, because a lower-cased action reads as the agent's paraphrase.
            action = entry["label"].rstrip(".")
            key = action.casefold()
            owned.add(key)
            if key not in labels:
                labels[key] = action
                actions.append(key)
                note_ids[key] = []
            for register_id in entry["ids"]:
                if register_id not in note_ids[key]:
                    note_ids[key].append(register_id)
        per_role[role] = owned
    if not actions:
        return _es_text(lang, "roles.matrix_no_actions") or (
            f"_{TBD}: no role has a recorded capability or permission — the access model for this product "
            "has not been captured and needs sign-off._"
        )
    # design-pinned: add-spanish-support design.md L133 (cell "puede") + L135 (§5 matrix header "| Acción | ... |")
    header_word = "Acción" if lang == "es" else "Action"
    cell_may = "puede" if lang == "es" else "may"
    header = f"| {header_word} | " + " | ".join(_cell(role, 24) for role in roles) + " |"
    separator = "| --- | " + " | ".join("---" for _role in roles) + " |"
    lines_out = [header, separator]
    for index, action in enumerate(actions, start=1):
        cells = [cell_may if action in per_role.get(role, set()) else "—" for role in roles]
        lines_out.append(f"| {_compact_action(labels[action])} [{index}] | " + " | ".join(cells) + " |")
    lines_out.append("")
    lines_out.append(
        _es_text(lang, "roles.evidence_note") or "*Evidence* — each marker cites the register row(s) behind the action:"
    )
    for index, action in enumerate(actions, start=1):
        ids = ", ".join(note_ids[action]) if note_ids[action] else "(ledger text)"
        lines_out.append(f"- [{index}] {ids} — {labels[action]}")
    lines_out.append("")
    covered = {role: sum(1 for action in per_role.get(role, set()) if action in actions) for role in roles}
    coverage = " · ".join(f"{role} {covered[role]}/{len(actions)}" for role in roles)
    actions_note = _es_text(lang, "roles.actions_recorded", n=len(actions), coverage=coverage) or (
        f"Actions recorded: {len(actions)} · role coverage — {coverage}"
    )
    lines_out.append(f"_{actions_note}_")
    uncovered = [role for role in roles if not covered[role]]
    if uncovered:
        uncovered_note = _es_text(
            lang,
            "roles.no_recorded_action",
            roles=", ".join(uncovered),
            verb="tiene" if len(uncovered) == 1 else "tienen",
        ) or (
            f"{', '.join(uncovered)} {'has' if len(uncovered) == 1 else 'have'} no recorded action — "
            "the register does not prove this role's access."
        )
        lines_out.append(f"_{uncovered_note}_")
    dash_note = _es_text(lang, "roles.dash_note") or (
        "A dash means the ledger records no permission for that pairing — it is missing evidence, not a "
        "prohibition. A role the matrix leaves unproven is an open question for the sponsor, not a denial."
    )
    lines_out.append(f"_{dash_note}_")
    return "\n".join(lines_out)


def _permission_matrix_stats(state: SessionState) -> dict:
    """The structured tally of the permission matrix — additive to `spec_stats`."""
    roles = _stakeholder_roles(state) or _story_roles(state)
    if not roles:
        return {"actions": 0, "roles": {}, "uncovered_roles": []}
    actions: list[str] = []
    per_role: dict[str, set[str]] = {}
    seen: set[str] = set()
    for role in roles:
        owned: set[str] = set()
        for entry in _role_evidence(state, role):
            key = entry["label"].rstrip(".").casefold()
            owned.add(key)
            if key not in seen:
                seen.add(key)
                actions.append(key)
        per_role[role] = owned
    return {
        "actions": len(actions),
        "roles": {
            role: {
                "covered": sum(1 for action in per_role.get(role, set()) if action in actions),
                "total": len(actions),
            }
            for role in roles
        },
        "uncovered_roles": [role for role in roles if not per_role.get(role)],
    }


def ensure_role_personas(body: str, state: SessionState) -> str:
    """Give section 5 one persona subsection per known role, then the role summary table.

    The roles come from the approved summary — the same list section 9 partitions its story tables by, so the two
    sections cannot disagree about who the users are. Each persona keeps whatever the writer drafted for that role;
    the rest are filled from the ledger, and a role with no evidence says so rather than going quiet.
    """
    lang = _session_language(state)
    roles = _stakeholder_roles(state) or _story_roles(state)
    if not roles:
        return body

    intro, blocks = _split_h3_blocks(body)
    used: set[int] = set()
    out: list[str] = [intro, ""] if intro else []
    for role in roles:
        match_index = next(
            (
                i
                for i, (heading, text) in enumerate(blocks)
                if i not in used and text.strip() and _role_matches_heading(role, heading)
            ),
            None,
        )
        out += [f"### {role} {_es_text(lang, 'roles.heading_suffix') or 'Persona'}", ""]
        if match_index is not None:
            used.add(match_index)
            out += [blocks[match_index][1], ""]
            continue
        capabilities = _role_capabilities(state, role)
        permissions = _role_permissions(state, role)
        need = _persona_needs(state).get(_role_key(role), "")
        persona = [
            f"**Persona:** {need}"
            if need
            else _es_text(lang, "roles.no_need", role=role)
            or f"**Persona:** _{TBD}: the summary records no need for the {role} role._",
            "",
        ]
        persona += [_es_text(lang, "roles.capabilities_label") or "**Capabilities:**"]
        persona += [f"- {line}" for line in capabilities] or [
            _es_text(lang, "roles.no_capability", role=role)
            or f"_{TBD}: no capability was captured for the {role} role — confirm what this role does in the system._"
        ]
        persona += ["", _es_text(lang, "roles.permissions_label") or "**Permissions:**"]
        if permissions:
            persona += [f"- {line}" for line in permissions[:_PERSONA_PERMISSION_PREVIEW]]
            if len(permissions) > _PERSONA_PERMISSION_PREVIEW:
                rest = len(permissions) - _PERSONA_PERMISSION_PREVIEW
                matrix_heading = _es_text(lang, "roles.matrix_heading") or _PERMISSION_MATRIX_HEADING
                more = _es_text(lang, "roles.more_permissions", n=rest, matrix=matrix_heading) or (
                    f"…{rest} more permission(s) the ledger records for this role — see the {matrix_heading} "
                    "below, which states them as an action-by-role grid rather than a list."
                )
                persona.append(f"- {more}")
        else:
            persona.append(
                _es_text(lang, "roles.no_permission_boundary", role=role)
                or f"_{TBD}: no permission boundary was confirmed for the {role} role — what it may and may "
                "not change needs sign-off._"
            )
        out += ["\n".join(persona), ""]
    folded_headings = {
        _normalize_title(_ROLE_SUMMARY_HEADING),
        _normalize_title(_PERMISSION_MATRIX_HEADING),
    }
    if lang == "es":
        folded_headings |= {
            _normalize_title(ASSEMBLY_CHROME_ES["roles.summary_heading"]),
            _normalize_title(ASSEMBLY_CHROME_ES["roles.matrix_heading"]),
        }
    for index, (heading, text) in enumerate(blocks):  # drafted content is relocated, never dropped
        # except the role summary table: the assembler writes that one from the approved role list below, and a
        # drafted copy beside it printed two "Role Summary Table" subsections in the live run's section 5.
        if index in used or _normalize_title(heading) in folded_headings:
            # The assembler writes both from the approved role list and the ledger rows; a drafted copy beside
            # them printed the subsection twice in the live run's section 5.
            continue
        out += [f"### {heading}", "", text, ""]
    matrix_heading = _es_text(lang, "roles.matrix_heading") or _PERMISSION_MATRIX_HEADING
    summary_heading = _es_text(lang, "roles.summary_heading") or _ROLE_SUMMARY_HEADING
    out += [f"### {matrix_heading}", "", _role_permission_matrix(state, roles, language=lang), ""]
    out += [f"### {summary_heading}", "", _role_summary_table(state, roles, language=lang), ""]
    return "\n".join(out).strip()


_MMD_NODE_RE = re.compile(r'\b([A-Za-z_][\w-]*)\s*(?:\["([^"]+)"\]|\{"([^"]+)"\}|\[([^\]]+)\]|\{([^}]+)\}|\(([^)]+)\))')
_MMD_EDGE_RE = re.compile(
    r"\b([A-Za-z_][\w-]*)\s*(?:\[[^\]]*\]|\{[^}]*\}|\([^)]*\))?\s*"
    r'(?:--\s*"?([^"|>\-][^"\-]*?)"?\s*-->|-->\s*\|([^|]+)\||-{2,}>|==>)\s*'
    r"([A-Za-z_][\w-]*)"
)
#: A labelled node is a decision when it is drawn with braces or asked as a question.
_MMD_DECISION_RE = re.compile(r"^\s*(?:[A-Za-z_][\w-]*)?\s*\{")
#: The trigger written after a state transition: ``Booked --> CheckedIn: staff checks items in``.
_MMD_TRIGGER_RE = re.compile(
    r"^\s*([A-Za-z_][\w-]*)\s*(?:\[[^\]]*\]|\{[^}]*\}|\([^)]*\))?\s*-->\s*"
    r"([A-Za-z_][\w-]*)\s*(?:\[[^\]]*\]|\{[^}]*\}|\([^)]*\))?\s*:\s*(.+?)\s*$",
    re.M,
)
#: "Broker submits claim" → the actor is the phrase before the verb. Only used when no known role matches.
_MMD_ACTOR_RE = re.compile(
    r"^\s*(?:the\s+|a\s+|an\s+)?([A-Za-z][\w' -]{2,28}?)\s+"
    r"(submits?|approves?|confirms?|sends?|receives?|records?|scans?|reviews?|uploads?|"
    r"generates?|notifies?|marks?|closes?|updates?|checks?|pays?|collects?|books?|registers?|requests?)\b",
    re.I,
)


def _mermaid_graph(
    code: str,
) -> tuple[dict[str, str], set[str], list[tuple[str, str, str]], dict[tuple[str, str], str]]:
    """Parse a Mermaid flow into ``(labels, decision_node_ids, edges, transition_labels)``.

    Deliberately shallow: it reads node labels, edges and the trigger written after a state transition
    (``Booked --> CheckedIn: staff checks items in``), nothing else. A flow it cannot read yields no rows.

    This is also the one point where a diagram becomes prose, so it is where the diagram's line breaks are
    joined out: every caller of this function builds reader-facing text, and the labels arrive already wrapped
    by ``clean_mermaid``. The diagram itself is untouched — the stored code, the ``.mmd`` and the rendered SVG
    keep their ``<br/>``, because the figure stacks on it.
    """
    labels: dict[str, str] = {}
    decisions: set[str] = set()
    for match in _MMD_NODE_RE.finditer(code):
        node, label = match.group(1), next((g for g in match.groups()[1:] if g), "")
        if not label:
            continue
        labels.setdefault(node, unwrap_label(label))
        if _MMD_DECISION_RE.match(match.group(0)[len(node) :]) or unwrap_label(label).endswith("?"):
            decisions.add(node)
    edges: list[tuple[str, str, str]] = []
    for match in _MMD_EDGE_RE.finditer(code):
        source, branch, target = match.group(1), unwrap_label(match.group(2) or match.group(3) or ""), match.group(4)
        if source != target:
            edges.append((source, branch, target))
    triggers: dict[tuple[str, str], str] = {}
    for match in _MMD_TRIGGER_RE.finditer(code):
        text = unwrap_label(match.group(3))
        if text:
            triggers.setdefault((match.group(1), match.group(2)), text)
    return labels, decisions, edges, triggers


#: A step whose node label names no actor still gets a lane; the name is the finding.
_UNATTRIBUTED_LANE = "Unattributed"


def _known_name_in(text: str, names: list[str]) -> str:
    """The first known role/system name evidenced in `text`: exact substring, or every >3-letter word present.

    The word test is deliberately narrow: a row that says "the claims desk officer confirms" evidences
    "Claims Desk Officer", while a row that says only "the system shall" evidences no name at all — and an
    unattributed lane stays a finding instead of becoming a guess.
    """
    lowered = text.lower()
    for name in names:
        if name.lower() in lowered:
            return name
        words = [w for w in name.lower().replace("/", " ").split() if len(w) > 3]
        if words and all(w in lowered for w in words):
            return name
    return ""


def _lane_actor_source(
    label: str, roles: list[str], systems: list[str], linked_rows: list[LedgerItem | None]
) -> tuple[str, str]:
    """Who performs a step, and what evidence names them: `label`, `linked_row`, `linked_row_target` or `lane_word`.

    The precedence was measured before it was chosen (`scripts/swimlane_probe.py`, task 1.0 of
    `machine-review-loop-and-swimlane-attribution`): a captured role or system name written in the step's own
    wording is direct evidence; the diagram's own node→ledger-row links — whose verdicts are re-derived at render
    exactly as the design in docs/designs/2026-11-30-swimlane-node-row-link.md requires — fill the lanes the
    wording leaves blank, strong enough to attribute a lane but never to overwrite a named actor; a leading
    "Broker submits" phrase counts only when it matches a captured name, which deletes the `Duplicate`-class
    actors by construction. On the 2026-12-02 final leg this moved 15 unattributed lanes to 3, the only residue
    being the virus-scan steps whose system genuinely is not in the register. A named lane that says "we do not
    know" is more useful in a printed table than a placeholder: the gate keys on `_UNATTRIBUTED_LANE`, not on a
    guess.
    """
    known = roles + systems
    lowered = label.lower()
    for name in known:
        if name.lower() in lowered:
            return name, "label"
    for row, origin in zip(linked_rows, ("linked_row", "linked_row_target"), strict=True):
        if row is None:
            continue
        text = " ".join([row.title, row.body, row.owner, " ".join(row.acceptance)])
        hit = _known_name_in(text, known)
        if hit:
            return hit, origin
    match = _MMD_ACTOR_RE.match(label)
    if match:
        capture = " ".join(match.group(1).split()).lower()
        if not known:
            # With no captured role or system vocabulary anywhere in the run there is nothing to gate
            # against; the diagram's own leading phrase is all the document has, and it is the step's
            # wording, not an invention — the old behaviour stays, origin `label` included.
            actor = " ".join(match.group(1).split())
            return actor[:1].upper() + actor[1:], "label"
        cap_words = set(capture.split())
        for name in known:
            words = set(name.lower().replace("/", " ").split())
            if cap_words and cap_words <= words and (len(cap_words) >= 2 or name in roles):
                return name, "lane_word"
    return _UNATTRIBUTED_LANE, "unnamed"


def _swimlane_derivation(state: SessionState) -> dict[str, Any]:
    """One pass over the run's diagrams: every derived step with its endpoint nodes, the verified node→row map
    produced by the model's own step links, and how each actor came to be named.

    The swimlane table, the link footer and the `swimlane_link_coverage` lint all read this single derivation;
    the duplicated row-derivation copies this replaced had already drifted. Deliberately shallow: it reads
    whatever node labels and edges the Mermaid source carries, and a flow it cannot read yields no rows —
    the renderer says so rather than inventing a lane.
    """
    lang = _session_language(state)
    roles = _stakeholder_roles(state) or _story_roles(state)
    systems = [group["name"] for group in _integration_systems(state)]
    ledger_by_id = {item.id: item for item in state.ledger}
    entries: list[dict[str, Any]] = []
    verdicts: list[dict[str, str]] = []
    node_row: dict[str, LedgerItem] = {}
    seen: set[tuple[str, str]] = set()
    c4_unlinked = 0
    for diagram in state.diagrams or []:
        if not isinstance(diagram, dict):
            continue
        if isinstance(diagram.get("ir"), dict):
            ir_kind = str(diagram["ir"].get("kind") or "")
            if ir_kind.startswith("c4_"):
                try:
                    c4_ir = C4Diagram.model_validate(diagram["ir"])
                except Exception:  # noqa: BLE001 - fall back cleanly if stored C4 IR dict is malformed
                    c4_ir = None
                if c4_ir is not None:
                    c4_res = element_link_verdicts(c4_ir, set(ledger_by_id))
                    c4_unlinked += int(c4_res["unlinked"])
                    for item in c4_res["links"]:
                        verdicts.append(
                            {
                                "step_ref": item["step"],
                                "row_id": item["row_id"],
                                "verdict": "verified",
                                "reason": "",
                            }
                        )
                    for item in c4_res["dropped"]:
                        verdicts.append(
                            {
                                "step_ref": item["step"],
                                "row_id": item["row_id"],
                                "verdict": "unverified",
                                "reason": "row id not in the ledger",
                            }
                        )
                continue
            try:
                ir = ProcessDiagram.model_validate(diagram["ir"])
            except Exception:  # noqa: BLE001 - fall back cleanly if stored IR dict is malformed
                ir = None
            if ir is not None:
                for step in derived_process_steps(ir, language=lang):
                    key = (step["stage"], step["action"])
                    if key in seen:
                        continue
                    seen.add(key)
                    entries.append({**step, "ir_actor": step.get("actor")})
                for lv in ir_step_link_verdicts(ir, set(ledger_by_id)):
                    nid = lv["node_id"]
                    rid = lv["step_ref"]
                    if lv["verdict"] == "verified":
                        verdicts.append({"step_ref": nid, "row_id": rid, "verdict": "verified", "reason": ""})
                        node_row.setdefault(nid, ledger_by_id[rid])
                    elif lv["verdict"] == "dangling":
                        verdicts.append(
                            {
                                "step_ref": nid,
                                "row_id": rid,
                                "verdict": "unverified",
                                "reason": "row id not in the ledger",
                            }
                        )
                continue
        if not (diagram.get("code") or "").strip():
            continue
        code = diagram.get("code") or ""
        is_state = "stateDiagram" in code
        labels, decisions, edges, triggers = _mermaid_graph(code)
        start = len(entries)
        for source, branch, target in edges:
            stage = labels.get(source, " ".join(source.split()))
            if branch:
                stage = f"{stage} — {branch}"
            state_to = labels.get(target, " ".join(target.split()))
            # A brace-shaped target is a gate, not a system action; saying so keeps the column honest.
            outcome = f"{state_to} (decision)" if target in decisions and not is_state else state_to
            action = triggers.get((source, target)) or outcome
            if (stage, action) in seen:
                continue
            seen.add((stage, action))
            # Design line 109's swimlane repair: in a flowchart the target node is the state the system is in
            # after this action, exactly as in a state diagram, so the Status column reads from it too. It used
            # to be TBD for every non-stateDiagram row, which left the reference document's fourth column empty
            # on the diagram shape the writer actually produces. A decision node is not a status: it stays
            # marked as the gate it is.
            entries.append(
                {
                    "stage": stage,
                    "action": action,
                    "status": outcome,
                    "node_label": labels.get(source, ""),
                    "source": source,
                    "target": target,
                }
            )
        nodes = {e["source"] for e in entries[start:]} | {e["target"] for e in entries[start:]}
        for link in diagram.get("links") or []:
            if not isinstance(link, dict):
                continue
            step_ref = str(link.get("step_ref") or "").strip()
            row_id = str(link.get("row_id") or "").strip()
            if not step_ref or not row_id:
                verdicts.append(
                    {"step_ref": step_ref, "row_id": row_id, "verdict": "unverified", "reason": "malformed link"}
                )
            elif step_ref not in nodes:
                verdicts.append(
                    {
                        "step_ref": step_ref,
                        "row_id": row_id,
                        "verdict": "unverified",
                        "reason": "step_ref not in shipped code",
                    }
                )
            elif row_id not in ledger_by_id:
                verdicts.append(
                    {
                        "step_ref": step_ref,
                        "row_id": row_id,
                        "verdict": "unverified",
                        "reason": "row id not in the ledger",
                    }
                )
            else:
                # A node's first verified link in emitted order wins the lane; later claims on the same node
                # still count as verified, but the actor is attributed from one row only, deterministically.
                verdicts.append({"step_ref": step_ref, "row_id": row_id, "verdict": "verified", "reason": ""})
                node_row.setdefault(step_ref, ledger_by_id[row_id])
    unattributed = 0
    sources = {"label": 0, "linked_row": 0, "linked_row_target": 0, "lane_word": 0, "unnamed": 0}
    for entry in entries:
        if "ir_actor" in entry:
            ir_actor = entry["ir_actor"]
            actor, origin = (str(ir_actor), "label") if ir_actor else (_UNATTRIBUTED_LANE, "unnamed")
        else:
            actor, origin = _lane_actor_source(
                entry["node_label"],
                roles,
                systems,
                [node_row.get(entry["source"]), node_row.get(entry["target"])],
            )
        entry["actor"] = actor
        sources[origin] += 1
        if actor == _UNATTRIBUTED_LANE:
            unattributed += 1
    return {
        "entries": entries,
        "unattributed": unattributed,
        "sources": sources,
        "verified": [v for v in verdicts if v["verdict"] == "verified"],
        "dropped": [v for v in verdicts if v["verdict"] == "unverified"],
        "c4_unlinked": c4_unlinked,
    }


def _swimlane_rows(state: SessionState) -> tuple[list[tuple[str, str, str, str]], int, dict[str, int]]:
    """``(stage, actor, system action, status)`` rows, the count naming no actor, and a tally of how each is known."""
    derived = _swimlane_derivation(state)
    rows = [(e["stage"], e["actor"], e["action"], e["status"]) for e in derived["entries"]]
    return rows, derived["unattributed"], derived["sources"]


def _es_text(lang: Language, key: str, **fmt: object) -> str | None:
    """Spanish assembly chrome for ``key`` (``fmt`` fills its ``{name}`` placeholders), or None when not es.

    The English emission sites keep their inline literals and en emission never consults
    ``ASSEMBLY_CHROME_ES``, so English assembly output is byte-identical by construction
    (fix-es-spec-language-leak design D1). A site reads
    ``text = _es_text(lang, key, ...) or "<english literal>"`` and renders ``text`` the same way.
    (D5 correction, fix-es-spec-coverage-gaps task 2.8: the claim is about emission, not about
    every read — one en-path site consults the dict unconditionally, the lint marker tuple that
    accepts either spelling when MATCHING the rendered absence note; it feeds matching, never
    emission, so the en bytes stay untouched.)
    """
    if lang != "es":
        return None
    template = ASSEMBLY_CHROME_ES[key]
    return template.format(**fmt) if fmt else template


def _pl(n: int, singular: str, plural: str | None = None) -> str:
    return f"{n} {singular}" if n == 1 else f"{n} {plural or singular + 's'}"


def _step_link_verdicts(state: SessionState) -> dict:
    """The ledger-link verdict for every model-emitted step link — read from the same derivation the swimlane
    table renders from, so the footer's counts and the table's actors can never disagree. A link is verified only
    when its step_ref names a node in a surviving derived row of the shipped code AND its row_id exists in the
    ledger; everything else is dropped and counted — never shipped as verified. Legacy legs carry no links: they
    report zero and the table falls back to naming what the steps themselves say.
    """
    derived = _swimlane_derivation(state)
    verified, dropped = derived["verified"], derived["dropped"]
    verified_nodes = {v["step_ref"] for v in verified}
    # A row whose only claim was dropped falls back exactly as a row with no claim does: the footer's
    # "falls back" count must mean "no verified link", never "no claim at all".
    unlinked = sum(
        1 for e in derived["entries"] if e["source"] not in verified_nodes and e["target"] not in verified_nodes
    ) + int(derived.get("c4_unlinked") or 0)
    return {
        "verified": len(verified),
        "unlinked": unlinked,
        "unverified": len(dropped),
        "rows_cited": sorted({v["row_id"] for v in verified}),
        "dropped": dropped,
    }


def swimlane_unattributed_steps(state: SessionState) -> int:
    """How many process steps the diagram leaves without a lane owner (0 when there is no diagram)."""
    rows, unattributed, _sources = _swimlane_rows(state)
    return unattributed if rows else 0


#: The swimlane table's truncation disclosure, as one shared shape instead of a string
#: that two modules must each guess at. The PDF lane recognises the emitted `…` row by
#: exactly this (artifacts/typst.py lifts it out of the data grid — an orphaned
#: one-row fragment on a continuation page, review 25), so the matcher and the emitter
#: live here together: the template builds the row, the recogniser matches it, and a
#: near-miss (`…`, empty cells, but no truncation sentence, or any cell carrying a QA
#: register id) is left exactly where it is.
SWIMLANE_DISCLOSURE_ROW = (
    "…",
    "",
    "",
    "_truncated at {shown} of {total} steps — see the diagram in section 7.2._",
)
# design-pinned: add-spanish-support design.md L134 (§7.3 swimlane disclosure row, es)
SWIMLANE_DISCLOSURE_ROW_ES = (
    "…",
    "",
    "",
    "_truncado en {shown} de {total} pasos — consulte el diagrama en la sección 7.2._",
)
#: The matcher for the disclosure sentence, BUILT FROM the template constant (never restated next
#: to it, so a template edit cannot silently orphan the regex — goldfish #26 finding 9).
_SWIMLANE_TRUNCATED_NOTE_RE = re.compile(
    "^" + re.escape(SWIMLANE_DISCLOSURE_ROW[3]).replace(r"\{shown\}", r"\d+").replace(r"\{total\}", r"\d+") + "$"
)
# design-pinned: add-spanish-support design.md L134 — es matcher, built from the es template the same way.
_SWIMLANE_TRUNCATED_NOTE_RE_ES = re.compile(
    "^" + re.escape(SWIMLANE_DISCLOSURE_ROW_ES[3]).replace(r"\{shown\}", r"\d+").replace(r"\{total\}", r"\d+") + "$"
)


def swimlane_truncation_note(total: int, shown: int = 25, *, language: Language = "en") -> str:
    """The disclosure sentence itself, with the row counts it must state."""
    row = SWIMLANE_DISCLOSURE_ROW_ES if language == "es" else SWIMLANE_DISCLOSURE_ROW
    return row[3].format(shown=shown, total=total)


def is_swimlane_disclosure_row(cells: Sequence[str]) -> bool:
    """True exactly for the truncation row this module emits — four cells, three of them
    the fixed shape, the fourth the truncation sentence. The anchored sentence regex cannot
    match around a register id, so an id-bearing row can never be mistaken for the disclosure.
    (Goldfish #26 removed a separate id guard here: unreachable once shape+regex hold, and its
    credited test was really testing the shape.)
    """
    if len(cells) != 4 or tuple(cells[:3]) != SWIMLANE_DISCLOSURE_ROW[:3]:
        return False
    return bool(
        _SWIMLANE_TRUNCATED_NOTE_RE.match(cells[3].strip()) or _SWIMLANE_TRUNCATED_NOTE_RE_ES.match(cells[3].strip())
    )


def render_swimlane_summary(state: SessionState, *, language: Language | None = None) -> str:
    """Section 7's closing subsection: the lanes the diagram actually draws.

    Generated from the Mermaid source rather than written by a model, so the table cannot disagree with the picture
    above it. A step whose lane the diagram does not name is shown in an `Unattributed` lane — that is a gap in the
    flow, reported rather than a lane quietly guessed.
    """
    lang = _session_language(state, language)
    diagrams = [d for d in (state.diagrams or []) if isinstance(d, dict) and (d.get("code") or "").strip()]
    if not diagrams:
        return (
            "_"
            + (
                _es_text(lang, "swimlane.no_diagram_note")
                or f"{TBD}: no process diagram was produced for this run, so the lanes cannot be read from one. "
                "Confirm the steps from trigger to outcome and who owns each."
            )
            + "_"
        )

    rows, unattributed, sources = _swimlane_rows(state)
    if not rows:
        return (
            "_"
            + (
                _es_text(lang, "swimlane.unreadable_note")
                or f"{TBD}: the process diagram for this run could not be read as steps — it names no labelled nodes "
                "and edges, so there are no lanes to summarise."
            )
            + "_"
        )
    # design-pinned: add-spanish-support design.md L135 (§7.3 swimlane table header)
    header = (
        "| Etapa | Actor | Acción del sistema | Estado |"
        if lang == "es"
        else "| Stage | Actor | System Action | Status |"
    )
    lines = [header, "|---|---|---|---|"]
    for stage, actor, action, status in rows[:25]:
        # design-pinned: add-spanish-support design.md L133 (lane name "Sin atribuir" wherever it displays)
        shown_actor = "Sin atribuir" if lang == "es" and actor == _UNATTRIBUTED_LANE else actor
        lines.append(f"| {_cell(stage)} | {_cell(shown_actor)} | {_cell(action)} | {_cell(status)} |")
    if len(rows) > 25:
        # A swimlane table longer than this stops being a summary. The reader is owed how much was dropped: a note
        # that says only "truncated at 25" cannot tell a process of 27 steps from one of 200. The row's exact shape
        # is shared with the PDF lane (`is_swimlane_disclosure_row`), which renders the sentence above the grid
        # instead of shipping the `…` row to a continuation page alone.
        lines.append(f"| … | | | {swimlane_truncation_note(len(rows), language=lang)} |")
    table = "\n".join(lines)
    if unattributed:
        lane_shown = "Sin atribuir" if lang == "es" else _UNATTRIBUTED_LANE
        unattributed_note = _es_text(
            lang,
            "swimlane.unattributed_note",
            n=unattributed,
            paso="paso" if unattributed == 1 else "pasos",
            pron="lo" if unattributed == 1 else "los",
            lane=lane_shown,
        ) or (
            f"{unattributed} step(s) sit in the `{lane_shown}` lane: the diagram does not name who performs "
            "them. Each one needs a lane owner before delivery."
        )
        table += f"\n\n_{unattributed_note}_"
    if sources["linked_row"] or sources["linked_row_target"] or sources["lane_word"]:
        # Named actors are not all equally known: a captured role or system written into the step's own wording
        # is direct evidence and needs no caveat (a lane where every actor is of that kind prints nothing here —
        # that is how notes stop being ignored). The weaker kinds — an actor inherited from the linked register
        # row, or a leading phrase matched to a captured name — are what this sentence is for.
        provenance_note = _es_text(
            lang,
            "swimlane.provenance_note",
            label=sources["label"],
            total=len(rows),
            linked=sources["linked_row"] + sources["linked_row_target"],
            lane_word=sources["lane_word"],
        ) or (
            f"{sources['label']} of {len(rows)} actor(s) name the actor in the step's own wording; "
            f"{sources['linked_row'] + sources['linked_row_target']} are named by the register row a verified "
            f"link ties to the step; {sources['lane_word']} rest on a leading phrase that matches a captured "
            "name, which is weaker evidence and worth a glance."
        )
        table += f"\n\n_{provenance_note}_"
    link_stats = _step_link_verdicts(state)
    if link_stats["verified"] or link_stats["unverified"]:
        # The ledger-link claim is only as good as its verification, and this footer says exactly what the
        # register can back: verified steps, steps that fall back to inference, and the links dropped as
        # unverifiable — named, bounded, never silently swallowed.
        verified = link_stats["verified"]
        unlinked = link_stats["unlinked"]
        dropped = link_stats["unverified"]
        dropped_ids = [v["row_id"] for v in link_stats["dropped"] if v["row_id"]]
        listed = (
            (
                " ("
                + ", ".join(dropped_ids[:3])
                + (f", +{len(dropped_ids) - 3} more" if len(dropped_ids) > 3 else "")
                + ")"
            )
            if dropped_ids
            else ""
        )
        more = (_es_text(lang, "swimlane.more_suffix", n=len(dropped_ids) - 3) or "") if len(dropped_ids) > 3 else ""
        listed_es = (" (" + ", ".join(dropped_ids[:3]) + more + ")") if dropped_ids else ""
        if lang == "es":
            note = _es_text(
                lang,
                "swimlane.link_stats_note",
                verified=verified,
                v_paso="paso" if verified == 1 else "pasos",
                v_verb="lleva" if verified == 1 else "llevan",
                unlinked=unlinked,
                u_paso="paso" if unlinked == 1 else "pasos",
                u_verb="vuelve" if unlinked == 1 else "vuelven",
                dropped=dropped,
                d_enlace="enlace" if dropped == 1 else "enlaces",
                d_adj="descartado" if dropped == 1 else "descartados",
                listed=listed_es,
            )
            table += f"\n\n_{note}_"
        else:
            verified_verb = "carries" if verified == 1 else "carry"
            unlinked_verb = "falls" if unlinked == 1 else "fall"
            table += (
                f"\n\n_{_pl(verified, 'step')} {verified_verb} a verified ledger link; "
                f"{_pl(unlinked, 'step')} {unlinked_verb} back to inference; "
                f"{_pl(dropped, 'link')} dropped{listed}._"
            )
    return table


def status_model_rows(state: SessionState) -> tuple[list[tuple[str, list[str], list[str]]], list[str]]:
    """The canonical status set read off the run's diagrams, plus the labels deliberately kept out of it.

    Design line 109 adopts the reference deliverable's cut (its §16.2, "Canonical Order Status Model"): the
    lifecycle stays a single auditable path only if a condition recorded *on* a step — a no-show, a late hand-off,
    an approval pending, "yes"/"no" on a gate — is not allowed to become a status. Statuses are the named states
    transitions land on; everything else the diagram labels is reported as a flag instead of silently joining the
    set, so a reviewer can see the difference rather than re-deriving it from the picture.
    """
    enters: dict[str, list[str]] = {}
    exits: dict[str, list[str]] = {}
    flags: list[str] = []
    for diagram in state.diagrams or []:
        if not isinstance(diagram, dict):
            continue
        code = diagram.get("code") or ""
        if not code.strip():
            continue
        labels, decisions, edges, _triggers = _mermaid_graph(code)
        for source, branch, target in edges:
            source_label = " ".join((labels.get(source) or source).split())
            target_label = " ".join((labels.get(target) or target).split())
            # A gate is a decision point, not a position in the lifecycle; its branch text is a flag. It may still
            # name where a state is entered from, which is informative, but it must never become a status row
            # itself - that is the exact confusion the reference deliverable's status model exists to prevent.
            if target in decisions:
                flag = " ".join((branch or target_label).split())
                if flag and flag not in flags:
                    flags.append(flag)
                continue
            if not target_label:
                continue
            enters.setdefault(target_label, []).append(source_label)
            if source not in decisions:
                exits.setdefault(source_label, []).append(target_label)
                # A state that is only ever left (the entry point) still belongs to the set.
                enters.setdefault(source_label, [])
    rows = [(status, enters.get(status, []), exits.get(status, [])) for status in enters]
    return rows, [flag for flag in flags if flag not in enters]


#: Ledger prose that defines a lifecycle: an enumeration of states and/or transition pairs. The final leg
#: recorded "The claim lifecycle has exactly 9 states: Submitted, ... and Closed." and "Only 11 transitions are
#: allowed: Submitted -> Intake Validated; ..." — FACT/FR rows the §7.4 renderer used to ignore entirely while
#: dumping 18 rows of diagram adjacency under a "Canonical" heading (change machine-review-loop... task 1.2).
_LIFECYCLE_PROSE_RE = re.compile(r"lifecycle|state machine|states?[\s:=]|→|->", re.I)
_STATE_ENUM_RE = re.compile(r"\bstates?\s*(?:are|:)\s*(.+?)(?:\.|;|$)", re.I | re.S)
_TRANSITION_PAIR_RE = re.compile(r"([A-Za-z][\w' \-]{1,40}?)\s*(?:→|->)\s*([A-Za-z][\w' \-]{1,40}?)(?=\s*[;.]|$)", re.M)


def _recorded_status_model(state: SessionState) -> dict[str, Any] | None:
    """The state set and transitions the ledger itself records, with the row ids it was read from.

    Deliberately textual: the record only counts as holding a model when its prose enumerates states or names
    transition pairs — "lifecycle events" or "lifecycle section" prose proves nothing and yields nothing. Every
    row kind can carry the model (the final leg carried it in FACT and FR rows); the channel of the rows that
    contributed decides how far the section may call it canonical.
    """
    states: list[str] = []
    enters: dict[str, list[str]] = {}
    exits: dict[str, list[str]] = {}
    pairs: set[tuple[str, str]] = set()
    cited: list[str] = []
    channels: set[str] = set()
    for item in state.ledger:
        text = f"{item.title} {item.body}"
        if not _LIFECYCLE_PROSE_RE.search(text):
            continue
        clean = " ".join(text.replace("**", "").split())
        contributed = False
        enum = _STATE_ENUM_RE.search(clean)
        if enum:
            for part in re.split(r",|\band\b", enum.group(1)):
                name = " ".join(part.split()).strip(" .:")
                if (
                    1 <= len(name.split()) <= 4
                    and re.fullmatch(r"[A-Z][A-Za-z][\w' \-]{1,38}", name)
                    and name not in states
                ):
                    states.append(name)
                    contributed = True
        for raw_a, raw_b in _TRANSITION_PAIR_RE.findall(clean):
            a, b = " ".join(raw_a.split()), " ".join(raw_b.split())
            for name in (a, b):
                if name not in states:
                    states.append(name)
            if (a, b) in pairs:
                continue  # the same transition restated in another row is one transition, cited once
            pairs.add((a, b))
            enters.setdefault(b, []).append(a)
            exits.setdefault(a, []).append(b)
            contributed = True
        if contributed:
            cited.append(item.id)
            channels.add(str(item.source_channel))
    if not states:
        return None
    return {
        "states": states,
        "enters": enters,
        "exits": exits,
        "transitions": len(pairs),
        "cited": cited,
        "channels": sorted(channels),
        "canonical": bool(channels) and channels <= _HUMAN_SOURCE_CHANNELS,
    }


def _canonical_status_block(state: SessionState, *, language: Language | None = None) -> list[str]:
    """§7's status-model subsection: the recorded model first and channel-disclosed, the figure only ever a
    comparison against it — or the proposed set, or the honest statement that nothing could be read."""
    lang = _session_language(state, language)
    recorded = _recorded_status_model(state)
    rows, flags = status_model_rows(state)
    if recorded:
        if recorded["canonical"]:
            heading = f"### {_es_text(lang, 'status.canonical_heading') or 'Canonical Status Model'}"
        else:
            heading = "### " + (
                _es_text(lang, "status.recorded_heading") or "Status Model (recorded — awaiting human confirmation)"
            )
        # design-pinned: add-spanish-support design.md L135 (§7.4 status-model table header)
        status_header = (
            "| Estado | Ingresa desde | Sale hacia |" if lang == "es" else "| Status | Entered from | Exits to |"
        )
        lines = [
            "",
            heading,
            "",
            status_header,
            "|---|---|---|",
        ]
        entry_marker = _es_text(lang, "status.entry_marker") or "— (entry point)"
        terminal_marker = _es_text(lang, "status.terminal_marker") or "— (terminal)"
        for status in recorded["states"]:
            froms = dict.fromkeys(recorded["enters"].get(status, []))
            tos = dict.fromkeys(recorded["exits"].get(status, []))
            lines.append(
                f"| {_cell(status)} | {_cell(', '.join(froms) or entry_marker)} "
                f"| {_cell(', '.join(tos) or terminal_marker)} |"
            )
        table = "\n".join(lines)
        ids = ", ".join(recorded["cited"])
        transitions = recorded["transitions"]
        if recorded["canonical"]:
            note = _es_text(
                lang,
                "status.recorded_note",
                n=len(recorded["states"]),
                t=transitions,
                ids=ids,
            ) or (
                f"{len(recorded['states'])} states and {transitions} transitions quoted from ledger rows "
                f"{ids} — the record the stakeholder stood behind."
            )
            table += f"\n\n_{note}_"
        else:
            note = _es_text(
                lang,
                "status.recorded_unconfirmed_note",
                n=len(recorded["states"]),
                t=transitions,
                ids=ids,
                channels="/".join(recorded["channels"]),
            ) or (
                f"{len(recorded['states'])} states and {transitions} transitions quoted from ledger rows "
                f"{ids}, recorded through the {'/'.join(recorded['channels'])} channel: the run holds the model, "
                "but no stakeholder has confirmed it — confirm or replace these rows to make the model canonical."
            )
            table += f"\n\n_{note}_"
        if rows:
            implied = {status for status, _e, _x in rows}
            never_reached = [s for s in recorded["states"] if s not in implied]
            unnamed = sorted(implied - set(recorded["states"]))
            parts = []
            never_reached_label = _es_text(lang, "status.never_reaches") or "recorded states the figure never reaches: "
            unnamed_label = _es_text(lang, "status.not_named") or "figure states the record does not name: "
            if never_reached:
                parts.append(
                    never_reached_label
                    + ", ".join(map(repr, never_reached[:6]))
                    + (" …" if len(never_reached) > 6 else "")
                )
            if unnamed:
                parts.append(unnamed_label + ", ".join(map(repr, unnamed[:6])) + (" …" if len(unnamed) > 6 else ""))
            if parts:
                disagrees = _es_text(lang, "status.disagrees", parts="; ".join(parts)) or (
                    f"The run's figure disagrees with the recorded model — {'; '.join(parts)} — a finding for "
                    "the diagram's author, not a second status model."
                )
                table += f"\n\n_{disagrees}_"
        return [table, ""]

    if not rows:
        canonical_heading = _es_text(lang, "status.canonical_heading") or "Canonical Status Model"
        no_set_note = _es_text(lang, "status.no_set_note") or (
            f"{TBD}: no status set could be read from this run's diagram, so no lifecycle can be declared. "
            "Name the states the object passes through, from intake to its final disposition."
        )
        return ["", f"### {canonical_heading}", "", f"_{no_set_note}_"]

    is_state_diagram = any(
        "stateDiagram" in (d.get("code") or "") for d in (state.diagrams or []) if isinstance(d, dict)
    )
    if is_state_diagram:
        heading_text = f"### {_es_text(lang, 'status.canonical_heading') or 'Canonical Status Model'}"
    else:
        heading_text = "### " + (
            _es_text(lang, "status.proposed_heading")
            or "Status Model (proposed — derived from the diagram, not yet canonical)"
        )
    lines = [
        "",
        # A real stateDiagram is the shape a human-delivered model takes: it keeps the canonical heading.
        # A flowchart's adjacency does not: it is a proposal until the ledger records states, and the section
        # says so instead of presenting an inferred table as fact.
        heading_text,
        "",
    ]
    if not is_state_diagram:
        proposal_note = _es_text(lang, "status.no_lifecycle_note") or (
            f"{TBD}: no ledger row states the lifecycle, so the set below is derived from the run's figure and "
            "is a proposal — accept or replace it."
        )
        lines += [f"_{proposal_note}_", ""]
    # design-pinned: add-spanish-support design.md L135 (§7.4 status-model table header)
    lines += [
        "| Estado | Ingresa desde | Sale hacia |" if lang == "es" else "| Status | Entered from | Exits to |",
        "|---|---|---|",
    ]
    entry_marker = _es_text(lang, "status.entry_marker") or "— (entry point)"
    terminal_marker = _es_text(lang, "status.terminal_marker") or "— (terminal)"
    for status, sources, targets in rows:
        lines.append(
            f"| {_cell(status)} | {_cell(', '.join(dict.fromkeys(sources)) or entry_marker)} "
            f"| {_cell(', '.join(dict.fromkeys(targets)) or terminal_marker)} |"
        )
    table = "\n".join(lines)
    if flags:
        flags_note = _es_text(lang, "status.flags_note", flags=", ".join(repr(flag) for flag in flags)) or (
            f"Flags kept out of the status set: {', '.join(repr(flag) for flag in flags)}. Each one is a "
            "condition recorded on a step, not a position in the lifecycle: a set that mixes the two stops "
            "being single-path and stops being auditable."
        )
        table += f"\n\n_{flags_note}_"
    return [table, ""]


def render_process_flow(state: SessionState, *, language: Language | None = None) -> str:
    """The End-to-End Process Flow section: the diagram notes as narrative, then the figure's home.

    Both subsections are always emitted — a run that produced no diagram still owes the reader the heading and
    an explicit statement that the flow is missing, rather than a silently shorter document.
    """
    lang = _session_language(state, language)
    diagrams = [d for d in (state.diagrams or []) if isinstance(d, dict)]

    blocks: list[str] = [f"### {_es_text(lang, 'flow.narrative_heading') or 'Process Flow Narrative'}", ""]
    if diagrams:
        for diagram in diagrams:
            default_title = _es_text(lang, "flow.default_title") or "Process flow"
            title = " ".join((diagram.get("title") or default_title).split())
            notes = " ".join((diagram.get("notes") or "").split())
            if notes:
                blocks.append(f"**{title}.** {notes}\n")
            else:
                order_note = _es_text(lang, "flow.diagram_order") or (
                    "Read the diagram below in order: each edge is a hand-off between the roles listed in section 5."
                )
                blocks.append(f"**{title}.** {order_note}\n")
    else:
        no_flow_note = _es_text(lang, "flow.no_flow_note") or (
            "_No end-to-end flow was captured for this run. Confirm the steps from trigger to outcome so the "
            "process diagram can be drawn._"
        )
        blocks.append(f"{no_flow_note}\n")

    # design-pinned: add-spanish-support design.md L134 (§7.2 heading)
    blocks += ["### Diagrama de Proceso" if lang == "es" else "### Process Diagram", ""]
    sourced = [d for d in diagrams if (d.get("code") or "").strip()]
    if sourced:
        # The reference deliverable prints the Mermaid source inside section 7, and the Markdown file is
        # itself a deliverable. Typst/PDF skip fenced Mermaid (they typeset the rendered SVG figure), and
        # HTML folds the source into a collapsed block under the inline figure, so this does not duplicate.
        for diagram in sourced:
            code = (diagram.get("code") or "").strip()
            if code.startswith("```"):
                code = code.strip("`").strip()  # the writer fenced its own fence
            title = " ".join((diagram.get("title") or (_es_text(lang, "flow.default_title") or "Process flow")).split())
            mermaid_note = _es_text(lang, "flow.mermaid_source", title=title) or f"Mermaid source — {title}."
            blocks += [f"_{mermaid_note}_", "", "```mermaid", code, "```", ""]
    elif diagrams:
        blocks.append(
            _es_text(lang, "flow.typeset_note")
            or "The diagram is typeset from the Mermaid source in the deliverable bundle."
        )
    else:
        blocks.append(f"_{_es_text(lang, 'flow.no_diagram_note') or 'No process diagram was produced for this run.'}_")

    blocks += [
        "",
        f"### {_es_text(lang, 'flow.swimlane_heading') or 'Swimlane Summary'}",
        "",
        render_swimlane_summary(state, language=lang),
    ]
    # The status model closes §7: it is read from the same source as the lanes above it, so the two cannot
    # disagree, and it stays numbered 7.4 rather than renumbering the subsections the reference document pins.
    blocks += _canonical_status_block(state, language=lang)
    return "\n".join(blocks).strip()


_USER_STORY_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\b(US-[A-Za-z0-9-]+)\b[*)\]\s:.|-]*\s*(.*)$")
#: The article is optional, and the phrase has to be the story form (`, I want`). A live leg lost five of its
#: thirteen stories to the article-only pattern: "As Claims desk staff, I want …" matched nothing, so the story
#: printed under `Unassigned` while the same role's own heading claimed no story had been captured - three of that
#: section's four gap notes were an artifact of this regex rather than a gap in the evidence.
#:
#: Bilingual (task 4.1): the Spanish story form is ``Como <rol>, quiero <capacidad>, para <beneficio>.`` — no
#: article before the role, and the verb is ``quiero``. The English alternative is tried first, so an English
#: story matches exactly as before; ``como … quiero`` only ever fires on Spanish text.
_STORY_ROLE_RE = re.compile(r"\b(?:as\s+(?:(?:a|an|the)\s+)?|como\s+)([^,;]+?),\s*(?:i want|quiero)\b", re.I)
#: ``acceptance:`` / ``accepted:`` in English, ``Criterios de aceptación:`` in Spanish. ``aceptaci[oó]n`` covers
#: the accented and folded forms; the English branch is unchanged.
_ACCEPTANCE_RE = re.compile(r"(?:accept(?:ance|ed)|criterios?\s+de\s+aceptaci[oó]n)\s*[:\-–]\s*(.+)", re.I)
#: A stakeholder line is "Role — short need"; the role is the part before the need.
_STAKEHOLDER_ROLE_RE = re.compile(r"^(.{2,40}?)(?:\s*[—–]\s*|\s*[:|]\s*|\s*\().*$")


def _stakeholder_roles(state: SessionState) -> list[str]:
    """Role labels from the approved summary, so section 9 has a table per known role."""
    labels: list[str] = []
    seen: set[str] = set()
    for entry in state.summary.stakeholders if state.summary else []:
        text = " ".join(str(entry).split())
        if not text:
            continue
        match = _STAKEHOLDER_ROLE_RE.match(text)
        label = ((match.group(1) if match else text) or "").strip(" .,;")[:40].strip()
        if not label:
            continue
        label = label[:1].upper() + label[1:]
        key = _role_key(label)
        if key in seen:
            continue
        seen.add(key)
        labels.append(label)
    return labels


#: Stories whose `As a …` role matches no §5 persona. The live run invented `### System owner` and `### User`
#: headings beside its four approved personas; a story cannot promote itself to a persona.
_OTHER_ROLES = "Unassigned"


def render_user_stories_by_role(state: SessionState, *, language: Language | None = None) -> str:
    """Regroup the user stories the use-case writer produced into one table per role.

    The role headings are the personas section 5 approved, so the two sections cannot disagree. A story naming a
    different role stays visible under one `Unassigned` table with the role it claims recorded in its own column,
    which is also how a reviewer sees that section 5 is missing that role.
    """
    lang = _session_language(state, language)
    #: Both drafts can carry a story line: the use-case writer lists them with the cases and the section-9 draft
    #: groups them by role. Reading only the use-case draft dropped a story written nowhere else.
    body = "\n".join([state.sections.get("use_cases") or "", state.sections.get("user_stories") or ""])
    seeded = {_role_key(label): label for label in (_stakeholder_roles(state) or _story_roles(state))}
    roles: dict[str, list[dict[str, str]]] = {label: [] for label in seeded.values()}
    order: list[str] = list(seeded.values())
    extras: list[dict[str, str]] = []
    by_id: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None

    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            current = None
            continue
        acceptance = _ACCEPTANCE_RE.search(line)
        story = _USER_STORY_RE.match(line)
        if story:
            text = story.group(2).strip()
            if acceptance:
                text = text[: acceptance.start()].strip(" -–\t")
            role_match = _STORY_ROLE_RE.search(text)
            role = (role_match.group(1).strip() if role_match else "Unassigned").strip()
            role = seeded.get(_role_key(role), role[:1].upper() + role[1:])
            current = {
                "id": story.group(1),
                "story": text,
                "acceptance": acceptance.group(1).strip() if acceptance else "",
            }
            previous = by_id.get(current["id"])
            if previous is not None:
                #: The same story written in both drafts stays one row; the acceptance from whichever says it wins.
                if not previous["acceptance"]:
                    previous["acceptance"] = current["acceptance"]
                current = previous
                continue
            if not seeded:
                # No approved personas to group against: fall back to one heading per stated role.
                if role not in roles:
                    roles[role] = []
                    order.append(role)
                roles[role].append(current)
                by_id[current["id"]] = current
            elif role in roles:
                roles[role].append(current)
                by_id[current["id"]] = current
            else:
                #: The Unassigned table names the role, so the placed row is a copy carrying it.
                entry = {**current, "role": role}
                extras.append(entry)
                by_id[current["id"]] = entry
                current = entry
            continue
        if current is not None and acceptance and not current["acceptance"]:
            current["acceptance"] = acceptance.group(1).strip()

    #: Generated stories derived at assembly time fill the gaps the writer provably left behind. They render in
    #: the same role tables, visibly marked and cited to their source FR, and are never deduped against the
    #: writer's rows — a captured story is never duplicated by a derived one (the FR-coverage evidence is the
    #: gate that keeps the two sets honest).
    for generated in generate_missing_stories(state):
        role_label = generated.role
        role_key = _role_key(generated.role)
        match = next((label for label in order if _role_key(label) == role_key), None)
        entry = {
            "id": generated.id,
            "story": generated.story,
            "acceptance": "",
            "generated": True,
            "source_fr": generated.source_fr,
        }
        if match is not None:
            roles[match].append(entry)
        else:
            extras.append({**entry, "role": role_label})

    if not order and not extras:
        return (
            "_"
            + (
                _es_text(lang, "stories.no_standalone")
                or "No standalone user stories were captured; they are listed with the use cases above."
            )
            + "_"
        )

    blocks: list[str] = []

    def _generated_row(entry: dict, with_role: bool) -> str | None:
        """One derived story row at its decided fate (R4 — quote-or-ask, design 2026-11-30-post-leg-defect-fixes.md).

        * discarded at the gate: no section-9 row at all — the named gap prints in section 14;
        * confirmed at the gate: a real row whose acceptance cell quotes the source FR's register
          acceptance verbatim (or shows the visible gap when the FR has none) — never invented text;
        * undecided (gate off / not reached): the historical derived rendering with its hardcoded cell.
        """
        decision = (state.story_decisions or {}).get(entry["id"], "")
        if decision == "discarded":
            return None
        if decision == "confirmed":
            source = _by_id(state).get(entry.get("source_fr", ""))
            quoted = "; ".join(c.strip() for c in (source.acceptance if source else []) if c and c.strip())
            no_acc = _es_text(lang, "stories.no_acceptance_for", fr=entry["source_fr"]) or (
                f"no acceptance captured for {entry['source_fr']}"
            )
            acceptance = quoted or f"_{no_acc}_"
            source_chunk = (
                "_"
                + (_es_text(lang, "stories.source_suffix", fr=entry["source_fr"]) or f"(source: {entry['source_fr']})")
                + "_"
            )
            story_cell = f"{_cell(entry['story'], None)} {source_chunk}"
            role_cell = f"| {_cell(entry.get('role', ''))} " if with_role else ""
            return f"| {entry['id']} {role_cell}| {story_cell} | {acceptance} |"
        derived_chunk = (
            "_"
            + (
                _es_text(lang, "stories.derived_suffix", fr=entry["source_fr"])
                or f"(derived — not sponsor-captured; {entry['source_fr']})"
            )
            + "_"
        )
        story_cell = f"{_cell(entry['story'], None)} {derived_chunk}"
        role_cell = f"| {_cell(entry.get('role', ''))} " if with_role else ""
        derived_cell = _es_text(lang, "stories.derived_cell") or "derived — no acceptance criteria captured"
        return f"| {entry['id']} {role_cell}| {story_cell} | {derived_cell} |"

    for role in order:
        blocks += [f"### {role}", ""]
        if not roles[role]:
            no_story_note = _es_text(lang, "stories.no_story_for_role", role=role) or (
                f"{TBD}: no user story has been captured for the {role} role yet."
            )
            blocks += [f"_{no_story_note}_", ""]
            continue
        # design-pinned: add-spanish-support design.md L135 (§9 story table header)
        story_header = (
            "| ID | Historia de usuario | Criterios de aceptación |"
            if lang == "es"
            else "| ID | User story | Acceptance criteria |"
        )
        blocks += [story_header, "|---|---|---|"]
        for entry in roles[role]:
            if entry.get("generated"):
                row = _generated_row(entry, with_role=False)
                if row is not None:
                    blocks.append(row)
            else:
                blocks.append(
                    f"| {entry['id']} | {_cell(entry['story'], None)} | "
                    f"{_cell(entry['acceptance'], None) or (_es_text(lang, 'tables.missing_acceptance') or MISSING_ACCEPTANCE)} |"
                )
        blocks.append("")

    if extras:
        # design-pinned: add-spanish-support design.md L133 (the Unassigned role heading displays "Sin asignar")
        unassigned_heading = "Sin asignar" if lang == "es" else _OTHER_ROLES
        blocks += [
            f"### {unassigned_heading}",
            "",
            _es_text(lang, "stories.extras_header") or "| ID | Role as stated | User story | Acceptance criteria |",
            "|---|---|---|---|",
        ]
        for entry in extras:
            if entry.get("generated"):
                row = _generated_row(entry, with_role=True)
                if row is not None:
                    blocks.append(row)
            else:
                # design-pinned: add-spanish-support design.md L133 (the Unassigned role displays "Sin asignar")
                stated_role = "Sin asignar" if lang == "es" and entry["role"] == _OTHER_ROLES else entry["role"]
                blocks.append(
                    f"| {entry['id']} | {_cell(stated_role)} | {_cell(entry['story'], None)} "
                    f"| {_cell(entry['acceptance'], None) or (_es_text(lang, 'tables.missing_acceptance') or MISSING_ACCEPTANCE)} |"
                )
        claims = ", ".join(dict.fromkeys(entry["role"] for entry in extras))
        claims_note = _es_text(lang, "stories.extras_note", claims=claims) or (
            f"{TBD}: {claims} appear in these stories but not in the role personas — confirm whether they are "
            "roles this project serves."
        )
        blocks.append(f"\n_{claims_note}_")
        blocks.append("")
    return "\n".join(blocks).strip()


def _captured_story_texts(state: SessionState) -> list[str]:
    """Every story line the writer drafts carry, deduplicated by id, with acceptance stripped.

    The generated-story pass asks only whether an FR is *provably covered* — that is, whether some captured
    story shares real content words with it. A fuzzy match is honest here: it refuses to generate a story for
    an FR the writer probably did capture, which is the failure mode that produces a fabricated duplicate.
    """
    body = "\n".join([state.sections.get("use_cases") or "", state.sections.get("user_stories") or ""])
    seen_ids: set[str] = set()
    texts: list[str] = []
    for raw in body.splitlines():
        line = raw.strip()
        story = _USER_STORY_RE.match(line)
        if not story:
            continue
        if story.group(1) in seen_ids:
            continue
        seen_ids.add(story.group(1))
        text = story.group(2).strip()
        acceptance = _ACCEPTANCE_RE.search(text)
        if acceptance:
            text = text[: acceptance.start()].strip(" -–\t")
        if text:
            texts.append(text)
    return texts


def _significant_words(text: str) -> set[str]:
    """Content words worth a coverage match: long enough not to be a grammatical particle, and not function words.

    The existing `_content_words` is for near-duplicate register detection and keeps "the" — fine for that, but a
    story that restates "The broker shall submit a claim" has nothing in common with "Broker — view the dashboard"
    except exactly that particle, which is not evidence that an FR is covered.
    """
    function_words = {
        "the",
        "a",
        "an",
        "and",
        "or",
        "to",
        "of",
        "with",
        "in",
        "on",
        "at",
        "by",
        "from",
        "for",
        "every",
        "same",
        "each",
        "that",
        "this",
        "it",
        "is",
        "are",
        "was",
        "were",
        "have",
        "has",
        "been",
        "be",
        "can",
        "could",
        "would",
        "may",
        "might",
        "will",
        "shall",
        "should",
        "must",
        "their",
        "its",
        "his",
        "her",
        "they",
        "them",
        "these",
        "those",
        "not",
        "no",
        "nor",
        "but",
        "yet",
        "as",
    }
    # Story/metric coverage must SEE domain vocabulary ("claim", "claims"): `_WORD_STOP` is the near-duplicate
    # REGISTER stoplist and, now that it actually filters, would strip exactly those words and sink every
    # coverage match below the shared-word threshold. Extract directly instead — identical to the baseline set
    # `_content_words` produced while `_WORD_STOP` was inert — so only this function's own particle list applies.
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").casefold()) if len(w) >= 4 and w not in function_words}


def _story_covers(item: LedgerItem, captured: list[str]) -> bool:
    """True when a captured story provably covers this requirement.

    Two significant shared words, or one significant shared word plus one distinctive word — enough for a story
    to restate an FR, not enough to let a generic particle claim it. When in doubt, no story is generated and
    the FR stays visible in section 14, which is honest; generating a fabricated duplicate is not.
    """
    need = _significant_words(" ".join(f"{item.title or ''} {item.body or ''}".split()))
    if not need:
        return False
    return any(len(need & _significant_words(story)) >= 2 for story in captured)


def _story_role_for_requirement(state: SessionState, item: LedgerItem) -> str | None:
    """The approved role the requirement's text itself names — never a guess. None means no role evidence."""
    roles = _stakeholder_roles(state) or _story_roles(state)
    text = " ".join(f"{item.subject or ''} {item.title or ''} {item.body or ''}".split()).lower()
    for role in roles:
        variants = _role_variants(role)
        if any(v in text for v in variants):
            return role
    return None


def _generated_story_text(item: LedgerItem, role: str) -> str:
    """The story's own words: the requirement's capability, in the role's first person, no invented benefit."""
    text = " ".join((item.body or item.title or "").split()).rstrip(".")
    fragment = re.split(r"(?<=[.;:])\s+|,\s+", text, maxsplit=1)[0].strip()
    if len(fragment) > 160:
        fragment = fragment[:160].rsplit(" ", 1)[0].rstrip()
    article = "an" if role and role[0].lower() in "aeiou" else "a"
    fragment = fragment[0].lower() + fragment[1:] if fragment else ""
    return f"As {article} {role}, I want {fragment}."


def generate_missing_stories(state: SessionState) -> list[GeneratedStory]:
    """Mint derived stories for functional requirements the writer's drafts do not provably cover — once, at assembly.

    Stored on the state, so replay renders the same rows byte-identically and no id is ever minted twice.
    Captured wins: a story the writer produced is never duplicated by a generated one. An FR whose role the
    ledger cannot name is not a story at all — it stays visible in section 14 as an honest gap.
    """
    if state.generated_stories:
        return list(state.generated_stories)
    captured = _captured_story_texts(state)
    generated: list[GeneratedStory] = []
    for item in state.requirements():
        if not (item.category and item.category.value == "functional"):
            continue
        text = " ".join(f"{item.title or ''} {item.body or ''}".split()).strip()
        if not text:
            continue
        if _story_covers(item, captured):
            continue
        role = _story_role_for_requirement(state, item)
        if not role:
            continue
        generated.append(
            GeneratedStory(
                id=state.mint_id("story"),
                story=_generated_story_text(item, role),
                source_fr=item.id,
                role=role,
                provenance="standard",
            )
        )
    state.generated_stories = list(generated)
    return list(generated)


def _no_story_requirements(state: SessionState) -> list[str]:
    """Functional requirements with no provably captured story AND no role evidence — the honest fallback."""
    captured = _captured_story_texts(state)
    out: list[str] = []
    for item in state.requirements():
        if not (item.category and item.category.value == "functional"):
            continue
        text = " ".join(f"{item.title or ''} {item.body or ''}".split()).strip()
        if not text:
            continue
        if _story_covers(item, captured):
            continue
        if not _story_role_for_requirement(state, item):
            out.append(item.id)
    return out


def _generated_story_block(state: SessionState) -> str:
    """Section 14's derived-story block: counts and source ids, kept apart from the gap list itself.

    When the final gate has run, the block reports what the sponsor decided: confirmed rows are listed as
    confirmed, discarded rows are the named gaps of section 14 (R4, design 2026-11-30-post-leg-defect-fixes.md).
    """
    generated = state.generated_stories or []
    no_role = _no_story_requirements(state)
    if not generated and not no_role:
        return ""
    lang = _session_language(state)
    decisions = state.story_decisions or {}
    lines: list[str] = []
    if generated:
        n_gen = len(generated)
        historia = "historia" if n_gen == 1 else "historias"
        adj = "derivada" if n_gen == 1 else "derivadas"
        gen_heading = "### " + (
            _es_text(lang, "stories.generated_heading") or "Generated stories (derived — not sponsor-captured)"
        )
        if decisions:
            confirmed = [s for s in generated if decisions.get(s.id) == "confirmed"]
            discarded = [s for s in generated if decisions.get(s.id) == "discarded"]
            counts = _es_text(
                lang,
                "stories.generated_counts",
                n=n_gen,
                historia=historia,
                adj=adj,
                confirmed=len(confirmed),
                discarded=len(discarded),
            ) or (
                f"{len(generated)} {'story' if len(generated) == 1 else 'stories'} derived from the register "
                f"— never sponsor-captured; {len(confirmed)} confirmed, {len(discarded)} discarded at the "
                "final gate."
            )
            lines = [gen_heading, "", counts, ""]
            for story in generated:
                if decisions.get(story.id) == "discarded":
                    continue
                lines.append(
                    _es_text(
                        lang,
                        "stories.confirmed_line",
                        id=story.id,
                        role=story.role,
                        story=story.story,
                        fr=story.source_fr,
                    )
                    or f"- {story.id} — {story.role}: {story.story} (source: {story.source_fr}) — confirmed at the "
                    "final gate"
                )
            if discarded:
                disc_heading = _es_text(lang, "stories.discarded_heading") or "Discarded at the final gate (named gaps)"
                lines += ["", f"### {disc_heading}", ""]
                lines += [
                    _es_text(lang, "stories.discarded_line", id=story.id, fr=story.source_fr)
                    or f"- {story.id} (source: {story.source_fr}) — story discarded by sponsor at the final gate"
                    for story in discarded
                ]
                lines += [""]
        else:
            counts_short = _es_text(lang, "stories.generated_counts_short", n=n_gen, historia=historia, adj=adj) or (
                f"{len(generated)} {'story' if len(generated) == 1 else 'stories'} derived from the register "
                "— never sponsor-captured."
            )
            lines = [
                gen_heading,
                "",
                counts_short,
                "",
                *[
                    _es_text(lang, "stories.generated_line", id=s.id, role=s.role, story=s.story, fr=s.source_fr)
                    or f"- {s.id} — {s.role}: {s.story} (source: {s.source_fr})"
                    for s in generated
                ],
                "",
            ]
    if no_role:
        no_role_heading = _es_text(lang, "stories.no_role_heading") or "No story captured for"
        no_role_line = _es_text(lang, "stories.no_role_line") or "no role evidence in the ledger"
        lines += [
            f"### {no_role_heading}",
            "",
            *[f"- {fid} — {no_role_line}" for fid in no_role],
            "",
        ]
    return "\n".join(lines)


def render_acceptance_summary(state: SessionState, *, language: Language | None = None) -> str:
    """The Acceptance Criteria Summary: the demonstrable outcomes, straight from the ledger."""
    lang = _session_language(state, language)
    solution_fallback = _es_text(lang, "acceptance.solution_fallback") or "the solution"
    named = (state.plan.project_name if state.plan and state.plan.project_name else state.title) or solution_fallback
    items: list[str] = []
    for item in state.requirements():
        criteria = [c.strip() for c in (item.acceptance or []) if c.strip()]
        title = _cell(item.title or item.body, 120)
        if not title and not criteria:
            continue
        if criteria:
            items.append(f"{item.id} — {title}: {'; '.join(criteria)}")
        else:
            tbd_suffix = _es_text(lang, "acceptance.tbd_suffix") or "(acceptance criteria still TBD)"
            items.append(f"{item.id} — {title} {tbd_suffix}")
    if not items:
        return (
            "_"
            + (
                _es_text(lang, "acceptance.none_note")
                or "No acceptance criteria were captured — every requirement still needs a demonstrable outcome."
            )
            + "_"
        )
    intro = _es_text(lang, "acceptance.intro", named=named) or (
        f"The {named} build is considered complete when the following are demonstrated:"
    )
    lines = [intro, ""]
    lines += [f"{index}. {text}" for index, text in enumerate(items, start=1)]
    return "\n".join(lines)


# --------------------------------------------------------------------------- assembly


#: Sections whose text is a projection of the ledger — never written by a model.
STATIC_RENDERERS = {
    "open_questions": render_open_questions,
    "traceability": render_traceability,
    "process_flow": render_process_flow,
    "user_stories": render_user_stories_by_role,
    "acceptance_summary": render_acceptance_summary,
}


def _by_id(state: SessionState) -> dict[str, LedgerItem]:
    """Every register row by id, across categories."""
    return {item.id: item for item in state.requirements()}


def _text_agrees(cited_text: str, item: LedgerItem) -> bool:
    """Does a cited row's wording actually describe the row it cites?

    Containment either way, or a token overlap of 60% of the shorter side. Loose enough for the writer to shorten a
    sentence, strict enough to refuse the measured cases where a row cites `NFR-006` (12-month retention) while
    printing a 90-day rule.
    """
    want = _normalize_title(cited_text)
    if not want:
        return False
    held = _normalize_title(item.title or "") + _normalize_title(item.body or "")
    if want in held or (held and held in want):
        return True
    # design L60: fold accents so es tokens compare on their base letters instead of splitting at the diacritic
    # (no-op on ASCII; the casefold behaviour of each side is deliberately left exactly as it was).
    want_words = set(re.findall(r"[a-z0-9]+", fold_accents(cited_text.casefold())))
    held_words = set(re.findall(r"[a-z0-9]+", fold_accents(f"{item.title or ''} {item.body or ''}")))
    return bool(want_words) and len(want_words & held_words) / len(want_words) >= 0.6


def _normalize_title(title: str) -> str:
    # design L60: fold accents BEFORE the strip so es words survive as matching keys (í -> i, not í -> space);
    # fold_accents is a no-op on ASCII, so en keys stay byte-identical.
    return re.sub(r"[^a-z0-9]+", " ", fold_accents(title.lower())).strip()


def _title_key(title: str) -> str:
    """Two headings mean the same subject when these match, however the template spells them.

    Section titles carry a number and an ampersand (``6. Assumptions & Constraints``); a writer spells the same
    subject ``Assumptions and Constraints``. A literal compare never fires, which is how section 3 came to print
    ``### 3.1 Business Processes`` and ``### 3.8 Specification Review`` — another section's title and an
    elicitation stage — as capabilities.
    """
    spelled = _NUMBER_PREFIX_RE.sub("", str(title or "").strip()).replace("&", " and ")
    return " ".join(_normalize_title(spelled).split())


def _split_h3_blocks(body: str) -> tuple[str, list[tuple[str, str]]]:
    """Split a section body into ``(intro, [(heading, block), ...])`` on its ``###`` subsections."""
    matches = list(re.finditer(r"(?m)^###\s+(.+?)\s*$", body))
    if not matches:
        return body.strip(), []
    intro = body[: matches[0].start()].strip()
    blocks: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        blocks.append((match.group(1), body[match.end() : end].strip()))
    return intro, blocks


def _nfr_rows_for_topic(state: SessionState, topic: str) -> list[LedgerItem]:
    """The non-functional and data ledger rows that belong to one quality attribute.

    Data rows belong here too: an audit trail or a retention rule is a quality commitment the delivery team tests,
    and no other section's register prints them, so leaving them out of section 4 left them cited nowhere but
    Appendix A. A row whose wording names no quality attribute still fails the traceability lint — that is the
    check for a needle this table does not know, not something to paper over with a catch-all.
    """
    lang = _session_language(state)
    return [
        item
        for item in state.requirements()
        if item.category
        and item.category.value in {"non_functional", "data"}
        and topic in nfr_topics_mentioned(f"{item.title} {item.body}", language=lang)
    ]


def _nfr_table(rows: list[LedgerItem], *, language: Language = "en") -> str:
    """Those rows in the reference table shape."""
    # design-pinned: add-spanish-support design.md L135 (§4 NFR table header)
    header = "| ID | Requisito | Objetivo |" if language == "es" else "| ID | Requirement | Target |"
    lines = [header, "|---|---|---|"]
    lines.extend(_nfr_rows_only(rows))
    return "\n".join(lines)


def _nfr_rows_only(rows: list[LedgerItem]) -> list[str]:
    """The body rows only — appended under a table that already carries its own header and separator.

    Appending a second table with its own header was how the recorded leg got two 4.x tables, and the first
    one's duplicate separator rendered as a dash row (P1). One subsection is one table: the ledger-gap rows
    join the drafted table's body.
    """
    lines: list[str] = []
    for item in rows:
        requirement = item.body if item.body and not item.body.startswith(TBD) else item.title
        target = item.acceptance[0] if item.acceptance else TBD
        lines.append(f"| {item.id} | {_cell(requirement, None)} | {_cell(target, None)} |")
    return lines


def _nfr_block_for_topic(state: SessionState, topic: str, *, language: Language | None = None) -> str:
    lang = _session_language(state, language)
    rows = _nfr_rows_for_topic(state, topic)
    if not rows:
        spaced = topic.replace("_", " ")
        topic_note = _es_text(lang, "nfr.topic_tbd", topic=spaced) or (
            f"{TBD}: no {spaced} target has been captured — confirm the measurable threshold with the sponsor."
        )
        return f"_{topic_note}_"
    return _nfr_table(rows, language=lang)


#: MoSCoW priorities read as prose in a stakeholder-facing table, not as the raw enum value.
_MOSCOW_LABEL = {"must": "Must Have", "should": "Should Have", "could": "Could Have", "wont": "Won't Have"}


def _requirement_table(items: list[LedgerItem], *, language: Language = "en") -> str:
    # design-pinned: add-spanish-support design.md L131 (MoSCoW labels) + L135 (§3 table header)
    labels = MOSCOW_LABELS["es"] if language == "es" else _MOSCOW_LABEL
    header = "| ID | Requisito | Prioridad |" if language == "es" else "| ID | Requirement | Priority |"
    lines = [header, "|---|---|---|"]
    for item in items:
        text = item.body if item.body and not item.body.startswith(TBD) else item.title
        priority = labels.get(item.priority.value, TBD) if item.priority else TBD
        lines.append(f"| {item.id} | {_cell(text, None)} | {priority} |")
    return "\n".join(lines)


def _dashboard_table(items: list[LedgerItem], *, language: Language = "en") -> str:
    """10.3's register: the obligation is the row, the id a reference column.

    The id must not lead: a KPI id in a section-10 table's first column is a second occurrence of an id
    `align_register_rows` already met in 10.1, and the dashing rule strips the repeat - leaving an
    obligation with no id to look up by, the exact defect this section exists to avoid. Text leading keeps
    every id intact and searchable, which is why 10.3 is one table instead of a table plus a prose
    cross-reference (the split shape arrived at a sponsor as 2 rows and a 113-item sentence).
    """
    # design-pinned: add-spanish-support design.md L131 (MoSCoW labels) + L135 (§3 column vocabulary)
    labels = MOSCOW_LABELS["es"] if language == "es" else _MOSCOW_LABEL
    header = "| Requisito | ID | Prioridad |" if language == "es" else "| Requirement | ID | Priority |"
    lines = [header, "|---|---|---|"]
    for item in items:
        text = item.body if item.body and not item.body.startswith(TBD) else item.title
        priority = labels.get(item.priority.value, TBD) if item.priority else TBD
        lines.append(f"| {_cell(text, None)} | {item.id} | {priority} |")
    return "\n".join(lines)


#: A section-3 subsection must name a capability the product provides. A heading copied from an elicitation
#: topic or from another section's title is not one: the live run produced `3.1 Business Processes`,
#: `3.2 Non-Functional Requirements`, `3.3 Scope In/Out`, `3.4 Project Scope Boundary` and
#: `3.8 Specification Review`, and the reader could not tell what any of them covered.
_CAPABILITY_REJECTS = frozenset(
    {
        "",
        "assumptions",
        "background",
        "business objectives",
        "business processes",
        "brief",
        "constraints",
        "dependencies",
        "document",
        "end to end process flow and process diagram",
        "functional requirements",
        "general",
        "glossary",
        "in scope",
        "interview",
        "introduction",
        "kpis",
        "non functional requirements",
        "objectives",
        "open questions",
        "out of scope",
        "platforms and systems",
        "process diagram",
        "process flow",
        "project scope boundary",
        "reporting",
        "reporting and analytics",
        "requirements",
        "risks",
        "roles",
        "personas",
        "scope",
        "scope boundary",
        "scope in out",
        "specification review",
        "success measures",
        "traceability",
        "transcript",
        "unknown",
        "user stories",
        "user stories by role",
        "use cases",
    }
)

#: Functional rows no drafted capability claimed. One honest bucket beats an invented heading.
_UNGROUPED_CAPABILITY = "Requirements"


def _capability_name(heading: str) -> str:
    """A drafted section-3 heading as a capability name, or "" when it is not a capability."""
    name = _NUMBER_PREFIX_RE.sub("", " ".join(str(heading or "").split())).strip().strip(" .:;")
    if not name or len(name.split()) > 6:
        return ""
    key = _normalize_title(name)
    if key in _CAPABILITY_REJECTS or _title_key(name) in {_title_key(section.title) for section in SPEC_TEMPLATE}:
        return ""  # an elicitation topic, or another section's title, is not a capability
    return name


def _capability_groups(state: SessionState) -> dict[str, list[LedgerItem]]:
    """Functional requirements grouped by the capability the section-3 draft files them under.

    The draft names its groups as `###` headings and cites the ids it discusses — the live run's
    `### Claim Submission and Attachments` paragraph cites FR-001, FR-026, FR-027 and FR-028 — so a citation is
    the capability boundary a business analyst drew. The interview *subject* that happened to gather the row is
    an elicitation topic, never a capability: grouping by subject gave FR-010 (attachment count limit) a
    subsection headed `Non-Functional Requirements`, FR-011/012/013 (email notifications) one headed
    `Scope In/Out`, and FR-032 one headed `Specification Review`. A row no drafted group cites lands in a single
    `Requirements` subsection, where the linter can name it.
    """
    rows = [item for item in state.requirements() if item.category and item.category.value == "functional"]
    _intro, blocks = _split_h3_blocks(state.sections.get("functional_requirements") or "")
    groups: dict[str, list[LedgerItem]] = {}
    claimed: set[str] = set()
    for heading, text in blocks:
        name = _capability_name(heading)
        if not name:
            continue
        for item in rows:
            if item.id in claimed or not re.search(rf"\b{re.escape(item.id)}\b", text):
                continue
            groups.setdefault(name, []).append(item)
            claimed.add(item.id)

    # A row no drafted group cites still needs a capability, and the interview subject is the only label left.
    # It is used only when it reads as a capability: the live run's subjects "Business Processes", "Scope In/Out"
    # and "Specification Review" produced subsections 3.1-3.4 and 3.8, which the reviewer could not place.
    by_name = {_normalize_title(name): name for name in groups}
    loose: list[LedgerItem] = []
    for item in rows:
        if item.id in claimed:
            continue
        name = _capability_name(item.subject or "")
        if not name:
            loose.append(item)
            continue
        key = _normalize_title(name)
        groups.setdefault(by_name.setdefault(key, name), []).append(item)
        claimed.add(item.id)
    if loose:
        groups.setdefault(_UNGROUPED_CAPABILITY, []).extend(loose)
    return groups


def ensure_functional_tables(body: str, state: SessionState, *, language: Language | None = None) -> str:
    """Section 3 is the ledger rendered as one capability table per subsection.

    The writer frames the section and names the capability groups; the tables come from the ledger, so every row
    carries a real FR id, a real MoSCoW priority and traceability the linter can check. A model-written register
    would only duplicate it — but the grouping is the writer's, read back from the ids each group cites.
    """
    lang = _session_language(state, language)
    groups = _capability_groups(state)
    intro, drafted = _split_h3_blocks(body)
    #: Drafted blocks whose heading is not a capability: kept as prose, with the false heading demoted.
    orphans = [(heading, text.strip()) for heading, text in drafted if not _capability_name(heading) and text.strip()]
    if not groups and not orphans:
        return body
    if orphans:
        groups.setdefault(_UNGROUPED_CAPABILITY, [])

    parts: list[str] = [intro.strip(), ""] if intro.strip() else []
    for name, items in groups.items():
        shown_name = name
        if name == _UNGROUPED_CAPABILITY:
            shown_name = _es_text(lang, "functional.ungrouped_heading") or name
        parts += [f"### {shown_name}", ""]
        if items:
            parts += [_requirement_table(items, language=lang), ""]
        if name == _UNGROUPED_CAPABILITY:
            relocated_tail = _es_text(lang, "functional.relocated_tail") or (
                "relocated from the section-3 draft (not a capability)"
            )
            for heading, text in orphans:
                parts += [f"**{heading}** — {relocated_tail}", "", text, ""]
    return "\n".join(parts).strip()


#: Section 6's subsection spine, each filled from the ledger when the writer leaves it out.
_SECTION6_SUBSECTIONS: tuple[tuple[str, str], ...] = (
    ("Assumptions", "assumptions"),
    ("Constraints", "constraints"),
    ("Dependencies", "dependencies"),
    ("Risks and Mitigations", "risks"),
)

#: Heading words that identify a drafted section-6 subsection. The es spellings join each bucket so a drafted
#: es heading merges into the ledger-driven Spanish set (fix-es-spec-language-leak task 3.1); "depend"
#: already matches "Dependencias", so dependencies needs no es addition.
_SECTION6_MATCH = {
    "assumptions": ("assumption", "supuesto"),
    "constraints": ("constraint", "restriccion", "restricción"),
    "dependencies": ("depend",),
    "risks": ("risk", "riesgo"),
}


def _ledger_bullets(items: list[LedgerItem]) -> str:
    return "\n".join(f"- {item.body or item.title}" for item in items)


def _provenance_suffix(item: LedgerItem, *, language: Language | None = None) -> str:
    """The words that say whose commitment a row is. Two tables print them, so they live in one place."""
    if item.provenance == "standard":
        return _es_text(language or "en", "provenance.standard") or " — standard practice, not stakeholder-stated"
    if item.provenance == "confirmed":
        return _es_text(language or "en", "provenance.confirmed") or " — agent-proposed, stakeholder confirmed"
    return ""


def _source_label(item: LedgerItem, *, language: Language | None = None) -> str:
    base = f"Q{item.source_q}" if item.source_q else ("brief" if item.subject == "brief" else TBD)
    return f"{base}{_provenance_suffix(item, language=language)}"


def _constraints_block(state: SessionState, *, language: Language | None = None) -> str:
    """Constraints as a table: a numbered list hides the type and the consequence (item 11)."""
    lang = _session_language(state, language)
    items = [item for item in state.ledger if item.kind == "constraint"]
    if not items:
        return (
            "_"
            + (
                _es_text(lang, "boundary.constraints_tbd")
                or f"{TBD}: no boundaries (budget, deadline, mandate, technology) have been captured yet."
            )
            + "_"
        )
    # design-pinned: add-spanish-support design.md L135 (§6 constraints table header)
    header = "| Restricción | Tipo | Impacto | Fuente |" if lang == "es" else "| Constraint | Type | Impact | Source |"
    lines = [header, "|---|---|---|---|"]
    for item in items:
        lines.append(
            f"| {_cell(item.body or item.title, None)} | {_cell(item.constraint_type or TBD)} "
            f"| {_cell(item.impact or TBD, None)} | {_source_label(item, language=lang)} |"
        )
    return "\n".join(lines)


def _risks_block(state: SessionState, *, language: Language | None = None) -> str:
    """The risk register: Impact as its own column, Severity from the ledger (item 12)."""
    lang = _session_language(state, language)
    items = [item for item in state.ledger if item.kind == "risk"]
    if not items:
        return (
            "_"
            + (
                _es_text(lang, "boundary.risks_tbd")
                or f"{TBD}: no risks have been recorded — name the failure modes the delivery team must manage."
            )
            + "_"
        )
    # design-pinned: add-spanish-support design.md L132 (Severity labels) + L135 (§6 risk table header)
    header = "| ID | Riesgo | Impacto | Severidad |" if lang == "es" else "| ID | Risk | Impact | Severity |"
    lines = [header, "|---|---|---|---|"]
    for item in items:
        severity: str | None = item.severity
        if lang == "es" and severity:
            severity = SEVERITY_LABELS["es"].get(severity.strip().casefold(), severity)
        lines.append(
            f"| {item.id} | {_cell(item.body or item.title, None)} | {_cell(item.impact or TBD, None)} "
            f"| {_cell(severity or TBD)} |"
        )
    return "\n".join(lines)


def ensure_boundary_blocks(body: str, state: SessionState, *, language: Language | None = None) -> str:
    """Give section 6 its four canonical subsections, filling each from the ledger."""
    lang = _session_language(state, language)
    intro, blocks = _split_h3_blocks(body)
    unused = list(blocks)
    out: list[str] = [intro, ""] if intro else []

    assumptions = [item for item in state.ledger if item.kind == "assumption"]
    integrations = [
        item for item in state.requirements() if item.category and item.category.value in {"integration", "data"}
    ]
    assumptions_tbd = _es_text(lang, "boundary.assumptions_tbd") or (
        f"{TBD}: no assumptions recorded — state what this plan rests on."
    )
    dependencies_tbd = _es_text(lang, "boundary.dependencies_tbd") or (
        f"{TBD}: no external systems or accounts the delivery depends on have been captured."
    )
    fill = {
        "assumptions": _ledger_bullets(assumptions) if assumptions else f"_{assumptions_tbd}_",
        "constraints": _constraints_block(state, language=lang),
        "dependencies": _ledger_bullets(integrations) if integrations else f"_{dependencies_tbd}_",
        "risks": _risks_block(state, language=lang),
    }

    for title, key in _SECTION6_SUBSECTIONS:
        needle = _SECTION6_MATCH.get(key, (title.lower().split()[0],))
        match = next((block for block in unused if any(word in block[0].lower() for word in needle)), None)
        title_es = _es_text(lang, f"boundary.{key}") or title
        out.append(f"### {title_es}")
        out.append("")
        if match is not None:
            unused.remove(match)
            out.append(match[1] or fill[key])
        else:
            out.append(fill[key])
        out.append("")
    for heading, text in unused:
        out += [f"### {heading}", text, ""]
    return "\n".join(out).strip()


#: A drafted §4 table row whose ID cell the model left blank. The live legs put 80 of these in the deliverable
#: (`| — | The system shall create daily backups … |`), which reads as a commitment nobody in the register owns -
#: the table-form twin of CR-33. `SPEC_TEMPLATE` guidance at section 10 already forbids a model-written ID column
#: because the assembler owns ids; §4 said the opposite by omission, so the model kept inventing ids and dashes.
#: A cell that is a table separator or an empty placeholder rather than content (`---`, `:---`, `—`, blank). A
#: drafted section 4 row built only from these is a stray separator inside the table body, not an ownerless
#: obligation, so it is dropped and counted rather than rendered.
_PLACEHOLDER_CELL_RE = re.compile(r"^(?:-+|:?-+:?|—|–)$")
_ID_CITED_RE = re.compile(r"^(?:FR|NFR|INT|DAT|KPI)-\d+$")
#: A requirement cell that opens with a register id: the writer restating a row the ledger already has. A live leg
#: printed 39 rows this way; the old reading minted a twin for each, because the leading id defeats both the
#: title lookup and the substring lookup.
_CITED_ID_IN_TEXT_RE = re.compile(r"^((?:FR|NFR|DAT|INT|KPI)-\d{3})\s*[:\-–—]\s*(.+)$")
_NFR_TABLE_HEADER = ("ID", "Requirement", "Target")


def _split_table_row(line: str) -> list[str]:
    return [" ".join(cell.split()) for cell in line.strip().strip("|").split("|")]


# design L175: priority labels are matched in both locales — the es draft tables carry the pinned MoSCoW
# display labels (MOSCOW_LABELS["es"]), so the label->value map must include them too. en keeps _MOSCOW_LABEL.
_PRIORITY_BY_LABEL = {
    label.casefold(): value for labels in (_MOSCOW_LABEL, MOSCOW_LABELS["es"]) for value, label in labels.items()
}


def _register_table_header(cells: list[str]) -> str | None:
    """Recognize a register-shaped table header and report what its last column holds.

    Both shapes the writer produced are accepted: `Requirement | Target` (no ID column, the rule section 10 states
    for KPIs) and any `ID | Requirement | <column>` table - the live legs used `Target` in section 4 and `Priority`
    in a register table parked under `### 10.3 Dashboard Requirements`, and keying on one literal header would
    walk past the other.
    """
    header = [cell for cell in cells if cell]
    if header == ["Requirement", "Target"]:
        return "Target"
    if len(header) >= 3 and header[0] == "ID" and header[1] == "Requirement":
        return header[-1]
    return None


def _attribute_nfr_rows(
    block: str, state: SessionState, *, language: Language | None = None
) -> tuple[str, list[str], int, int]:
    """Give every table row in one drafted block its register id, minting a row for an uncaptured obligation.

    A row whose ID cell is a dash and whose content cells are also placeholders (`| — | --- | --- |`) is a stray
    separator inside the table body: it asserts nothing, so it is dropped and counted rather than rendered as an
    empty obligation with no owner - the same reading the id column exists to prevent.
    """
    lang = _session_language(state, language)
    pool = [
        item
        for item in state.requirements()
        if item.category and item.category.value in {"functional", "non_functional", "data"}
    ]
    lookup = {_normalize_title(item.title or item.body): item for item in pool if (item.title or item.body).strip()}
    lines = block.split("\n")
    out: list[str] = []
    minted: list[str] = []
    filled = dropped = 0
    last_column = ""
    id_less = False
    seen_content_row = False
    #: After the assembler re-adds a header + separator for an id-less table, the writer's own separator is
    #: a duplicate — the recorded leg rendered it as the first body row of every 4.x table (P1). It is dropped
    #: until the first content row appears.
    separator_emitted = False
    for line in lines:
        if not line.lstrip().startswith("|"):
            id_less = False
            seen_content_row = False
            separator_emitted = False
            out.append(line)
            continue
        cells = _split_table_row(line)
        recognized = _register_table_header(cells)
        if recognized:
            id_less = cells[0] == "Requirement"
            last_column = recognized
            seen_content_row = False
            separator_emitted = False
            if id_less:  # the assembler owns the ID column, so it adds the header back
                # design-pinned: add-spanish-support design.md L135 (§4 NFR table header)
                out.append("| ID | Requisito | Objetivo |" if lang == "es" else "| ID | Requirement | Target |")
                out.append("|---|---|---|")
                separator_emitted = True
            else:
                out.append(line)
            continue
        if len(cells) < 2 or (len(cells) < 3 and not id_less):
            # A two-cell row that no `Requirement | Target` header authorised is somebody else's table - the
            # glossary's `| Term | Definition |` - and minting a register id onto it leaked markdown into the
            # HTML deliverable.
            out.append(line)
            continue
        if all(_PLACEHOLDER_CELL_RE.fullmatch(cell) for cell in cells):
            if not seen_content_row and not separator_emitted:
                out.append(line)  # the separator belongs directly under a header
                continue
            # A duplicate separator (or a same-shape dash row mid-body) renders as an empty obligation with
            # no owner; leg B's section-4 tables carried 10 of these after their first authored rows, and the
            # recorded leg rendered the writer's own separator as the first body row of every 4.x table (P1).
            dropped += 1
            continue
        separator_emitted = False
        if id_less:
            # Only a table whose header said `Requirement | Target` counts as id-less. A two-cell row on its own is
            # indistinguishable from the glossary's `| Term | Definition |`, and stamping register ids onto glossary
            # rows leaked raw markdown into the HTML deliverable's text.
            requirement, target = cells[0], cells[-1]
        else:
            requirement, target = cells[1], cells[-1]
        if _ID_CITED_RE.match(cells[0]) and not id_less:
            seen_content_row = True
            out.append(line)
            continue
        #: Resolve a cited id before minting. `NFR-007: Maintain winter peak availability` is the writer quoting
        #: NFR-007, not a new obligation - but the citation is only trusted when the wording agrees, because the same
        #: leg printed 6 rows that cite an id while stating different content, and binding those would attach a
        #: printed commitment to an id that says something else.
        cited = _CITED_ID_IN_TEXT_RE.match(requirement)
        #: A cited id is looked up across every register family: `NFR-006` quoted in a quality table is that ledger
        #: row. A row with **no** cited id is matched only inside the families this table mints into, and that is
        #: deliberate - a quality table sentence that happens to share words with a metric states an obligation, not
        #: a measurement, and binding the two would delete a commitment the sponsor has to sign.
        claimed = _by_id(state).get(cited.group(1)) if cited is not None else None
        item: LedgerItem | None = None
        if cited is not None and claimed is not None and _text_agrees(cited.group(2), claimed):
            item = claimed
            requirement = cited.group(2).strip()
        if item is None:
            item = lookup.get(_normalize_title(requirement))
        if item is None and cited is not None:
            item = next(
                (
                    candidate
                    for candidate in pool
                    if cited.group(2) and _normalize_title(cited.group(2)) in _normalize_title(candidate.body)
                ),
                None,
            )
        if item is None:
            wanted = _normalize_title(requirement)
            item = next(
                (candidate for candidate in pool if wanted and wanted in _normalize_title(candidate.body)),
                None,
            )
        if cited is not None:
            #: Whatever row this row lands on, the register prints the id once: in the ID column. The rebuilt cell has
            #: to reach the printed row too, not only the minted ledger entry, or the document keeps reading
            #: `| NFR-007 | NFR-006: Retain claim records ... |` at the sponsor.
            requirement = cited.group(2).strip() or requirement
            if not id_less:
                cells = [cells[0], requirement, *cells[2:]]
        if item is None:
            if not requirement or _PLACEHOLDER_CELL_RE.fullmatch(requirement) or _PLACEHOLDER_CELL_RE.fullmatch(target):
                dropped += 1
                continue
            priority: Priority | None = None
            if last_column.casefold().startswith("priority"):
                key = _PRIORITY_BY_LABEL.get(" ".join(target.split()).casefold())
                priority = Priority(key) if key else None
            item = LedgerItem(
                id=state.new_requirement_id(RequirementCategory.NON_FUNCTIONAL),
                kind="requirement",
                title=requirement[:120],
                body=requirement,
                category=RequirementCategory.NON_FUNCTIONAL,
                acceptance=[target] if target and priority is None else [],
                priority=priority,
                subject="brief",
                #: `engine`, not `brief`: the brief never contained this obligation - the writer's table did,
                #: and the code is what gave it a register id. Measured on the delivered legs the channel census
                #: reads `brief 40 / simulated 842 / engine 5` (leg C) and `34 / 532 / 6` (leg D), so stamping
                #: assembler-minted rows `brief` inflates what the sponsor is told came from their own brief.
                source_channel="engine",
                #: These rows come out of the drafted table, not out of a stakeholder answer, and the previous stamp
                #: said otherwise: an export-time mint entered the register as `said`, which is the bucket reserved
                #: for what the stakeholder actually stated. `standard` is what the artifact's own marker prints.
                provenance="standard",
            )
            state.ledger.append(item)
            pool.append(item)
            lookup[_normalize_title(requirement)] = item
            minted.append(item.id)
        filled += 1
        seen_content_row = True
        rest = cells if id_less else cells[1:]
        out.append("| " + " | ".join([item.id, *rest]) + " |")
    return "\n".join(out), minted, filled, dropped


#: A fenced block opener/closer, mirroring `sanitize._MD_FENCE_RE`: a fence is source shown to the reader,
#: and its line breaks are correct there.
_SNAPSHOT_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")


def unwrap_markup_in_prose(markdown: str) -> str:
    """Join diagram line-break markup in stored document text, leaving fenced blocks exactly as they are.

    The generator strips the markup where a label leaves the diagram, but `write_deliverables` ships
    `state.spec_markdown` when a writer snapshot exists — so a session drafted before the fix would keep
    shipping it. Measured on the live leg: re-rendering its stored snapshot reproduces 112 occurrences where a
    fresh assembly now yields 16, every one of them inside the fenced diagram source. Fence-aware because a
    fence is source the reader is meant to see verbatim.
    """
    out: list[str] = []
    fence: str | None = None
    for line in markdown.split("\n"):
        marker = _SNAPSHOT_FENCE_RE.match(line.strip())
        if marker:
            if fence is None:
                fence = marker.group(1)
            elif marker.group(1) == fence:
                fence = None
            out.append(line)
            continue
        out.append(line if fence is not None else unwrap_label(line))
    return "\n".join(out)


def own_table_ids(state: SessionState, markdown: str) -> tuple[str, list[str], int, int]:
    """Give the drafted document's section-4 table rows their register ids, minting rows for uncaptured obligations.

    `export.write_deliverables` ships ``state.spec_markdown`` when the writer batch produced one, and that snapshot
    carries the model's own tables: measured on the two Phase-4 legs, leg A's stored document held 15 rows whose
    ID cell was a dash and leg B's held 28, none of them visible to the assembler's subsection rules because the
    snapshot is the path that runs. Design decision D5A says register tables are code-rendered and the writer is
    prose-only, so re-owning the ids in whatever document arrives is what makes that decision hold.

    Blocks are delimited by **any** `###` heading and processed only when they hold a register-shaped table
    (`| ID | Requirement | Target |`). An earlier cut keyed on the five quality-attribute titles, so the last
    subsection's block ran to the end of the document and the pass minted 54 rows and dropped 67 - the permission
    matrix's `—` cells are deliberate no-evidence markers, not defects. Keying on the table shape instead also
    catches leg B's register table parked under `### 10.3 Dashboard Requirements`, where 22 dash-ID rows waited.
    """
    headings = list(re.finditer(r"(?m)^###\s", markdown))
    if not headings:
        return markdown, [], 0, 0

    # The trigger is the table shape, not the heading: leg B put a register-shaped table (`| ID | Requirement |
    # Target |`) under `### 10.3 Dashboard Requirements`, where 22 dash-ID rows waited, and keying on the five
    # quality-attribute titles would have walked straight past them. Section placement is a separate question that
    # `identifier_section_mismatch` already answers; owning the ids is unconditional.
    def _is_header_line(line: str) -> bool:
        return _register_table_header(_split_table_row(line)) is not None

    def _needs_ownership(block: str) -> bool:
        """A block is register-owned when its tables are register-shaped, or when a row opens with a placeholder.

        Leg B also wrote tables with the header line dropped, where `| — | requirement | target |` rows sat under
        a bare separator; matching on headers alone left 10 dash rows in the document. The first cell is the only
        one examined, so section 5.3's `—` no-evidence markers - which sit in the role columns - stay untouched.
        """
        for line in block.splitlines():
            if not line.lstrip().startswith("|"):
                continue
            cells = _split_table_row(line)
            if _is_header_line(line) or (
                len(cells) >= 3
                and _PLACEHOLDER_CELL_RE.fullmatch(cells[0])
                and not all(_PLACEHOLDER_CELL_RE.fullmatch(cell) for cell in cells)
            ):
                return True
        return False

    parts: list[str] = []
    minted: list[str] = []
    filled = dropped = 0
    for index, match in enumerate(headings):
        end_of_block = headings[index + 1].start() if index + 1 < len(headings) else len(markdown)
        block = markdown[match.start() : end_of_block]
        if index == 0:
            parts.append(markdown[: headings[0].start()])
        if _needs_ownership(block):
            owned, block_minted, block_filled, block_dropped = _attribute_nfr_rows(block, state)
            minted += block_minted
            filled += block_filled
            dropped += block_dropped
            parts.append(owned)
        else:
            parts.append(block)
    return "".join(parts), minted, filled, dropped


def ensure_nfr_subsections(body: str, state: SessionState, *, language: Language | None = None) -> str:
    """Give section 4 its five canonical subsections, in the reference document's order.

    A drafted subsection survives under its canonical heading when its title names the quality attribute; the
    missing ones are filled from the non-functional ledger. A deliverable must not silently drop Usability or the
    maintainability commitments a delivery team tests against.
    """
    lang = _session_language(state, language)
    intro, blocks = _split_h3_blocks(body)
    unused = list(blocks)
    out: list[str] = [intro, ""] if intro else []
    # design-pinned: add-spanish-support design.md L128 (§4 subsection names, es)
    subsections = NFR_SUBSECTIONS_ES if lang == "es" else NFR_SUBSECTIONS
    english_titles = {topic: title for title, topic in NFR_SUBSECTIONS}
    for title, topic in subsections:
        # An es session also honours a drafted block under the English title for the same topic.
        titles_to_match = {title, english_titles[topic]} if lang == "es" else {title}
        match = next(
            (
                block
                for block in unused
                if topic in nfr_topics_mentioned(block[0], language=lang)
                or any(_normalize_title(block[0]) == _normalize_title(other) for other in titles_to_match)
            ),
            None,
        )
        out += [f"### {title}", ""]
        if match is None:
            out += [_nfr_block_for_topic(state, topic, language=lang), ""]
            continue
        unused.remove(match)
        text = match[1] or _nfr_block_for_topic(state, topic, language=lang)
        # A drafted subsection keeps its prose, but it does not get to swallow a row: the live run wrote five
        # quality-attribute subsections and never mentioned `NFR-034`, `NFR-036` or `DAT-035`, which then appeared
        # in the deliverable only in the acceptance summary and the appendix. The rows its own topic covers are
        # registered underneath, with their ids.
        text, minted, _filled, _dropped = _attribute_nfr_rows(text, state, language=lang)
        if minted:
            # The drafted table already carries these obligations; minting keeps the register and the document
            # agreeing rather than adding a second copy of the row underneath.
            unwritten = [
                item for item in _nfr_rows_for_topic(state, topic) if item.id not in text and item.id not in minted
            ]
        else:
            unwritten = [item for item in _nfr_rows_for_topic(state, topic) if item.id not in text]
        if text.strip() and unwritten:
            if any(line.lstrip().startswith("| ID |") for line in text.splitlines()):
                # The drafted subsection already carries a register table: the ledger-gap rows join its body
                # under the existing header, so the subsection prints one table with one separator (P1).
                text = f"{text.rstrip()}\n" + "\n".join(_nfr_rows_only(unwritten))
            else:
                text = f"{text}\n\n{_nfr_table(unwritten, language=lang)}"
        out += [text, ""]
    for heading, text in unused:  # content written under another heading is relocated, never dropped
        out += [f"### {heading}", "", text, ""]
    return "\n".join(out).strip()


#: A use-case block and the field that closes it out.
_UC_HEADING_RE = re.compile(r"(?m)^###\s+UC-[A-Za-z0-9-]+.*$")
#: Bilingual (task 4.1): English ``Acceptance criteria`` and Spanish ``Criterios de aceptación``. The English
#: branch is unchanged; the Spanish branch only fires on ``criterio(s) de aceptación``.
_UC_ACCEPTANCE_RE = re.compile(r"(?im)^\s*(?:\*\*)?(?:acceptance\s+criteria|criterios?\s+de\s+aceptaci[oó]n)")


#: A drafted subsection that restates the story register inside section 8. The live run's `### User Stories` list
#: and section 9's role tables held the same twelve US- ids, so the reader could not tell which was authoritative.
#: Bilingual (task 4.1): also drops the Spanish ``### Historias de Usuario`` heading the es-branch prompts emit.
_STORY_REGISTER_HEADING_RE = re.compile(r"(?mi)^###\s+[^\n]*(?:user stories?|historias?\s+de\s+usuarios?)[^\n]*$")


def _drop_duplicate_story_register(body: str) -> str:
    """Remove section 8's own user-story list; section 9 renders the same ids grouped by role.

    The bullets are read out of this section's body to build section 9, so nothing is lost — only the second copy
    goes away. Any other prose the writer put under that heading survives in place.
    """
    matches = list(_STORY_REGISTER_HEADING_RE.finditer(body))
    if not matches:
        return body
    parts: list[str] = []
    cursor = 0
    for match in matches:
        following = re.search(r"(?m)^###\s+", body[match.end() :])
        end = match.end() + following.start() if following else len(body)
        kept = "\n".join(
            line for line in body[match.end() : end].splitlines() if not _USER_STORY_RE.match(line.strip())
        ).strip()
        parts.append(body[cursor : match.start()])
        parts.append(kept)
        parts.append("\n\n")
        cursor = end
    parts.append(body[cursor:])
    return re.sub(r"\n{3,}", "\n\n", "".join(parts)).strip() + "\n"


def ensure_use_case_acceptance(body: str, state: SessionState) -> str:
    """Every use case must say how it is judged done, with the criteria sourced from the ledger.

    A writer that omits the field is not silently shipped: the block gets the ledger's acceptance criteria for the
    requirement ids it references, or a TBD line naming what is missing. The section's own story list is dropped
    first, because section 9 is the one register of user stories.
    """
    body = _drop_duplicate_story_register(body)
    headings = list(_UC_HEADING_RE.finditer(body))
    if not headings:
        return body

    lang = _session_language(state)
    requirements = state.requirements()
    parts: list[str] = []
    cursor = 0
    for index in range(len(headings)):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        block = body[cursor:end]
        cursor = end
        parts.append(block)
        if _UC_ACCEPTANCE_RE.search(block):
            continue
        criteria = (
            "; ".join(
                f"{item.id}: {criterion}"
                for item in requirements
                if item.id in block and item.acceptance
                for criterion in item.acceptance[:2]
            )
            or _es_text(lang, "uc.missing")
            or _UC_ACCEPTANCE_MISSING
        )
        acceptance_label = _es_text(lang, "uc.acceptance_label") or "**Acceptance criteria:**"
        parts.append(f"\n{acceptance_label} {criteria}\n")
    return "".join(parts).rstrip() + "\n"


#: What §8 says when a use case references no ledger row that states acceptance criteria. The reference
#: document forbids a placeholder in prose — `**Acceptance criteria:** TBD` is the orphan the review report
#: names, a label with nothing behind it — so the line states the absence in words instead, and the linter
#: still reports it (`uc_acceptance_uncaptured`) rather than letting the filled line pass for a settled one.
_UC_ACCEPTANCE_MISSING = (
    "_Not captured — no ledger row this use case references states acceptance criteria; "
    "the conditions that prove it works need sponsor sign-off_"
)

#: A glossary entry as the writer tends to produce it: `- **Term** — definition` or `- Term: definition`.
_GLOSSARY_PAIR_RE = re.compile(
    r"^[-*]\s*(?:\*\*(?P<bold>[^*]+)\*\*|(?P<plain>[^—–:|]{2,80}))\s*(?:[—–]|[:|-]{1,3})\s*(?P<defn>.+)$"
)
_GLOSSARY_HEADER_WORDS = {"term", "word", "glossary term"}


def glossary_to_table(markdown: str, *, language: Language = "en") -> str:
    """Render a glossary as `| Term | Definition |` tables, one per group heading (item 18).

    Group headings survive; bullets, plain lists and the writer's own tables all collapse into the same row shape,
    so the coverage check can count rows instead of guessing at prose.
    """
    intro, drafted = _split_h3_blocks(markdown)
    groups: list[tuple[str, str]] = ([("(intro)", intro)] if intro.strip() else []) + list(drafted)
    # design-pinned: add-spanish-support design.md L135 (§13 header word skip + table header)
    header_words = _GLOSSARY_HEADER_WORDS | {"término"} if language == "es" else _GLOSSARY_HEADER_WORDS
    table_header = "| Término | Definición |" if language == "es" else "| Term | Definition |"

    def pairs_from(text: str) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        table_rows: list[list[str]] = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("|"):
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if all(set(cell) <= set("-: ") for cell in cells):
                    continue
                table_rows.append(cells)
                continue
            match = _GLOSSARY_PAIR_RE.match(stripped)
            if match:
                term = (match.group("bold") or match.group("plain") or "").strip()
                if term:
                    pairs.append((term, match.group("defn").strip()))
        for cells in table_rows:
            if len(cells) >= 2 and cells[0] and cells[1] and cells[0].strip().lower() not in header_words:
                pairs.append((cells[0].strip(), cells[1].strip()))
        return pairs

    def table(pairs: list[tuple[str, str]]) -> str:
        if not pairs:
            return ""
        lines = [table_header, "|---|---|"]
        lines += [f"| {_cell(term, 80)} | {_cell(definition, 400)} |" for term, definition in pairs]
        return "\n".join(lines)

    out: list[str] = []
    for heading, text in groups:
        rendered = table(pairs_from(text))
        if heading == "(intro)":
            out += [rendered or text.strip(), ""]
        else:
            group_tbd = _es_text(language, "glossary.group_tbd") or f"{TBD}: no terms defined in this group."
            out += [f"### {heading}", "", rendered or f"_{group_tbd}_", ""]
    return "\n".join(out).strip()


#: What each id family in this document means, in the reader's language rather than the engine's.
#: A sponsor who sees `DAT-027` in a scope paragraph and `NFR-004` in a table has to know which register to go argue
#: with, and the delivered legs defined FR/NFR/DAT/INT/KPI in their Acronyms table but never `must`/`should`/`may` or
#: the `—` of the role matrix - the words that decide whether a sentence is a commitment at all.
_NOTATION_GLOSS: dict[str, str] = {
    "FR": "Functional requirement: something the system must do. Owned by section 3.",
    "NFR": "Non-functional requirement: a quality the system must have - speed, security, availability. Owned by section 4.",
    "UC": "Use case: one actor doing one thing with the system. Owned by section 5.",
    "US": "User story: a requirement written in a stakeholder's words, grouped by role in section 9.",
    "INT": "Integration: a system this one sends data to or receives it from. Owned by section 8.",
    "KPI": "Key performance indicator: a number that says whether the project worked. Owned by section 10.1.",
    "REP": "Reporting requirement: a report or screen the system must produce. Owned by section 10.",
    "DAT": "Data requirement: what the system must record, retain or exchange. Owned by section 11.",
    "ASSUMPTION": "Assumption: taken to be true without evidence yet. If it is wrong, the plan changes.",
    "CONSTRAINT": "Constraint: a limit somebody outside the project has already set.",
    "DECISION": "Decision: a choice already made, with who made it and when.",
    "RISK": "Risk: something that could go wrong, with what is being done about it.",
    "OPEN": "Open question: still unanswered, and somebody owns finding the answer.",
    "FACT": "Fact: stated by a named source, used as the basis for the rows above.",
}

#: The control vocabulary, plus the one symbol in the role matrix that reads like a gap and is not one.
_NOTATION_WORDS: tuple[tuple[str, str], ...] = (
    ("must", "The system has to do this. A missed `must` fails acceptance."),
    ("should", "Expected, and a documented exception is acceptable - the exception has to be written down somewhere."),
    ("may", "Permitted, not required. Nothing is owed if the system never does it."),
    (
        "—",
        "In the role permission matrix: no evidence that this role performs this action. "
        "It is not a prohibition, and it is not a gap in the system.",
    ),
)

# design-pinned: add-spanish-support design.md L135 (§13 RFC-2119 rows keep the canonical keyword + Spanish
# definition). The id-family glosses above are not design-pinned and stay English for every language.
_NOTATION_WORDS_ES: tuple[tuple[str, str], ...] = (
    ("must", "El sistema debe hacer esto. Un `must` incumplido hace fallar la aceptación."),
    (
        "should",
        "Es esperable, y una excepción documentada es aceptable: la excepción debe quedar escrita en alguna parte.",
    ),
    ("may", "Permitido, no obligatorio. No se debe nada si el sistema nunca lo hace."),
    (
        "—",
        "En la matriz de permisos por rol: no hay evidencia de que este rol realice esta acción. "
        "No es una prohibición, y no es una brecha del sistema.",
    ),
)


def ensure_notation_rows(body: str, state: SessionState, *, language: Language | None = None) -> str:
    """Append the notation the document uses but never defines, skipping terms its own tables already define.

    The first draft of this fix would have printed `FR`, `NFR` and `DAT` a second time: the delivered legs' Acronyms
    tables already carry them. So every candidate is matched case-insensitively against the terms already in the
    section, with the id suffix stripped on both sides, and only the genuinely missing rows are appended. Families are
    listed only if an id of that family actually appears in the ledger - a legend for a family this project never used
    is noise that teaches the reader to skip the section.
    """
    lang = _session_language(state, language)
    if lang == "es":
        # A write that predates the es catalog left the legend under its English heading; the es document ships
        # the es legend instead, so the stale copy is removed before the fresh one is appended below.
        body = re.sub(r"(?ms)^###\s+(?:\d+(?:\.\d+)*\.?\s+)?Notation\s*$.*?(?=^###|^##|\Z)", "", body)
    existing = {
        re.sub(r"[-_ ]?(\d+|#+)$", "", cell.strip()).casefold()
        for cell in re.findall(r"^\|([^|]+)\|", body, re.M)
        if cell.strip() and not set(cell.strip()) <= set("-: ") and cell.strip().lower() != "term"
    }

    used = {match.group(1) for item in state.ledger if (match := re.match(r"^([A-Z]+)-\d+$", item.id or ""))}
    rows: list[tuple[str, str]] = []
    for prefix in sorted(used):
        if prefix.casefold() in existing:
            continue
        gloss = _NOTATION_GLOSS.get(prefix)
        if gloss is None:  # a family this function has never heard of: say so rather than invent a meaning
            gloss = f"{prefix} identifier used in this document. Appendix A lists every one and where it is owned."
        rows.append((f"{prefix}-###", gloss))
    # design-pinned: add-spanish-support design.md L135 (RFC-2119 rows: canonical keyword + Spanish definition)
    notation_words = _NOTATION_WORDS_ES if lang == "es" else _NOTATION_WORDS
    for term, gloss in notation_words:
        if term.casefold() in existing:
            continue
        rows.append((term, gloss))
    if not rows:
        return body

    # design-pinned: add-spanish-support design.md L135 (§13 heading + table header)
    heading = "### Notación" if lang == "es" else "### Notation"
    header = "| Término | Definición |" if lang == "es" else "| Term | Definition |"
    table = "\n".join([heading, "", header, "| --- | --- |"] + [f"| {term} | {gloss} |" for term, gloss in rows])
    text = body.rstrip()
    if text and not text.endswith("\n"):
        text += "\n"
    return f"{text}\n{table}\n"


def glossary_term_count(text: str) -> int:
    """Defined terms in a glossary: table rows (headers and separators excluded), plus legacy bullets."""
    count, after_header = 0, False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            if after_header:
                after_header = False
                continue
            if set(stripped) <= set("|-: "):
                continue
            first_cell = stripped.strip("|").split("|")[0].strip().lower()
            # An es glossary table's header row ("Término") is not a defined term (design.md L135).
            if first_cell in _GLOSSARY_HEADER_WORDS or first_cell == "término":
                after_header = True
                continue
            count += 1
        elif re.match(r"^[-*]\s+\*\*\s*\S", stripped):
            count += 1
    return count


def resolved_section_body(state: SessionState, section_id: str) -> str:
    """The text this section will have in the assembled document.

    Single source of truth for both the assembler and the linter: static sections are projected from the
    ledger here, so a code-rendered section can never be reported as "missing" by the completeness check.
    """
    renderer = STATIC_RENDERERS.get(section_id)
    if renderer is not None:
        return renderer(state).strip()
    return (state.sections.get(section_id) or "").strip()


def assemble_spec(state: SessionState, version: str | None = None, *, language: Language | None = None) -> str:
    """Deterministic assembly in template order — the model never controls document structure.

    ``language`` overrides the session's own language for the title page, the ``##`` headings and the fixed
    prose rows. ``SPEC_TEMPLATE`` stays the single English source of truth (resolution C2), so the heading is
    taken from ``_section_heading`` while the ordinal prefix used for subsection numbering is still read from
    the English title — ordinals ("4.") are language-independent. The ``ensure_*`` section fillers derive the
    language from ``state`` themselves, so they stay in step without every call site threading it.
    """
    lang = _session_language(state, language)
    assembly = ASSEMBLY_STRINGS[lang]
    parts: list[str] = []
    for section in SPEC_TEMPLATE:
        if section.id == "title":
            parts.append(render_title(state, version=version, language=lang))
            if any(question.answer_source == "simulated" for question in state.questions):
                parts.append(f"> {assembly['simulation_notice']}")
            continue
        body = resolved_section_body(state, section.id)
        if not body:
            if section.required:
                body = assembly["section_pending"]
            else:
                continue
        body = demote_headings(body)
        if section.id == "scope":
            body = ensure_scope_subsections(body, state)
        if section.id == "roles_personas":
            body = ensure_role_personas(body, state)
        if section.id == "functional_requirements":
            body = ensure_functional_tables(body, state)
        if section.id == "assumptions_constraints":
            body = ensure_boundary_blocks(body, state)
        if section.id == "kpis":
            body = ensure_kpi_subsections(body, state)
        if section.id == "integrations":
            body = ensure_integration_subsections(body, state)
        if section.id == "use_cases":
            body = ensure_use_case_acceptance(body, state)
        if section.id == "non_functional_requirements":
            body = ensure_nfr_subsections(body, state)
        if section.id == "glossary":
            # Also applied by the glossary writer, so a re-assembly of a stored session is not the only way to get it;
            # `ensure_notation_rows` is idempotent, so the two sites cannot print the legend twice.
            if lang == "es":
                # A stored session written before the es catalog re-renders its glossary tables under the es header.
                body = glossary_to_table(body, language="es")
            body = ensure_notation_rows(body, state, language=lang)
        number_match = re.match(r"^(\d+)\.\s", section.title)
        if number_match and section.numbered:
            body = number_subsections(body, int(number_match.group(1)))
        parts.append(f"## {_section_heading(section.id, lang)}\n\n{body}\n")
    document = ensure_table_separators("\n".join(parts).strip() + "\n")
    document = align_register_rows(document, state, language=lang)[0]
    return re.sub(r"\n{4,}", "\n\n\n", document)


#: Register-table sections: the ones whose first-column ids MUST be the ledger's (the traceability
#: appendix is generated from the ledger already; every other section may cross-reference ids freely).
_REGISTER_TABLE_SECTIONS = ("3.", "4.", "10.", "11.")
#: A table row whose first cell carries a register id.
_REGISTER_ID_ROW_RE = re.compile(r"^\|\s*((?:FR|NFR|KPI|DAT|INT|DEC|CON)-\d+)\s*\|")


def _norm_reg(text: str) -> str:
    return re.sub(r"\W+", "", text or "").casefold()


def align_register_rows(
    document: str, state: SessionState, *, language: Language | None = None
) -> tuple[str, int, int]:
    """Make the ledger the only source of body-table ids inside the register sections.

    The writer models restated the same requirement in a second table under the same id (measured on
    arm D: 13 KPI ids appeared in 10.1 with the ledger title and again in 10.3 with the body text —
    the body-table id column is model-authored even where the register tables are generated). At
    assembly: rewrite an id cell to the ledger entry its requirement text actually matches
    (exact normalized title, else exact normalized body); keep the first occurrence of any id;
    strip the id cell of every later row that re-states it; strip ids that reference no ledger entry
    at all. Returns ``(document, stripped_count, dropped_count)``; both counts are linted.

    A repeat that restates the row kept above it - its text is that ledger entry's own title or body,
    which is arm D's shape (10.1 printing a metric's title, 10.3 printing its body) - is no longer left
    in the table with a dashed id. Dashing was chosen because silently deleting content is worse than an
    unlabelled row, and that reasoning still holds; what was missed is that the dashed row *is* the
    defect the sponsor reports. On the assembled legs it produced 10 such rows in leg C and 8 in leg D,
    section-4 subsections reading `| — | NFR-004: Broker response latency | ...` where NFR-004 was
    printed two subsections earlier. So the sentence moves out of the register table and into a note
    under it: nothing is deleted, the register's ID column carries only ids, and the count is returned
    and reported. A repeat that says something genuinely different under a borrowed id stays dashed:
    that is a conflict a reviewer has to see, not a duplicate.
    """
    assembly = ASSEMBLY_STRINGS[_session_language(state, language)]
    index: dict[str, str] = {}
    texts: dict[str, tuple[str, str]] = {}
    known: set[str] = set()
    for item in state.ledger:
        if not item.id or not _REGISTER_ID_ROW_RE.match(f"| {item.id} |"):
            continue
        known.add(item.id)
        pair = (_norm_reg(item.title), _norm_reg(item.body))
        texts[item.id] = pair
        for key in pair:
            if key:
                index.setdefault(key, item.id)

    out: list[str] = []
    current_is_register = False
    seen: set[str] = set()
    #: What the kept row for each id actually says, so a repeat can be recognised as a restatement.
    kept_text: dict[str, str] = {}
    #: Restatements waiting to be written back as a note under the table they came from.
    pending_notes: list[str] = []
    stripped = dropped = 0
    for line in document.splitlines():
        head = re.match(r"^## (\d+)\.\s", line)
        if head:
            current_is_register = f"{head.group(1)}." in _REGISTER_TABLE_SECTIONS
            seen = set()
        if pending_notes and not line.lstrip().startswith("|"):
            #: The table ended; the folded sentences reappear under it where a reader still finds them.
            out.append(assembly["restated_note"])
            out.extend(pending_notes)
            out.append("")
            pending_notes = []
        match = _REGISTER_ID_ROW_RE.match(line) if current_is_register else None
        if match:
            cells = line.split("|")
            text = cells[2] if len(cells) > 2 else ""
            stated = match.group(1)
            norm_text = _norm_reg(text)
            own = texts.get(stated, ("", ""))
            if norm_text and norm_text not in own:
                rid = index.get(norm_text, "")
                if rid and rid != stated:
                    cells[1] = f" {rid} "
                    stated = rid
            if stated not in known or stated in seen:
                kept = kept_text.get(stated, "")
                # An empty kept text must not match everything, so each side is guarded before containment.
                same_as_kept = bool(kept) and (norm_text in kept or kept in norm_text)
                same_as_ledger_row = any(entry and (norm_text in entry or entry in norm_text) for entry in own)
                restates = bool(norm_text) and (same_as_kept or same_as_ledger_row)
                if stated in seen and restates:
                    #: Out of the table, into the note under it: the words stay, the id column stops lying.
                    dropped += 1
                    pending_notes.append(f"- {text.strip()} {assembly['stated_under_suffix'].format(id=stated)}")
                    continue
                cells[1] = " — "
                stripped += 1
            else:
                seen.add(stated)
                if norm_text:
                    kept_text[stated] = norm_text
            line = "|".join(cells)
        out.append(line)
    if pending_notes:  # a document that ends inside a table still gets its note
        out.append(assembly["restated_note"])
        out.extend(pending_notes)
    return "\n".join(out), stripped, dropped


_NUMBER_PREFIX_RE = re.compile(r"^\s*\d+(?:\.\d+)*[.\)]?\s+")
#: Sub-sections keyed by an entity id (use cases, requirements) keep their own id and are not renumbered.
_ENTITY_SUBSECTION_RE = re.compile(r"^(?:UC|US|FR|NFR|INT|KPI|REP|RISK|ASM|DEC|Q)-\d", re.I)


def number_subsections(markdown: str, section_number: int) -> str:
    """Give each ``###`` sub-heading in a section its ``N.M`` number, matching the AutoGen deliverable.

    The model's own numbers (which drift, collide, or restart) are stripped first; sub-sections whose
    title already carries an entity id (``### UC-01 …``) are left untouched so their ids stay stable.
    ``####`` and deeper headings are not renumbered.
    """
    lines: list[str] = []
    sub = 0
    for line in markdown.splitlines():
        match = re.match(r"^###\s+(.*)$", line)
        if match:
            title = match.group(1).strip()
            if _ENTITY_SUBSECTION_RE.match(title):
                lines.append(line)
                continue
            title = _NUMBER_PREFIX_RE.sub("", title).strip()
            sub += 1
            lines.append(f"### {section_number}.{sub} {title}")
        else:
            lines.append(line)
    return "\n".join(lines)


def demote_headings(markdown: str) -> str:
    """Models keep emitting `#`/`##` inside a section; the assembler owns heading levels."""
    lines = []
    for line in markdown.splitlines():
        if re.match(r"^#\s+", line):
            lines.append("###" + line[1:])
        elif re.match(r"^##\s+", line):
            lines.append("###" + line[2:])
        else:
            lines.append(line)
    return "\n".join(lines).strip()


#: Section 10's subsection spine, in the reference document's order.
_SECTION10_SUBSECTIONS: tuple[tuple[str, str], ...] = (
    ("Core KPIs", "core_kpis"),
    ("Reporting Cadence", "cadence"),
    ("Dashboard Requirements", "dashboards"),
)

#: Heading words that identify a drafted section-10 subsection. ``dashboards`` is tested before ``cadence``
#: because a dashboard heading routinely promises reporting as well, and the first match wins.
_SECTION10_MATCH: dict[str, tuple[str, ...]] = {
    # es spellings join each bucket (fix-es-spec-language-leak task 3.1); "kpi" already matches es headings.
    "dashboards": ("dashboard", "report requirement", "analytics", "export", "visual", "admin portal", "panel"),
    "cadence": ("cadence", "frequency", "review", "reporting", "how often", "frecuencia", "reporte"),
    "core_kpis": ("kpi", "metric", "measure", "success", "target"),
}

#: Cadence words an interview may already have used. Each becomes a labelled group in 10.2.
_CADENCE_WORDS: tuple[tuple[str, str], ...] = (
    ("real-time", "real-time"),
    ("real time", "real-time"),
    ("continuous", "continuous"),
    ("hourly", "hourly"),
    ("daily", "daily"),
    ("weekly", "weekly"),
    ("monthly", "monthly"),
    ("quarterly", "quarterly"),
    ("on demand", "on demand"),
)

#: 10.3's selection stems. A display obligation says, with a display verb, what a screen or report has to show a
#: person; a report-content row ("the report includes X") or a production row ("generate the report") is a number
#: to track, not a screen to build. The old nine-word substring list matched `report` inside "monthly close report …"
#: (113 of 117 metrics of a leg in one cross-reference sentence) and `log` inside `logins` / `view` inside `review`
#: (MFA and access-review rows in the dashboard table).
_DISPLAY_VERBS = ("show", "display", "present", "expose", "render", "surface", "visualis", "visualiz")
_DISPLAY_OBJECTS = (
    "dashboard",
    "report",
    "screen",
    "view",
    "panel",
    "portal",
    "chart",
    "board",
    "table",
    "list",
    "status",
)


def _states_a_display(text: str) -> bool:
    """Word-boundary stem match: `log` inside `logins` or `view` inside `review` must never qualify."""
    lowered = text.lower()
    return any(re.search(rf"\b{stem}\w*", lowered) for stem in _DISPLAY_VERBS) and any(
        re.search(rf"\b{stem}\w*", lowered) for stem in _DISPLAY_OBJECTS
    )


_UNSTATED_CADENCE = "Cadence not stated"


def _reporting_items(state: SessionState) -> list[LedgerItem]:
    """The ledger rows promising a measurement or a report — section 10's only honest source."""
    return [item for item in state.requirements() if item.category and item.category.value == "reporting"]


#: A cadence word inside a denial is not a cadence: the live run filed `REP-025 — No real-time analytics in v1`
#: under a `**real-time**` heading, which reads as a promise the project explicitly refuses.
_CADENCE_DENIAL_RE = re.compile(r"\b(no|not|never|without|neither|exclude\w*|out of scope|deferred)\b", re.I)


def _cadences_mentioned(text: str) -> list[str]:
    found: list[str] = []
    for sentence in re.split(r"(?<=[.;!?])\s+", text):
        if not sentence.strip() or _CADENCE_DENIAL_RE.search(sentence):
            continue
        lowered = sentence.lower()
        for needle, label in _CADENCE_WORDS:
            if needle in lowered and label not in found:
                found.append(label)
    return found


#: Section 10.1's column shape. The ID cell holds a metrics-register id (KPI-###); the requirement ids a metric
#: is built from belong in Traces to, never in the ID cell.
_KPI_COLUMNS = ("ID", "Metric", "Baseline", "Target", "How measured", "Owner", "Cadence", "Traces to")
# design-pinned: add-spanish-support design.md L135 (§10 KPI header tuple, es)
_KPI_COLUMNS_ES = ("ID", "Métrica", "Línea base", "Objetivo", "Cómo se mide", "Responsable", "Frecuencia", "Traza a")
#: The columns the section-10 writer is asked for, in order; the assembler adds ID and Traces to.
_KPI_DRAFTED_COLUMNS = ("Metric", "Baseline", "Target", "How measured", "Owner", "Cadence")
_METRIC_ID_RE = re.compile(r"\b(?:FR|NFR|INT|DAT|KPI|REP|REQ)-\d+\b")


def _table_cells(text: str) -> tuple[list[str], list[list[str]]]:
    """Header cells and body rows of the first markdown table in a block."""
    lines = [line for line in text.splitlines() if line.strip().startswith("|")]
    if len(lines) < 3:
        return [], []

    def cells(line: str) -> list[str]:
        return [cell.strip() for cell in line.strip().strip("|").split("|")]

    return cells(lines[0]), [cells(line) for line in lines[2:] if any(cell.strip() for cell in line)]


def _metric_traces(item: LedgerItem) -> str:
    """The ledger ids a metric row itself cites — its traceability, kept out of the metric's own id."""
    text = f"{item.title} {item.body} {' '.join(item.acceptance)}"
    return ", ".join(dict.fromkeys(i for i in _METRIC_ID_RE.findall(text) if i != item.id))


def _metric_trace_for(state: SessionState, metric_text: str) -> str:
    """The deterministic, confidence-gated trace of a metric against the FR/NFR/DAT ledger (R2).

    The recorded leg printed `TBD` in every Traces-to cell because `_metric_traces` only reads ids the KPI
    writer was told NOT to write. This stage recovers the column without an LLM: significant-word overlap
    (the same helpers the story-coverage test uses) between the metric's words and each ledger row's words.

    The confidence gate is deliberately strict, because a false match asserts a dependency the sponsor never
    confirmed (design 2026-11-30-post-leg-defect-fixes.md, M3):
      * a match needs at least two shared significant words (the `_story_covers` threshold);
      * a tie at the top score is ambiguity — every tied row is named in the evidence, none is asserted;
      * a non-match is still an *evidence-bearing* TBD, never a bare one.
    """
    lang = _session_language(state)
    #: The trace cells are display chrome (task 2.9): the es document shipped the raw English
    #: "TBD — see evidence: …" cells — live evidence, leg leg_es_reconfirm_20261216, 24 ambiguous
    #: cells in the shipped §10.1. The en literals stay byte-identical via the or-idiom.
    metric_words = _significant_words(metric_text)
    if not metric_words:
        return _es_text(lang, "kpi.trace_no_words") or (
            "TBD — see evidence: the metric carries no significant words to match against"
        )
    scored: list[tuple[int, str, list[str]]] = []
    for candidate in state.requirements():
        category = candidate.category and candidate.category.value
        if category not in {"functional", "non_functional", "data"}:
            continue
        shared = metric_words & _significant_words(f"{candidate.title or ''} {candidate.body or ''}")
        if len(shared) >= 2:
            scored.append((len(shared), candidate.id, sorted(shared)))
    if not scored:
        return _es_text(lang, "kpi.trace_no_match") or (
            "TBD — see evidence: no ledger row shares two significant words with this metric"
        )
    scored.sort(key=lambda entry: (-entry[0], entry[1]))
    top_count, top_id, top_shared = scored[0]
    ties = [entry[1] for entry in scored if entry[0] == top_count]
    if len(ties) > 1:
        return _es_text(
            lang,
            "kpi.trace_ambiguous",
            ids="/".join(ties[:3]),
            n=top_count,
            word="palabra" if top_count == 1 else "palabras",
            adj="" if top_count == 1 else "s",
            shared=", ".join(top_shared),
        ) or (
            f"TBD — see evidence: ambiguous — {'/'.join(ties[:3])} each share {top_count} significant word"
            f"{'s' if top_count != 1 else ''} ({', '.join(top_shared)})"
        )
    return top_id


def _all_table_cells(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Header cells and body rows of **every** markdown table in a block.

    The live run drafted two metrics tables in one section-10 block (`KPIs` and `Success metrics`); reading only
    the first one left the second table's eight rows invisible to the assembler, so they reached the reader as an
    id-less stray subsection instead of being merged into the generated table.
    """
    tables: list[tuple[list[str], list[list[str]]]] = []
    current: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line.strip().startswith("|"):
            current.append(line)
            continue
        if current:
            header, body = _table_cells("\n".join(current))
            if header:
                tables.append((header, body))
            current = []
    return tables


def _drafted_metric_rows(text: str) -> list[dict[str, str]]:
    """The reviewer's section-10 tables as column-keyed rows, their id columns read as traces.

    The live run's table led with `FR-001, FR-026, FR-027, FR-028, NFR-029, FR-030` in an `ID(s)` column, so the
    metrics had no identity of their own and the reader could not tell a KPI from a requirement. Those ids are
    kept — as traceability — and each row is given a metric id by the caller.
    """
    rows: list[dict[str, str]] = []
    for header, body in _all_table_cells(text):
        #: The column that lists requirement ids, found by header first: the live run's ``ID(s)`` cell held
        #: ``FR-001, FR-026, FR-027``, which a single-id pattern does not match, and the row shifted one column.
        id_columns = {index for index, cell in enumerate(header) if re.search(r"(?i)\bids?\b|trace", cell)}
        for cells in body:
            if not cells:
                continue
            traced = list(dict.fromkeys(_METRIC_ID_RE.findall(" ".join(cells))))
            if id_columns:
                values = [cell for index, cell in enumerate(cells) if index not in id_columns]
            else:
                # No header to go by: a first cell made only of ids is the id column.
                tokens = [token for token in re.split(r"[,;/&\s]+", cells[0].replace("**", "").strip()) if token]
                values = cells[1:] if tokens and all(_METRIC_ID_RE.fullmatch(token) for token in tokens) else cells
            row = {"Traces to": ", ".join(traced)}
            row.update(dict(zip(_KPI_DRAFTED_COLUMNS, values, strict=False)))
            rows.append(row)

    #: The same table can be drafted twice (the live run restated its metrics in two blocks). One metric is one
    #: register row: the copy is dropped and the ids it cited are merged into the row that stays.
    unique: dict[str, dict[str, str]] = {}
    for row in rows:
        key = " ".join(row.get(column, "") for column in _KPI_DRAFTED_COLUMNS).lower()
        kept = unique.setdefault(key, row)
        if kept is not row:
            kept["Traces to"] = ", ".join(dict.fromkeys(filter(None, [kept["Traces to"], row["Traces to"]])))
    return list(unique.values())


def _drafted_metric_matches(candidate: dict[str, str], item: LedgerItem) -> bool:
    """A drafted metric row is the captured row when one side's words sit wholly inside the other's.

    The R2 prompt forbids register ids inside the metrics table, and a paraphrased title never equals
    the captured one, so the citation and exact-title merges never fire on a live draft: a metric the
    interview captured under a longer name stayed ``(drafted only)`` beside its own registered row.
    Word-set containment (both sides reduced to significant words, at least two shared) is the evidence
    that two rows name one metric — ``utility reconciliation`` inside ``report utility invoice
    reconciliation count monthly``, ``migration validation`` inside ``generate migration validation
    report``. A bare overlap of two words that several candidates share (``data``, ``subject``) is not
    containment either way: that stays an ambiguity the Traces-to column already reports, never a guess.
    """
    draft_words = _significant_words(candidate.get("Metric", ""))
    held_words = _significant_words(f"{item.title or ''} {item.body or ''}")
    if len(draft_words & held_words) < 2:
        return False
    return draft_words <= held_words or held_words <= draft_words


def _kpi_table(rows: list[dict[str, str]], *, language: Language = "en") -> str:
    # design-pinned: add-spanish-support design.md L135 (§10 KPI header tuple). Row keys stay the canonical
    # English column names; only the printed header is localized.
    header = _KPI_COLUMNS_ES if language == "es" else _KPI_COLUMNS
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        lines.append("| " + " | ".join(_cell(row.get(column, "") or TBD, None) for column in _KPI_COLUMNS) + " |")
    return "\n".join(lines)


def _kpi_fills(state: SessionState, drafted_core: str = "", *, language: Language | None = None) -> dict[str, str]:
    """Section 10's content, built from the reporting rows the interview actually captured.

    A KPI table a model invents is a wish list; this one lists only what was asked for, and says out loud where a
    target or a cadence was never agreed. A drafted metric table is merged into it rather than dropped: a drafted
    row that cites a register row — or restates one under a longer or shorter name (word-overlap match,
    ``_drafted_metric_matches``) — enriches that row under the register's own id, and a drafted row with no
    captured counterpart keeps its content under a ``(drafted only)`` marker with the gap labelled.
    """
    lang = _session_language(state, language)
    items = _reporting_items(state)
    drafted = _drafted_metric_rows(drafted_core)
    #: A drafted row is a unique containment match for exactly one captured metric — or it is
    #: ambiguous and stays flagged. The live leg's writer named most metrics "… monthly close
    #: report …", so the three-word draft "monthly close completion" sits inside half the
    #: register; merging it into the first match would have stamped its "how measured" cell on
    #: a dozen unrelated rows.
    fuzzy_target: dict[int, LedgerItem] = {}
    for candidate in drafted:
        matches = [item for item in items if _drafted_metric_matches(candidate, item)]
        if len(matches) == 1:
            fuzzy_target[id(candidate)] = matches[0]

    merged: list[dict[str, str]] = []
    consumed: set[int] = set()
    for item in items:
        cadences = _cadences_mentioned(f"{item.title} {item.body}")
        row = {
            "ID": item.id,
            "Metric": item.title or item.body,
            #: The three columns used to be constants. A stakeholder who named the baseline, the owner and the
            #: reporting rhythm in the same answer that agreed the metric still read `TBD` in all three, on
            #: every row: 24 of them in leg C, 12 in leg D. The stored field wins; `TBD` now means the answer
            #: genuinely never said, which is what the gate below reports.
            "Baseline": item.baseline or TBD,
            "Target": item.acceptance[0] if item.acceptance else TBD,
            "How measured": "; ".join(item.acceptance[1:]) if len(item.acceptance) > 1 else TBD,
            "Owner": item.owner or TBD,
            "Cadence": item.cadence or (", ".join(cadences) if cadences else TBD),
            "Traces to": _metric_traces(item),
        }
        if not row["Traces to"].strip():
            # R2: the writer is told not to write requirement ids in the metric table, so the citation-only
            # trace is usually empty — fill it from the ledger, or leave an evidence-bearing TBD (never bare).
            row["Traces to"] = _metric_trace_for(state, f"{item.title or ''} {item.body or ''}")
        for candidate in drafted:
            if id(candidate) in consumed:
                continue
            cited = set(_METRIC_ID_RE.findall(candidate.get("Traces to", "")))
            exact = item.id in cited or (candidate.get("Metric", "").lower() == (item.title or "").lower())
            if exact or fuzzy_target.get(id(candidate)) is item:
                for column in _KPI_DRAFTED_COLUMNS:
                    # A cited or exact-title match is the draft's own row restated: its words win. A
                    # word-overlap match is weaker evidence, and the row's cells hold the interview's
                    # words — the draft only fills the cells the capture left empty (the TBD placeholder
                    # counts as empty; a captured value never gets replaced by a drafted one).
                    if candidate.get(column) and (exact or row[column] in ("", TBD)):
                        row[column] = candidate[column]
                extra = ", ".join(sorted(cited - {item.id}))
                row["Traces to"] = ", ".join(dict.fromkeys(filter(None, [row["Traces to"], extra])))
                consumed.add(id(candidate))
        merged.append(row)

    uncaptured: list[str] = []
    rest = [row for row in drafted if id(row) not in consumed]
    if rest:
        # A drafted metric row that cites no register row keeps its content but does NOT get an identifier.
        # Inventing ``KPI-001…KPI-009`` here did two things wrong: it consumed numbers from the reporting
        # register that no captured row owned, and it presented a model's wish list in the same shape as a
        # stakeholder commitment. The row stays visible with its gap named, which is what the reviewer chases.
        drafted_only = _es_text(lang, "kpi.drafted_only_marker") or "(drafted only)"
        unnamed_metric = _es_text(lang, "kpi.unnamed_metric") or "(unnamed metric)"
        for row in rest:
            row["ID"] = drafted_only
            if not (row.get("Traces to") or "").strip():
                row["Traces to"] = _metric_trace_for(state, row.get("Metric", ""))
            uncaptured.append(row.get("Metric", "") or unnamed_metric)
            merged.append(row)

    if not merged:
        success_tbd = _es_text(lang, "kpi.success_tbd") or (
            f"{TBD}: no success metric (KPI-) was captured — the sponsor must name how this product is judged to "
            "be working and what the v1 target is."
        )
        core = f"_{success_tbd}_"
    else:
        core = _kpi_table(merged, language=lang)
        if uncaptured:
            draft_note = _es_text(lang, "kpi.draft_only_note", metrics=", ".join(uncaptured)) or (
                f"{TBD}: {', '.join(uncaptured)} appear only in the section-10 draft — no interview answer "
                "captured them, so each must become a metrics-register row before sign-off. They are listed "
                "without identifiers on purpose."
            )
            core += f"\n\n_{draft_note}_"

    groups: dict[str, list[str]] = {}
    silent: list[str] = []
    for item in items:
        #: A row that carries a stated cadence is not cadence-less because the word order in its title defeated a
        #: phrase list: the field is the answer, the regex is the fallback for rows captured before it existed.
        named = [item.cadence] if item.cadence else _cadences_mentioned(f"{item.title} {item.body}")
        if not named:
            silent.append(item.id)
        label = ", ".join(named) if named else _UNSTATED_CADENCE
        groups.setdefault(label, []).append(f"{item.id} — {_cell(item.title or item.body, 90)}")
    #: The group label is display chrome, not a join key: the all-uncadenced test below compares
    #: against _UNSTATED_CADENCE, so the key stays and only the rendered label localizes
    #: (fix-es-spec-coverage-gaps task 2.7 — the es document shipped the raw English label).
    unstated_label = _es_text(lang, "kpi.cadence_not_stated_label") or _UNSTATED_CADENCE
    blocks = [
        f"**{unstated_label if label == _UNSTATED_CADENCE else label}**\n\n"
        + "\n".join(f"- {entry}" for entry in entries)
        for label, entries in groups.items()
    ]
    cadence = "\n\n".join(blocks)
    if list(groups) == [_UNSTATED_CADENCE]:
        unstated_note = _es_text(lang, "kpi.unstated_rhythm") or (
            f"{TBD}: these metrics were captured without a review rhythm — say who looks at them and how "
            "often, or they will not be looked at."
        )
        cadence += f"\n\n_{unstated_note}_"
    elif silent:
        silent_note = _es_text(lang, "kpi.silent_rhythm", silent=", ".join(silent)) or (
            f"{TBD}: {', '.join(silent)} have no stated review rhythm — name who looks at them and how often."
        )
        cadence += f"\n\n_{silent_note}_"

    #: 10.3 is one register: every requirement, from any register family, whose sentence states what a screen
    #: or report has to show or produce. It used to ship as a two-row non-metric table plus a prose
    #: cross-reference of the qualifying metrics - on a leg whose KPIs were all named "monthly close report …"
    #: that arrived as 2 rows and a 113-item sentence. One table, obligation text leading, is complete and
    #: scannable, and keeps every id intact (a leading KPI id would be dashed as a 10.1 repeat).
    obligations = sorted(
        (item for item in state.requirements() if _states_a_display(f"{item.title} {item.body}")),
        key=lambda item: item.id,
    )
    if obligations:
        obligations_note = _es_text(lang, "kpi.display_obligations") or (
            "Display obligations, each stated once. Rows whose id is a KPI or REP are the same metrics 10.1 "
            "prints as numbers, listed here because their sentence says what a screen or report must show."
        )
        dashboards = f"_{obligations_note}_\n\n" + _dashboard_table(obligations, language=lang)
    else:
        no_metrics_note = _es_text(lang, "kpi.no_metrics_note", n=len(items)) or (
            f"{TBD}: {len(items)} metric(s) were captured but none says what a report or dashboard must show — "
            "confirm what the reporting interface has to display."
        )
        dashboards = f"_{no_metrics_note}_"
    return {"core_kpis": core, "cadence": cadence, "dashboards": dashboards}


def _section10_key(heading: str) -> str | None:
    for key, needles in _SECTION10_MATCH.items():
        if any(needle in heading.lower() for needle in needles):
            return key
    return None


def kpi_subsections_filled(state: SessionState) -> list[str]:
    """Which canonical section-10 subsections carry no drafted content, so the assembler supplied them."""
    _intro, blocks = _split_h3_blocks(state.sections.get("kpis", ""))
    drafted = {key for heading, text in blocks if text.strip() for key in [_section10_key(heading)] if key}
    return [title for title, key in _SECTION10_SUBSECTIONS if key not in drafted]


def ensure_kpi_subsections(body: str, state: SessionState) -> str:
    """Give section 10 its three canonical subsections, in the reference document's order.

    A drafted block survives under the canonical heading its words identify; the rest are filled from the reporting
    rows. A run that captured no metric still shows all three headings with the gap named — section 10 is where a
    sponsor sees whether the project can be measured at all.

    Core KPIs is the exception: its drafted table is merged into the generated one rather than kept as written,
    because a model-written id column borrows requirement ids and leaves the metrics themselves unlabelled. The
    merge keeps every drafted row's content and gives each one a metric id of its own.
    """
    intro, blocks = _split_h3_blocks(body)
    lang = _session_language(state)
    by_key: dict[str, str] = {}
    leftovers: list[tuple[str, str]] = []
    for heading, text in blocks:
        key = _section10_key(heading)
        if not key or not text.strip():
            leftovers.append((heading, text))
            continue
        # Every drafted block that names the same canonical subsection is folded into it. The live run wrote its
        # metrics twice — a `KPIs` block and a `Success metrics` block — and only the first was kept, so the
        # second reached the reader as a stray `10.4` holding an id-less table the register never saw.
        by_key[key] = f"{by_key[key]}\n\n{text}" if key in by_key else text
    fill = _kpi_fills(state, by_key.get("core_kpis", ""))

    #: es spine titles (fix-es-spec-language-leak): the dict keys differ from the fill keys on purpose.
    kpi_title_keys = {
        "core_kpis": "kpi.core_title",
        "cadence": "kpi.cadence_title",
        "dashboards": "kpi.dashboards_title",
    }
    out: list[str] = [intro, ""] if intro else []
    for title, key in _SECTION10_SUBSECTIONS:
        body_text = fill[key] if key == "core_kpis" else by_key.get(key) or fill[key]
        title_es = _es_text(lang, kpi_title_keys[key]) or title
        out += [f"### {title_es}", "", body_text, ""]
    for heading, text in leftovers:  # written content is relocated, never dropped
        out += [f"### {heading}", "", text, ""]
    return "\n".join(out).strip()


def _integration_items(state: SessionState) -> list[LedgerItem]:
    """External systems the ledger names — section 11's spine and section 2.3's list are the same rows."""
    return [item for item in state.requirements() if item.category and item.category.value == "integration"]


def _integration_name(item: LedgerItem) -> str:
    """The system's own name, read out of the row's words — never the interview subject.

    The subject names the part of the interview a row came from ("Users, Roles & Personas", "Data &
    Integrations"), which is not a system the product touches; using it produced headings that no reader could
    match against section 2.3. When a row never names a system, the row's own title is the heading, so the
    register still shows what the interview recorded.
    """
    named = _system_name(item)
    if named:
        return named
    title = " ".join(str(item.title or "").split()).strip(" .,;")
    return _cell(title or item.id, 60)


#: Head nouns that mean "an external system" — but only when something in front of them qualifies them.
_SYSTEM_HEAD_NOUNS = (
    r"api|apis|endpoint|endpoints|system|systems|service|services|platform|gateway|server|database|db|"
    r"schema|webhook|queue|scheduler|feed|connector|sdk|cli|library|driver|rest|soap|graphql|sftp|ftp|"
    r"smtp|imap|mail server|email server|sms gateway|batch file|csv|excel|spreadsheet|file share|bucket|"
    r"identity provider|sso|oauth|active directory|ldap|dashboard|reporting tool|data warehouse|"
    r"payment gateway|payment rail|point of sale|pos|terminal|kiosk|card reader|printer|scanner"
)

#: Brands are a system name on their own; a bare generic noun never is.
_SYSTEM_BRANDS = (
    "stripe",
    "paypal",
    "adyen",
    "worldpay",
    "square",
    "braintree",
    "twilio",
    "sendgrid",
    "amazon ses",
    "salesforce",
    "hubspot",
    "shopify",
    "magento",
    "woocommerce",
    "sap",
    "oracle",
    "netsuite",
    "quickbooks",
    "xero",
    "jira",
    "servicenow",
    "zendesk",
    "intercom",
    "slack",
    "microsoft teams",
    "okta",
    "auth0",
    "active directory",
)

#: Grammar words end the walk backwards from a head noun, so a name never swallows the sentence around it.
_SYSTEM_NAME_STOP = frozenset(
    {
        "the",
        "a",
        "an",
        "its",
        "it",
        "their",
        "his",
        "her",
        "our",
        "this",
        "that",
        "these",
        "those",
        "existing",
        "current",
        "legacy",
        "old",
        "new",
        "same",
        "other",
        "both",
        "all",
        "any",
        "each",
        "every",
        "some",
        "for",
        "from",
        "into",
        "onto",
        "with",
        "without",
        "by",
        "of",
        "to",
        "in",
        "on",
        "at",
        "and",
        "or",
        "as",
        "is",
        "are",
        "be",
        "using",
        "use",
        "uses",
        "used",
        "call",
        "calls",
        "called",
        "read",
        "reads",
        "send",
        "sends",
        "push",
        "pushes",
        "pull",
        "validate",
        "validates",
        "through",
        "against",
        "over",
        "per",
        "they",
        "we",
        "will",
        "shall",
        "must",
        "should",
        "can",
        "via",
        "which",
        "when",
        "where",
        "who",
        "given",
        "during",
        "after",
        "before",
        "until",
        "once",
        "then",
        "than",
        "if",
    }
)

#: Bare generic words. "Data & Integrations" and "the system" name no product.
_GENERIC_SYSTEM_NAMES = frozenset(
    {
        "system",
        "api",
        "service",
        "platform",
        "data",
        "integration",
        "provider",
        "endpoint",
        "dashboard",
        "reporting",
        "tool",
        "product",
        "application",
        "portal",
        "interface",
        "module",
        # Protocol words: "over REST" names a mechanism, and "Claim open via REST" is a
        # sentence fragment, not a product.
        "rest",
        "soap",
        "graphql",
        "sftp",
        "ftp",
        "smtp",
        "imap",
        "oauth",
        "sso",
        "ldap",
        "webhook",
    }
)

_SYSTEM_HEAD_RE = re.compile(
    # Look-arounds keep "policy-system" from being read as the noun "system" with a
    # stray "policy-" in front of it; a hyphenated token is one word.
    r"(?<![-\w])(?:" + "|".join(_SYSTEM_BRANDS) + r"|" + _SYSTEM_HEAD_NOUNS + r")(?![-\w])",
    re.I,
)


def _singular(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ses") or word.endswith("xes"):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def _name_key(phrase: str) -> str:
    """A comparison key for system names: lowercase, punctuation-free, singular."""
    cleaned = re.sub(r"[^a-z0-9&+ ]", " ", " ".join(phrase.lower().split()))
    return " ".join(_singular(word) for word in cleaned.split())


def _system_phrase(text: str) -> str:
    """The external system named in a sentence, or "" when it names none.

    The walk back from the head noun stops at the first grammar word, so "the existing policy system REST API"
    reads as "policy system REST API" while "call the existing policy system over REST" reads as "policy system"
    — the same product, and the grouping below folds one into the other.
    """
    best: list[str] = []
    for match in _SYSTEM_HEAD_RE.finditer(text):
        phrase = [match.group(0)]
        for word in reversed(text[: match.start()].split()):
            clean = word.strip(",.;:()[]{}\"'\u201c\u201d\u2019")
            if not clean or len(clean) < 2 or clean.lower() in _SYSTEM_NAME_STOP or any(ch.isdigit() for ch in clean):
                break
            phrase.insert(0, clean)
            if len(phrase) >= 5:
                break
        key = _name_key(" ".join(phrase))
        if key in _SYSTEM_BRANDS:
            pass
        elif key in _GENERIC_SYSTEM_NAMES or (len(key.split()) == 1 and key.split()[0] in _GENERIC_SYSTEM_NAMES):
            continue
        if len(phrase) > len(best):
            best = phrase
    return " ".join(" ".join(best).split())


def _system_name(item: LedgerItem) -> str:
    """The system a row is about, looked for in the title first because a title is shorter and more named."""
    for text in (item.title, item.body):
        phrase = _system_phrase(" ".join(str(text or "").split()))
        if phrase:
            return phrase[:1].upper() + phrase[1:]
    return ""


class _SystemGroup(TypedDict):
    """One external system and every integration row that talks about it."""

    name: str
    items: list[LedgerItem]


#: Words that name a transport or a container, never a system. A subsection whose whole name is built from
#: these says "there is an interface" rather than "there is a system", which is how one live run gave the
#: policy system's REST API a second subsection (`REST API`, from a row about adjuster review) beside its real
#: one (`Policy-system REST`).
_GENERIC_TRANSPORT_WORDS = frozenset(
    {
        "api",
        "apis",
        "rest",
        "soap",
        "graphql",
        "http",
        "https",
        "sftp",
        "ftp",
        "endpoint",
        "endpoints",
        "interface",
        "transport",
        "protocol",
        "integration",
        "integrations",
        "external",
        "system",
        "systems",
        "service",
        "services",
        "channel",
        "channels",
        "feed",
        "webhook",
        "webhooks",
        "file",
        "files",
        "batch",
        "csv",
        "excel",
        "spreadsheet",
        "database",
        "db",
        "schema",
    }
)


def _integration_systems(state: SessionState) -> list[_SystemGroup]:
    """Integration rows collected by system, in the order the ledger introduces them.

    Seven rows about one REST API are one integration, not seven. The reference gives each system a single
    subsection, and sections 2.3 and 11 read the same rows, so a reader must see the same systems in both.
    A row may name the system loosely ("policy system") or precisely ("policy system REST API"), so the first
    pass files rows under the exact name they use and the second pass folds a name whose words are all inside
    another name's into it, keeping the most precise spelling. Disjoint word sets stay separate: "order api"
    and "order database" are two products.
    """
    groups: list[_SystemGroup] = []
    for item in _integration_items(state):
        name = _integration_name(item)
        key = _name_key(name)
        home = next((group for group in groups if _name_key(group["name"]) == key), None)
        if home is None:
            groups.append({"name": name, "items": [item]})
        else:
            home["items"].append(item)

    # Merge the loosest names last: seeding a cluster with its most precise spelling is what keeps
    # "policy system" and "policy REST API" in the same subsection as "policy system REST API".
    # Two names that share a two-word phrase name one system even when neither contains the other: the live
    # run captured "Broker policy system" and "Existing Policy System (REST)" as separate integrations, so the
    # same external system got two subsections with contradicting field tables. Sharing one loose word
    # ("order api" / "order database") still keeps them apart.
    position = {id(group): index for index, group in enumerate(groups)}
    merged: list[_SystemGroup] = []
    for group in sorted(groups, key=lambda entry: -len(set(_name_key(entry["name"]).split()))):
        words = set(_name_key(group["name"]).split())
        home = None
        for other in merged:
            here = set(_name_key(other["name"]).split())
            if _same_system(words, here):
                home = other
                if len(words) > len(here):
                    other["name"] = group["name"]
                break
        if home is None:
            merged.append(group)
        else:
            home["items"].extend(group["items"])
    return sorted(merged, key=lambda entry: position[id(entry)])


#: What an integration subsection owes the reader. The last two are the ones interviews most often skip.
_INTEGRATION_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("Purpose", "", "what this system is for"),
    ("Behaviour", "", "how the product uses it"),
    (
        "Failure handling",
        r"unavail|outage|fail|retry|down|fallback|timeout|degrad|error|stale|offline|retries",
        "what happens when it is unavailable",
    ),
    (
        "Credential lifecycle",
        r"sandbox|credential|api key|token|secret|environment|auth",
        "how access is granted in test and in production",
    ),
)


class _IntegrationRead(TypedDict):
    """One integration row read into the fields section 11 asks for."""

    name: str
    purpose: str
    fields: dict[str, str]
    extras: list[str]
    gaps: list[str]


def _integration_fields(item: LedgerItem) -> _IntegrationRead:
    """One integration row read into the reference's fields: its own sentences, sorted, nothing added.

    A field the interview never covered is recorded as a gap rather than filled with plausible text — the
    difference between a short integration section and an unimplemented one.
    """
    text = " ".join(str(item.body or item.title or "").split())
    sentences = [s.strip(" -") for s in re.split(r"(?<=[.;])\s+", text) if s.strip(" -.")]
    named = _integration_name(item)
    purpose = str(next((s for s in sentences if named.lower() in s.lower()), "") or (item.title or "").strip())
    rest = [s for s in sentences if s != purpose]
    fields: dict[str, str] = {}
    gaps: list[str] = []
    for field, needle, gap in _INTEGRATION_FIELDS:
        if field == "Purpose":
            continue
        hit = next((s for s in rest if re.search(needle, s, re.I)), "")
        if hit:
            rest = [s for s in rest if s != hit]
            fields[field] = hit
        elif field == "Behaviour":
            behaviour = str(item.acceptance[0] if item.acceptance else "") or (rest[0] if rest else "")
            if behaviour:
                rest = [s for s in rest if s != behaviour]
                fields[field] = behaviour
            else:
                gaps.append(gap)
        else:
            gaps.append(gap)
    read: _IntegrationRead = {
        "name": named,
        "purpose": purpose or named,
        "fields": fields,
        "extras": rest,
        "gaps": gaps,
    }
    return read


def _and_join(words: list[str], *, language: Language = "en") -> str:
    if language == "es":
        # Catalog home for the Spanish y/e join rules: i18n.and_join (design 4.1 `_and_join`).
        return and_join(words, "es")
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


class _GroupRead(TypedDict):
    """Every row about one system, merged into the fields that system's subsection carries."""

    purpose: str
    uses: list[str]
    use_refs: list[str]
    behaviours: list[str]
    failure: str
    credential: str
    extras: list[str]
    gaps: list[str]


def _group_read(group: _SystemGroup, *, language: Language = "en") -> _GroupRead:
    reads = [_integration_fields(item) for item in group["items"]]
    uses: list[str] = []
    use_refs: list[str] = []
    behaviours: list[str] = []
    extras: list[str] = []
    gaps: list[str] = []
    failure = credential = ""
    for item, read in zip(group["items"], reads, strict=True):
        title = " ".join(str(item.title or "").split()).strip(" .;")
        if title and title.lower() != group["name"].lower() and title not in uses:
            uses.append(title)
            use_refs.append(str(item.id or ""))
        behaviour = read["fields"].get("Behaviour", "")
        if behaviour and behaviour not in behaviours:
            behaviours.append(behaviour)
        failure = failure or read["fields"].get("Failure handling", "")
        credential = credential or read["fields"].get("Credential lifecycle", "")
        for sentence in read["extras"]:
            if sentence not in extras:
                extras.append(sentence)
        for gap in read["gaps"]:
            if gap not in gaps:
                gaps.append(gap)
    purpose = next((read["purpose"] for read in reads if read["purpose"] and read["purpose"] != group["name"]), "")
    return {
        "purpose": purpose or (_and_join(uses, language=language) if uses else group["name"]),
        "uses": uses,
        "use_refs": use_refs,
        "behaviours": behaviours,
        "failure": failure,
        "credential": credential,
        "extras": extras,
        "gaps": gaps,
    }


def _used_for(read: _GroupRead) -> str:
    """The uses of one system, each tagged with the ledger row it came from.

    A register line a reader cannot trace back to an interview answer is a claim, not evidence. The ids also make
    finding 14.6 legible: two rows describing the same use appear as two rows, not as a rendering glitch.
    """
    return "; ".join(f"{use} ({ref})" if ref else use for use, ref in zip(read["uses"], read["use_refs"], strict=True))


def _integration_block(group: _SystemGroup, *, language: Language = "en") -> str:
    """One system's subsection: the reference's fields, filled only from what the ledger says about it."""
    read = _group_read(group, language=language)
    purpose_label = _es_text(language, "integrations.purpose_label") or "Purpose"
    used_for_label = _es_text(language, "integrations.used_for_label") or "Used for"
    behaviour_label = _es_text(language, "integrations.behaviour_label") or "Behaviour"
    failure_label = _es_text(language, "integrations.failure_label") or "Failure handling"
    credential_label = _es_text(language, "integrations.credential_label") or "Credential lifecycle"
    also_recorded_label = _es_text(language, "integrations.also_recorded_label") or "Also recorded"
    lines = [f"- {purpose_label}: {_cell(read['purpose'])}"]
    if len(read["uses"]) > 1:
        lines.append(f"- {used_for_label}: {_cell(_used_for(read))}")
    for behaviour in read["behaviours"]:
        lines.append(f"- {behaviour_label}: {_cell(behaviour)}")
    for field, sentence in ((failure_label, read["failure"]), (credential_label, read["credential"])):
        if sentence:
            lines.append(f"- {field}: {_cell(sentence)}")
    for sentence in read["extras"]:
        lines.append(f"- {also_recorded_label}: {_cell(sentence)}")
    if read["gaps"]:
        gap_note = _es_text(
            language,
            "integrations.gap_note",
            system=group["name"],
            gaps=_and_join(read["gaps"], language=language),
        ) or (
            f"{TBD}: not confirmed for {group['name']} — {_and_join(read['gaps'], language=language)}. "
            "Each one changes the delivery plan."
        )
        lines += ["", f"_{gap_note}_"]
    return "\n".join(lines)


def _strongest_priority(items: list[LedgerItem], *, language: Language = "en") -> str:
    rank = {"must": 0, "should": 1, "could": 2, "wont": 3}
    values = [item.priority.value for item in items if item.priority]
    if not values:
        return TBD
    # design-pinned: add-spanish-support design.md L131 (MoSCoW display labels)
    labels = MOSCOW_LABELS["es"] if language == "es" else _MOSCOW_LABEL
    return labels.get(min(values, key=lambda value: rank.get(value, 9)), TBD)


def _integration_summary(groups: list[_SystemGroup], *, language: Language = "en") -> str:
    # design-pinned: add-spanish-support design.md L135 (§11 integration summary header)
    header = (
        "| Integración | Propósito | Comportamiento clave | Prioridad | Filas del registro |"
        if language == "es"
        else "| Integration | Purpose | Key Behaviour | Priority | Ledger rows |"
    )
    lines = [header, "|---|---|---|---|---|"]
    for group in groups:
        read = _group_read(group, language=language)
        behaviour = read["behaviours"][0] if read["behaviours"] else TBD
        refs = ", ".join(str(item.id) for item in group["items"] if item.id)
        lines.append(
            f"| {_cell(group['name'], None)} | {_cell(read['purpose'], None)} | {_cell(behaviour, None)} | "
            f"{_strongest_priority(group['items'], language=language)} | {_cell(refs, None) or TBD} |"
        )
    return "\n".join(lines)


def _name_words(phrase: str) -> set[str]:
    """The words of a system name, normalised for comparison."""
    return set(_name_key(phrase).split())


def _transport_only(words: set[str]) -> bool:
    """True when a name says only how something is reached, never what it is (`REST API`, `SFTP files`)."""
    return bool(words) and words & _GENERIC_TRANSPORT_WORDS == words


def _same_system(left: set[str], right: set[str]) -> bool:
    """Whether two word sets name one system: one contains the other, they share a two-word phrase, or one
    side names nothing but a transport the other side speaks.

    Sharing one loose word is not enough — "order api" and "order database" are two products — but the live run
    wrote "Broker policy system" and "Existing Policy System (REST)" for the same integration, and neither
    spelling contains the other. A row that only ever says "REST API" is the same kind of restatement: it names
    the door, not the room.
    """
    if left <= right or right <= left or len(left & right) >= 2:
        return True
    smaller, larger = (left, right) if len(left) <= len(right) else (right, left)
    return _transport_only(smaller) and bool(smaller & larger) and not _transport_only(larger)


def _system_for_heading(heading: str, groups: list[_SystemGroup]) -> _SystemGroup | None:
    """Which named system a drafted subsection belongs to ("Stripe notes" -> Stripe)."""
    words = " ".join(heading.lower().split())
    heading_words = _name_words(heading)
    for group in groups:
        name = _name_key(group["name"])
        if name == words or name in words or (len(words) > 3 and words in name):
            return group
    return next((group for group in groups if _same_system(_name_words(group["name"]), heading_words)), None)


def integration_subsections_filled(state: SessionState) -> list[str]:
    """What section 11 is missing: the summary when no system was named, or the systems themselves."""
    groups = _integration_systems(state)
    if not groups:
        return ["Integration Summary"]
    drafted = [heading for heading, text in _split_h3_blocks(state.sections.get("integrations", ""))[1] if text.strip()]
    return [group["name"] for group in groups if not any(_system_for_heading(h, [group]) for h in drafted)]


def _integration_dependencies(groups: list[_SystemGroup], *, language: Language = "en") -> str:
    """What the delivery plan is still waiting on, per system: the fields section 11 could not confirm.

    The live run wrote these facts inside each system's subsection and nowhere else, so a reader comparing two
    systems had to read every block to find the open dependencies. Here they are one list, next to the summary.
    """
    lines: list[str] = []
    for group in groups:
        read = _group_read(group, language=language)
        if not read["gaps"]:
            continue
        refs = ", ".join(str(item.id) for item in group["items"] if item.id)
        lines.append(f"- **{group['name']}** ({refs or TBD}): {_and_join(read['gaps'], language=language)}.")
    if not lines:
        return _es_text(language, "integrations.no_dependencies") or (
            "Every system listed above has its purpose, behaviour, failure handling and credential lifecycle "
            "confirmed — no integration dependency is outstanding."
        )
    return "\n".join(lines)


#: The two closing subsections of section 11. They are generated, so the writer's own copies of them are folded
#: into these rather than left as a second summary in the middle of the system list.
_INTEGRATION_SUMMARY_HEADING = "### Integration Summary"
_INTEGRATION_DEPENDENCIES_HEADING = "### Integration Dependencies"
_INTEGRATION_SUMMARY_HEADING_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.\)]?\s+)?(?:integration summary|resumen de integraciones)\s*$", re.I
)
_INTEGRATION_DEPENDENCIES_HEADING_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.\)]?\s+)?(?:integration dependencies|dependencias de integracion|dependencias de integración)\s*$",
    re.I,
)


def ensure_integration_subsections(body: str, state: SessionState, *, language: Language | None = None) -> str:
    """Give section 11 one subsection per named system, closed by the summary and the dependency list.

    The systems come from the same integration rows section 2.3 lists, so the two sections cannot disagree about
    what the product touches. Every row that names a system lands in that system's subsection, which carries the
    reference's fields; a field the interview never covered is written as a gap in those words rather than left
    out, and drafted prose is relocated under the right system rather than dropped.

    The summary and the dependency list come last. The live run appended the summary before relocating the
    writer's own blocks, so `### Integration Summary` sat at 11.3 with two integrations still after it and the
    reader could not tell whether the table was complete.
    """
    lang = _session_language(state, language)
    groups = _integration_systems(state)
    intro, blocks = _split_h3_blocks(body)
    out: list[str] = [intro, ""] if intro else []

    by_name: dict[str, str] = {}
    relocated: list[tuple[str, str]] = []
    drafted_dependencies: list[str] = []
    drafted_summary: list[str] = []
    for heading, text in blocks:
        if _INTEGRATION_SUMMARY_HEADING_RE.search(heading):
            # A second summary table would be a second truth, but its rows are kept: a system the writer
            # named here and the ledger never recorded has to stay visible.
            drafted_summary.append(text.strip())
        elif _INTEGRATION_DEPENDENCIES_HEADING_RE.search(heading):
            drafted_dependencies.append(text.strip())
        else:
            group = _system_for_heading(heading, groups)
            if group and text.strip():
                # The generated fields carry the structure; the writer's prose is kept below them.
                name = group["name"]
                by_name[name] = f"{by_name[name]}\n\n{text}" if name in by_name else text
            else:
                relocated.append((heading, text))  # written content is relocated, never dropped

    if not groups:
        for heading, text in relocated:
            out += ["", f"### {heading}", "", text]
        summary_heading = _es_text(lang, "integrations.summary_heading") or _INTEGRATION_SUMMARY_HEADING
        dependencies_heading = _es_text(lang, "integrations.dependencies_heading") or _INTEGRATION_DEPENDENCIES_HEADING
        no_system_note = _es_text(lang, "integrations.no_system_note") or (
            f"{TBD}: no external system was named during the interview — section 2.3 has nothing to list and this "
            "table has no rows. Name every system this product touches (APIs, payment rails, messengers, batch "
            "files, identity providers); each one changes the delivery plan."
        )
        no_system_named_note = _es_text(lang, "integrations.no_system_named_note") or (
            f"{TBD}: with no system named, no interface, credential or failure behaviour has been confirmed."
        )
        out += [
            "",
            summary_heading,
            "",
            f"_{no_system_note}_",
            "",
            dependencies_heading,
            "",
            f"_{no_system_named_note}_",
        ]
        return "\n".join(out).strip()

    for group in groups:
        generated = _integration_block(group, language=lang)
        drafted = by_name.get(group["name"], "")
        out += [f"### {group['name']}", "", f"{generated}\n\n{drafted}" if drafted else generated, ""]

    for heading, text in relocated:
        out += [f"### {heading}", "", text, ""]

    extra_blocks, extra_rows = _drafted_integration_notes(drafted_summary, groups, relocated, language=lang)
    for heading, text in extra_blocks:
        out += [f"### {heading}", "", text, ""]

    summary = _integration_summary(groups, language=lang)
    if extra_rows:
        summary += "\n" + "\n".join(extra_rows)
    summary_heading = _es_text(lang, "integrations.summary_heading") or _INTEGRATION_SUMMARY_HEADING
    dependencies_heading = _es_text(lang, "integrations.dependencies_heading") or _INTEGRATION_DEPENDENCIES_HEADING
    out += [summary_heading, "", summary, ""]
    out += [
        dependencies_heading,
        "",
        _merge_dependency_lines(_integration_dependencies(groups, language=lang), drafted_dependencies),
    ]
    return "\n".join(out).strip()


def _drafted_integration_notes(
    drafted_summary: list[str],
    groups: list[_SystemGroup],
    relocated: list[tuple[str, str]],
    *,
    language: Language | None = None,
) -> tuple[list[tuple[str, str]], list[str]]:
    """What a writer-drafted summary says about systems the ledger never recorded.

    Dropping the drafted table was the old behaviour and it silently deleted the live run's row about the
    email service. Here its systems are named in their own subsection with the fields the interview never
    covered written as gaps, and they get a row in the generated summary marked as untraced.
    """
    covered = {_name_key(group["name"]) for group in groups}
    covered |= {_name_key(heading) for heading, _text in relocated}
    blocks: list[tuple[str, str]] = []
    rows: list[str] = []
    for text in drafted_summary:
        _header, cells = _table_cells(text)
        for columns in cells:
            if not columns:
                continue
            name = columns[0].strip()
            if not name or _name_key(name) in covered:
                continue
            covered.add(_name_key(name))
            purpose = columns[1].strip() if len(columns) > 1 else ""
            behaviour = columns[2].strip() if len(columns) > 2 else ""
            priority = columns[3].strip() if len(columns) > 3 else TBD
            purpose_label = _es_text(language or "en", "integrations.purpose_label") or "Purpose"
            behaviour_label = _es_text(language or "en", "integrations.behaviour_label") or "Behaviour"
            lines = [f"- {purpose_label}: {_cell(purpose or name)}"]
            if behaviour:
                lines.append(f"- {behaviour_label}: {_cell(behaviour)}")
            lines.append("")
            draft_tbd = _es_text(language or "en", "integrations.draft_tbd") or (
                f"{TBD}: named only in this section's draft — no interview row records it, so what happens "
                "when it is unavailable and how its credentials are issued are unconfirmed."
            )
            lines.append(f"_{draft_tbd}_")
            blocks.append((name, "\n".join(lines)))
            no_ledger_row = _es_text(language or "en", "integrations.no_ledger_row") or (f"_{TBD}: no ledger row_")
            rows.append(
                f"| {_cell(name)} | {_cell(purpose or name, 70)} | {_cell(behaviour or TBD)} | "
                f"{_cell(priority)} | {no_ledger_row} |"
            )
    return blocks, rows


def _merge_dependency_lines(generated: str, drafted: list[str]) -> str:
    """The generated dependency lines first, then the writer's that are not already there.

    The live run's own `### Integration Dependencies` bullets said some of the same things the generated list
    says; keeping both copies would read as two open questions about one interface.
    """
    lines = [line for line in generated.splitlines() if line.strip()]
    seen = {" ".join(line.lower().split()) for line in lines}
    for block in drafted:
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped or " ".join(stripped.lower().split()) in seen:
                continue
            seen.add(" ".join(stripped.lower().split()))
            lines.append(stripped)
    return "\n".join(lines)


# --------------------------------------------------------------------------- linter


#: R3 detection: a markdown separator cell (`---`, `:---`, `---:`) anywhere it is not directly under a header.
_LINT_SEP_CELL_RE = re.compile(r"^:?-+:?$")
#: R3 detection: a placeholder cell — empty, a dash, or a placeholder token. design D5/L62 (C8): the single-word
#: Spanish ``Pendiente`` / ``Ninguno`` live ONLY here (full-cell check), never in the prose ``_TBD_RE`` scan, so a
#: sentence that merely contains "pendiente" (e.g. "pago pendiente") is not flagged as a placeholder.
_LINT_PLACEHOLDER_CELL_RE = re.compile(r"^(\s|-+|—|–|\?+|TBD|TODO|n/?a|na|none|Pendiente|Ninguno)$", re.IGNORECASE)


def _placeholder_table_defects(document: str) -> list[tuple[int, str]]:
    """R3(a): table rows that render as dashes — the recorded leg's P1 class.

    Two shapes: a separator row that is no longer directly under a header (it renders as a body row of
    dashes), and a body row whose cells are all placeholder text. This is scoped to what
    `malformed_markdown_table` and `table_headers_without_separator` miss: those judge the table's column
    arithmetic and its first separator; this one judges rows that are well-formed but assert nothing.
    """
    defects: list[tuple[int, str]] = []
    lines = document.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith("|"):
            index += 1
            continue
        run = []
        while index < len(lines) and lines[index].lstrip().startswith("|"):
            run.append(index)
            index += 1
        for position, line_no in enumerate(run):
            raw = lines[line_no].strip()
            cells = [cell.strip() for cell in raw.strip("|").split("|")]
            non_empty = [cell for cell in cells if cell]
            is_separator = bool(non_empty) and all(_LINT_SEP_CELL_RE.fullmatch(cell) for cell in non_empty)
            if is_separator:
                # Legal only directly under the header (or first, for a headerless table): the recorded leg
                # shipped a duplicate separator as its first body row — a row of dashes that reads as content.
                if position > 1:
                    defects.append((line_no + 1, f"separator row renders as a body row of dashes ({raw!r})"))
                continue
            if position == 0:
                continue  # the header
            is_placeholder_row = bool(cells) and all(
                cell == "" or _LINT_PLACEHOLDER_CELL_RE.fullmatch(cell) for cell in cells
            )
            if is_placeholder_row:
                defects.append((line_no + 1, f"body row is all placeholder text ({raw!r})"))
    return defects


def _kpi_trace_defects(document: str) -> list[tuple[int, str]]:
    """R3(b): register rows with an empty or bare-TBD Traces-to cell — the recorded leg's P3 class.

    After R2 an unresolved cell reads `TBD — see evidence: …`, which is honest and passes; only a genuinely
    empty cell or a bare `TBD` is a defect. One finding per affected row.
    """
    defects: list[tuple[int, str]] = []
    lines = document.splitlines()
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            continue
        header = [cell.strip() for cell in line.strip().strip("|").split("|")]
        # design D6/L175: the es KPI header pins the trace column to "Traza a" (_KPI_COLUMNS_ES), so the gate
        # accepts both the English and the Spanish stem; header[0] stays the canonical ASCII "ID" in both.
        if len(header) < 3 or header[0].upper() != "ID" or not header[-1].lower().startswith(("traces", "traza")):
            continue
        for row_index in range(index + 2, len(lines)):
            if not lines[row_index].lstrip().startswith("|"):
                break
            row = [cell.strip() for cell in lines[row_index].strip().strip("|").split("|")]
            if len(row) < len(header):
                continue
            trace = row[-1]
            if not trace or trace.upper() == "TBD":
                defects.append((row_index + 1, f"row {row[0] or '(no id)'} has an empty Traces-to cell"))
        break  # the KPI table is one; the first matching header is it
    return defects


@dataclass
class LintFinding:
    code: str
    message: str
    severity: Literal["blocker", "warning"] = "warning"
    kind: Literal["internal", "user"] = "internal"
    section_id: str = ""
    #: Stakeholder-facing wording for user-kind findings. Without it, a diagnostic such as
    #  "only 1 functional requirement captured" would be shown to a human as if it were a question.
    question_for_user: str = ""

    def __post_init__(self) -> None:
        """Fill in the section a finding belongs to when its author did not name one.

        Three of the ~30 findings in `lint_spec` know their section by id; the rest are wording-only ("section
        11 cannot name the external systems", "Glossary defines fewer than 5 terms"). The review step can only
        re-draft a section it can name, so an empty `section_id` is a blocker that gets reported and never fixed
        — the round spends its budget re-critiquing the same document. The prose mapper used by the open-question
        register is the same table, so the linter, the register and the remediation pass agree.
        """
        if not self.section_id:
            self.section_id = section_for_gap_text(f"{self.code} {self.message}")

    def line(self) -> str:
        return f"[{self.severity}/{self.kind}] {self.code}: {self.message}"


NFR_TOPICS = {
    # "Performance and Capacity" is the heading, so capacity and scalability wording belongs to that
    # subsection; the live run's `Broker user population capacity` row matched no topic at all and reached
    # neither §4 nor any other section.
    "performance": (
        "performance",
        "latency",
        "throughput",
        "response time",
        "speed",
        "scal",
        "capacity",
        "concurrent",
        "volume",
    ),
    # Audit trails, session lifetime and retention are security-and-compliance controls, and the interview
    # recorded them in those words ("session inactivity timeout", "claim state change audit log").
    "security": (
        "security",
        "authentication",
        "authorisation",
        "authorization",
        "encryption",
        "rbac",
        "gdpr",
        "audit",
        "logging",
        "retention",
        "session",
        "timeout",
        "inactivity",
    ),
    "availability": ("availability", "uptime", "sla", "recovery", "backup", "rto", "rpo", "resilience"),
    "scalability": ("scal", "capacity", "concurrent", "volume"),
    # The two quality attributes the reference deliverable treats as first-class subsections. Without them the
    # document quietly drops the usability and lifecycle commitments a delivery team tests against.
    "usability": ("usability", "accessible", "accessibility", "wcag", "usab"),
    "maintainability": (
        "maintainab",
        "supportab",
        "testab",
        "extensib",
        "modular",
        "observab",
        "lifecycle",
        "deployment",
        "ci/cd",
    ),
}

# Section 4's subsection spine, in document order, each keyed to the NFR topic that fills it.
NFR_SUBSECTIONS: tuple[tuple[str, str], ...] = (
    ("Availability and Reliability", "availability"),
    ("Security and Compliance", "security"),
    ("Performance and Capacity", "performance"),
    ("Usability", "usability"),
    ("Maintainability and Integration Lifecycle", "maintainability"),
)

# design-pinned: add-spanish-support design.md L128 (§4 NFR subsection names, es)
NFR_SUBSECTIONS_ES: tuple[tuple[str, str], ...] = (
    ("Disponibilidad y Fiabilidad", "availability"),
    ("Seguridad y Cumplimiento", "security"),
    ("Rendimiento y Capacidad", "performance"),
    ("Usabilidad", "usability"),
    ("Mantenibilidad y Ciclo de Vida de Integración", "maintainability"),
)

#: Needles that must match as whole words. Plain substring search made "sla" fire on "island" and "slate".
_WHOLE_WORD_NEEDLES = frozenset({"sla", "rto", "rpo", "rbac", "gdpr"})


def _mentions(text: str, needle: str) -> bool:
    if needle in _WHOLE_WORD_NEEDLES:
        return re.search(rf"\b{re.escape(needle)}\b", text) is not None
    return needle in text


def nfr_topics_mentioned(text: str, *, language: Language = "en") -> set[str]:
    """Quality-attribute topics named in ``text`` (lower-cased by the caller or here).

    design D5/D6: for an es session the six fallback topic groups judge the ledger with their Spanish evidence
    needles (``NFR_TOPICS_ES``), accent-folded at match time. The topic keys stay English identifiers in both
    locales, so callers compare against the same set; only the evidence wording differs.
    """
    if language == "es":
        lowered = fold_accents(text.lower())
        return {
            topic
            for topic, needles in NFR_TOPICS_ES.items()
            if any(_mentions(lowered, fold_accents(n)) for n in needles)
        }
    lowered = text.lower()
    return {topic for topic, needles in NFR_TOPICS.items() if any(_mentions(lowered, n) for n in needles)}


#: A placeholder written as `_TBD: …_` still reads as a word-adjacent token to `\\bTBD\\b`, so counting the
#: honest gaps needs boundaries that only exclude letters and digits. design D5/L62 (C8): the unambiguous
#: placeholder set spans both locales — the language-neutral tokens plus the multi-word Spanish phrases. The
#: single-word ``Pendiente`` / ``Ninguno`` stay in ``_LINT_PLACEHOLDER_CELL_RE`` only (full-cell), so prose that
#: merely contains "pendiente" (e.g. "pago pendiente") is not flagged. ``[por definir]`` is covered by
#: ``por definir`` (the bracketed form is the same placeholder written with brackets).
_TBD_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:TBD|TBC|TODO|N/A|por definir|por confirmar|pendiente de definir)(?![A-Za-z0-9])",
    re.I,
)

#: Uncovered-topic count at which both the linter and the gap detector report a missing quality attribute group.
NFR_UNCOVERED_THRESHOLD = 3

#: Sections the writer is asked to fill; the static ones are generated, so a placeholder found there is
#: the assembler reporting a gap in its own words (`_TBD: no risks have been recorded — …_`), which is a
#: deliberate report and not the defect the reference document forbids.
_DRAFTED_SECTION_IDS = frozenset(sp.id for sp in SPEC_TEMPLATE if sp.kind != "static")


#: A placeholder written as `_TBD: …_` still reads as a word-adjacent token to `\\bTBD\\b`, so counting the
#: honest gaps needs boundaries that only exclude letters and digits.
def drafted_tbd_gaps(state: SessionState) -> list[tuple[str, str]]:
    """Placeholder tokens the *writer* left in prose, as (section id, line).

    The prompt already forbids this (``section.md.j2``: never write placeholder text), and a live arm ignored
    it: a mandated `TBD —` prose style put the token in 152 places, of which the reviewer could act on none,
    because an inline placeholder names neither the missing value nor the section that could supply it. The
    assembler's own gap notes are excluded on purpose — they are the report of a gap, they are counted
    separately as `tbd_placeholders`, and blanking them would hide information the sponsor needs. What this
    returns is the actionable class: a drafted section that must be re-drafted without the placeholder.
    """
    gaps: list[tuple[str, str]] = []
    for section_id in _DRAFTED_SECTION_IDS:
        body = state.sections.get(section_id) or ""
        for line in body.splitlines():
            if line.lstrip().startswith("|"):
                # A cell placeholder is a structural gap the checkers report on (`metric_row_gaps` reads it).
                continue
            hit = _TBD_RE.search(line)
            if hit:
                gaps.append((section_id, " ".join(line.split())[:120]))
    return gaps


#: What a metrics row must state before it can be chased at sign-off. The reference deliverable carries these as
#: columns in section 10; a row that leaves one as TBD records an intention, not a measure.
_METRIC_ROW_FIELDS = ("baseline", "target", "owner", "cadence")

#: The three numbered registers the coverage floors count rows in.
COVERAGE_LABELS = {
    "functional": "functional requirements",
    "non_functional": "non-functional requirements",
    "metrics": "reporting (KPI) requirements",
}
COVERAGE_SECTIONS = {
    "functional": "functional_requirements",
    "non_functional": "non_functional_requirements",
    "metrics": "kpis",
}


class CoverageFloors(Protocol):
    """The `coverage:` section of config.yaml, read structurally — `spec.py` does not import `config.py`."""

    min_functional: int
    min_non_functional: int
    min_metrics: int
    min_nfr_categories: int
    enforce_targets: bool


def coverage_counts(state: SessionState) -> dict[str, int]:
    """Rows per numbered register. Counted from the ledger, never from rendered table rows."""
    requirements = state.requirements()

    def _of(category: str) -> int:
        return sum(1 for r in requirements if r.category and r.category.value == category)

    return {"functional": _of("functional"), "non_functional": _of("non_functional"), "metrics": _of("reporting")}


def coverage_shortfalls(state: SessionState, *, coverage: CoverageFloors | None) -> dict[str, tuple[int, int]]:
    """kind → (captured, floor) for every coverage floor the register misses.

    A floor of 0 switches that kind off, which is the revert path `design.md` decision 5 records; `coverage=None`
    means the caller has no opinion to report.
    """
    if coverage is None:
        return {}
    floors = {
        "functional": int(coverage.min_functional),
        "non_functional": int(coverage.min_non_functional),
        "metrics": int(coverage.min_metrics),
    }
    counts = coverage_counts(state)
    return {kind: (counts[kind], floor) for kind, floor in floors.items() if floor > 0 and counts[kind] < floor}


#: Curated evidence phrases per corpus category (corpus/nfr_category_needles.yaml). A census that
#: credits a category ONLY when its title phrase appears calls a ledger full of "GDPR", "7-year
#: retention" and "audit log" constraints "Legal & Regulatory ... untouched" - measured on
#: ba-20261204-060703-4bb476: 12 of 19 categories phrase-blind (QA-OBS-2, openspec task 4.1).
#: Read once per process; a missing or broken file falls back to title+NFR_TOPICS matching, the
#: pre-needle behaviour, rather than reporting zero evidence. The path is a module constant so
#: the fallback branch is testable by pointing it elsewhere.
NEEDLE_FILE = Path(__file__).resolve().parents[2] / "corpus" / "nfr_category_needles.yaml"


@lru_cache(maxsize=1)
def _curated_category_needles() -> dict[str, tuple[str, ...]]:
    path = NEEDLE_FILE
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    raw = data.get("needles") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {
        str(title): tuple(str(needle) for needle in needles)
        for title, needles in raw.items()
        if isinstance(needles, (list, tuple))
    }


def nfr_category_census(
    state: SessionState,
    *,
    checklist: Sequence[str] | None = None,
    needles: Mapping[str, Sequence[str]] | None = None,
    language: Language | None = None,
) -> tuple[list[str], list[str]]:
    """(touched, untouched) quality-attribute categories, judged against the ledger text.

    `checklist` is the numbered category list task 4.3 generates from the pinned NFR catalogue. While that file does
    not exist the universe is `NFR_TOPICS` — the topic groups the linter has used since phase 1 — and the stand-in is
    stated where the count is reported, so it never reads as the catalogue itself. A checklist category counts as
    touched when its own name appears in the ledger OR any of its evidence needles match: `needles` (default: the
    curated file, joined over the `NFR_TOPICS` groups) makes coverage judgment see evidence, not just the title.
    """
    lang = _session_language(state, language)
    text = " ".join(
        f"{item.title} {item.body} {item.impact}" for item in state.ledger if item.kind != "open_question"
    ).lower()
    # Open-question rows are excluded on purpose: recording "availability, performance, scalability are untouched"
    # in the open-questions register would otherwise make the next census read those categories as touched.
    # design D6: an es session judges the ledger with the Spanish evidence catalog (NFR_NEEDLES_ES per category,
    # NFR_TOPICS_ES for the fallback groups), accent-folded at match time. The English path is byte-identical:
    # `es_needles`/`topics` fall back to the English tables and fold_accents is a no-op on ASCII.
    measure = fold_accents(text) if lang == "es" else text
    if checklist:
        universe = [str(category) for category in checklist]
        if needles is None:
            needles = _curated_category_needles()
        es_needles = NFR_NEEDLES_ES if lang == "es" else {}
        topics = NFR_TOPICS_ES if lang == "es" else NFR_TOPICS
        touched = [
            category
            for category in universe
            if _mentions(measure, category.lower())
            or any(
                _mentions(measure, fold_accents(needle))
                for needle in (es_needles.get(category) or needles.get(category, ()))
            )
            or (category in topics and any(_mentions(measure, fold_accents(needle)) for needle in topics[category]))
        ]
    else:
        universe = sorted(NFR_TOPICS)
        touched = sorted(nfr_topics_mentioned(text, language=lang))
    return touched, [category for category in universe if category not in touched]


def metric_row_gaps(document: str) -> list[tuple[str, list[str]]]:
    """(row label, missing fields) for every section-10 metrics row that leaves a required column empty or TBD.

    This reads the table the reader gets rather than the ledger behind it on purpose: a drafted row that did state a
    baseline is credited, and a register row the assembler could not fill is reported.
    """
    section10 = re.search(r"^## 10\..*?(?=^## |\Z)", document, re.M | re.S)
    if not section10:
        return []
    gaps: list[tuple[str, list[str]]] = []
    for header, rows in _all_table_cells(section10.group(0)):
        columns = {
            field: index
            for field in _METRIC_ROW_FIELDS
            for index, cell in enumerate(header)
            if _mentions(cell.lower(), field)
        }
        if len(columns) < 2:
            continue  # not a metrics table
        for cells in rows:
            missing = [
                field
                for field, index in sorted(columns.items(), key=lambda item: item[1])
                if index >= len(cells) or not (cells[index] or "").strip() or cells[index].strip() == TBD
            ]
            if not missing:
                continue
            row_id = next((token for token in re.findall(r"\b[A-Z]{2,5}-\d+\b", " ".join(cells))), "")
            label = row_id or next(
                (cell.strip() for cell in cells if cell.strip() and cell.strip() != TBD), "an unnamed metric"
            )
            gaps.append((label, missing))
    return gaps


def coverage_gap_lines(
    state: SessionState,
    *,
    coverage: CoverageFloors | None,
    nfr_categories: Sequence[str] | None = None,
    language: Language | None = None,
) -> list[str]:
    """The coverage floors phrased as things to ask the stakeholder about (task 3.3).

    Same numbers as the linter's findings, deliberately: `deterministic_gaps` and `lint_spec` have disagreed about
    what counts as enough before, and the interview then stopped asking about a shortfall the review still reported.

    design D1/L136: sentences and labels come from the language registries (``GAP_REGISTRY`` /
    ``COVERAGE_LABELS_LOCALE`` / ``NO_CATEGORY_LEFT``), so an es session phrases the shortfall in the pinned
    Spanish wording; the English entries mirror ``COVERAGE_LABELS`` and the module sentences byte-for-byte.
    """
    lang = _session_language(state, language)
    registry = GAP_REGISTRY[lang]
    labels = COVERAGE_LABELS_LOCALE[lang]
    lines = [
        registry["full_shortfall"].template.format(have=have, label=labels[kind], floor=floor)
        for kind, (have, floor) in sorted(coverage_shortfalls(state, coverage=coverage).items())
    ]
    if coverage is not None and int(coverage.min_nfr_categories) > 0:
        touched, untouched = nfr_category_census(state, checklist=nfr_categories, language=lang)
        if len(touched) < int(coverage.min_nfr_categories):
            named = ", ".join(untouched) or NO_CATEGORY_LEFT[lang]
            lines.append(
                registry["category_census"].template.format(
                    names=named, floor=int(coverage.min_nfr_categories), have=len(touched)
                )
            )
    return lines


def _narrative_of_document(doc: str) -> str:
    """The assembled document minus the static registers, for traceability.

    Section bodies are fetched through `resolved_section_body` only *before* assembly; the assembler then adds the
    ledger-generated tables inside narrative sections (`10.2`, `10.3`, section 3's capability tables). Those
    subsections are part of the document, so they count as coverage here. The static sections — title page, process
    flow, user-story tables, acceptance summary, open questions, Appendix A — stay out, because they list ids as
    their whole purpose and would make the check vacuous.
    """
    static_titles = {section.title for section in SPEC_TEMPLATE if section.kind == "static"}
    kept: list[str] = []
    for block in re.split(r"(?m)^(?=## )", doc):
        title = block.split("\n", 1)[0].strip().lstrip("#").strip()
        if title not in static_titles:
            kept.append(block)
    return "\n".join(kept)


#: The near-duplicate basis lives in one place so the finding can name it and a test can pin it. Overlap is measured
#: against the SHORTER row's content words, because a restatement buried inside a longer sentence is the usual shape;
#: stop words and domain words (`system`, `portal`, `claim`) are dropped, since they are shared by nearly every row in
#: this corpus and would match everything. Both rows need 8 content words so a short title cannot pair with the world.
#: ``.split()`` is load-bearing: without it the triple-quoted text becomes a frozenset of single CHARACTERS, the
#: membership test never fires, and every word survives — the stoplist would be a silent no-op (design D5 / C8).
_NEAR_DUPLICATE_OVERLAP = 0.8
_NEAR_DUPLICATE_MIN_WORDS = 8
_WORD_STOP = frozenset(
    """
    the and for are but not you all any with that this from they their its our have has was were been will shall
    should must can when what which who how after before under into over than then them each other same such only
    also may does did via per use used using system systems portal portals claim claims policy user users data
    """.split()  # noqa: SIM905 — the stoplist stays a readable prose block; the list-literal form would be one 60-word line
)


def _content_words(text: str) -> set[str]:
    return {
        word for word in re.findall(r"[a-z0-9]+", (text or "").casefold()) if len(word) > 2 and word not in _WORD_STOP
    }


def near_duplicate_rows(rows: Sequence[LedgerItem]) -> list[tuple[str, str, float]]:
    """Register pairs that state one commitment twice, strongest first."""
    prepared = [
        (item.id, _content_words(f"{item.title or ''} {item.body or ''}"))
        for item in rows
        if item.id and item.kind == "requirement"
    ]
    prepared = [pair for pair in prepared if len(pair[1]) >= _NEAR_DUPLICATE_MIN_WORDS]
    scored: list[tuple[str, str, float]] = []
    for index, (first_id, first_words) in enumerate(prepared):
        for second_id, second_words in prepared[index + 1 :]:
            overlap = len(first_words & second_words) / min(len(first_words), len(second_words))
            if overlap >= _NEAR_DUPLICATE_OVERLAP:
                scored.append((first_id, second_id, overlap))
    return sorted(scored, key=lambda entry: -entry[2])


#: IC3+D6 (fix-es-spec-coverage-gaps task 2.4): the sections whose H3 spine the assembler owns.
#: A drafted heading that matches no fold needle is relocated beside the canonical set — never
#: dropped — and before this check it also never reported: an English-looking leftover
#: ("### Exclusions", the IC3 shape) or an es synonym standing in for a canonical title
#: ("### Alcance", "### Exclusiones", "### Indicadores", "### Métricas" — the D6 set) shipped
#: silently beside the Spanish spine. The linter flags them; the document keeps every word.
_ES_LEFTOVER_SECTIONS: tuple[tuple[int, str], ...] = (
    (2, "scope"),
    (4, "non_functional_requirements"),
    (6, "assumptions_constraints"),
    (10, "kpis"),
    (11, "integrations"),
)
#: D6's es synonyms: exact folded cores only, never substring matches, so the canonical
#: "Dentro del Alcance" never trips on "alcance".
_ES_SYNONYM_LEFTOVER_CORES = frozenset({"alcance", "exclusiones", "indicadores", "metricas"})
#: The English spine vocabulary a leftover heading is flagged on. Deliberately narrow: system
#: names ("### Core banking API") and content headings stay unflagged — the finding is about a
#: section SPINE shipping in the wrong language, not about English words anywhere. (`personas?`
#: was dropped 2026-12-16: Spanish «Persona(s)» is a legitimate heading component — the es
#: canonical persona heading is «### <Rol> — Persona» — the token false-positived on es docs.)
_ENGLISH_LEFTOVER_RE = re.compile(
    r"(?i)\b(out of scope|in scope|won't have|wont have|exclusions?|requirements|assumptions|constraints|"
    r"dependencies|risks|mitigations|objectives|platforms?|systems|cadence|dashboards?|glossary|terms|"
    r"acceptance criteria|criteria|stories|narrative|summary|scope|boundary|"
    r"integrations?|reporting|use cases|user stor)\b"
)


def _es_leftover_heading_findings(doc: str) -> list[LintFinding]:
    """Flag es documents' leftover spine headings, one finding per section (IC3+D6).

    Reads the assembled document — the leftovers ship numbered there — and strips the ordinal
    prefix the way the census does, so "### 2.6 Exclusions" and "### Exclusions" are one core.
    Flagged, never dropped: the document keeps every relocated heading and its content.
    """
    by_number: dict[int, list[str]] = {}
    for chunk in re.split(r"(?m)^(?=## )", doc):
        match = re.match(r"## (\d+)\. ", chunk)
        if not match:
            continue
        number = int(match.group(1))
        for heading in re.findall(r"(?m)^### ([^\n]+)$", chunk):
            core = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", heading).strip()
            if not core:
                continue
            if fold_accents(core.casefold()) in _ES_SYNONYM_LEFTOVER_CORES or _ENGLISH_LEFTOVER_RE.search(core):
                by_number.setdefault(number, []).append(core)
    findings: list[LintFinding] = []
    for number, section_id in _ES_LEFTOVER_SECTIONS:
        cores = by_number.get(number)
        if not cores:
            continue
        quoted = ", ".join(f'"{core}"' for core in cores)
        findings.append(
            LintFinding(
                "es_leftover_heading",
                f"Section {number} ships leftover headings in the es document: {quoted} — the canonical "
                "spine is Spanish; a drafted heading that matched no fold needle was relocated beside "
                "it, never dropped.",
                "warning",
                "user",
                section_id=section_id,
                question_for_user=(
                    f"La sección {number} contiene encabezados que no pertenecen al conjunto canónico en "
                    f"español: {quoted} — confirme si son contenido intencional o renómbrelos al conjunto "
                    "canónico de la sección."
                ),
            )
        )
    return findings


def lint_spec(
    state: SessionState,
    *,
    min_functional_requirements: int = 5,
    document: str = "",
    coverage: CoverageFloors | None = None,
    nfr_categories: Sequence[str] | None = None,
    language: Language | None = None,
) -> list[LintFinding]:
    """Judge a session. `document` names the text to measure; empty means the session's shipped document.

    `coverage` is the `coverage:` config section: without it the hard floors are judged and the targets are not, so
    a caller that has the section must pass it — the shortfall findings and the interview's gap questions then agree.
    `nfr_categories` is the category checklist (`corpus/nfr_categories.yaml`, task 4.3); empty means the
    `NFR_TOPICS` stand-in and the finding says so.

    Passing a freshly assembled document matters during review: the review round appends ledger rows of its own,
    while `state.spec_markdown` was assembled in the draft phase, so measuring the stored text reports rows the
    current ledger already places.
    """
    # design D5/P2: the stakeholder-facing question wording follows the session language; the internal
    # ``finding.message`` stays canonical English in every locale (resolution P2, design L175).
    lang = _session_language(state, language)
    findings: list[LintFinding] = []

    for section in SPEC_TEMPLATE:
        if not section.required:
            continue
        body = resolved_section_body(state, section.id)
        if not body:
            findings.append(
                LintFinding(
                    "missing_section", f"Section '{section.title}' is missing.", "blocker", "internal", section.id
                )
            )
        elif len(body) < section.min_chars:
            findings.append(
                LintFinding(
                    "thin_section",
                    f"Section '{section.title}' has only {len(body)} characters (expected ≥{section.min_chars}).",
                    "warning" if len(body) > section.min_chars // 2 else "blocker",
                    "internal",
                    section.id,
                )
            )

    requirements = state.requirements()
    functional = [r for r in requirements if (r.category and r.category.value == "functional")]

    min_fr = max(1, int(min_functional_requirements))
    if len(functional) < int(min_fr):
        findings.append(
            LintFinding(
                "too_few_requirements",
                f"Only {len(functional)} functional requirements captured (expected ≥{int(min_fr)}).",
                "blocker",
                "user",
                question_for_user="Which main capabilities must the system provide? Please list the things users "
                "actually need to do, one per line — I will turn them into requirements.",
            )
        )

    doc = document or state.spec_markdown or assemble_spec(state)

    if lang == "es":
        findings += _es_leftover_heading_findings(doc)

    # Traceability is checked against the *narrative* sections of the assembled document.
    # id by construction, so including it would make this check vacuous — what matters is whether the document a
    # reader gets actually uses them. Measuring the pre-assembly section bodies instead made the check cry wolf on
    # the live run: it named eleven uncited rows, and all eleven were printed with their ids in `10.2 Reporting
    # Cadence` and `10.3 Dashboard Requirements`, which the assembler adds while assembling.
    narrative = _narrative_of_document(doc)
    missing_ids = [r.id for r in requirements if r.id not in narrative]
    if missing_ids:
        findings.append(
            LintFinding(
                "untraceable_requirements",
                f"Requirements not referenced in the document body: {', '.join(missing_ids[:12])}.",
                "warning",
                "internal",
            )
        )

    # R3 (docs/designs/2026-11-30-post-leg-defect-fixes.md): the two defect classes the recorded leg shipped
    # under a green lint. Both are `blocker` — they hold the final gate until resolved or explicitly
    # acknowledged, which is what makes them a gate and not a warning list (review finding M6).
    for line_no, description in _placeholder_table_defects(doc):
        findings.append(
            LintFinding(
                "placeholder_table_row",
                f"Table defect at line {line_no}: {description}.",
                "blocker",
                "internal",
            )
        )
    for line_no, description in _kpi_trace_defects(doc):
        findings.append(
            LintFinding(
                "kpi_trace_missing",
                f"KPI table defect at line {line_no}: {description}.",
                "blocker",
                "internal",
            )
        )

    must_without_acceptance = [
        r.id for r in requirements if (r.priority and r.priority.value == "must") and not r.acceptance
    ]
    if must_without_acceptance:
        findings.append(
            LintFinding(
                "missing_acceptance_criteria",
                f"'must' requirements without acceptance criteria: {', '.join(must_without_acceptance[:12])}.",
                "warning",
                "internal",
            )
        )

    unfilled_roles = role_personas_filled(state)
    if unfilled_roles:
        findings.append(
            LintFinding(
                "role_personas",
                "Section 5 was rebuilt on the approved roles; these had no drafted persona and were filled from "
                "the ledger: " + ", ".join(unfilled_roles) + ".",
                "warning",
                "internal",
            )
        )

    unfilled_scope = scope_subsections_filled(state)
    if unfilled_scope:
        findings.append(
            LintFinding(
                "scope_subsections",
                "Section 2 was rebuilt on its standard subsections; these had no drafted content and were filled "
                "from the approved summary: " + ", ".join(unfilled_scope) + ".",
                "warning",
                "internal",
            )
        )

    unfilled_kpis = kpi_subsections_filled(state)
    if unfilled_kpis:
        findings.append(
            LintFinding(
                "kpi_subsections",
                "Section 10 was rebuilt on its standard subsections; these had no drafted content and were filled "
                "from the reporting rows: " + ", ".join(unfilled_kpis) + ".",
                "warning",
                "internal",
            )
        )

    missing_systems = integration_subsections_filled(state)
    if missing_systems:
        findings.append(
            LintFinding(
                "integration_subsections",
                "Section 11 was rebuilt on the systems the ledger names; these had no drafted content and were "
                "filled from the integration rows: " + ", ".join(missing_systems) + ".",
                "warning",
                "internal",
            )
        )

    # A register the reader cannot parse is a register that was never written: the live run's section 4 drafted
    # tables without their `|---|` row, so the pipes reached the PDF as text (pdf_qa `markdown_leaks`).
    malformed_tables = table_headers_without_separator(doc)
    if malformed_tables:
        findings.append(
            LintFinding(
                "malformed_markdown_table",
                "Table header written without a separator row, which renders as text instead of a table: "
                + "; ".join(malformed_tables[:4])
                + ("" if len(malformed_tables) <= 4 else f" (+{len(malformed_tables) - 4} more)."),
                "warning",
                "internal",
            )
        )

    # The mirror defect: the separator row arrives but the header never did
    # (ba-20261204-181552-1ee5a4 section 4). The renderers now draw these headerless, so the finding
    # exists for the writer's omission itself - the register's columns would otherwise be nameless.
    headerless = separator_first_tables(doc)
    if headerless:
        findings.append(
            LintFinding(
                "table_without_header",
                "Table written without a header row (rendered headerless): "
                + "; ".join(headerless[:4])
                + ("" if len(headerless) <= 4 else f" (+{len(headerless) - 4} more)."),
                "warning",
                "internal",
            )
        )
    # A header row that starts with a register id ate a data row as the header, losing that row's
    # text from this table (section 4.1 shipped `| NFR-020 | Target | Traces to |`).
    eaten_headers = register_id_header_rows(doc)
    if eaten_headers:
        findings.append(
            LintFinding(
                "register_id_header_row",
                "Table header starts with a register id - a data row was consumed as the header and "
                "its text is missing from this table: " + "; ".join(eaten_headers[:4]),
                "warning",
                "internal",
            )
        )

    drafted_titles = re.findall(r"(?m)^###\s+(.+?)\s*$", state.sections.get("non_functional_requirements", ""))
    unfilled = [
        title
        for title, topic in NFR_SUBSECTIONS
        if not any(topic in nfr_topics_mentioned(drafted, language=lang) for drafted in drafted_titles)
    ]
    if unfilled:
        findings.append(
            LintFinding(
                "nfr_subsections",
                "Section 4 was rebuilt on its standard subsections; these had no drafted content and were filled "
                "from the ledger: " + ", ".join(unfilled) + ".",
                "warning",
                "internal",
            )
        )

    #: The swimlane table names a lane per step only if the diagram does; an ownerless step is a gap in the flow.
    unattributed = swimlane_unattributed_steps(state)
    if unattributed:
        findings.append(
            LintFinding(
                "swimlane_actors",
                f"{unattributed} step(s) in the process diagram do not name who performs them, so the swimlane "
                "summary has no lane for them.",
                "warning",
                "internal",
                "process_flow",
            )
        )

    #: The ledger-link claim is only as good as its verification: when the model emitted links and few of them
    #: verify against the shipped code and the register, that is a signal about the emission itself. It is never
    #: a blocker — the table is still honest about what it knows — and legacy legs with no links are silent.
    link_stats = _step_link_verdicts(state)
    emitted = link_stats["verified"] + link_stats["unverified"]
    if emitted and link_stats["verified"] < emitted / 2:
        findings.append(
            LintFinding(
                "swimlane_link_coverage",
                f"Only {link_stats['verified']} of {emitted} diagram step link(s) verify against the shipped "
                "code and the register — the register cannot back most of the lanes, so the swimlane is "
                "inference again.",
                "warning",
                "user",
                "process_flow",
            )
        )

    # Coverage is judged on what the evidence actually says (the ledger), not on the assembled document: the
    # section-4 subsection headings we generate ourselves would otherwise read as coverage of every topic.
    ledger_text = " ".join(f"{item.body} {item.title}" for item in state.ledger)
    covered_topics = nfr_topics_mentioned(ledger_text, language=lang)
    uncovered = sorted(set(NFR_TOPICS) - covered_topics)
    if len(uncovered) >= NFR_UNCOVERED_THRESHOLD:
        findings.append(
            LintFinding(
                "nfr_coverage", f"Non-functional targets not addressed for: {', '.join(uncovered)}.", "warning", "user"
            )
        )

    #: Section 10 and section 11 are only as good as the ledger rows behind them: metrics come from
    #: REPORTING requirements, external systems from INTEGRATION ones.
    captured_categories = {r.category.value for r in requirements if r.category}
    if "reporting" not in captured_categories:
        findings.append(
            LintFinding(
                "no_success_metrics",
                "No reporting/success-metric requirement (KPI-) was captured, so section 10 has no measurable "
                "target to list.",
                "warning",
                "user",
                "kpis",
            )
        )

    #: A metric the section-10 draft asserted but no interview answer captured is kept in the table without an
    #: identifier (inventing one read as a commitment and consumed register numbers). The linter still has to say
    #: which rows are placeholders, so it reads the marker the generator writes.
    register_ids = {item.id for item in requirements if item.category and item.category.value == "reporting"}
    section10 = re.search(r"^## 10\..*?(?=^## |\Z)", doc, re.M | re.S)
    section10_text = section10.group(0) if section10 else ""
    placeholder = sorted({found for found in re.findall(r"\bKPI-\d+\b", section10_text) if found not in register_ids})
    drafted_only = sorted(
        {
            (match.group(1) or "").strip()
            for match in re.finditer(r"\|\s*\(drafted only\)\s*\|\s*([^|\n]{1,120})\|", section10_text)
        }
    )
    if placeholder or drafted_only:
        named = ", ".join(filter(None, [", ".join(drafted_only), *placeholder]))
        findings.append(
            LintFinding(
                "kpi_rows_uncaptured",
                f"Section 10 lists {named} with no interview-captured reporting requirement behind "
                "them — the metric came from the draft and must be confirmed before sign-off.",
                "warning",
                "user",
                "kpis",
            )
        )

    #: A metrics table with no ID column is a second, untraceable register: the assembler folds drafted tables
    #: into 10.1 and gives every row a metric id, so one that survives elsewhere in the section was filed under
    #: a heading that did not read as metrics and nobody can chase a row that has no name.
    if section10:
        for table_header, table_rows in _all_table_cells(section10.group(0)):
            shaped = any(re.search(r"(?i)\bmetric", cell) for cell in table_header)
            identified = any(re.search(r"(?i)^\s*id\b", cell) for cell in table_header)
            if shaped and not identified and table_rows:
                findings.append(
                    LintFinding(
                        "metrics_table_without_ids",
                        f"Section 10 carries a {len(table_rows)}-row metrics table with no ID column — those metrics "
                        "have no register entry, so nothing can be traced to them or chased at sign-off.",
                        "warning",
                        "user",
                        "kpis",
                    )
                )
                break

    # Coverage targets (task 3.2). `too_few_requirements` above is the hard floor that blocks a run; these say how
    # far the register still is from the reference deliverable, and the severity follows `coverage.enforce_targets`
    # (`design.md` decision 5) so a small real project is told about the gap without being failed by it.
    target_severity: Literal["blocker", "warning"] = (
        "blocker" if (coverage is not None and coverage.enforce_targets) else "warning"
    )
    for kind, (have, floor) in sorted(coverage_shortfalls(state, coverage=coverage).items()):
        label = COVERAGE_LABELS[kind]
        findings.append(
            LintFinding(
                f"{kind}_shortfall",
                f"Coverage target: {label} captured {have}, target is {floor} — {floor - have} short.",
                target_severity,
                "user",
                COVERAGE_SECTIONS[kind],
                question_for_user=(
                    f"We only have {have} {label}. What else should be on the list? "
                    "Name the ones we have missed and I will write them up."
                ),
            )
        )

    if coverage is not None and int(coverage.min_nfr_categories) > 0:
        touched, untouched = nfr_category_census(state, checklist=nfr_categories, language=lang)
        if len(touched) < int(coverage.min_nfr_categories):
            universe = (
                f"the pinned NFR catalogue's {len(nfr_categories)} categories"
                if nfr_categories
                else "the quality-attribute topics we track"
            )
            # Capped: this sentence reaches the reader's open-issues list and the gap prompt, and with 16 untouched
            # categories out of 19 the list was longer than the point being made. The question below keeps six.
            shown = ", ".join(untouched[:8]) + (f" (+{len(untouched) - 8} more)" if len(untouched) > 8 else "")
            named = (
                shown
                if untouched
                else "(every listed category matched — the target counts more categories than the checklist holds)"
            )
            findings.append(
                LintFinding(
                    "nfr_category_shortfall",
                    f"Only {len(touched)} of the {int(coverage.min_nfr_categories)} quality-attribute categories the "
                    f"coverage target expects are addressed in {universe}. Untouched: {named} — judged against the "
                    "ledger text, not the document.",
                    target_severity,
                    "user",
                    "non_functional_requirements",
                    question_for_user=(
                        f"Which of these quality attributes matter for this system: {', '.join(untouched[:6])}? "
                        "For each one, tell me the requirement and how we would know it is met."
                    ),
                )
            )

    #: A metric row the reader cannot chase: no baseline, no target, no owner, no cadence. Named per row because a
    #: count would send the stakeholder hunting through section 10 for the row that is thin.
    for label, missing in metric_row_gaps(doc):
        findings.append(
            LintFinding(
                "metric_row_incomplete",
                f"Metric '{label}' leaves {' / '.join(missing)} unstated — without those the number cannot be "
                "verified at sign-off.",
                target_severity,
                "user",
                "kpis",
                question_for_user=(
                    f"For the metric '{label}': what is the current baseline, the target, who owns it, and how often "
                    "is it reported?"
                ),
            )
        )

    #: Section 3's subsections name capabilities, never another section's title, and the assembler enforces that
    #: itself — so this warning is about the draft it had to repair. It tells the BA the writer labelled
    #: requirements by interview topic, which is worth knowing even though the document came out right.
    titles = {_title_key(section.title) for section in SPEC_TEMPLATE if section.id != "functional_requirements"}
    repeated = [
        heading
        for heading in re.findall(
            r"(?m)^###\s+(?:(?:\d+\.\d+)\s+)?(.+?)\s*$", state.sections.get("functional_requirements", "")
        )
        if _title_key(heading) in titles
    ]
    if repeated:
        findings.append(
            LintFinding(
                "capability_headings",
                f"Section 3's draft headed a block with another section's title: {', '.join(repeated)}. Its "
                "requirements were regrouped under capability headings.",
                "warning",
                "internal",
                "functional_requirements",
            )
        )

    if "integration" not in captured_categories:
        findings.append(
            LintFinding(
                "no_integrations",
                "No integration requirement was captured, so section 11 cannot name the external systems this "
                "product depends on.",
                "warning",
                "user",
                "integrations",
            )
        )

    use_cases = state.sections.get("use_cases", "")
    if "UC-" not in use_cases and len(functional) > 0:
        findings.append(
            LintFinding("no_use_cases", "Use Cases section has no UC- identifiers.", "blocker", "internal", "use_cases")
        )
    use_cases = state.sections.get("use_cases", "")
    uc_titles = re.findall(r"(?m)^###\s+(UC-[A-Za-z0-9-]+[^\n]*)$", use_cases)
    uc_blocks = re.split(r"(?m)^###\s+UC-[A-Za-z0-9-]+[^\n]*$", use_cases)
    uc_missing = [
        title.strip()
        for title, block in zip(uc_titles, uc_blocks[1:], strict=False)
        if not _UC_ACCEPTANCE_RE.search(block)
    ]
    if uc_missing:
        findings.append(
            LintFinding(
                "uc_acceptance",
                "Use cases written without acceptance criteria (filled from the ledger at assembly): "
                + ", ".join(uc_missing[:8])
                + ".",
                "warning",
                "internal",
                "use_cases",
            )
        )
    # The filled line is not the same as a settled one. When §8 says "Not captured", the use case has an
    # acceptance label with nothing behind it but a description of the absence — a reviewer signing §8 off
    # would be signing off on an unprovable claim. The marker is a constant so this check cannot drift from
    # the renderer that writes it, and it reads the assembled document because assembly is what injects it.
    doc_titles = re.findall(r"(?m)^###\s+(UC-[A-Za-z0-9-]+[^\n]*)$", doc)
    doc_blocks = re.split(r"(?m)^###\s+UC-[A-Za-z0-9-]+[^\n]*$", doc)
    #: The es renderer writes the localized absence note (fix-es-spec-language-leak), so the check accepts
    #: either spelling — the marker must keep firing in an es document, not silently pass.
    missing_markers = (_UC_ACCEPTANCE_MISSING, ASSEMBLY_CHROME_ES["uc.missing"])
    uncaptured = [
        title.strip()
        for title, block in zip(doc_titles, doc_blocks[1:], strict=False)
        if any(marker in block for marker in missing_markers)
    ]
    if uncaptured:
        findings.append(
            LintFinding(
                "uc_acceptance_uncaptured",
                f"{len(uncaptured)} use case(s) state no acceptance criteria at all: "
                + ", ".join(uncaptured[:8])
                + " — the conditions that prove them work are an open question for the sponsor.",
                "warning",
                "user",
                "use_cases",
            )
        )

    glossary = state.sections.get("glossary", "")
    if glossary_term_count(glossary) < 5:
        findings.append(
            LintFinding("thin_glossary", "Glossary defines fewer than 5 terms.", "warning", "internal", "glossary")
        )

    tbd_count = len(_TBD_RE.findall(doc))
    if tbd_count > 8:
        # One number, two classes. The assembler's `_TBD: …_` notes are the *report* of a gap the ledger could not
        # fill; a placeholder the writer left in prose is a drafting failure the review loop can re-draft. This finding
        # counts both, because it is read by the sponsor, and says so - the delivered legs were compared on a single
        # "127 TBD" figure that meant something different in every conversation about it.
        #: `drafted` is a str elsewhere in this function, so shadowing it here would be a silent trap.
        drafted_prose = len(drafted_tbd_gaps(state))
        findings.append(
            LintFinding(
                "too_many_tbd",
                f"{tbd_count} 'TBD' placeholders remain in the document: {drafted_prose} left in drafted prose "
                f"(re-draftable) and {tbd_count - drafted_prose} gap notes the assembler printed because the ledger "
                "could not fill the section (answerable by interview).",
                "warning",
                "user",
            )
        )
    # The zero-TBD-in-body policy, enforced where it is actionable. A placeholder the *writer* left in prose
    # names neither the missing value nor the section that could supply it, so the sponsor reads an unfinished
    # document and the review loop has nothing to re-draft. The finding carries the section id, which is
    # exactly what `dirty_sections` consumes. The assembler's own `_TBD: …_` notes stay out of this class
    # on purpose: they are the report of a gap in a section the ledger could not fill, and blanking them
    # would hide the gap rather than track it (the count above still shows them).
    drafted_gaps = drafted_tbd_gaps(state)
    if drafted_gaps:
        sections_hit = sorted({section_id for section_id, _line in drafted_gaps})
        findings.append(
            LintFinding(
                "tbd_placeholder_in_prose",
                f"{len(drafted_gaps)} placeholder(s) written in prose in {', '.join(sections_hit)} — the gap "
                f"belongs in section 14 as an OPEN-### row, not here: {drafted_gaps[0][1]}",
                "blocker",
                "user",
                sections_hit[0],
            )
        )

    # --- identifier integrity (design WP4): one owner, one grammar, nothing invented by drafting ---
    owned_ids = {item.id for item in state.ledger}
    _INVENTED_SHAPE = re.compile(r"\b(?:FR|NFR|INT|DAT|KPI|REP|REQ)-\d{1,3}\b")
    invented: list[str] = []
    invented_section = ""
    for section in SPEC_TEMPLATE:
        drafted = state.sections.get(section.id) or ""
        for match in _INVENTED_SHAPE.finditer(drafted):
            if match.group(0) not in owned_ids:
                invented.append(f"{match.group(0)} ({section.id})")
                invented_section = invented_section or section.id
    if invented:
        findings.append(
            LintFinding(
                "drafted_identifiers_invented",
                f"Drafted prose carries {len(invented)} identifier(s) no ledger row owns: "
                f"{', '.join(invented[:10])}. Assembly keeps the ledger-owned id.",
                "blocker",
                "internal",
                invented_section,
            )
        )

    # A row filed in the wrong register is the other half of the numbering complaint: run #9's section 4
    # (Non-Functional Requirements) carried 8 of 16 rows with `FR-`/`INT-` ids. Those ids are owned by ledger rows,
    # so the check above cannot see them — the row is real, the filing is wrong.
    expected_prefix = {
        "functional_requirements": "FR",
        "non_functional_requirements": "NFR",
        "integrations": "INT",
        "kpis": "KPI",
    }
    #: The register families a first cell can name at all.
    _REGISTER_PREFIXES = frozenset({"FR", "NFR", "INT", "DAT", "KPI", "REP"})
    #: §4 is filled from the non-functional AND the data registers — `_nfr_rows_for_topic` says why: an audit
    #: trail or a retention rule is a quality commitment a delivery team tests, and no other register prints
    #: data rows, so §4 is the only place `DAT-###` appears in the document. Treating that pairing as a
    #: misplaced row would block the one section that is doing the right thing.
    allowed_extra_prefixes: dict[str, set[str]] = {"non_functional_requirements": {"DAT"}}
    misplaced: list[str] = []
    for section_id, want in expected_prefix.items():
        body = resolved_section_body(state, section_id)
        for _header, rows in _all_table_cells(body):
            for row in rows:
                if not row:
                    continue
                first = row[0].strip()
                found = re.fullmatch(r"([A-Z]+)-(\d{1,3})", first)
                # `prefix` is "" when the first cell is not an id at all, which is neither a register row
                # nor a misfiling, so the empty string simply fails the family test below.
                prefix = found.group(1) if found else ""
                if (
                    prefix != want
                    and prefix in _REGISTER_PREFIXES
                    and prefix not in allowed_extra_prefixes.get(section_id, set())
                ):
                    misplaced.append(f"{first} ({section_id})")
    if misplaced:
        findings.append(
            LintFinding(
                "identifier_section_mismatch",
                f"{len(misplaced)} register row(s) filed in the wrong section: {', '.join(misplaced[:10])}. "
                "Move the row to its own register or re-capture it under the right kind.",
                "blocker",
                "internal",
                next((sid for sid in expected_prefix if f"({sid})" in ", ".join(misplaced)), "kpis"),
            )
        )

    # A row that cites no register id is a commitment nobody owns. `export.write_deliverables` re-owns drafted
    # table ids (and mints a row for an obligation the register never captured), so this check is the guard that
    # keeps that repair from silently regressing: the measured legs shipped 15 and 28 such rows across sections 4 and 10.
    unowned: list[str] = []
    for line in document.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = _split_table_row(line)
        if (
            len(cells) >= 3
            and _PLACEHOLDER_CELL_RE.fullmatch(cells[0])
            and not all(_PLACEHOLDER_CELL_RE.fullmatch(cell) for cell in cells)
        ):
            # A row of nothing but dashes is a table separator, not an unowned obligation: counting it made the
            # gate fire on clean documents and taught nothing.
            unowned.append(_cell(" ".join(c for c in cells[1:] if c)[:80]) or "(empty row)")
    if unowned:
        findings.append(
            LintFinding(
                "unowned_table_rows",
                f"{len(unowned)} table row(s) cite no register id, so the document asserts obligations no "
                f"ledger row owns: {unowned[:6]}. Re-run the deliverable through the assembler, which stamps "
                "the id or files the missing row.",
                "blocker",
                "internal",
                "non_functional_requirements",
            )
        )

    # Two ids for one commitment is how a signed register turns contradictory: the same obligation committed under
    # NFR-030 and measured under KPI-002, with nothing telling the sponsor which one governs. The count depends on the
    # basis above, so the message states it.
    duplicates = near_duplicate_rows(state.requirements())
    if duplicates:
        listed = ", ".join(f"{first}~{second} ({score:.2f})" for first, second, score in duplicates[:8])
        findings.append(
            LintFinding(
                "near_duplicate_register_rows",
                f"{len(duplicates)} pair(s) of register rows state the same commitment under different ids "
                f"(content-word overlap >= {_NEAR_DUPLICATE_OVERLAP:.2f} against the shorter row): {listed}. "
                "Merge them or write down how they differ.",
                "warning",
                "user",
            )
        )

    # A hole *between* the numbers of one register is the signature of a second minting site: run #9 shared
    # one sequence across kinds, so the functional register reached FR-032 while holding 16 rows.
    numbered: dict[str, set[int]] = {}
    for item in state.ledger:
        row_id = re.fullmatch(r"([A-Z]+)-(\d{3})", item.id or "")
        if row_id and row_id.group(1) in {"FR", "NFR", "INT", "DAT", "KPI"}:
            numbered.setdefault(row_id.group(1), set()).add(int(row_id.group(2)))
    for prefix, numbers in sorted(numbered.items()):
        if len(numbers) < 2:
            continue
        holes = sorted(set(range(min(numbers), max(numbers) + 1)) - numbers)
        if holes:
            findings.append(
                LintFinding(
                    "register_identifiers_gapped",
                    f"{prefix} register skips {len(holes)} number(s) between {prefix}-{min(numbers):03d} and "
                    f"{prefix}-{max(numbers):03d} (first: {prefix}-{holes[0]:03d}); identifiers should come from "
                    "one counter per kind.",
                    "warning",
                    "internal",
                )
            )

    # A section the writer left empty but the assembler filled from the ledger must say so out loud, or a
    # generated skeleton reads as authored content. Run #9 drafted nothing for process_flow or user_stories
    # and the shipped document carried 15 generated user-story rows with no such label.
    for section_id in _AUTO_FILLABLE_SECTIONS:
        drafted = (state.sections.get(section_id) or "").strip()
        generated = resolved_section_body(state, section_id)
        left_empty = not drafted or re.fullmatch(r"\(?\s*(empty|none|n/?a|[-–])\s*\)?", drafted, re.I)
        if left_empty and generated.strip() not in {"(empty)", ""}:
            title = next((s.title for s in SPEC_TEMPLATE if s.id == section_id), section_id)
            findings.append(
                LintFinding(
                    "auto_filled_subsections",
                    f"Section '{title}' ships without authored prose — drafting left it empty. Any rows in "
                    "it are generated from the ledger and must be reviewed as such.",
                    "warning",
                    "internal",
                    section_id,
                )
            )

    # Every ledger kind the interview is supposed to fill must be visible to the check, not just requirements.
    # Run #9 reported no identifier problem at all while holding 28 assumptions and 40 decisions that the
    # deliverable never numbers — a check blind to a kind cannot report that kind being empty.
    for kind in ("risk", "assumption", "decision", "constraint", "open_question", "fact"):
        if not any(item.kind == kind for item in state.ledger):
            findings.append(
                LintFinding(
                    "register_empty_kind",
                    f"No {kind} row was captured — the register is empty, not merely unnumbered.",
                    "warning",
                    "internal",
                )
            )

    # A claim that names no origin is a commitment nobody agreed to. Run #9's constraints table shipped rows
    # whose Source cell read `TBD`, and the reader was still asked to sign the section off.
    ungrounded = [item.id for item in state.ledger if item.kind in _CLAIM_KINDS and not _claim_is_grounded(item)]
    if ungrounded:
        findings.append(
            LintFinding(
                "ungrounded_claims",
                f"{len(ungrounded)} claim(s) lack a grounded origin: {', '.join(ungrounded[:12])}. "
                "A model-supplied label is not grounding evidence by itself — record who said it, or have a human "
                "channel confirm it, so the reader knows whose commitment it is.",
                "warning",
                "user",
                "assumptions_constraints",
            )
        )

    # Register-id collisions inside the register sections (arm D: 13 KPI ids re-listed by a model
    # table with body text under the same id). assemble_spec's align_register_rows makes the shipped
    # document zero by construction; a non-zero count here means some path bypassed it.
    per_section: dict[str, dict[str, int]] = {}
    current_number = ""
    for line in doc.splitlines():
        head = re.match(r"^## (\d+)\.\s", line)
        if head:
            current_number = f"{head.group(1)}."
            continue
        if current_number in _REGISTER_TABLE_SECTIONS:
            hit = _REGISTER_ID_ROW_RE.match(line)
            if hit:
                tally = per_section.setdefault(current_number, {})
                tally[hit.group(1)] = tally.get(hit.group(1), 0) + 1
    duplicated = sum(n - 1 for tally in per_section.values() for n in tally.values() if n > 1)
    if duplicated:
        findings.append(
            LintFinding(
                "duplicate_register_ids",
                f"{duplicated} register-table row(s) repeat an id already used in the same section — "
                "body-table ids must come from the ledger (assembly alignment failed).",
                "warning",
                "internal",
            )
        )

    return findings


def deterministic_gaps(
    state: SessionState,
    *,
    min_functional_requirements: int = 5,
    coverage: CoverageFloors | None = None,
    nfr_categories: Sequence[str] | None = None,
    language: Language | None = None,
) -> list[str]:
    """Findings that need stakeholder input — feeds the clarify phase (no model needed to detect them).

    ``min_functional_requirements`` must be the same ``config.review.min_functional_requirements`` that
    :func:`lint_spec` uses, otherwise the interview and the linter disagree about how many requirements is enough.
    ``coverage`` (task 3.3) adds the target floors on top of that hard floor, so an unmet category reaches the
    stakeholder as a question rather than only as a review finding.

    design D1/L136: the sentences come from ``GAP_REGISTRY[state.language]`` — the same co-located table the
    render-time recount reads — so a raised line and its recount cannot drift, and an es session raises the
    pinned Spanish wording. The English templates mirror the module constants byte-for-byte.
    """
    lang = _session_language(state, language)
    registry = GAP_REGISTRY[lang]
    gaps: list[str] = []
    requirements = state.requirements()
    functional = [r for r in requirements if r.category and r.category.value == "functional"]

    floor = max(1, int(min_functional_requirements))
    if len(functional) < floor:
        gaps.append(registry["functional_floor"].template.format(n=len(functional), floor=floor))
    if not any(r.category and r.category.value == "non_functional" for r in requirements):
        gaps.append(registry["no_nfr_targets"].template)
    if not state.summary or not state.summary.scope_in:
        gaps.append(registry["boundary"].template)
    if not any(i.kind == "decision" for i in state.ledger):
        gaps.append(registry["no_decisions"].template)

    text = " ".join((i.body + " " + i.title) for i in state.ledger)
    missing_topics = sorted(set(NFR_TOPICS) - nfr_topics_mentioned(text, language=lang))
    if len(missing_topics) >= NFR_UNCOVERED_THRESHOLD:
        gaps.append(registry["quality_untouched"].template.format(names=", ".join(missing_topics)))

    # The coverage floors, in the same words the linter reports them (task 3.3). They go first: the clarify phase
    # only asks `interview.max_gap_questions_per_round` of these per round, and a quantified target shortfall
    # ("we have 5 of 25") is the one worth spending a question on.
    gaps = coverage_gap_lines(state, coverage=coverage, nfr_categories=nfr_categories, language=lang) + gaps

    return gaps


#: Channels that carry a person standing behind the row. `transcript` is human speech captured out of band;
#: `human` is the live lane. Everything else (simulated, engine, brief-as-code) is not a human attestation.
_HUMAN_SOURCE_CHANNELS = frozenset({"human", "transcript"})


def _claim_is_grounded(item: LedgerItem) -> bool:
    """Is this claim accounted for — by a stakeholder statement, or by a label a recorded human channel stood behind?

    The grounded/ungrounded lint finding and `claim_provenance` read the same rule. A model-supplied label
    (`standard`/`confirmed`) on a model/simulated/engine channel is not grounding evidence by itself: it is the
    extraction pass classifying its own wording, and counting it as grounded silenced the check that would question it
    (Dec pair: 314/314 and 345/345 grounded; 36 non-`said` rows, all model-channel, 0 human-channel).
    """
    if item.provenance == "said":
        # A stakeholder statement is grounded when it came from an interview turn, or from the fixed code paths
        # that have no question number but do have an accountable source.
        if item.source_q:
            return True
        return item.subject in {"brief", "chat", "summary review"}
    # A non-`said` label grounds the row only when a human channel stands behind it. A self-label on a
    # simulated/engine/model path stays ungrounded even when it came from an interview turn, so the census and
    # lint can name it honestly instead of letting the label silence the check.
    return item.source_channel in _HUMAN_SOURCE_CHANNELS


def claim_provenance(state: SessionState) -> dict[str, Any]:
    """The register census and the grounded/ungrounded split of the claims the document renders.

    Run #9's run metadata reported 215 ledger rows and never said what kinds they were, so a reviewer could
    not see that the metrics register held one row while the decision log held forty. The census now also
    reports provenance by channel, because a class label without its channel cannot distinguish a stakeholder
    attestation from the extraction pass classifying its own wording.
    """
    registers: dict[str, int] = {}
    for item in state.ledger:
        prefix = (item.id or "").rsplit("-", 1)[0]
        if prefix:
            registers[prefix] = registers.get(prefix, 0) + 1
    claims = [item for item in state.ledger if item.kind in _CLAIM_KINDS]
    grounded = [item for item in claims if _claim_is_grounded(item)]
    classes = ("said", "confirmed", "standard")
    by_class = {cls: sum(1 for item in claims if item.provenance == cls) for cls in classes}
    # class x channel: keeps the per-class totals readable while exposing who stood behind each label.
    by_class_channel: dict[str, dict[str, int]] = {}
    for cls in classes:
        rows = [item for item in claims if item.provenance == cls]
        channels: dict[str, int] = {}
        for item in rows:
            ch = item.source_channel or "unknown"
            channels[ch] = channels.get(ch, 0) + 1
        by_class_channel[cls] = dict(sorted(channels.items()))
    # Dominant channel per non-empty class, so a self-labelled run reads as self-labelled at a glance.
    dominant_channel: dict[str, str | None] = {}
    for cls in classes:
        channels = by_class_channel[cls]
        dominant_channel[cls] = max(channels, key=lambda k: channels[k]) if channels else None
    non_said = [item for item in claims if item.provenance != "said"]
    self_labelled = bool(non_said) and all(item.source_channel not in _HUMAN_SOURCE_CHANNELS for item in non_said)
    return {
        "registers": registers,
        "claims_total": len(claims),
        "claims_grounded": len(grounded),
        "claims_ungrounded": len(claims) - len(grounded),
        "claims_by_provenance": by_class,
        "claims_by_provenance_channel": by_class_channel,
        "claims_dominant_channel": dominant_channel,
        "claims_self_labelled": self_labelled,
        "sections_generated": [sid for sid in _AUTO_FILLABLE_SECTIONS if not (state.sections.get(sid) or "").strip()],
    }


def subject_open_gaps(state: SessionState) -> dict[str, Any]:
    """The subjects the interview pressed without an answer ever becoming a ledger row (task 4.2).

    `counts_from_ledger` says how thin the register is; this says which subjects caused it. The marker is written by
    `workflow._after_agenda_answer` (`schemas.open_gap_note`), so the list is derived from what actually happened in
    the run rather than from a post-hoc guess about which subjects went thin.
    """
    gaps = [
        {"subject": subject.name, "answers": subject.asked, "status": subject.status, "notes": subject.notes}
        for subject in state.subjects
        # i18n OPEN_GAP_MARKERS pairs both locales: schemas.open_gap_note writes "open gap:" for en and
        # "brecha abierta:" for es, so a thin subject is detected in whichever language its notes were written.
        if any(marker in (subject.notes or "") for marker in OPEN_GAP_MARKERS)
    ]
    return {"open_gaps": gaps, "open_gaps_total": len(gaps)}


def spec_stats(state: SessionState) -> dict[str, Any]:
    doc = state.spec_markdown or assemble_spec(state)
    requirements = state.requirements()
    return {
        "words": len(re.findall(r"\S+", doc)),
        "sections_present": [s.id for s in SPEC_TEMPLATE if resolved_section_body(state, s.id)],
        "requirements_total": len(requirements),
        "functional": sum(1 for r in requirements if r.category and r.category.value == "functional"),
        "non_functional": sum(1 for r in requirements if r.category and r.category.value == "non_functional"),
        "with_acceptance": sum(1 for r in requirements if r.acceptance),
        "tbd_placeholders": len(_TBD_RE.findall(doc)),
        "tbd_placeholders_in_drafted_prose": len(drafted_tbd_gaps(state)),
        **claim_provenance(state),
        **subject_open_gaps(state),
        "swimlane_actor_sources": _swimlane_rows(state)[2],
        "swimlane_link_sources": _step_link_verdicts(state),
        "permission_matrix": _permission_matrix_stats(state),
    }
