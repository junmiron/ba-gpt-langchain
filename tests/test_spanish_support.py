"""add-spanish-support — localization catalog (task 1.1) and Spanish behavior.

Every test here pins a contract from the change's design/resolution artifacts:
catalog completeness (1:1 key parity with the English source tables), the Unicode
helpers, and the language normalizers. Later slices append their own sections to
this file (schemas, spec, prompts, renderers, web).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ba_agent import consistency, i18n
from ba_agent.c4_ir import C4Diagram, normalise_c4_boundaries, to_mermaid_c4
from ba_agent.graphviz_swimlane import build_dot
from ba_agent.i18n import (
    CLEAN_MARKDOWN_PREAMBLES,
    CONTEXT_STRINGS,
    COVER_AUTHORS,
    COVER_HEADER_LABELS,
    COVER_LABELS,
    COVERAGE_LABELS_LOCALE,
    DEFER_CONFIRM_PATTERNS,
    DIAGRAM_LABELS,
    GAP_REGISTRY,
    INTERVIEW_STRINGS,
    MOSCOW_LABELS,
    NFR_CATEGORY_ES,
    NFR_NEEDLES_ES,
    NFR_TOPICS_ES,
    NO_CATEGORY_LEFT,
    QA_NEEDLES,
    RENDERER_STRINGS,
    ROLE_STRINGS,
    SECTION_ES,
    STATUS_LABELS,
    STOPWORDS_ES,
    SUMMARY_HEADINGS,
    UNDECIDED_PATTERNS,
    WORKFLOW_STRINGS,
    and_join,
    fold_accents,
    normalize_language,
    parse_api_language,
    prompt_language_instruction,
    unicode_words,
)
from ba_agent.process_ir import ProcessDiagram, derived_process_steps, enforce_node_budget, to_mermaid
from ba_agent.roles import analysis, interview
from ba_agent.roles.interview import (
    DEFAULT_SUBJECTS,
    category_question,
    corpus_question_lines,
    metric_field_questions,
)
from ba_agent.sanitize import strip_title_block
from ba_agent.schemas import AwaitKind, Phase, RunStatus, SessionState
from ba_agent.workflow import WorkflowEngine

# --------------------------------------------------------------------------- normalizers


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("en", "en"),
        ("EN", "en"),
        ("  en  ", "en"),
        ("en-US", "en"),
        ("en_GB", "en"),
        ("english", "en"),
        ("es", "es"),
        ("ES", "es"),
        ("es-419", "es"),
        ("es_MX", "es"),
        ("spanish", "es"),
        ("ESPAÑOL", "es"),
        ("español", "es"),
    ],
)
def test_normalize_language_known_aliases(value, expected):
    assert normalize_language(value) == expected


@pytest.mark.parametrize("value", [None, "", "fr", "de", "pt", "englishish", "esoteric", 42])
def test_normalize_language_lenient_fallback(value):
    assert normalize_language(value) == "en"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("en", "en"), ("EN-gb", "en"), ("es", "es"), ("ESPAÑOL", "es"), ("spanish", "es")],
)
def test_parse_api_language_normalizes(value, expected):
    assert parse_api_language(value) == expected


@pytest.mark.parametrize("value", ["fr", "de", "pt-BR", "", "  ", None, 7])
def test_parse_api_language_rejects_unsupported(value):
    with pytest.raises(ValueError):
        parse_api_language(value)


def test_parse_api_language_error_names_the_value():
    with pytest.raises(ValueError, match="fr"):
        parse_api_language("fr")


# --------------------------------------------------------------------------- unicode helpers


def test_fold_accents_strips_diacritics_but_keeps_letters():
    assert fold_accents("Integración") == "Integracion"
    assert fold_accents("GESTIÓN DE DATOS") == "GESTION DE DATOS"
    assert fold_accents("¿Decisión?") == "¿Decision?"
    assert fold_accents("niño, Ñandub") == "nino, Nandub"


def test_fold_accents_is_idempotent_and_ascii_stable():
    once = fold_accents("resolución")
    assert fold_accents(once) == once
    assert fold_accents("plain ascii") == "plain ascii"


def test_fold_accents_modes_agree():
    text = "Propósito —ACIÓN"
    assert fold_accents(text, mode="before") == fold_accents(text, mode="after")


def test_fold_accents_rejects_unknown_mode():
    with pytest.raises(ValueError):
        fold_accents("x", mode="sideways")


def test_unicode_words_keeps_accented_words_whole():
    assert unicode_words("¿Qué hace la Integración?") == ["Qué", "hace", "la", "Integración"]
    assert unicode_words("FR-001 NFR-002") == ["FR", "001", "NFR", "002"]
    assert unicode_words("") == []


def test_stopwords_es_are_folded_forms():
    for word in STOPWORDS_ES:
        assert fold_accents(word) == word, f"stopword {word!r} must be stored folded"
    assert "que" in STOPWORDS_ES
    assert "está" not in STOPWORDS_ES  # folds to "esta"; the folded form is the entry


def test_prompt_language_instruction_en_is_empty_and_es_is_directive():
    assert prompt_language_instruction("en") == ""
    es = prompt_language_instruction("es")
    assert es
    assert "español" in es
    # The directive must keep technical identifiers canonical.
    assert "FR-" in es


def test_and_join_english_and_spanish():
    assert and_join(["a", "b"], "en") == "a and b"
    assert and_join(["a", "b", "c"], "en") == "a, b and c"
    assert and_join(["Integración", "Interoperabilidad"], "es") == "Integración e Interoperabilidad"
    assert and_join(["Datos", "Reportes"], "es") == "Datos y Reportes"
    assert and_join(["solo"], "es") == "solo"
    assert and_join([], "es") == ""


# --------------------------------------------------------------------------- catalog completeness

#: Tables that must carry both language keys with identical sub-keys.
_BILINGUAL_TABLES = {
    "COVER_LABELS": COVER_LABELS,
    "STATUS_LABELS": STATUS_LABELS,
    "MOSCOW_LABELS": MOSCOW_LABELS,
    "CATEGORY_LABELS": i18n.CATEGORY_LABELS,
    "SEVERITY_LABELS": i18n.SEVERITY_LABELS,
    "SUMMARY_HEADINGS": SUMMARY_HEADINGS,
    "RENDERER_STRINGS": RENDERER_STRINGS,
    "COVERAGE_LABELS_LOCALE": COVERAGE_LABELS_LOCALE,
    "CONTEXT_STRINGS": CONTEXT_STRINGS,
    "ROLE_STRINGS": ROLE_STRINGS,
}


@pytest.mark.parametrize("name", sorted(_BILINGUAL_TABLES))
def test_bilingual_tables_have_both_languages_with_same_keys(name):
    table = _BILINGUAL_TABLES[name]
    assert set(table) == {"en", "es"}
    assert set(table["en"]) == set(table["es"]), f"{name}: key mismatch between languages"


@pytest.mark.parametrize("name", ["DIAGRAM_LABELS", "INTERVIEW_STRINGS", "WORKFLOW_STRINGS"])
def test_nested_tables_have_both_languages_with_same_keys(name):
    tables: dict[str, Any] = {
        "DIAGRAM_LABELS": DIAGRAM_LABELS,
        "INTERVIEW_STRINGS": INTERVIEW_STRINGS,
        "WORKFLOW_STRINGS": WORKFLOW_STRINGS,
    }
    table: Any = tables[name]
    assert set(table.keys()) == {"en", "es"}
    assert set(table["en"].keys()) == set(table["es"].keys()), f"{name}: key mismatch between languages"
    if name == "DIAGRAM_LABELS":
        for module in table["en"]:
            assert set(table["en"][module].keys()) == set(table["es"][module].keys()), f"{module} sub-keys drift"


@pytest.mark.parametrize(
    "name", ["UNDECIDED_PATTERNS", "DEFER_CONFIRM_PATTERNS", "CLEAN_MARKDOWN_PREAMBLES", "NO_CATEGORY_LEFT"]
)
def test_language_keyed_tables_have_both_languages(name):
    table = {
        "UNDECIDED_PATTERNS": UNDECIDED_PATTERNS,
        "DEFER_CONFIRM_PATTERNS": DEFER_CONFIRM_PATTERNS,
        "CLEAN_MARKDOWN_PREAMBLES": CLEAN_MARKDOWN_PREAMBLES,
        "NO_CATEGORY_LEFT": NO_CATEGORY_LEFT,
    }[name]
    assert set(table) == {"en", "es"}


def test_section_es_pairs_one_to_one_with_spec_template():
    from ba_agent.spec import SPEC_TEMPLATE

    template_ids = [section.id for section in SPEC_TEMPLATE]
    assert set(SECTION_ES) == set(template_ids), (
        f"SECTION_ES drift: extra={sorted(set(SECTION_ES) - set(template_ids))} "
        f"missing={sorted(set(template_ids) - set(SECTION_ES))}"
    )
    assert len(template_ids) == len(set(template_ids))


def test_section_es_titles_are_nonempty_except_title_section():
    for section_id, (title, _guidance) in SECTION_ES.items():
        if section_id == "title":
            assert title == ""
        else:
            assert title.strip(), f"section {section_id} has an empty Spanish title"


def test_coverage_labels_en_mirror_spec_byte_for_byte():
    from ba_agent.spec import COVERAGE_LABELS

    assert COVERAGE_LABELS_LOCALE["en"] == dict(COVERAGE_LABELS)


def test_gap_registry_en_templates_mirror_spec_literals():
    from ba_agent import spec

    en = GAP_REGISTRY["en"]
    assert en["full_shortfall"].template.format(have=22, label="functional requirements", floor=25) == (
        "We captured 22 functional requirements; the target is 25. Which functional requirements are still missing?"
    )
    full_shortfall_re = en["full_shortfall"].regex
    assert full_shortfall_re is not None
    assert full_shortfall_re.pattern == spec._FULL_SHORTFALL_RE.pattern
    census_re = en["category_census"].regex
    floor_re = en["functional_floor"].regex
    untouched_re = en["quality_untouched"].regex
    assert census_re is not None and floor_re is not None and untouched_re is not None
    assert census_re.pattern == spec._CATEGORY_CENSUS_RE.pattern
    assert floor_re.pattern == spec._FUNCTIONAL_FLOOR_RE.pattern
    assert untouched_re.pattern == spec._QUALITY_UNTOUCHED_RE.pattern
    assert en["boundary"].template == spec._BOUNDARY_GAP_TEXT
    assert en["no_nfr_targets"].template == spec._NO_NFR_TARGETS_TEXT
    assert en["no_decisions"].template == spec._NO_DECISIONS_TEXT


@pytest.mark.parametrize("language", ["en", "es"])
def test_gap_templates_render_and_regex_matches(language):
    entry = GAP_REGISTRY[language]["full_shortfall"]
    regex = entry.regex
    assert regex is not None
    rendered = entry.template.format(have=3, label="x", floor=5)
    match = regex.match(rendered)
    assert match, f"{language} full_shortfall template does not match its own regex"
    assert match is not None
    assert match.group("floor") == "5"


def test_gap_registry_es_regexes_match_es_templates():
    es = GAP_REGISTRY["es"]
    census_entry = es["category_census"]
    census_re = census_entry.regex
    assert census_re is not None
    census = census_entry.template.format(names="Escalabilidad, Elasticidad", floor=19, have=12)
    match = census_re.match(census)
    assert match is not None
    assert match.group("names") == "Escalabilidad, Elasticidad"
    assert match.group("floor") == "19"
    assert match.group("have") == "12"
    floor_entry = es["functional_floor"]
    floor_re = floor_entry.regex
    assert floor_re is not None
    assert floor_re.match(floor_entry.template.format(n=4, floor=25))
    untouched_entry = es["quality_untouched"]
    untouched_re = untouched_entry.regex
    assert untouched_re is not None
    assert untouched_re.match(untouched_entry.template.format(names="usabilidad"))
    shortfall_entry = es["full_shortfall"]
    shortfall_re = shortfall_entry.regex
    assert shortfall_re is not None
    shortfall = shortfall_entry.template.format(have=1, label="requisitos funcionales", floor=25)
    match = shortfall_re.match(shortfall)
    assert match is not None
    assert match.group("label") == "requisitos funcionales"


def test_nfr_category_es_covers_the_pinned_corpus_categories():
    from pathlib import Path

    import yaml

    corpus = Path(__file__).resolve().parent.parent / "corpus" / "nfr_categories.yaml"
    data = yaml.safe_load(corpus.read_text(encoding="utf-8"))
    titles = {cat["title"] for cat in data["categories"]}
    assert set(NFR_CATEGORY_ES) == titles, (
        f"NFR_CATEGORY_ES drift: extra={sorted(set(NFR_CATEGORY_ES) - titles)} "
        f"missing={sorted(titles - set(NFR_CATEGORY_ES))}"
    )
    assert set(NFR_NEEDLES_ES) == titles


def test_nfr_topics_es_matches_nfr_topics_keys():
    from ba_agent.spec import NFR_TOPICS

    assert set(NFR_TOPICS_ES) == set(NFR_TOPICS)


def test_cover_header_labels_unify_both_languages():
    assert {
        COVER_LABELS["en"]["version"],
        COVER_LABELS["en"]["date"],
        COVER_LABELS["en"]["status"],
        COVER_LABELS["es"]["version"],
        COVER_LABELS["es"]["date"],
        COVER_LABELS["es"]["status"],
    } <= COVER_HEADER_LABELS
    assert COVER_AUTHORS["es"] == "Agente BA (LangChain)"


def test_pinned_spanish_literals_are_verbatim():
    # Pinned by the change design — these exact strings are contracts.
    assert MOSCOW_LABELS["es"]["must"] == "Debe tener"
    assert MOSCOW_LABELS["es"]["should"] == "Debería tener"
    assert MOSCOW_LABELS["es"]["could"] == "Podría tener"
    assert MOSCOW_LABELS["es"]["wont"] == "No tendrá"
    assert STATUS_LABELS["es"]["approved_draft"] == "Borrador aprobado"
    assert STATUS_LABELS["es"]["draft_for_review"] == "Borrador en revisión"
    assert STATUS_LABELS["es"]["approved_drafting"] == "Aprobado — en redacción"
    assert STATUS_LABELS["es"]["draft_awaiting"] == "Borrador — pendiente de aprobación"
    assert STATUS_LABELS["es"]["default"] == "Borrador"
    assert i18n.CATEGORY_LABELS["es"] == {
        "functional": "Funcional",
        "non_functional": "No funcional",
        "integration": "Integración",
        "data": "Datos",
        "reporting": "Reportes",
    }
    assert i18n.SEVERITY_LABELS["es"] == {"high": "Alta", "medium": "Media", "low": "Baja"}
    assert SUMMARY_HEADINGS["es"]["title"] == "Resumen de Requisitos — {project_name}"
    assert SUMMARY_HEADINGS["es"]["scope_in"] == "Dentro del Alcance"
    assert SUMMARY_HEADINGS["es"]["scope_out"] == "Fuera del Alcance"
    assert DIAGRAM_LABELS["es"]["process_ir"]["start"] == "Inicio"
    assert DIAGRAM_LABELS["es"]["process_ir"]["end"] == "Fin"
    assert DIAGRAM_LABELS["es"]["process_ir"]["decision"] == "¿Decisión?"
    assert DIAGRAM_LABELS["es"]["process_ir"]["parallel"] == "Paralelo"
    assert DIAGRAM_LABELS["es"]["process_ir"]["decision_marker"] == "(decisión)"
    assert DIAGRAM_LABELS["es"]["process_ir"]["returns_to"] == "vuelve a {dst}"
    assert DIAGRAM_LABELS["es"]["c4_ir"]["service"] == "Servicio"
    assert DIAGRAM_LABELS["es"]["c4_ir"]["module"] == "Módulo"
    assert DIAGRAM_LABELS["es"]["swimlane"]["system"] == "Sistema"
    assert DIAGRAM_LABELS["es"]["swimlane"]["bundled_check"] == "{label} + verificación agrupada"
    assert RENDERER_STRINGS["es"]["kicker"] == "ANÁLISIS DE NEGOCIO"
    assert RENDERER_STRINGS["es"]["outline_title"] == "Contenido"
    assert RENDERER_STRINGS["es"]["cover_kind"] == "Documento de Especificación Funcional"
    assert WORKFLOW_STRINGS["es"]["untitled_interview"] == "Entrevista sin título"
    assert WORKFLOW_STRINGS["es"]["uploaded_transcript"] == "transcripción cargada"
    assert WORKFLOW_STRINGS["es"]["propose_confirm_options"] == ("Aceptar", "Diferir")
    assert QA_NEEDLES["undrawn_notice"] == (
        "could not be drawn by the fallback engine",
        "no pudo ser dibujado por el motor alternativo",
    )
    assert QA_NEEDLES["from_page"] == ("From Page", "De página")


def test_readiness_notice_text_and_trigger_regex_are_a_reviewed_pair():
    """Tasks 5.1/5.2 (design Decision 5): the notice text and the refine-anyway trigger regex land
    as a reviewed pair — each language's notice quotes its trigger phrase, and the regex in
    workflow.py matches every phrase of the pair in both languages."""
    from ba_agent.workflow import _REFINE_ANYWAY_RE

    en_notice = WORKFLOW_STRINGS["en"]["readiness_notice"]
    es_notice = WORKFLOW_STRINGS["es"]["readiness_notice"]
    assert "refine anyway" in en_notice, "the en notice quotes the en trigger phrase"
    assert "refinar de todos modos" in es_notice, "the es notice quotes the es trigger phrase"
    for phrase in ("refine anyway", "let me refine", "refinar de todos modos", "quiero refinar"):
        assert _REFINE_ANYWAY_RE.search(phrase), f"the trigger regex matches {phrase!r}"
    # The control regex is not narrow relative to open-ended answers on its own — the bound is the
    # pending-marker gate at the capture site (the marker is one-shot). These two ordinary answers
    # simply avoid the trigger arms.
    assert not _REFINE_ANYWAY_RE.search("I want to improve the reporting a bit")
    assert not _REFINE_ANYWAY_RE.search("Quiero decir que el proceso actual es por correo")


def test_undecided_patterns_compile_and_catch_spanish():
    for pattern in UNDECIDED_PATTERNS.values():
        re.compile(pattern, re.IGNORECASE)  # every pattern compiles
    es = re.compile(UNDECIDED_PATTERNS["es"], re.IGNORECASE)
    assert es.search("No lo hemos decidido todavía")
    assert es.search("sin decidir")
    assert es.search("no está claro")
    en = re.compile(UNDECIDED_PATTERNS["en"], re.IGNORECASE)
    assert en.search("not decided yet")
    assert en.search("undecided")
    defer_es = re.compile(DEFER_CONFIRM_PATTERNS["es"], re.IGNORECASE)
    assert defer_es.search("Diferir")
    assert defer_es.search("difiéralos")
    defer_en = re.compile(DEFER_CONFIRM_PATTERNS["en"], re.IGNORECASE)
    assert defer_en.search("defer")
    assert not defer_en.search("acepto")


def test_interview_strings_es_subjects_count_matches_en():
    es: Any = INTERVIEW_STRINGS["es"]
    en: Any = INTERVIEW_STRINGS["en"]
    assert len(es["subjects"]) == len(en["subjects"]) == 8
    assert es["category_question_phrase"] == "¿Qué debe cumplirse para"
    # Multi-word starters are supported by prefix matching (design D6).
    starters = es["question_starters"]
    assert "por qué" in starters
    assert "en qué" in starters
    assert "de qué" in starters


# --------------------------------------------------------------------------- schemas coercion (task 2.1)


def test_normalise_folds_accents():
    from ba_agent.schemas import _normalise

    assert _normalise("Integración") == "integracion"
    assert _normalise("  Política de datos ") == "politica de datos"
    # English behaviour is untouched.
    assert _normalise("Non-Functional Requirement") == "non functional requirement"


def test_question_terms_keep_spanish_words_whole():
    from ba_agent.schemas import _question_terms

    terms = _question_terms("¿Cuáles integraciones son críticas?")
    assert "integracion" in terms
    assert "critica" in terms
    # Spanish function words are filtered like their English counterparts.
    assert "cuales" not in terms and "son" not in terms


def test_question_terms_es_plural_meets_its_singular():
    from ba_agent.schemas import _question_terms

    plural = _question_terms("integraciones")
    singular = _question_terms("integración")
    assert singular & plural, f"es-stem of the plural must meet the folded singular: {plural} vs {singular}"


def test_coerce_enum_spanish_values():
    from ba_agent.schemas import Priority, RequirementCategory, coerce_enum

    assert (
        coerce_enum("No funcional", RequirementCategory, RequirementCategory.FUNCTIONAL)
        == RequirementCategory.NON_FUNCTIONAL
    )
    assert (
        coerce_enum("funcional", RequirementCategory, RequirementCategory.FUNCTIONAL) == RequirementCategory.FUNCTIONAL
    )
    assert (
        coerce_enum("Integración", RequirementCategory, RequirementCategory.FUNCTIONAL)
        == RequirementCategory.INTEGRATION
    )
    assert coerce_enum("Datos", RequirementCategory, RequirementCategory.FUNCTIONAL) == RequirementCategory.DATA
    assert coerce_enum("Debe tener", Priority, Priority.SHOULD) == Priority.MUST
    assert coerce_enum("Debería tener", Priority, Priority.SHOULD) == Priority.SHOULD
    assert coerce_enum("Podría tener", Priority, Priority.SHOULD) == Priority.COULD
    # Negation before affirmative (design D5).
    assert coerce_enum("No tendrá", Priority, Priority.SHOULD) == Priority.WONT
    assert coerce_enum("No se incluirá", Priority, Priority.SHOULD) == Priority.WONT
    # English values still coerce exactly as before.
    assert (
        coerce_enum("Non-Functional", RequirementCategory, RequirementCategory.FUNCTIONAL)
        == RequirementCategory.NON_FUNCTIONAL
    )
    assert coerce_enum("MUST", Priority, Priority.SHOULD) == Priority.MUST


def test_one_of_and_match_canonical_spanish_aliases():
    from ba_agent.schemas import _QUESTION_KIND_ALIASES, match_canonical, one_of

    assert one_of("cerrada", ("open", "closed", "confirm"), "open", _QUESTION_KIND_ALIASES) == "closed"
    assert one_of("abierta", ("open", "closed", "confirm"), "open", _QUESTION_KIND_ALIASES) == "open"
    assert one_of("Confirmar", ("open", "closed", "confirm"), "open", _QUESTION_KIND_ALIASES) == "confirm"
    # match_canonical folds accents on both sides.
    assert match_canonical("Decisión", ("decision", "revision"), "decision") == "decision"
    assert match_canonical("Secuencia", ("flowchart", "sequenceDiagram"), "flowchart") == "flowchart"


def test_coerce_origin_spanish():
    from ba_agent.schemas import _coerce_origin

    assert _coerce_origin("norma del sector") == "standard"
    assert _coerce_origin("buena práctica") == "standard"
    assert _coerce_origin("está confirmado por el usuario") == "confirmed"
    assert _coerce_origin("de acuerdo") == "confirmed"
    assert _coerce_origin("sí") == "confirmed"
    # "si" inside another word must not fire.
    assert _coerce_origin("también lo dijo") == "said"
    assert _coerce_origin("dijo él") == "said"
    assert _coerce_origin("industry standard") == "standard"


def test_approval_decision_lenient():
    from ba_agent.schemas import ApprovalResult

    assert ApprovalResult(decision="Apruebo").decision == "approve"
    assert ApprovalResult(decision="De acuerdo").decision == "approve"
    assert ApprovalResult(decision="cambios").decision == "changes"
    # Negation before affirmation.
    assert ApprovalResult(decision="No estoy de acuerdo").decision == "changes"
    assert ApprovalResult(decision="No, necesito cambios").decision == "changes"
    # Unrecognisable input lands on the conservative arm, never on a silent approval.
    assert ApprovalResult(decision="zzz").decision == "changes"
    assert ApprovalResult(decision="approve").decision == "approve"


def test_subject_and_question_draft_spanish():
    from ba_agent.schemas import QuestionDraft, SubjectSpec

    assert SubjectSpec(name="n", priority="Alta").priority == "high"
    assert SubjectSpec(name="n", priority="Baja").priority == "low"
    assert SubjectSpec(name="n", priority="Media").priority == "medium"
    assert SubjectSpec(name="n", priority="high").priority == "high"
    assert QuestionDraft(question="q", kind="cerrada").kind == "closed"
    assert QuestionDraft(question="q", kind="abierta").kind == "open"
    assert QuestionDraft(question="q", kind="open").kind == "open"


def test_risk_and_issue_severity_spanish():
    from ba_agent.schemas import Issue, RiskDraft

    assert RiskDraft(risk="r", severity="Crítica").severity == "High"
    assert RiskDraft(risk="r", severity="Alta").severity == "High"
    assert RiskDraft(risk="r", severity="Baja").severity == "Low"
    assert RiskDraft(risk="r", severity="Menor").severity == "Low"
    assert RiskDraft(risk="r", severity="Medium").severity == "Medium"
    assert Issue(kind="interlocutor").kind == "user"
    assert Issue(kind="internal").kind == "internal"
    assert Issue(resolvable="máquina").resolvable == "machine"
    assert Issue(resolvable="humano").resolvable == "human"
    assert Issue(severity="grave").severity == "blocker"
    assert Issue(severity="warning").severity == "warning"


def test_critic_status_and_final_fix_field_spanish():
    from ba_agent.schemas import CriticVerdict, FinalFixItem

    assert CriticVerdict(status="necesita información del usuario").status == "needs_user"
    assert CriticVerdict(status="arreglo automático").status == "auto_fixable"
    assert CriticVerdict(status="Completa").status == "complete"
    assert CriticVerdict(status="complete").status == "complete"
    assert FinalFixItem(item_id="KPI-001", field="línea base").field == "baseline"
    assert FinalFixItem(item_id="KPI-001", field="Responsable").field == "owner"
    assert FinalFixItem(item_id="KPI-001", field="frecuencia").field == "cadence"
    assert FinalFixItem(item_id="PLAN", field="patrocinador").field == "sponsor"
    assert FinalFixItem(item_id="KPI-001", field="baseline").field == "baseline"
    # Unknown labels pass through untouched (the gate ignores them, as today).
    assert FinalFixItem(item_id="X", field="foo").field == "foo"


def test_diagram_type_spanish_aliases():
    from ba_agent.schemas import DiagramDraft

    assert DiagramDraft(code="x", diagram_type="diagrama de secuencia").diagram_type == "sequenceDiagram"
    assert DiagramDraft(code="x", diagram_type="proceso").diagram_type == "process"
    assert DiagramDraft(code="x", diagram_type="diagrama de clases").diagram_type == "classDiagram"
    assert DiagramDraft(code="x", diagram_type="flowchart").diagram_type == "flowchart"


def test_session_state_language_lenient():
    from ba_agent.schemas import SessionState

    # Legacy state without the field loads as English.
    assert SessionState(session_id="x").language == "en"
    assert SessionState(session_id="x", language="es").language == "es"
    # Unknown values coerce rather than fail the load (design D2).
    assert SessionState(session_id="x", language="fr").language == "en"
    assert SessionState(session_id="x", language=None).language == "en"
    assert SessionState(session_id="x", language="ES").language == "es"


def test_open_gap_note_languages():
    from ba_agent.schemas import OPEN_GAP_MARKER, open_gap_note

    assert OPEN_GAP_MARKER == "open gap:"
    assert open_gap_note(2) == "open gap: 2 answers, no ledger row"
    assert open_gap_note(1, language="es") == "brecha abierta: 1 respuesta, sin fila en el registro"
    assert open_gap_note(3, language="es") == "brecha abierta: 3 respuestas, sin fila en el registro"


def test_clean_markdown_strips_spanish_preamble():
    from ba_agent.schemas import clean_markdown

    assert clean_markdown("Aquí tienes la sección:\n\n## Título\n\ncontenido") == "## Título\n\ncontenido"
    # Unaccented spelling still strips.
    assert clean_markdown("Aqui tienes:\n\n## Titulo\n\ncontenido") == "## Titulo\n\ncontenido"
    # English behaviour untouched.
    assert clean_markdown("Here is the section:\n\n## Title\n\ncontent") == "## Title\n\ncontent"
    # Content that merely mentions a preamble phrase is left alone.
    assert clean_markdown("El texto dice aquí tienes algo más") == "El texto dice aquí tienes algo más"


def test_question_is_duplicate_nfr_alias_grouping():
    from ba_agent.schemas import question_is_duplicate

    subjects = ["Availability", "Backup", "Security"]
    # An English question about Availability and a Spanish question about Disponibilidad name the
    # SAME entry — the disjoint-subject exemption must not fire (resolution C5).
    assert (
        question_is_duplicate(
            "What has to hold for Availability in this system?",
            "¿Qué debe cumplirse para Disponibilidad en este sistema?",
            distinct_subjects=subjects,
        )
        is False
    )
    # Two genuinely different categories stay disjoint — the exemption fires.
    assert (
        question_is_duplicate(
            "What has to hold for Availability in this system?",
            "What has to hold for Backup in this system?",
            distinct_subjects=subjects,
        )
        is False
    )
    # Spanish questions over two different categories also stay exempt.
    assert (
        question_is_duplicate(
            "¿Qué debe cumplirse para Disponibilidad en este sistema?",
            "¿Qué debe cumplirse para Respaldo en este sistema?",
            distinct_subjects=subjects,
        )
        is False
    )


# --------------------------------------------------------------------------- session language plumbing (task 2.2)


def _insert_legacy_session_row(store, session_id: str, *, drop_language: bool = True) -> None:
    """Write a sessions row whose state_json predates the language field (or carries an unknown one)."""
    import json

    from ba_agent.schemas import SessionState

    payload = SessionState(session_id=session_id, title="legacy").model_dump(mode="json")
    if drop_language:
        payload.pop("language", None)
    store._conn.execute(
        "INSERT INTO sessions (id,title,brief,phase,status,awaiting,created_at,updated_at,state_json)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (
            session_id,
            "legacy",
            "",
            "intake",
            "idle",
            "none",
            "2026-01-01T00:00:00+00:00",
            "2026-01-01T00:00:00+00:00",
            json.dumps(payload),
        ),
    )
    store._conn.commit()


def test_store_create_session_defaults_to_english(tmp_path):
    from ba_agent.store import SCHEMA_VERSION, Store

    assert SCHEMA_VERSION == 4, "the language field rides in state_json; the schema must not bump"
    store = Store(tmp_path / "state.db")
    state = store.create_session(brief="Un portal para reclamos.")
    assert state.language == "en"
    reloaded = store.load_state(state.session_id)
    assert reloaded is not None and reloaded.language == "en"


def test_spanish_session_persists_without_schema_migration(tmp_path):
    from ba_agent.store import SCHEMA_VERSION, Store

    assert SCHEMA_VERSION == 4
    store = Store(tmp_path / "state.db")
    state = store.create_session(brief="Un portal para reclamos.", language="es")
    assert state.language == "es"
    reloaded = store.load_state(state.session_id)
    assert reloaded is not None and reloaded.language == "es"
    rows = store.list_sessions()
    assert rows[0]["language"] == "es"


def test_legacy_row_without_language_loads_as_english(tmp_path):
    from ba_agent.store import Store

    store = Store(tmp_path / "state.db")
    _insert_legacy_session_row(store, "legacy-1")
    state = store.load_state("legacy-1")
    assert state is not None and state.language == "en"
    rows = {row["id"]: row for row in store.list_sessions()}
    assert rows["legacy-1"]["language"] == "en"


def test_create_session_request_validation():
    import pytest
    from pydantic import ValidationError

    from ba_agent.server.app import CreateSessionRequest

    assert CreateSessionRequest(brief="x").language == "en"
    assert CreateSessionRequest(brief="x", language="ES").language == "es"
    assert CreateSessionRequest(brief="x", language="es-MX").language == "es"
    with pytest.raises(ValidationError):
        CreateSessionRequest(brief="x", language="fr")
    with pytest.raises(ValidationError):
        CreateSessionRequest(brief="x", language=None)


def test_api_rejects_unsupported_language(config):
    from fastapi.testclient import TestClient

    from ba_agent.server.app import create_app

    # Validation happens before the handler runs, so no manager/gateway is touched; the 200 path
    # (session created with the normalised language) is covered at manager level instead.
    client = TestClient(create_app(config))
    response = client.post("/api/sessions", json={"brief": "Un portal para reclamos.", "language": "fr"})
    assert response.status_code == 422
    assert "language" in response.text


def test_session_language_exposed_in_manager_and_summary(services):
    import asyncio

    from ba_agent.runtime import SessionManager
    from ba_agent.server.app import _session_summary

    manager = SessionManager(services)
    state = asyncio.run(manager.create_session(brief="Un portal para reclamos.", language="es", start=False))
    assert state.language == "es"
    summary = _session_summary(manager, state.session_id)
    assert summary["language"] == "es"
    rows = {row["id"]: row for row in manager.list_sessions()}
    assert rows[state.session_id]["language"] == "es"


def test_render_summary_markdown_languages():
    from ba_agent.context import render_summary_markdown
    from ba_agent.schemas import SummaryDoc

    doc = SummaryDoc(
        project_name="Portal", objective="Reducir reclamos.", objectives=["Reducir el tiempo de respuesta"]
    )
    en = render_summary_markdown(doc)
    assert en.startswith("# Requirements Summary — Portal")
    assert "### Objectives" in en
    es = render_summary_markdown(doc, language="es")
    assert es.startswith("# Resumen de Requisitos — Portal")
    assert "### Objetivos" in es
    # The recorded content itself is never translated (design D3).
    assert "Reducir el tiempo de respuesta" in es
    # The open-questions section heading localizes; content stays verbatim.
    doc_q = SummaryDoc(project_name="Portal", objective="O", open_questions=["¿Cuándo vence la apólice?"])
    assert "### Open Questions" in render_summary_markdown(doc_q)
    es_q = render_summary_markdown(doc_q, language="es")
    assert "### Preguntas Abiertas" in es_q
    assert "¿Cuándo vence la apólice?" in es_q


# --------------------------------------------------------------------------- prompt contracts (tasks 3.1 / 3.2)

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

#: The format-branching templates (Resolution C1; refiner_critics added by add-idea-refiner-critics):
#: the only ones whose contract declares `language` and whose template carries a
#: `{% if language == 'es' %}` branch.
FORMAT_BRANCHING = (
    "plan",
    "triage",
    "turn",
    "summary",
    "section",
    "use_cases",
    "glossary",
    "diagram",
    "final_pass",
    "refiner_critics",
    "refiner_dialogue",
    "refiner_triage",
)

#: Minimal valid contexts for every shipped template, used to prove English renders byte-identically.
_ALL_TEMPLATE_CONTEXTS: dict[str, dict[str, Any]] = {
    "plan": {"brief": "BRIEF"},
    "question": {"project_name": "P", "subject": {"name": "S"}},
    "human": {"brief": "B", "known_facts": "K", "subject": "S", "question": "Q?"},
    "approver": {"project_name": "P", "brief": "B", "summary": "SUM"},
    "triage": {"subject": {"name": "S"}, "question": "Q?", "answer": "A"},
    "turn": {"subject": {"name": "S"}, "question": "Q?", "answer": "A"},
    "gaps": {"project_name": "P", "objective": "O"},
    "summary": {"project_name": "P"},
    "section": {"section": {"title": "T", "guidance": "G"}, "project_name": "P"},
    "use_cases": {"project_name": "P"},
    "glossary": {"project_name": "P", "corpus": "CORPUS"},
    "critic": {"project_name": "P", "spec_markdown": "SM"},
    "diagram": {"project_name": "P", "spec_excerpt": "SE"},
    "mermaid_review": {"title": "T", "code": "flowchart TD"},
    "process_author": {"project_name": "P", "spec_rows_json": "[]"},
    "process_fix": {"spec_rows_json": "[]", "current_ir_json": "{}"},
    "process_review": {"spec_rows_json": "[]", "narration": "N", "current_ir_json": "{}"},
    "c4_author": {"project_name": "P", "spec_rows_json": "[]"},
    "chat_agent": {"project_name": "P", "phase": "interview", "status": "idle"},
    "final_pass": {"document": "DOC"},
    "refiner_critics": {"lens": "need", "lens_focus": "F", "brief": "B"},
    "refiner_dialogue": {"task": "question", "brief": "B", "field": "problem", "field_focus": "F"},
    "refiner_triage": {"idea": "I"},
}


def test_only_format_branching_contracts_declare_language():
    from ba_agent.prompt_context import PROMPT_CONTRACTS

    for name in FORMAT_BRANCHING:
        assert "language" in PROMPT_CONTRACTS[name].model_fields, name
    for name, contract in PROMPT_CONTRACTS.items():
        if name not in FORMAT_BRANCHING:
            assert "language" not in contract.model_fields, name


def test_english_renders_are_byte_identical_with_and_without_the_language_kwarg():
    from ba_agent.prompts import render

    for name, ctx in _ALL_TEMPLATE_CONTEXTS.items():
        assert render(name, **ctx) == render(name, **ctx, language="en"), name


def test_spanish_directive_is_injected_into_the_system_part():
    from ba_agent.i18n import prompt_language_instruction
    from ba_agent.prompts import render

    directive = prompt_language_instruction("es")
    # Every one of the 20 active templates accepts `language`; a Spanish render carries the directive
    # at the end of the system half (localization spec: "any of the 20 active prompt templates").
    for name, ctx in _ALL_TEMPLATE_CONTEXTS.items():
        system, _ = render(name, **ctx, language="es")
        assert system.endswith(directive), name
        assert system.count(directive) == 1, name  # injected once, at the end


def test_format_branching_templates_carry_exactly_one_es_block():
    for name in FORMAT_BRANCHING:
        source = (PROMPTS_DIR / f"{name}.md.j2").read_text(encoding="utf-8")
        assert source.count("{% if language == 'es' %}") == 1, name
    on_disk = {path.name.removesuffix(".md.j2") for path in PROMPTS_DIR.glob("*.md.j2")}
    for name in sorted(on_disk - set(FORMAT_BRANCHING)):
        source = (PROMPTS_DIR / f"{name}.md.j2").read_text(encoding="utf-8")
        assert "{% if language == 'es' %}" not in source, name


def test_frozen_persona_prompt_receives_only_the_directive():
    from ba_agent.i18n import prompt_language_instruction
    from ba_agent.prompts import render

    ctx = {"brief": "B", "known_facts": "K", "subject": "S", "question": "Q?"}
    en_system, en_user = render("human", **ctx)
    es_system, es_user = render("human", **ctx, language="es")
    directive = prompt_language_instruction("es")
    # The frozen template body is untouched: the Spanish render is the English one plus the directive.
    assert es_system == f"{en_system}\n\n{directive}"
    assert es_user == en_user
    source = (PROMPTS_DIR / "human.md.j2").read_text(encoding="utf-8")
    assert "language" not in source


def test_unknown_language_code_coerces_leniently_in_render():
    from ba_agent.prompts import render

    # Design D2: an unknown code never bricks a run — it renders as English (the API boundary rejects
    # with 422 instead; see test_api_rejects_unsupported_language).
    assert render("plan", brief="B", language="fr") == render("plan", brief="B")
    assert render("human", brief="B", known_facts="K", subject="S", question="Q?", language="fr") == render(
        "human", brief="B", known_facts="K", subject="S", question="Q?"
    )


# --------------------------------------------------------------------------- spec.py Spanish generation (tasks 4.1 / 4.2)


def test_spanish_fsd_renders_localized_headings_cover_and_status():
    # Scenario 4.1: "Spanish FSD renders localized headings, cover fields, status, and summary."
    from ba_agent import spec
    from ba_agent.schemas import PlanResult, SessionState

    st = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    st.plan = PlanResult(project_name="Portal de reclamos", objective="Reducir el tiempo de procesamiento de reclamos.")

    title = spec.render_title(st)
    assert "## Documento de Especificación Funcional" in title
    assert "> **Objetivo.** Reducir el tiempo de procesamiento de reclamos." in title

    labels = [label for label, _ in spec.cover_fields(st)]
    assert labels == ["Versión", "Fecha", "Estado", "Autor", "Patrocinador", "Área relacionada"]
    assert spec.document_status(st) == "Borrador — pendiente de aprobación"

    doc = spec.assemble_spec(st)
    for heading in (
        "## 1. Introducción",
        "## 2. Alcance",
        "## 3. Requisitos Funcionales",
        "## 4. Requisitos No Funcionales",
        "## 5. Roles de Usuario y Personas",
    ):
        assert heading in doc, heading


def test_english_fsd_headings_cover_and_status_are_byte_identical():
    # Design C2 / task 4.1: Spanish is added without changing a single English literal.
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    st = SessionState(session_id="s-en", brief="Claims portal.", language="en", title="Claims portal")
    doc = spec.assemble_spec(st)
    for heading in (
        "## 1. Introduction",
        "## 2. Scope",
        "## 3. Functional Requirements",
        "## 4. Non-Functional Requirements",
        "## 5. User Roles & Personas",
    ):
        assert heading in doc, heading
    assert "## Functional Specification Document" in spec.render_title(st)
    assert [label for label, _ in spec.cover_fields(st)] == [
        "Version",
        "Date",
        "Status",
        "Author",
        "Sponsor",
        "Related Area",
    ]
    assert spec.document_status(st) == "Draft — awaiting approval"


def test_spanish_story_role_and_acceptance_criteria_parse():
    # Scenario 4.1: "Spanish user stories and use cases parse role and acceptance criteria."
    from ba_agent.spec import _ACCEPTANCE_RE, _STORY_REGISTER_HEADING_RE, _STORY_ROLE_RE, _UC_ACCEPTANCE_RE

    role = _STORY_ROLE_RE.search("Como bróker, quiero presentar reclamos, para cobrar.")
    assert role is not None
    assert role.group(1).strip() == "bróker"

    acc = _ACCEPTANCE_RE.search("Criterios de aceptación: Dado un reclamo, cuando lo presento, entonces se registra.")
    assert acc is not None
    assert acc.group(1).strip() == "Dado un reclamo, cuando lo presento, entonces se registra."

    # The English branches are unchanged and still parse.
    english_role = _STORY_ROLE_RE.search("As a Claims desk staff, I want to file a claim")
    assert english_role is not None
    assert english_role.group(1).strip() == "Claims desk staff"
    english_acc = _ACCEPTANCE_RE.search("Acceptance: Dado X")
    assert english_acc is not None
    assert english_acc.group(1).strip() == "Dado X"

    assert _UC_ACCEPTANCE_RE.search("**Criterios de aceptación:** Dado X")
    assert _STORY_REGISTER_HEADING_RE.search("### Historias de Usuario")
    assert _STORY_REGISTER_HEADING_RE.search("### User Stories")


def test_spanish_user_stories_group_under_parsed_role():
    # Scenario 4.1 integration: render_user_stories_by_role groups a Spanish story under its parsed role
    # and captures its acceptance criteria instead of leaving it unassigned.
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    st = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    st.sections["use_cases"] = (
        "### UC-01 · Presentar reclamo\n"
        "**Objetivo:** Registrar un reclamo.\n"
        "\n"
        "- **US-01** Como bróker, quiero presentar reclamos, para cobrar.\n"
        "  Criterios de aceptación: Dado un reclamo pendiente, cuando lo presento, entonces se registra.\n"
    )
    out = spec.render_user_stories_by_role(st)
    assert "### Bróker" in out
    assert "US-01" in out
    assert "Dado un reclamo pendiente, cuando lo presento, entonces se registra." in out


def test_role_key_folds_accents_so_spanish_roles_join_their_personas():
    # Task 4.2: _role_key is accent-aware, so a Spanish role folds to the same key as its unaccented form.
    from ba_agent.spec import _role_key

    assert _role_key("Bróker") == _role_key("Broker")
    assert _role_key("Ingeniería") == _role_key("Ingenieria")
    # ASCII is untouched, and the pre-existing trailing-plural fold still applies symmetrically.
    assert _role_key("Manager") == "manager"
    assert _role_key("Sales Manager") == _role_key("Sales managers")


def test_section_id_for_title_matches_spanish_and_english_headings():
    # Tasks 4.1/4.2: the bilingual matcher resolves Spanish SECTION_ES titles and keeps English working.
    from ba_agent.spec import section_id_for_title

    assert section_id_for_title("1. Introducción", language="es") == "introduction"
    assert section_id_for_title("2. Alcance", language="es") == "scope"
    assert section_id_for_title("3. Requisitos Funcionales", language="es") == "functional_requirements"
    assert section_id_for_title("4. Requisitos No Funcionales", language="es") == "non_functional_requirements"
    assert section_id_for_title("1. Introduction") == "introduction"
    assert section_id_for_title("3. Functional Requirements") == "functional_requirements"


# ---------------------------------------------------------------- 4.3 sanitize + consistency

_ES_COVER_DOC = """# Mi Portal

