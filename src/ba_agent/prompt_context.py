"""Typed prompt-context contracts (``langchain-core``-style: every step has a declared shape).

Every Jinja template under ``prompts/`` gets a matching pydantic model here. Two things follow from that:

* ``render(name, **context)`` validates the context before any model is called, so a typo in a role
  (``knowledge_context`` vs ``knowledge``) is caught in milliseconds offline instead of surfacing as an
  ``UndefinedError`` inside a live interview;
* ``undeclared_variables()`` compares what a template actually reads against what its contract declares,
  which catches a template that grew a new reference while the caller never learned about it.

The contract is intentionally permissive about types (lists/strs are normalised by the callers), strict
about *names*.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment
from jinja2.nodes import Name, Node
from jinja2.parser import Parser
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .i18n import Language, normalize_language


class _Contract(BaseModel):
    """Names only: extra keys are a bug, missing ones are a crash later."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)


class _LanguageContract(_Contract):
    """Base for the format-branching contracts only (resolution C1).

    `language` is declared here — and *only* here — because `tests/test_prompt_contracts.py` asserts a
    contract declares exactly the variables its template reads (`unused == set()`), and just the nine
    format-branching templates grow a `{% if language == 'es' %}` branch. The other eleven contracts
    must not declare it: their templates are frozen against it (`human.md.j2` included). ``prompts.render``
    still accepts `language` on every call and injects the system directive from it; this field only
    governs what the *template* sees.
    """

    language: Language = "en"

    @field_validator("language", mode="before")
    @classmethod
    def _normalise_language(cls, value: object) -> Language:
        # Lenient like the rest of the state (design D2): an unknown code coerces to English rather
        # than crashing a run mid-interview; the API boundary rejects with 422 instead (parse_api_language).
        return normalize_language(value)