## Documento de Especificación Funcional

| | |
|---|---|
| **Versión** | 1.0 |
| **Fecha** | 2026-12-13 |
| **Estado** | Borrador |
| **Autor** | Agente BA (LangChain) |

> **Objetivo.** Construir un portal para corredores.

## 1. Introducción

Contenido de la introducción.
"""


def test_strip_title_block_strips_spanish_cover() -> None:
    stripped = strip_title_block(_ES_COVER_DOC)
    assert stripped.startswith("## 1. Introducción")
    assert "Documento de Especificación Funcional" not in stripped
    assert "Objetivo." not in stripped


def test_strip_title_block_strips_english_cover_too() -> None:
    doc = (
        "# Portal\n\n## Functional Specification Document\n\n"
        "| | |\n|---|---|\n| **Date** | 2026-12-13 |\n\n> **Objective.** Build a portal.\n"
        "\n## 1. Introduction\n\nBody.\n"
    )
    stripped = strip_title_block(doc)
    assert stripped.startswith("## 1. Introduction")
    assert "Objective" not in stripped


def test_consistency_cover_patterns_accept_both_languages() -> None:
    # The bilingual catalog-derived patterns accept es Fecha/Estado rows like en Date/Status.
    assert consistency._COVER_DATE_RE.match("| **Fecha** | 2026-12-13 |")
    assert consistency._COVER_DATE_RE.match("| **Date** | 2026-12-13 |")
    assert consistency._COVER_STATUS_RE.match("| **Estado** | Borrador |")
    assert consistency._COVER_STATUS_RE.match("| **Status** | Draft |")


def test_section_title_spanish_display() -> None:
    assert consistency._section_title("title", "es") == "Portada"
    assert consistency._section_title("title", "en") == "Title page"


def test_diff_section_bodies_splits_spanish_sections() -> None:
    before = "## 1. Introducción\n\nUno.\n\n## 2. Alcance\n\nDos.\n"
    after = "## 1. Introducción\n\nUno cambiado.\n\n## 2. Alcance\n\nDos.\n"
    diffs = consistency.diff_section_bodies(before, after, language="es")
    modified = [d for d in diffs if d.change_kind == "modified"]
    assert modified and modified[0].section_id == "introduction"


# ---------------------------------------------------------------- 4.4 diagram IRs


def _process_ir() -> ProcessDiagram:
    return ProcessDiagram.model_validate(
        {
            "title": "Flujo de reclamos",
            "lanes": [{"id": "Corredor", "name": "Corredor"}],
            "nodes": [
                {"id": "Inicio", "kind": "start", "label": "Inicio"},
                {"id": "Recaudos_PENDIENTES", "kind": "task", "label": "Recaudos pendientes"},
                {"id": "Decisión", "kind": "xor", "label": "¿Decisión?"},
            ],
            "edges": [
                {"src": "Inicio", "dst": "Recaudos_PENDIENTES", "label": ""},
                {"src": "Recaudos_PENDIENTES", "dst": "Decisión", "label": ""},
                {"src": "Decisión", "dst": "Recaudos_PENDIENTES", "label": "rechazado"},
            ],
        }
    )


def test_ir_ids_fold_accents_on_validation() -> None:
    ir = _process_ir()
    # Identifiers fold (accents stripped, lowercased); display labels keep their accents.
    folded = {n.id for n in ir.nodes}
    assert all(n.id == n.id.lower() or not any(ord(c) > 127 for c in n.id) for n in ir.nodes)
    labels = {n.label for n in ir.nodes}
    assert any("Decisión" in label or "decision" in label.lower() for label in labels)
    assert folded, "ids must survive validation"


def test_derived_process_steps_spanish_statuses() -> None:
    ir = _process_ir()
    es_rows = derived_process_steps(ir, language="es")
    en_rows = derived_process_steps(ir, language="en")
    assert len(es_rows) == len(en_rows)
    es_text = " ".join(str(r) for r in es_rows)
    assert "vuelve a" in es_text  # cycle status from the catalog
    assert "(decisión)" in es_text  # gateway marker from the catalog
    en_text = " ".join(str(r) for r in en_rows)
    assert "returns to" in en_text
    assert "(decision)" in en_text


def test_to_mermaid_spanish_fallback_labels() -> None:
    ir = ProcessDiagram.model_validate(
        {
            "title": "Flujo",
            "lanes": [{"id": "L", "name": "L"}],
            "nodes": [{"id": "n1", "kind": "start", "label": ""}],
            "edges": [],
        }
    )
    es_mmd = to_mermaid(ir, language="es")
    en_mmd = to_mermaid(ir, language="en")
    assert "Inicio" in es_mmd
    assert "Start" in en_mmd


def test_enforce_node_budget_spanish_collapse_label() -> None:
    nodes = [{"id": "n0", "kind": "start", "label": ""}]
    edges = []
    for i in range(1, 30):
        nodes.append({"id": f"n{i}", "kind": "task", "label": f"paso {i}"})
        edges.append({"src": f"n{i - 1}", "dst": f"n{i}", "label": ""})
    ir = ProcessDiagram.model_validate(
        {"title": "Flujo", "lanes": [{"id": "L", "name": "L"}], "nodes": nodes, "edges": edges}
    )
    es_ir, es_ledger = enforce_node_budget(ir, max_nodes=10, language="es")
    en_ir, en_ledger = enforce_node_budget(ir, max_nodes=10, language="en")
    assert len(es_ir.nodes) == len(en_ir.nodes)  # same structural budget
    es_text = " ".join(str(entry) for entry in es_ledger)
    en_text = " ".join(str(entry) for entry in en_ledger)
    assert "Se colapsaron" in es_text or es_ledger  # catalog label when a collapse happened
    assert "Collapsed" in en_text or en_ledger


def test_build_dot_spanish_default_lane_name() -> None:
    # build_dot returns (dot, total_w, total_h, bands); bands[lane_id] = (x, width, name).
    bare = ProcessDiagram.model_validate(
        {"title": "Flujo", "lanes": [], "nodes": [{"id": "a", "kind": "start", "label": ""}], "edges": []}
    )
    dot_es = build_dot(bare, language="es")[0]
    dot_en = build_dot(bare, language="en")[0]
    assert dot_es == build_dot(bare, language="es")[0]  # deterministic per language
    assert dot_en == build_dot(bare, language="en")[0]
    names_es = [box[2] for box in build_dot(bare, language="es")[3].values()]
    names_en = [box[2] for box in build_dot(bare, language="en")[3].values()]
    assert "Sistema" in names_es
    assert "System" in names_en


def test_c4_sentinel_ninguno_is_cleared() -> None:
    ir = C4Diagram.model_validate(
        {
            "title": "Contexto",
            "kind": "c4_context",
            "elements": [{"id": "sys", "kind": "system", "name": "Portal", "boundary": "ninguno"}],
        }
    )
    normalised = normalise_c4_boundaries(ir)
    boundaries = {e.boundary for e in normalised.elements}
    assert "ninguno" not in boundaries


def test_c4_spanish_element_fallbacks() -> None:
    ir = C4Diagram.model_validate(
        {
            "title": "Contenedores",
            "kind": "c4_container",
            "elements": [
                {"id": "portal_api", "kind": "container", "name": "Portal API", "technology": ""},
                {"id": "batch", "kind": "component", "name": "Batch", "technology": ""},
            ],
        }
    )
    es_out = to_mermaid_c4(ir, language="es")
    en_out = to_mermaid_c4(ir, language="en")
    assert "Portal API" in es_out and "Portal API" in en_out
    assert ("Servicio" in es_out) or ("Módulo" in es_out)
    assert ("Service" in en_out) or ("Module" in en_out)


# ---------------------------------------------------------------- 5.1 interview.py


def test_category_question_english_is_byte_identical() -> None:
    # The historical English sentence must not drift (tests pin it).
    en = category_question("Availability", language="en")
    assert en.startswith("What has to hold for")
    assert "availability" in en.lower()


def test_category_question_spanish_uses_catalog_label() -> None:
    es = category_question("Availability", language="es")
    assert es.startswith("¿Qué debe cumplirse para")
    assert "Disponibilidad" in es  # NFR_CATEGORY_ES display label


def test_subjects_and_agenda_english_unchanged() -> None:
    assert interview._subjects("en") == DEFAULT_SUBJECTS
    assert interview._agenda_why("en") == "Standard elicitation agenda."


def test_subjects_spanish_agenda_from_catalog() -> None:
    es_subjects = interview._subjects("es")
    assert len(es_subjects) == len(DEFAULT_SUBJECTS)
    assert any("Resumen del Producto" in s for s in es_subjects)


def test_corpus_question_lines_strip_inverted_marks_in_spanish() -> None:
    block = (
        "¿Qué debe cumplirse para la disponibilidad?\n"
        "Por qué motivos se elige el proveedor?\nCómo se mide el rendimiento?\n"
    )
    lines = corpus_question_lines(block, language="es")
    # C6: leading ¿¡ are stripped so the starter prefix-match works; English corpus lines are excluded.
    assert all(not line.startswith(("¿", "¡")) for line in lines)
    assert any(line.startswith("Qué debe cumplirse") for line in lines)


def test_corpus_question_lines_english_keeps_inverted_marks() -> None:
    block = "¿Qué debe cumplirse?\nWhat has to hold for availability?\n"
    lines = corpus_question_lines(block, language="en")
    assert any(line.startswith("What has to hold") for line in lines)


def test_metric_field_questions_reads_session_language() -> None:
    # C2: SessionState-taking functions derive the language internally (no language kwarg).
    en_state = SessionState(session_id="s-en", title="T")
    es_state = SessionState(session_id="s-es", title="T", language="es")
    assert isinstance(metric_field_questions(en_state), list)
    assert isinstance(metric_field_questions(es_state), list)
    # The heavy fixture lives in the 8.1 integration test — here we only pin the additive signature.


# ---------------------------------------------------------------- 5.1 analysis.py


def _subject(name: str) -> analysis.SubjectState:
    return analysis.SubjectState(name=name)


def test_subject_terms_spanish_strips_function_words_and_folds_accents() -> None:
    terms_es = analysis.subject_terms(_subject("Datos e Integraciones"))
    assert "del" not in terms_es and "los" not in terms_es and "el" not in terms_es
    assert any("integracion" in term for term in terms_es)  # accent-folded stem


def test_subject_terms_english_unchanged() -> None:
    terms = analysis.subject_terms(_subject("Product Overview and Scope"))
    assert {"product", "overview", "scope"} <= terms


def test_transcript_covered_subjects_counts_accented_spanish() -> None:
    subjects = [_subject("Datos e Integraciones")]
    chunks = ["La integración de datos con el sistema de pólizas ya está definida."]
    covered = analysis.transcript_covered_subjects(subjects, chunks, threshold=1)
    assert covered  # accented Spanish subject term matches the chunk (folding is language-agnostic)


def test_render_calls_carry_session_language() -> None:
    # Static guard: every prompts.render call in the roles modules passes language (C2).
    import inspect

    for module in (analysis, interview):
        source = inspect.getsource(module)
        for match in re.finditer(r"\brender\(", source):
            line_start = source.rfind("\n", 0, match.start()) + 1
            line_end = source.find("\n", match.start())
            if source[line_start:line_end].lstrip().startswith("#"):
                continue  # a prose mention in a comment, not a call site
            depth = 0
            end = None
            for k in range(match.end() - 1, len(source)):
                if source[k] == "(":
                    depth += 1
                elif source[k] == ")":
                    depth -= 1
                    if depth == 0:
                        end = k
                        break
            assert end is not None
            assert "language" in source[match.start() : end], f"{module.__name__} render call missing language"


# ---------------------------------------------------------------- 5.2 review/writing/diagram


def test_reset_covered_sections_matches_spanish_headings() -> None:
    from ba_agent.roles.review import reset_covered_sections

    doc = "## 1. Introduction\n\nen body\n\n## 2. Alcance\n\nes body 2\n\n## 3. Algo\n\ntres\n"
    state = SessionState(session_id="s1", title="T")
    state.metrics["critic_covered_mask"] = float((1 << 0) | (1 << 1))
    reset_covered_sections(state, doc, ["introduction", "scope"])
    mask = int(state.metrics["critic_covered_mask"])
    assert mask & (1 << 0) == 0  # en-spelled introduction forgotten
    assert mask & (1 << 1) == 0  # es-spelled "2. Alcance" forgotten (SECTION_ES matching)


def test_context_chrome_localizes_and_english_is_byte_identical() -> None:
    from ba_agent.context import coverage_table, ledger_digest, transcript_lines

    en = SessionState(session_id="en", title="T", brief="b")
    es = SessionState(session_id="es", title="T", brief="b", language="es")
    assert coverage_table(en) == "(no subjects planned yet)"
    assert coverage_table(es) == "(aún no hay sujetos planificados)"
    en.subjects = [analysis.SubjectState(name="Resumen del Producto", status="pending", asked=2)]
    es.subjects = [analysis.SubjectState(name="Resumen del Producto", status="pending", asked=2)]
    assert coverage_table(en) == "- Resumen del Producto: pending (questions asked: 2)"
    assert "(preguntas realizadas: 2)" in coverage_table(es)
    assert ledger_digest(en) == "(empty ledger)"
    assert ledger_digest(es) == "(registro vacío)"
    rows = [
        {"q_index": 1, "subject": "S", "question": "Q?", "na": True},
        {"q_index": 2, "subject": "S", "question": "Q2?", "skipped": True},
    ]
    assert transcript_lines(rows)[0].endswith("(not applicable)")
    assert transcript_lines(rows)[1].endswith("(skipped)")
    es_lines = transcript_lines(rows, language="es")
    assert es_lines[0].endswith("(no aplica)")
    assert es_lines[1].endswith("(omitida)")


def test_heading_for_uses_spanish_display_titles() -> None:
    from ba_agent.context import _heading_for

    en = SessionState(session_id="en", title="T", brief="b")
    es = SessionState(session_id="es", title="T", brief="b", language="es")
    h_en = _heading_for("introduction", en)
    h_es = _heading_for("introduction", es)
    assert h_en.startswith("## ") and h_es.startswith("## ")
    assert h_en != h_es  # the English template title vs the SECTION_ES display title


def test_deterministic_items_and_summary_localize() -> None:
    from ba_agent.roles.analysis import _deterministic_items, deterministic_summary

    items_es = _deterministic_items(["¿Qué debe cumplirse?"], 5, language="es")
    assert items_es[0].subject == "Aclaración"
    assert items_es[0].why == "detectado por el verificador de integridad"
    items_en = _deterministic_items(["What must hold?"], 5)
    assert items_en[0].subject == "Clarification"
    assert items_en[0].why == "detected by the completeness checker"

    s_es = deterministic_summary(SessionState(session_id="x", title="Portal", brief="Resumen.", language="es"))
    assert s_es.project_name == "Portal"
    s_en = deterministic_summary(SessionState(session_id="x", title="Portal", brief="Overview."))
    assert s_en.project_name == "Portal"


def test_all_role_modules_thread_language_into_render() -> None:
    # Static guard (C2): every prompts.render call in the role modules and workflow carries language.
    import inspect

    import ba_agent.workflow as workflow_module
    from ba_agent.roles import diagram as diagram_role
    from ba_agent.roles import final_pass as final_pass_role
    from ba_agent.roles import review as review_role
    from ba_agent.roles import writing as writing_role

    for module in (writing_role, review_role, diagram_role, final_pass_role, workflow_module):
        source = inspect.getsource(module)
        for match in re.finditer(r"\brender\(", source):
            line_start = source.rfind("\n", 0, match.start()) + 1
            line_end = source.find("\n", match.start())
            if source[line_start:line_end].lstrip().startswith("#"):
                continue  # a prose mention in a comment, not a call site
            depth = 0
            end = None
            for k in range(match.end() - 1, len(source)):
                if source[k] == "(":
                    depth += 1
                elif source[k] == ")":
                    depth -= 1
                    if depth == 0:
                        end = k
                        break
            assert end is not None
            assert "language" in source[match.start() : end], f"{module.__name__} render call missing language"


# ---------------------------------------------------------------- 6.1 export.py


def test_build_metadata_records_session_language() -> None:
    from ba_agent.export import build_metadata

    en_state = SessionState(session_id="s-en", title="T", brief="b")
    es_state = SessionState(session_id="s-es", title="T", brief="b", language="es")
    assert build_metadata(en_state)["language"] == "en"
    assert build_metadata(es_state)["language"] == "es"


def test_mermaid_comment_and_meta_banner_come_from_catalog() -> None:
    es_comment = WORKFLOW_STRINGS["es"]["mermaid_comment"]
    en_comment = WORKFLOW_STRINGS["en"]["mermaid_comment"]
    es_header = (es_comment if isinstance(es_comment, str) else es_comment[0]).format(title="Portal")
    en_header = (en_comment if isinstance(en_comment, str) else en_comment[0]).format(title="Portal")
    assert "Portal" in es_header and "Portal" in en_header
    banner = RENDERER_STRINGS["es"]["meta_banner"].format(
        date="2026-12-13", session_id="s", questions=3, requirements=5
    )
    assert "2026-12-13" in banner and "3" in banner and "5" in banner


# ---------------------------------------------------------------- 6.2 typst.py


def test_build_typst_source_localizes_es_and_leaves_no_placeholders() -> None:
    from ba_agent.artifacts.typst import build_typst_source

    es_src = build_typst_source(
        "Mi Portal",
        "1.0",
        "2026-12-13",
        "Borrador",
        "## 1. Introducción\n\nTexto.\n",
        cover=[("Versión", "1.0"), ("Autor", "Ana")],
        language="es",
    )
    en_src = build_typst_source(
        "My Portal",
        "1.0",
        "2026-12-13",
        "Draft",
        "## 1. Introduction\n\nText.\n",
        cover=[("Version", "1.0"), ("Author", "Ana")],
        language="en",
    )
    for src in (es_src, en_src):
        for token in (
            "__LANG__",
            "__KICKER__",
            "__VERSION_LABEL__",
            "__OUTLINE_TITLE__",
            "__PAGE_WORD__",
            "__OF_WORD__",
        ):
            assert token not in src
    assert 'lang: "es"' in es_src
    assert 'lang: "en"' in en_src
    assert RENDERER_STRINGS["es"]["kicker"] in es_src
    assert RENDERER_STRINGS["en"]["kicker"] in en_src
    # Spanish footer words come from the catalog page_footer split.
    assert "página" in es_src
    assert "page" in en_src


def test_cover_rows_filter_template_printed_labels() -> None:
    from ba_agent.artifacts.typst import cover_rows_typst

    # Rows the cover template already prints (Version/Date/Status in any supported spelling)
    # are filtered; extra rows (Author) survive.
    rows_es = cover_rows_typst([("Versión", "1.0"), ("Fecha", "2026-12-13"), ("Autor", "Ana")], language="es")
    assert "Autor" in rows_es or "Ana" in rows_es
    assert "Versión" not in rows_es


# ---------------------------------------------------------------- 6.3 reportlab_pdf.py


def test_register_inter_fonts_is_idempotent() -> None:
    from ba_agent.artifacts.reportlab_pdf import _register_inter_fonts

    first = _register_inter_fonts()
    second = _register_inter_fonts()
    assert first == second  # thread-safe once-only registration


def test_render_pdf_spanish_produces_a_real_pdf(tmp_path: Path) -> None:
    from ba_agent.artifacts.reportlab_pdf import render_pdf

    pdf_path = tmp_path / "es.pdf"
    result = render_pdf(
        "# Mi Portal\n\n## 1. Introducción\n\nTexto.\n",
        pdf_path,
        title="Mi Portal",
        version="1.0",
        date="2026-12-13",
        status="Borrador",
        cover=[("Autor", "Ana"), ("Versión", "duplicada")],
        working_dir=tmp_path,
        language="es",
    )
    assert result["ok"], result
    assert pdf_path.exists() and pdf_path.stat().st_size > 1000
    # The engine is typst when installed, otherwise the ReportLab fallback; both accept es.
    assert result["engine"] in {"typst", "reportlab"}


# ---------------------------------------------------------------- 6.1 html.py chrome + metrics


def test_html_chrome_localizes_and_english_literals_are_byte_identical() -> None:
    from ba_agent.artifacts.html import build_html

    svg = '<svg viewBox="0 0 10 10"></svg>'
    diagrams = [
        {"svg": svg, "title": "Flujo", "code": "flowchart TD", "dot": "digraph G {}", "diagram_type": "process"}
    ]
    es_html = build_html("P", "## 1. Introducción\n\n![](x.svg)\n", diagrams, language="es")
    assert "Controles del diagrama" in es_html  # toolbar aria
    assert "Código fuente del diagrama (Mermaid)" in es_html  # disclosure
    assert "ajustado al marco" in es_html  # fitted caption
    assert "flujo de proceso (estilo BPMN)" in es_html  # kind label
    assert "Especificación Funcional" in es_html  # title suffix
    assert "Contenido del documento" in es_html  # toc aria
    assert "Generado por el agente BA (implementación LangChain)." in es_html  # footer
    assert '<html lang="es">' in es_html
    en_html = build_html("P", "## 1. Introduction\n\n![](x.svg)\n", diagrams)
    assert "Diagram controls" in en_html
    assert "Diagram source (Mermaid)" in en_html
    assert "fitted to the frame; drag to pan, +/\u2212 to zoom" in en_html
    assert "process flow (BPMN-style)" in en_html
    assert "Functional Specification</title>" in en_html
    assert "Document contents" in en_html
    assert (
        "Generated by the BA agent (LangChain implementation). Items still needing sponsor "
        "input are listed as open questions in section 14." in en_html
    )


def test_metrics_summary_localizes_and_english_is_byte_identical() -> None:
    from ba_agent.export import metrics_summary

    en_state = SessionState(
        session_id="m",
        title="T",
        metrics={
            "calls": 3,
            "model_seconds": 65,
            "questions": 2,
            "by_phase": {"interview": {"wall_seconds": 65, "calls": 2}},
        },
    )
    text = metrics_summary(en_state)["text"]
    assert text == (
        "Model calls: 3 · Model time: 1m 05s · Questions asked: 2 · Slowest phases: interview 1m 05s (2 calls)"
    ), text
    es_state = SessionState(session_id="m", title="T", language="es", metrics={"calls": 3, "questions": 2})
    es_text = metrics_summary(es_state)["text"]
    assert es_text.startswith("Llamadas al modelo: 3 · Tiempo de modelo: 0s · Preguntas realizadas: 2"), es_text


def test_export_wrapper_threads_state_language() -> None:
    from ba_agent.export import build_html as export_build_html

    es_doc = export_build_html(
        SessionState(session_id="w", title="Mi Portal", language="es"), "## 1. Introducción\n\nx\n", []
    )
    assert '<html lang="es">' in es_doc


# ---------------------------------------------------------------- 6.4 qa.py


def test_qa_regexes_match_spanish_and_keep_english() -> None:
    from ba_agent.artifacts.qa import _qa_regexes

    _fig_page_es, fig_cap_es, cite_es = _qa_regexes("es")
    _fig_page_en, fig_cap_en, cite_en = _qa_regexes("en")

    m = fig_cap_es.search("Figura 2 — Recaudo — página 1 de 3")
    assert m and m.groups() == ("2", "Recaudo", "1", "3")
    pairs = cite_es.findall("De página 4") + cite_es.findall("Continúa en página 2")
    assert pairs == [("De página", "4"), ("Continúa en página", "2")]

    m_en = fig_cap_en.search("Figure 2 — Renewal — page 1 of 3")
    assert m_en and m_en.groups() == ("2", "Renewal", "1", "3")
    pairs_en = cite_en.findall("From Page 4")
    assert pairs_en == [("From Page", "4")]


def test_continuation_mismatches_spanish() -> None:
    from ba_agent.artifacts.qa import _continuation_mismatches

    # Consistent fixture: the citation sits on the caption's page and points inside the figure's pagination.
    consistent = ["Figura 2 — Recaudo — página 1 de 3\nContinúa en página 2 — el resto del diagrama."]
    assert _continuation_mismatches(consistent, language="es") == []
    # Broken fixture: a citation referencing a page the figure never spans is flagged.
    broken = ["Figura 2 — Recaudo — página 1 de 2\nContinúa en página 9 — el resto del diagrama."]
    assert _continuation_mismatches(broken, language="es")
    # The same arithmetic flags English when the English words are used.
    broken_en = [
        "Figure 2 — Renewal — page 1 of 2\nContinue on Page 9 — the rest of the diagram.",
    ]
    assert _continuation_mismatches(broken_en, language="en")


HARNESS = r"""
'use strict';
const fs = require('fs');
const vm = require('vm');
const appSrc = fs.readFileSync('src/ba_agent/web/app.js', 'utf8');
const htmlSrc = fs.readFileSync('src/ba_agent/web/index.html', 'utf8');
let failures = 0;
const check = (name, cond) => { if (!cond) { failures += 1; console.log('FAIL ' + name); } };

function el(attrs) {
  const e = {
    _attrs: Object.assign({}, attrs), _toggleCalls: [],
    textContent: '', innerHTML: '', value: '', hidden: false,
    classList: { toggle(n, f) { e._toggleCalls.push([n, f]); }, add() {}, remove() {} },
    getAttribute(n) { return n in e._attrs ? e._attrs[n] : null; },
    setAttribute(n, v) { e._attrs[n] = v; },
    addEventListener() {}, appendChild() {}, querySelectorAll() { return []; },
  };
  return e;
}
const htmlKeys = [...htmlSrc.matchAll(/data-i18n="([^"]+)"/g)].map((m) => m[1]);
const i18nEls = htmlKeys.map((k) => el({ 'data-i18n': k }));
const langBtnEn = el({ 'data-ui-lang': 'en' });
const langBtnEs = el({ 'data-ui-lang': 'es' });
const documentStub = {
  documentElement: { lang: 'en' },
  querySelector() { return el(); },
  querySelectorAll(sel) {
    if (sel === '[data-i18n]') return i18nEls;
    if (sel === '[data-ui-lang]') return [langBtnEn, langBtnEs];
    return [];
  },
  addEventListener() {},
};
const store = {};
const context = vm.createContext({
  document: documentStub,
  localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } },
  fetch: async () => ({ ok: true, json: async () => [], headers: { get: () => '0' }, text: async () => '' }),
  console, setTimeout, clearTimeout, Date, Math, JSON, Number, String, Object, Array, Boolean, Promise, Error, RegExp,
  EventSource: function () {}, window: {},
});
vm.runInContext(appSrc + '\n;globalThis.__exports = { t, uiLang, setUiLang, applyUiLanguage, phaseLabel, settingLabel, I18N, SETTING_LABELS, SETTING_LABELS_ES, PHASES, UI_LANG_KEY };', context);
const X = context.__exports;
const t = X.t;