class SubjectRef(BaseModel):
    """The interview subject a question is about (accepts ``SubjectState``/``SubjectSpec`` objects)."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    why: str = ""
    priority: str = "medium"
    status: str = "pending"
    asked: int = 0

    @field_validator("priority", "status", mode="before")
    @classmethod
    def _as_text(cls, value: Any) -> str:
        return str(value or "")


class PlanContext(_LanguageContract):
    brief: str
    knowledge_context: str = ""
    max_subjects_min: int = 4
    max_subjects: int = 10
    #: Lessons from previous runs (Phase 3 feedback loop), pinned so the plan avoids known blind spots.
    prior_lessons: list[str] = Field(default_factory=list)


class QuestionContext(_Contract):
    project_name: str
    objective: str = ""
    brief: str = ""
    subject: SubjectRef
    coverage_table: str = ""
    known_facts: list[str] = Field(default_factory=list)
    previous_questions: list[str] = Field(default_factory=list)
    asked_count: int = 0
    max_questions: int = 2
    knowledge_context: str = ""


class HumanContext(_Contract):
    """The stakeholder persona. No `knowledge_context` by design (design D4, option B): retrieved conventions
    stay out of the stakeholder lane, so no corpus wording can enter the ledger as a stakeholder fact.
    Consistency instead rides on the last answered pairs."""

    brief: str
    known_facts: str
    subject: str
    question: str
    previous_pairs: list[dict[str, str]] = Field(default_factory=list)


class ApproverContext(_Contract):
    project_name: str
    brief: str
    summary: str
    rejections_so_far: int = 0


class TriageContext(_LanguageContract):
    subject: SubjectRef
    question: str
    answer: str
    existing_titles: list[str] = Field(default_factory=list)


class TurnContext(_LanguageContract):
    """One call doing what `triage` and the coverage probe used to do separately.

    The variables are the union of the two old contracts: the extraction half needs the titles already in
    the register, the coverage half needs the subject's own rows, the question count and the next subject.
    Stated once, against the same (subject, question, answer) payload — that payload is why the two steps
    were coalesced (design Pillar 3: 10-30 calls per run saved).
    """

    subject: SubjectRef
    question: str
    answer: str
    existing_titles: list[str] = Field(default_factory=list)
    subject_ledger: list[str] = Field(default_factory=list)
    asked_count: int = 0
    max_questions: int = 2
    next_subject: str = ""
    brief: str = ""
    objective: str = ""
    known_facts: list[str] = Field(default_factory=list)
    previous_questions: list[str] = Field(default_factory=list)


class GapContext(_Contract):
    project_name: str
    objective: str
    knowledge_context: str = ""
    brief: str = ""
    coverage_table: str = ""
    deterministic_gaps: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    max_questions: int = 3


class SummaryContext(_LanguageContract):
    project_name: str
    objective: str = ""
    brief: str = ""
    requirements: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    transcript: list[str] = Field(default_factory=list)


class SectionContext(_LanguageContract):
    section: dict[str, Any]
    project_name: str
    objective: str = ""
    summary_block: str = ""
    requirements: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    outline: str = ""
    knowledge_context: str = ""
    target_words: int = 260
    extra_instructions: str = ""


class UseCasesContext(_LanguageContract):
    project_name: str
    objective: str = ""
    stakeholders: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    process_context: str = ""
    max_use_cases: int = 6


class GlossaryContext(_LanguageContract):
    project_name: str
    corpus: str


class CriticContext(_Contract):
    project_name: str
    lint_report: list[str] = Field(default_factory=list)
    section_ids: str = ""
    spec_markdown: str
    knowledge_context: str = ""


class DiagramContext(_LanguageContract):
    project_name: str
    spec_excerpt: str
    requirements: list[str] = Field(default_factory=list)
    max_diagrams: int = 3


class MermaidReviewContext(_Contract):
    title: str
    code: str
    validation_errors: list[str] = Field(default_factory=list)
    spec_excerpt: str = ""


class ProcessAuthorContext(_Contract):
    project_name: str
    spec_excerpt: str = ""
    spec_rows_json: str


class ProcessFixContext(_Contract):
    spec_rows_json: str
    current_ir_json: str
    errors: list[str] = Field(default_factory=list)


class ProcessReviewContext(_Contract):
    spec_rows_json: str
    narration: str
    current_ir_json: str


class C4AuthorContext(_Contract):
    project_name: str
    target_kind: str = "c4_context"
    spec_excerpt: str = ""
    spec_rows_json: str


class ChatAgentContext(_Contract):
    project_name: str
    phase: str
    status: str
    awaiting: str = "none"
    coverage_summary: str = ""
    requirement_count: int = 0


class FinalPassContext(_LanguageContract):
    """The read-only final pass over the assembled markdown (R5) — it reports, it never rewrites."""

    document: str
    lint_findings: list[str] = Field(default_factory=list)
    interviews: list[str] = Field(default_factory=list)
    ledger: list[str] = Field(default_factory=list)
    stories: list[str] = Field(default_factory=list)
    swimlane_summary: str = ""
    knowledge_context: str = ""
    stats: str = ""


class RefinerCriticsContext(_LanguageContract):
    """One critic-lens call (change add-idea-refiner-critics): the lens identity, the question it
    presses, the session language, and the serialised brief (claims + hypothesis) the lens critiques.
    The brief is data, never dialogue turns (design Decision 2 / spec req 1). `language` is declared
    here because the template branches en/es for its output language (the format-branching pattern).
    """

    lens: str
    lens_focus: str
    brief: str


class RefinerTriageContext(_LanguageContract):
    """First triage pass (change add-idea-refiner-dialogue): the stakeholder's raw idea and the
    session language. The template extracts claims + a draft hypothesis and asks for JSON; the engine
    stamps provenance code-side (owner D1 / design Decision 4). `language` is declared here because
    the template branches en/es for its output language (the format-branching pattern)."""

    idea: str


class RefinerDialogueContext(_LanguageContract):
    """One refiner dialogue call (change add-idea-refiner-dialogue): what to produce (`task`: one of
    'question' or 'hypothesis'), the serialised current brief, and — only for a question — the
    code-chosen target field and what it must nail down. The brief is data, never dialogue turns.
    `language` is declared here because the template branches en/es (the format-branching pattern)."""

    task: str
    brief: str
    field: str = ""
    field_focus: str = ""


#: template file name (without ``.md.j2``) -> contract. A template with no contract is untyped and
#: ``render`` will not validate it; the test suite asserts every shipped template has one.
PROMPT_CONTRACTS: dict[str, type[BaseModel]] = {
    "plan": PlanContext,
    "question": QuestionContext,
    "human": HumanContext,
    "approver": ApproverContext,
    "triage": TriageContext,
    "turn": TurnContext,
    "gaps": GapContext,
    "summary": SummaryContext,
    "section": SectionContext,
    "use_cases": UseCasesContext,
    "glossary": GlossaryContext,
    "critic": CriticContext,
    "diagram": DiagramContext,
    "mermaid_review": MermaidReviewContext,
    "process_author": ProcessAuthorContext,
    "process_fix": ProcessFixContext,
    "process_review": ProcessReviewContext,
    "c4_author": C4AuthorContext,
    "chat_agent": ChatAgentContext,
    "final_pass": FinalPassContext,
    "refiner_critics": RefinerCriticsContext,
    "refiner_dialogue": RefinerDialogueContext,
    "refiner_triage": RefinerTriageContext,
}


def template_source(name: str, prompts_dir: Path) -> str:
    return (prompts_dir / f"{name}.md.j2").read_text(encoding="utf-8")


def _iter_nodes(node: Node):
    """Depth-first walk of a Jinja AST (works on Jinja 3.1's `jinja2.nodes` tree)."""
    yield node
    for value in node.__dict__.values():
        if isinstance(value, Node):
            yield from _iter_nodes(value)
        elif isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, Node):
                    yield from _iter_nodes(item)


def template_variables(name: str, prompts_dir: Path) -> set[str]:
    """Every name the template *reads* (``{{ x }}`` / ``{% if x %}``), excluding loop targets."""
    tree = Parser(Environment(), template_source(name, prompts_dir)).parse()
    nodes = list(_iter_nodes(tree))
    loop_targets = {node.name for node in nodes if isinstance(node, Name) and node.ctx == "store"}
    return {
        node.name for node in nodes if isinstance(node, Name) and node.ctx == "load" and node.name not in loop_targets
    }


def undeclared_variables(name: str, prompts_dir: Path) -> set[str]:
    """Template variables the contract does not declare — the drift the test suite must catch."""
    contract = PROMPT_CONTRACTS.get(name)
    if contract is None:
        return template_variables(name, prompts_dir)
    return template_variables(name, prompts_dir) - set(contract.model_fields)