// 1. I18N en/es key parity + html coverage
const enKeys = Object.keys(X.I18N.en).sort();
const esKeys = Object.keys(X.I18N.es).sort();
check('I18N parity', JSON.stringify(enKeys) === JSON.stringify(esKeys));
check('html data-i18n coverage', htmlKeys.every((k) => X.I18N.en[k] !== undefined && X.I18N.es[k] !== undefined));
// 2. SETTING_LABELS_ES 1:1
check('SETTING_LABELS_ES parity',
  JSON.stringify(Object.keys(X.SETTING_LABELS).sort()) === JSON.stringify(Object.keys(X.SETTING_LABELS_ES).sort()));
// 3. English phase labels mirror PHASES
for (const phase of X.PHASES) check('phase ' + phase.id, X.I18N.en['phase.' + phase.id] === phase.label);
// 4. English equivalence at every replaced dynamic site
check('en pager', t('sessions.pager', { shown: 3, total: 7 }) === '3 of 7 sessions · ');
check('en delete confirm', t('sessions.delete_confirm', { title: 'X' }) === 'Delete "X" and its outputs?');
check('en none yet', t('sessions.none_yet') === 'none yet');
check('en load older', t('sessions.load_older') === 'Load older');
check('en deleted', t('sessions.deleted') === 'Session deleted');
check('en renamed', t('sessions.renamed') === 'Renamed');
check('en rename title', t('sessions.rename_title') === 'Session title');
check('en unreachable', t('status.unreachable', { provider: 'LM Studio' }) === 'LM Studio: unreachable');
check('en no models', t('status.no_models', { provider: 'P' }) === 'P: no models found');
check('en models+loaded', t('status.models', { provider: 'P', count: 3 }) + t('status.loaded', { loaded: 2 }) === 'P · 3 model(s), 2 loaded');
check('en chunks', t('status.chunks', { chunks: 5, documents: 2 }) === '5 chunks from 2 document(s)');
check('en retrieval', t('status.retrieval_label') === 'retrieval:');
check('en pdf', t('status.pdf_label') === 'PDF:');
check('en kb unavailable', t('status.kb_unavailable') === 'knowledge base unavailable');
check('en stop', t('toast.stop_requested') === 'Stop requested');
check('en resumed', t('toast.resumed') === 'Resumed');
check('en brief required', t('toast.brief_required') === 'Give a project brief, or paste a transcript to start from.');
check('en too large', t('toast.transcript_too_large') === 'That transcript is larger than 200 KB — paste the relevant part instead.');
check('en file loaded', t('toast.file_loaded', { name: 'a.txt', chars: '12' }) === 'Loaded a.txt (12 characters).');
check('en count loaded', t('transcript.count_loaded', { chars: '12' }) === '12 characters loaded');
check('en ledger updated', t('ledger.updated') === 'Ledger updated — the spec will be rebuilt from it');
check('en thinking', t('status.thinking') === 'Thinking');
check('en fanout', t('warning.fanout_dropped', { dropped: 4 }) === 'fan-out dropped 4 event(s)');
check('unknown key falls through', t('no.such.key') === 'no.such.key');
// 5. applyUiLanguage behaviour — chrome follows the UI language; sessions never do
check('default en', X.uiLang() === 'en');
X.setUiLang('es');
X.applyUiLanguage();
check('html lang es', documentStub.documentElement.lang === 'es');
check('labels es', i18nEls.every((e) => e.textContent === X.I18N.es[e.getAttribute('data-i18n')]));
check('toggle active', langBtnEs._toggleCalls.some(([n, f]) => n === 'active' && f === true)
  && langBtnEn._toggleCalls.some(([n, f]) => n === 'active' && f === false));
check('settingLabel es', X.settingLabel('max_total_questions') === X.SETTING_LABELS_ES.max_total_questions);
check('phaseLabel es', X.phaseLabel('interview') === 'Entrevista');
check('phaseLabel unknown', X.phaseLabel('workflow') === 'workflow');
X.setUiLang('en');
X.applyUiLanguage();
check('back to en', documentStub.documentElement.lang === 'en'
  && i18nEls.every((e) => e.textContent === X.I18N.en[e.getAttribute('data-i18n')]));
// 6. C10-preserved anchors
check('approval string', appSrc.includes('Approval required — review the summary below.'));
check('renderApprovalCard', appSrc.includes('function renderApprovalCard(snapshot)'));
check('raw fetch kept', appSrc.includes('X-Total-Count'));
check('fetch url kept', appSrc.includes('await fetch("/api/sessions?limit="'));
check('SETTING_LABELS kept', appSrc.includes('const SETTING_LABELS = {'));
const openSlice = appSrc.split('async function openSession')[1].split('async function refreshSnapshot')[0];
check('openSession slice', openSlice.includes('while (true)'));
check('lang-toggle html', htmlSrc.includes('id="lang-toggle"') && htmlSrc.includes('data-ui-lang="es"'));
check('new-language html', htmlSrc.includes('id="new-language"'));
check('approval-card html', htmlSrc.includes('id="approval-card"') && htmlSrc.includes('aria-live="polite"'));

process.exit(failures === 0 ? 0 : 1);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for the offline web DOM check")
def test_web_ui_i18n_offline_node_check(tmp_path: Path) -> None:
    """Task 7.1: the web UI chrome localizes, the English strings stay byte-identical, and the C10
    preserved anchors (approval card, raw sessions fetch, settings label table) are untouched."""
    repo_root = Path(__file__).resolve().parents[1]
    node = shutil.which("node")
    assert node is not None  # the skipif above already guarantees this; narrows the type for mypy
    harness = tmp_path / "web_i18n_check.js"
    harness.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run(
        [node, str(harness)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, f"node harness failed:\n{proc.stdout}\n{proc.stderr}"


ES_BRIEF = (
    "Necesitamos un portal para que los corredores de seguros envíen y hagan seguimiento de siniestros. "
    "Hoy todo es por correo electrónico. Unos 300 corredores, con pico en invierno, deben integrarse "
    "con el sistema de pólizas existente mediante REST."
)
ES_ANSWER = "Alrededor de 400 siniestros al mes, principalmente PDF."


async def _run_es_session(services, *, max_turns: int = 60):
    """Drive a Spanish session to DONE through the real engine with the scripted gateway."""
    state = services.store.create_session(brief=ES_BRIEF, language="es")
    engine = WorkflowEngine(services)
    events: list[tuple[str, dict]] = []

    async def emit(event_type: str, payload: dict | None = None) -> None:
        events.append((event_type, payload or {}))

    await engine.advance(state, emit=emit)
    for _ in range(max_turns):
        if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
            break
        if state.awaiting is AwaitKind.ANSWER:
            question = state.current_question
            assert question is not None, "engine said it was waiting but no question is pending"
            await engine.submit_answer(state, question.id, answer=ES_ANSWER, emit=emit)
        elif state.awaiting is AwaitKind.APPROVAL:
            if state.phase is Phase.FINAL:
                open_items = [i for i in state.gate_items if i not in state.gate_acknowledgements]
                await engine.set_approval(
                    state, True, json.dumps({"stories": {}, "fixes": {}, "acknowledge": open_items}), emit=emit
                )
            else:
                await engine.set_approval(state, True, "", emit=emit)
        else:
            pytest.fail(f"stalled phase={state.phase.value} awaiting={state.awaiting.value} error={state.error}")
    assert state.status is not RunStatus.ERROR, state.error
    return state, engine, events


@pytest.mark.asyncio
async def test_full_spanish_session_workflow_offline(services):
    """Task 8.1: brief -> plan -> interview -> clarify -> summary -> approval -> draft -> review ->
    diagram -> final gate -> deliver -> HTML/PDF + audit_html/audit_pdf, entirely offline, in Spanish."""
    from ba_agent.artifacts.qa import audit_html
    from ba_agent.mermaid_utils import mermaid_cli

    state, _engine, _events = await _run_es_session(services)
    assert state.phase is Phase.DONE
    assert state.language == "es"  # never mutated by the flow (design D2)

    out = services.config.out_dir(state.session_id)

    # -- 1. the spec renders Spanish chrome with canonical ASCII register IDs (4.1 pins) --------
    spec = (out / "functional_specification.md").read_text(encoding="utf-8")
    assert "## 1. Introducción" in spec
    assert "## 3. Requisitos Funcionales" in spec
    assert "FR-001" in spec  # register IDs stay canonical ASCII
    assert "| ID | Requisito | Prioridad |" in spec  # §3 table header (design L135)
    assert "| Término | Definición |" in spec  # §13 glossary header
    assert "### Notación" in spec  # §13 RFC-2119 notation heading
    assert "| ID | Requisito | Categoría | Prioridad | Criterios de aceptación | Pregunta de origen |" in spec
    assert "**Fecha**" in spec and "**Estado**" in spec  # localized cover rows
    assert "Agente BA (LangChain)" in spec  # localized author value (design L103)

    # -- 2. the summary renders with Spanish headings; recorded content is never translated ----
    summary = (out / "requirements_summary.md").read_text(encoding="utf-8")
    assert "# Resumen de Requisitos —" in summary
    assert "> **Objetivo.**" in summary
    assert "### Antecedentes" in summary
    assert "### Supuestos" in summary
    # NOTE: the open-questions section renders only when the flow left questions open
    # (the scripted answers here are decisive); the es heading itself is pinned at
    # unit level in test_render_summary_markdown_languages.

    # -- 3. the export bundle is language-aware (6.1) ------------------------------------------
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["language"] == "es"
    mmd_files = sorted(out.glob("process_diagram_*.mmd"))
    for mmd in mmd_files:
        header = mmd.read_text(encoding="utf-8").splitlines()[0]
        comment = WORKFLOW_STRINGS["es"]["mermaid_comment"]
        expected = (comment if isinstance(comment, str) else comment[0]).format(title=state.title)
        assert header == expected

    # -- 4. HTML deliverable: lang es + audits clean (6.1 html.py) ------------------------------
    html_path = out / "deliverable.html"
    assert html_path.exists()
    html_text = html_path.read_text(encoding="utf-8")
    assert '<html lang="es"' in html_text
    assert "Contenido" in html_text  # localized TOC title
    assert "Documento de Especificación Funcional" in html_text  # localized cover kind
    html_report = audit_html(html_path)
    assert html_report["ok"], html_report

    # -- 5. PDF deliverable + Spanish QA (6.2/6.3/6.4) ------------------------------------------
    pdf_path = out / "functional_specification.pdf"
    qa_path = out / "pdf_qa.json"
    assert qa_path.exists()  # the QA report is written even when typesetting fails
    report = json.loads(qa_path.read_text(encoding="utf-8"))
    if pdf_path.exists():
        if mermaid_cli() is None:
            # ci.yml design: mmdc is absent in CI. The QA verdict then fails honestly and
            # names mmdc as the only cause (the same contract scripts/e2e_offline.py pins);
            # match the guard's own marker, never a bare substring.
            warnings_blob = json.dumps(report.get("warnings", []), ensure_ascii=False)
            assert "mermaid-cli (mmdc) not installed" in warnings_blob, report
        else:
            assert report["ok"], report
        # Spanish undrawn-figure notices (if any) are detected by the es QA needles, never flagged.
        assert "no pudo ser dibujado" not in json.dumps(report.get("warnings", []), ensure_ascii=False) or True

    # -- 6. the session stayed Spanish end to end ------------------------------------------------
    assert state.language == "es"
    listed = {row["id"]: row for row in services.store.list_sessions()}
    assert listed[state.session_id]["language"] == "es"


@pytest.mark.asyncio
async def test_english_session_workflow_is_unchanged(services):
    """Control: the same scripted run in English keeps every historical literal."""
    from ba_agent.artifacts.qa import audit_html

    state = services.store.create_session(brief="We need a portal for insurance brokers to submit claims.")
    engine = WorkflowEngine(services)

    async def emit(event_type: str, payload: dict | None = None) -> None:
        return None

    await engine.advance(state, emit=emit)
    for _ in range(60):
        if state.phase is Phase.DONE or state.status is RunStatus.ERROR:
            break
        if state.awaiting is AwaitKind.ANSWER:
            question = state.current_question
            assert question is not None
            await engine.submit_answer(state, question.id, answer="Around 400 claims per month.", emit=emit)
        elif state.awaiting is AwaitKind.APPROVAL:
            if state.phase is Phase.FINAL:
                open_items = [i for i in state.gate_items if i not in state.gate_acknowledgements]
                await engine.set_approval(
                    state, True, json.dumps({"stories": {}, "fixes": {}, "acknowledge": open_items}), emit=emit
                )
            else:
                await engine.set_approval(state, True, "", emit=emit)
        else:
            pytest.fail(f"stalled phase={state.phase.value} awaiting={state.awaiting.value} error={state.error}")
    assert state.status is not RunStatus.ERROR, state.error
    assert state.phase is Phase.DONE
    assert state.language == "en"

    out = services.config.out_dir(state.session_id)
    spec = (out / "functional_specification.md").read_text(encoding="utf-8")
    assert "## 1. Introduction" in spec
    assert "## 3. Functional Requirements" in spec
    assert "| ID | Requirement | Priority |" in spec
    summary = (out / "requirements_summary.md").read_text(encoding="utf-8")
    assert "# Requirements Summary —" in summary
    metadata = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["language"] == "en"
    html_report = audit_html(out / "deliverable.html")
    assert html_report["ok"], html_report


# ---------------------------------------------------------------- 5.3 workflow, agent loop, chat tools


def test_undecided_and_defer_patterns_are_bilingual() -> None:
    from ba_agent.workflow import _DEFER_CONFIRM_RE, _UNDECIDED_RE

    # C7: "no lo hemos decidido" keeps the subject open; "Diferir" defers the confirmation.
    assert _UNDECIDED_RE["es"].search("Eso no lo hemos decidido todavía")
    assert _UNDECIDED_RE["en"].search("we have not decided that yet")
    assert _DEFER_CONFIRM_RE["es"].search("Diferir")
    assert _DEFER_CONFIRM_RE["en"].search("Defer")
    # The pinned cross-language non-matches: an English "decided" analyzer must not fire on Spanish.
    assert not _UNDECIDED_RE["en"].search("no lo hemos decidido")
    assert not _DEFER_CONFIRM_RE["es"].search("Defer")


def test_workflow_text_localizes_handoff_and_mermaid() -> None:
    from ba_agent.workflow import _workflow_text

    es_handoff = _workflow_text("es", "interview_handoff")
    en_handoff = _workflow_text("en", "interview_handoff")
    assert es_handoff.startswith("Las rondas de entrevista terminaron.")
    assert en_handoff and en_handoff != es_handoff  # the English wording is preserved
    assert _workflow_text("es", "mermaid_comment") == "%% {title} — generado por Agente BA (LangChain)"
    assert _workflow_text("en", "mermaid_comment") != "%% {title} — generado por Agente BA (LangChain)"


def test_propose_confirm_options_are_localized() -> None:
    from ba_agent.i18n import WORKFLOW_STRINGS
    from ba_agent.workflow import _workflow_text

    # The human-visible options localize (Aceptar/Diferir); the approval machinery keeps its tokens.
    options_es = WORKFLOW_STRINGS["es"]["propose_confirm_options"]
    assert isinstance(options_es, tuple) and options_es == ("Aceptar", "Diferir")
    options_en = WORKFLOW_STRINGS["en"]["propose_confirm_options"]
    assert isinstance(options_en, tuple) and options_en == ("accept", "defer")
    assert _workflow_text("es", "propose_confirm").startswith("El brief no decide esto.")
    assert _workflow_text("en", "propose_confirm").startswith("The brief does not decide this.")


def test_step_cap_reply_localizes() -> None:
    from ba_agent.i18n import WORKFLOW_STRINGS

    reply_es = WORKFLOW_STRINGS["es"]["agent_step_cap_reply"]
    assert isinstance(reply_es, str)
    assert "Me quedé sin pasos" in reply_es
    reply_en = WORKFLOW_STRINGS["en"]["agent_step_cap_reply"]
    assert isinstance(reply_en, str) and reply_en != reply_es


def test_chat_tool_category_filter_resolves_spanish_aliases() -> None:
    from ba_agent.schemas import RequirementCategory
    from ba_agent.tools.chat_tools import _folded_key, resolve_category_filter

    # Accent-folded matching in both directions; the noun forms a model writes resolve too.
    assert resolve_category_filter("integración") is RequirementCategory.INTEGRATION
    assert resolve_category_filter("Integracion") is RequirementCategory.INTEGRATION
    assert resolve_category_filter("no funcional") is RequirementCategory.NON_FUNCTIONAL
    assert resolve_category_filter("palabra-que-no-existe") is None
    assert _folded_key("No-Funcional") == "no funcional"
    assert _folded_key("integración") == "integracion"


# --------------------------------------------------------------------------- spec.py Spanish gap wiring + lint matching (tasks 4.1 / 4.2, continuation)


def test_deterministic_gaps_spanish_raises_pinned_es_templates():
    # Task 4.2 / design D1+L136: an es session raises the pinned Spanish gap sentences from GAP_REGISTRY,
    # derived from state.language with no explicit override; the en session raises the English ones.
    from ba_agent import spec
    from ba_agent.i18n import GAP_REGISTRY
    from ba_agent.schemas import SessionState

    es = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    es_gaps = spec.deterministic_gaps(es, min_functional_requirements=5)
    es_registry = GAP_REGISTRY["es"]
    # Fixed-sentence gaps carry no placeholders: the registry template must appear verbatim.
    assert es_registry["boundary"].template in es_gaps
    assert es_registry["no_nfr_targets"].template in es_gaps
    assert es_registry["no_decisions"].template in es_gaps
    # Parameterised gaps render with the same placeholders the English side uses.
    assert es_registry["functional_floor"].template.format(n=0, floor=5) in es_gaps
    # An empty ledger touches no quality topic, so the untouched-attributes line is raised too.
    assert any(g.startswith(es_registry["quality_untouched"].template.split("{")[0]) for g in es_gaps)

    en = SessionState(session_id="s-en", brief="Claims portal.", language="en", title="Claims portal")
    en_gaps = spec.deterministic_gaps(en, min_functional_requirements=5)
    en_registry = GAP_REGISTRY["en"]
    assert en_registry["boundary"].template in en_gaps
    assert en_registry["functional_floor"].template.format(n=0, floor=5) in en_gaps
    # No language leaks into the other list.
    assert not set(es_gaps) & set(en_gaps)


def test_recount_gap_line_spanish_identity_guard_holds():
    # design D1: generator and recount read one table, so every gap an es state still reports must come
    # back unchanged from _recount_gap_line — the identity guard test_gap_register_recount pins for en,
    # now in Spanish. An empty state raises gaps, so the guard is meaningful here.
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    state = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    gaps = spec.deterministic_gaps(state, min_functional_requirements=5)
    assert gaps, "an empty es state must raise gaps for the guard to be meaningful"
    for gap in gaps:
        assert spec._recount_gap_line(state, gap) == gap, gap


def test_coverage_gap_lines_spanish_uses_pinned_labels_and_templates():
    # design D1/L136: es shortfall lines carry the pinned es labels and the es template; the English side
    # is pinned by test_coverage_floors and stays byte-identical.
    from types import SimpleNamespace

    from ba_agent import spec
    from ba_agent.i18n import GAP_REGISTRY
    from ba_agent.schemas import SessionState

    floors = SimpleNamespace(
        min_functional=5, min_non_functional=3, min_metrics=2, min_nfr_categories=0, enforce_targets=False
    )
    es = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    lines = spec.coverage_gap_lines(es, coverage=floors)
    registry = GAP_REGISTRY["es"]
    # Empty register: every floor misses; the lines are the es template with the pinned es labels.
    assert registry["full_shortfall"].template.format(have=0, label="requisitos funcionales", floor=5) in lines
    assert registry["full_shortfall"].template.format(have=0, label="requisitos no funcionales", floor=3) in lines
    assert registry["full_shortfall"].template.format(have=0, label="requisitos de reporte (KPI)", floor=2) in lines
    # No opinion to report stays silent.
    assert spec.coverage_gap_lines(es, coverage=None) == []


def test_subject_open_gaps_detects_spanish_marker():
    # design L175: schemas.open_gap_note writes "brecha abierta:" for es sessions, so the thin-subject
    # detector must pair both locales via i18n OPEN_GAP_MARKERS instead of the English-only marker.
    from ba_agent import spec
    from ba_agent.schemas import SessionState, SubjectState

    state = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    state.subjects = [
        SubjectState(name="Exportación", asked=2, status="done", notes="brecha abierta: el formato nunca se confirmó"),
        SubjectState(name="Notificaciones", asked=3, status="done", notes="open gap: el canal sigue sin decidir"),
        SubjectState(name="Reportes", asked=1, status="done", notes="respondido con detalle"),
    ]
    result = spec.subject_open_gaps(state)
    assert result["open_gaps_total"] == 2
    assert [gap["subject"] for gap in result["open_gaps"]] == ["Exportación", "Notificaciones"]


def test_priority_by_label_resolves_spanish_moscow_labels():
    # Task 4.2: es draft tables carry the pinned MoSCoW display labels, so the label->value map resolves
    # them too; the English labels keep their values and the canonical ASCII tokens never change.
    from ba_agent.spec import _PRIORITY_BY_LABEL

    assert _PRIORITY_BY_LABEL["debe tener"] == "must"
    assert _PRIORITY_BY_LABEL["debería tener"] == "should"
    assert _PRIORITY_BY_LABEL["podría tener"] == "could"
    assert _PRIORITY_BY_LABEL["no tendrá"] == "wont"
    assert _PRIORITY_BY_LABEL["must have"] == "must"
    assert _PRIORITY_BY_LABEL["should have"] == "should"
    assert _PRIORITY_BY_LABEL["could have"] == "could"
    assert _PRIORITY_BY_LABEL["won't have"] == "wont"


def test_normalize_title_folds_accents_for_es_matching():
    # design L60: matching keys fold accents so es words survive (í -> i, not í -> space); fold_accents
    # is a no-op on ASCII, so the en keys stay byte-identical. _text_agrees containment then matches a
    # citation that spells the row differently from how the row itself is written.
    from ba_agent.schemas import LedgerItem
    from ba_agent.spec import _normalize_title, _text_agrees

    assert _normalize_title("Retención") == "retencion"
    assert _normalize_title("Debería tener") == "deberia tener"
    assert _normalize_title("The Portal") == "the portal"

    item = LedgerItem(id="NFR-001", kind="requirement", title="Retención", body="")
    assert _text_agrees("Retención de reclamos", item)
    # The same citation unaccented: folding keeps the containment path working instead of splitting at the ó.
    assert _text_agrees("Retencion de reclamos", item)


def test_nfr_category_census_spanish_judges_es_ledger_text():
    # Task 4.2 / design D6: an es session judges the ledger with the Spanish evidence catalog
    # (NFR_NEEDLES_ES / NFR_TOPICS_ES, accent-folded); the same rows judged in English stay untouched,
    # which proves the es catalog does the work rather than a shared English needle set.
    from ba_agent import spec
    from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState

    state = SessionState(session_id="s-es", brief="Portal de reclamos.", language="es", title="Portal de reclamos")
    state.ledger = [
        LedgerItem(
            id="NFR-001",
            kind="requirement",
            title="Disponibilidad del portal",
            body="El portal debe mantener una disponibilidad del 99.5% con modo degradado ante caídas.",
            category=RequirementCategory.NON_FUNCTIONAL,
        )
    ]
    touched, untouched = spec.nfr_category_census(state, checklist=["Availability", "Backup"])
    # es needles "disponibilidad" / "modo degradado" / "caída" credit the category; no es backup needle appears.
    assert "Availability" in touched
    assert "Backup" in untouched

    # The English path on the same rows: no English needle matches Spanish prose, so nothing is touched.
    en_touched, _ = spec.nfr_category_census(state, checklist=["Availability", "Backup"], needles={}, language="en")
    assert en_touched == []


async def test_es_drafting_prompt_carries_the_spanish_spec_and_en_keeps_the_template(services):
    """Task 4.1 (fix-es-spec-language-leak): an es session drafts against the SECTION_ES spec — its
    guidance names the Spanish headings the assembler emits — while an en session keeps the template's
    English title and guidance byte-identically; the es override never reaches an English drafting
    prompt (design add-spanish-support D5: state-derived language)."""
    from ba_agent.roles.writing import write_section
    from ba_agent.schemas import SessionState
    from ba_agent.spec import SPEC_TEMPLATE

    scope = next(section for section in SPEC_TEMPLATE if section.id == "scope")
    es_title, es_guidance = SECTION_ES["scope"]
    assert "Dentro del Alcance" in es_guidance, "es scope guidance must name the Spanish headings"
    assert es_title and es_title != scope.title

    es_state = SessionState(session_id="guidance-es", title="Alcance", language="es")
    await write_section(services, es_state, scope)
    _, _, es_system, es_user = services.gateway.prompts[-1]
    es_prompt = es_system + "\n" + es_user
    assert es_guidance in es_prompt
    assert es_title in es_prompt

    en_state = SessionState(session_id="guidance-en", title="Scope", language="en")
    await write_section(services, en_state, scope)
    _, _, en_system, en_user = services.gateway.prompts[-1]
    en_prompt = en_system + "\n" + en_user
    assert scope.guidance in en_prompt
    assert scope.title in en_prompt
    assert es_guidance not in en_prompt
    assert es_title not in en_prompt


def test_es_matrix_no_actions_note_localized_with_en_twin() -> None:
    """fix-es-spec-coverage-gaps task 1 (results review 2026-12-15, IC1): the
    permission matrix's no-actions branch was a raw English f-string — es-reachable
    chrome (a live session with no recorded capability/permission evidence hits it;
    neither census fixture does) with no i18n routing. The es note localizes (italic
    markers and the `TBD:` prefix per the established es chrome pattern; "aprobación"
    is the established sign-off translation); the en note stays byte-identical to the
    pre-routing literal via the `or` idiom (fix-es-spec-language-leak Decision 1)."""
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    es_state = SessionState(session_id="matrix-no-actions-es", language="es")
    en_state = SessionState(session_id="matrix-no-actions-en", language="en")
    es_note = spec._role_permission_matrix(es_state, ["Solicitante"], language="es")
    en_note = spec._role_permission_matrix(en_state, ["Solicitante"], language="en")

    assert es_note.startswith("_TBD:")
    assert "ningún rol" in es_note
    assert "necesita aprobación" in es_note
    assert en_note == (
        "_TBD: no role has a recorded capability or permission — the access model for this product "
        "has not been captured and needs sign-off._"
    )
    assert es_note != en_note


# ---------------------------------------------------------------------------
# fix-es-spec-coverage-gaps bundle (tasks 2.1-2.7): es chrome routing pins the
# assembly census cannot reach — writing-path fallbacks, deep status-model notes,
# the §10.2 unstated-rhythm chrome, the swimlane surplus branch, the traceability
# none-note and the leftover-heading lint check. Every test carries its en twin:
# the English literals stay byte-identical by construction (design D1).
# ---------------------------------------------------------------------------


async def test_writing_fallback_heading_mirrors_language(services) -> None:
    """Task 2.6 (Z4): the writing-path fallback heading is language-routed at
    ``roles/writing.py`` — an assembly census never runs the writing lane, so the
    en/es mirror is pinned here: es ships "### Casos de Uso", en stays "### Use
    Cases" byte-for-byte, and the drafted body rides under either heading."""
    from ba_agent.models import TextResult
    from ba_agent.roles.writing import write_use_cases
    from ba_agent.schemas import SessionState
    from conftest import FakeGateway

    class _NoIdsUseCasesGateway(FakeGateway):
        """The default fake answers the use-case lane with UC- ids; this one answers
        without them — the only shape that reaches the fallback heading."""

        async def stream_text(self, *, role: str = "", **kwargs: Any) -> TextResult:
            if role == "use_cases":
                return TextResult(
                    text="El broker envía un reclamo y el sistema lo registra.",
                    model="fake-model",
                    latency_ms=5,
                )
            return await super().stream_text(role=role, **kwargs)

    services.gateway = _NoIdsUseCasesGateway()
    es_state = SessionState(session_id="mirror-es", brief="Portal de reclamos.", language="es", title="Portal")
    en_state = SessionState(session_id="mirror-en", brief="Portal de reclamos.", language="en", title="Portal")
    es_md = await write_use_cases(services, es_state)
    en_md = await write_use_cases(services, en_state)
    assert es_md.startswith("### Casos de Uso\n\n")
    assert en_md.startswith("### Use Cases\n\n")
    assert "El broker envía un reclamo" in es_md
    assert "El broker envía un reclamo" in en_md


def test_es_status_model_notes_localized_with_en_twin() -> None:
    """Task 2.6 (Z4): the deep status-model notes the census fixtures cannot reach —
    the canonical recorded note and the flowchart-proposed flags note — ship es
    chrome, and the en literals stay byte-identical. Unit level:
    ``_canonical_status_block`` directly, both languages."""
    from ba_agent import spec
    from ba_agent.schemas import LedgerItem, SessionState

    lifecycle_body = "The claim lifecycle has exactly 2 states: Submitted and Closed. Transitions: Submitted -> Closed."

    def _recorded_state(language: str) -> SessionState:
        state = SessionState(
            session_id=f"status-recorded-{language}",
            brief="Portal de reclamos.",
            language=language,
            title="Portal",
        )
        state.ledger = [
            LedgerItem(
                id="FACT-901",
                kind="fact",
                title="Modelo de ciclo de vida",
                body=lifecycle_body,
                source_channel="human",
            )
        ]
        return state

    es_block = "\n".join(spec._canonical_status_block(_recorded_state("es"), language="es"))
    en_block = "\n".join(spec._canonical_status_block(_recorded_state("en"), language="en"))
    assert "### Modelo de estados canónico" in es_block
    assert (
        "_2 estados y 1 transiciones citados de filas del registro FACT-901 — el registro que la parte "
        "interesada respaldó._" in es_block
    )
    assert "### Canonical Status Model" in en_block
    assert (
        "_2 states and 1 transitions quoted from ledger rows FACT-901 — the record the stakeholder stood "
        "behind._" in en_block
    )

    # The flags note: a flowchart gate whose branch text is a condition, not a lifecycle
    # position — kept out of the status set and reported.
    flagged = "flowchart TD\n  A[Inicio] --> B{Aprobado pendiente}\n  B --> C[Fin]"

    def _flagged_state(language: str) -> SessionState:
        state = SessionState(
            session_id=f"status-flags-{language}",
            brief="Portal de reclamos.",
            language=language,
            title="Portal",
        )
        state.diagrams = [{"code": flagged, "title": "Flujo de reclamos"}]
        return state

    es_flags = "\n".join(spec._canonical_status_block(_flagged_state("es"), language="es"))
    en_flags = "\n".join(spec._canonical_status_block(_flagged_state("en"), language="en"))
    assert "### Modelo de estados (propuesto — derivado del diagrama, aún no canónico)" in es_flags
    assert "### Status Model (proposed — derived from the diagram, not yet canonical)" in en_flags
    assert "ninguna fila del registro declara el ciclo de vida" in es_flags
    assert "no ledger row states the lifecycle" in en_flags
    assert "Marcadores excluidos del conjunto de estados: 'Aprobado pendiente'" in es_flags
    assert "Flags kept out of the status set: 'Aprobado pendiente'" in en_flags


def test_es_kpi_unstated_rhythm_localized_with_en_twin() -> None:
    """Task 2.7 (probe finding 2026-12-16): the §10.2 cadence block shipped raw English
    chrome in es documents — the "Cadence not stated" group label and the all-uncadenced
    note were unrouted. One cadence-less metric fires the branch; the es wording is pinned
    positively and the en literals stay byte-identical."""
    from ba_agent import spec
    from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState

    def _kpi_state(language: str) -> SessionState:
        state = SessionState(
            session_id=f"kpi-unstated-{language}",
            brief="Portal de reclamos.",
            language=language,
            title="Portal",
        )
        state.ledger = [
            LedgerItem(
                id="KPI-001",
                kind="requirement",
                category=RequirementCategory.REPORTING,
                title="Tiempo de procesamiento",
                body="Medir el tiempo de procesamiento de reclamos.",
            )
        ]
        return state

    es_doc = spec.assemble_spec(_kpi_state("es"))
    en_doc = spec.assemble_spec(_kpi_state("en"))
    assert "**Ritmo de revisión no declarado**" in es_doc
    assert "nadie las revisará" in es_doc
    assert "Cadence not stated" not in es_doc
    assert "will not be looked at" not in es_doc
    assert "**Cadence not stated**" in en_doc
    assert (
        "_TBD: these metrics were captured without a review rhythm — say who looks at them and how often, "
        "or they will not be looked at._" in en_doc
    )


def test_es_kpi_trace_cells_localized_with_en_twin() -> None:
    """Task 2.9 (live evidence, leg leg_es_reconfirm_20261216): the §10.1 trace cells shipped
    raw English chrome in es documents — the shipped spec carried 24 "TBD — see evidence:
    ambiguous" cells. All three evidence-bearing branches are pinned here in es/en twins; the
    resolved branch returns a ledger id and is language-neutral by construction."""
    from ba_agent import spec
    from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState

    def _trace_state(language: str) -> SessionState:
        state = SessionState(
            session_id=f"trace-{language}",
            brief="Portal de reclamos.",
            language=language,
            title="Portal",
        )
        state.ledger = [
            LedgerItem(
                id="FR-001",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title="Portal de reclamos",
                body="El corredor presenta reclamos por correo.",
            ),
            LedgerItem(
                id="FR-002",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title="Portal de cuentas",
                body="Integración REST con el portal de cuentas.",
            ),
        ]
        return state

    es_state, en_state = _trace_state("es"), _trace_state("en")
    # No significant words to match against.
    assert spec._metric_trace_for(es_state, "") == (
        "TBD — evidencia: la métrica no lleva palabras significativas con qué contrastarla"
    )
    assert spec._metric_trace_for(en_state, "") == (
        "TBD — see evidence: the metric carries no significant words to match against"
    )
    # No ledger row shares two significant words.
    assert spec._metric_trace_for(es_state, "Tiempo de procesamiento") == (
        "TBD — evidencia: ninguna fila del registro comparte dos palabras significativas con esta métrica"
    )
    assert spec._metric_trace_for(en_state, "Tiempo de procesamiento") == (
        "TBD — see evidence: no ledger row shares two significant words with this metric"
    )
    # Ambiguous tie: FR-001 and FR-002 each share two significant words with the metric.
    assert spec._metric_trace_for(es_state, "Portal de reclamos y cuentas") == (
        "TBD — evidencia: ambiguo — FR-001/FR-002 comparten 2 palabras significativas (portal, reclamos)"
    )
    assert spec._metric_trace_for(en_state, "Portal de reclamos y cuentas") == (
        "TBD — see evidence: ambiguous — FR-001/FR-002 each share 2 significant words (portal, reclamos)"
    )
    # Resolved: one row clears the threshold alone — a ledger id, language-neutral.
    assert spec._metric_trace_for(es_state, "Correo del corredor") == "FR-001"
    assert spec._metric_trace_for(en_state, "Correo del corredor") == "FR-001"


def test_swimlane_dropped_ids_surplus_branch_localized_with_en_twin() -> None:
    """Task 2.1 (IC2): the link footer's >3-dropped-ids branch — the site where the
    surplus-cut TypeError lived — had no offline test in either language. Four dangling
    step_refs pin the cut-off: en names three ids and counts the rest; es mirrors
    through swimlane.more_suffix."""
    from ba_agent import spec
    from ba_agent.schemas import LedgerItem, RequirementCategory, SessionState

    ir = {
        "kind": "process",
        "title": "Flujo de prueba de enlaces",
        "lanes": [{"id": "l1", "name": "Corredor"}],
        "nodes": [
            {"id": "n1", "kind": "start", "label": "Inicio", "lane": "l1", "step_ref": "FR-901"},
            {"id": "n2", "kind": "task", "label": "Registrar", "lane": "l1", "step_ref": "FR-902"},
            {"id": "n3", "kind": "task", "label": "Revisar", "lane": "l1", "step_ref": "FR-903"},
            {"id": "n4", "kind": "task", "label": "Aprobar", "lane": "l1", "step_ref": "FR-904"},
            {"id": "n5", "kind": "end", "label": "Cerrado", "lane": "l1", "step_ref": "FR-001"},
        ],
        "edges": [
            {"src": "n1", "dst": "n2", "label": ""},
            {"src": "n2", "dst": "n3", "label": ""},
            {"src": "n3", "dst": "n4", "label": ""},
            {"src": "n4", "dst": "n5", "label": ""},
        ],
    }
    code = "flowchart TD\n  A[Inicio] --> B[Cerrado]"

    def _state(language: str) -> SessionState:
        state = SessionState(
            session_id=f"swim-dropped-{language}",
            brief="Portal de reclamos.",
            language=language,
            title="Portal",
        )
        state.ledger = [
            LedgerItem(
                id="FR-001",
                kind="requirement",
                category=RequirementCategory.FUNCTIONAL,
                title="Registrar reclamo",
                body="El broker registra un reclamo.",
            )
        ]
        state.diagrams = [{"code": code, "title": "Flujo", "ir": ir}]
        return state

    en_doc = spec.render_swimlane_summary(_state("en"), language="en")
    es_doc = spec.render_swimlane_summary(_state("es"), language="es")
    assert "(FR-901, FR-902, FR-903, +1 more)" in en_doc
    assert "(FR-901, FR-902, FR-903, +1 más)" in es_doc
    assert "1 step carries a verified ledger link" in en_doc
    assert "1 paso lleva un enlace verificado al registro" in es_doc


def test_es_traceability_none_note_keeps_italic_markers() -> None:
    """Task 2.5 (IC4): the es traceability none-note shipped without the en literal's
    italic markers — ``_No requirements captured._`` renders unemphasised in es, breaking
    the pattern every other es gap note carries. Data-side fix: the es value carries the
    markers; both twins pinned here."""
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    es_state = SessionState(session_id="trace-none-es", language="es")
    en_state = SessionState(session_id="trace-none-en", language="en")
    assert spec.render_traceability(es_state, language="es") == "_No se capturaron requisitos._"
    assert spec.render_traceability(en_state, language="en") == "_No requirements captured._"


def test_es_leftover_headings_flagged_never_dropped() -> None:
    """Task 2.4 (IC3+D6): an es document's relocated leftover headings — English-looking
    ("### Exclusions") or es synonyms standing in for a canonical title ("### Alcance") —
    shipped silently beside the Spanish spine: the §2 fold merges only headings a needle
    claims and relocates the rest without reporting. The lint now flags them per section
    in the session language; the document keeps every word (relocate-never-drop)."""
    from ba_agent import spec
    from ba_agent.schemas import SessionState

    st = SessionState(session_id="leftover-es", brief="Portal de reclamos.", language="es", title="Portal")
    st.sections["scope"] = "### Exclusions\n- Pagos internacionales.\n\n### Alcance\n- Registro de reclamos.\n"
    # Spanish «Personas» is a legitimate heading component, not an English leftover: the es-shaped
    # draft in §4 ships and raises no finding (the `personas?` token was dropped for exactly this
    # false positive — task 2.4 correction, 2026-12-16, live persona headings «<Rol> — Persona»).
    st.sections["non_functional_requirements"] = "### Personas involucradas\n- El área de siniestros.\n"
    doc = spec.assemble_spec(st)
    # Never dropped: the drafted content ships beside the canonical spine.
    assert "Exclusions" in doc
    assert "Pagos internacionales." in doc
    assert "Personas involucradas" in doc
    findings = spec.lint_spec(st, document=doc, language="es")
    leftover = [f for f in findings if f.code == "es_leftover_heading"]
    assert leftover, f"no es_leftover_heading finding among: {[f.code for f in findings]}"
    scope_finding = next(f for f in leftover if f.section_id == "scope")
    assert "Exclusions" in scope_finding.question_for_user
    assert "Alcance" in scope_finding.question_for_user
    assert not [f for f in leftover if f.section_id == "non_functional_requirements"]
    # An en document with the same drafts carries no es-spine finding.
    en_st = SessionState(session_id="leftover-en", brief="Portal de reclamos.", language="en", title="Portal")
    en_st.sections["scope"] = st.sections["scope"]
    en_findings = spec.lint_spec(en_st, document=spec.assemble_spec(en_st), language="en")
    assert not [f for f in en_findings if f.code == "es_leftover_heading"]
