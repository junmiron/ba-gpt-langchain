"""es chrome census — fix-es-spec-language-leak task 1.1.

Pre-fix these tests FAIL with non-zero counts (the RED evidence for task 1.1); after the
routing work they must pass with zero hits. The census list is the fixed-English chrome
inventory of the assembly path: heading constants, section-mapping spine titles, table-cell
fallbacks and gap/marker strings in ``ba_agent.spec`` (fillers and generated sections), plus
the ``### {role} Persona`` heading pattern and the §2 dual-set structural check.

Scope notes:
* Writing-path fallbacks (``roles/writing.py`` ``### Use Cases`` / ``### Casos de Uso``) do
  not fire in an assembly census — they are routed at ``roles/writing.py:48``/``:152``; the
  dedicated en/es mirror test lives in ``tests/test_spanish_support.py``
  (``test_writing_fallback_heading_mirrors_language``, change ``fix-es-spec-coverage-gaps``
  task 2.6, 2026-12-16).
* Deep status-model notes that these fixtures cannot reach (canonical recorded note, flags
  note) are unit-tested in ``tests/test_spanish_support.py``
  (``test_es_status_model_notes_localized_with_en_twin``, same task 2.6). The §10.2
  unstated-rhythm label and note (``kpi.cadence_not_stated_label`` / ``kpi.unstated_rhythm``,
  task 2.7, probe finding 2026-12-16) are routed chrome — the en literals are inventoried
  below and the positive es twin is pinned in the same file.
* The permission-matrix no-actions note (es-reachable; both census fixtures cannot reach
  it) is routed and guarded by ``test_spanish_support.py`` —
  ``test_es_matrix_no_actions_note_localized_with_en_twin`` (change
  ``fix-es-spec-coverage-gaps`` task 1, 2026-12-15).
* The es persona heading fix keeps the established ``Persona`` vocabulary (the H2 already
  reads "Roles de Usuario y Personas") and only breaks the English-style bare compound:
  the pattern below matches ``### X Persona`` but not the em-dash apposition ``### X — Persona``.
* The en twin pins the byte-identity invariant (task 2.1): routing literals through i18n must
  not change one byte of English assembly output.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

import pytest

from ba_agent import spec
from ba_agent.schemas import (
    LedgerItem,
    PlanResult,
    Priority,
    RequirementCategory,
    SessionState,
    SummaryDoc,
)

#: sha256 of the en assembly STRING of :func:`_rich_state`("en") BEFORE any routing change —
#: the byte-identity baseline recorded by the task-1.1 probe run (fixture frozen in this file).
#: String bytes (UTF-8), not the on-disk file: text-mode writes CRLF-translate on Windows.
EN_RICH_BASELINE_SHA256 = "9b3bc706b345213d7a97ba06ff501533671dc72216bd538516a906aca4a81a68"

#: sha256 of the en assembly STRING of :func:`_poor_state`("en") — the poor-fixture twin of the
#: rich pin (task 2.3, D2): the poor path exercises the gap-fill chrome the rich fixture never
#: reaches, so a routing edit that changes only fallback wording stays visible here. Recorded
#: 2026-12-16 under :data:`PIN_REFERENCE_DATE`, the same freeze the rich baseline uses.
EN_POOR_BASELINE_SHA256 = "1602f737ae401fb5e83f3f15b2c7a07baff3d2cf9fc83948111ed268e58ef68b"

#: The reference date the en byte-identity pins were recorded on (2026-12-15, the task-1.1
#: probe). The title page embeds ``date.today()`` (spec.py ``cover_fields``), so every pin must
#: freeze the clock or it drifts one cell per calendar day — the 2026-12-16 rollover failed the
#: rich pin on nothing but the date; under this freeze the baseline reproduces byte-for-byte.
PIN_REFERENCE_DATE = date(2026, 12, 15)


class _FrozenDate:
    """A ``datetime.date`` stand-in pinned to :data:`PIN_REFERENCE_DATE` for the sha pins."""

    @staticmethod
    def today() -> date:
        return PIN_REFERENCE_DATE


@pytest.fixture()
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Freeze the assembly clock so the byte-identity pins are calendar-independent (task 2.3)."""
    monkeypatch.setattr(spec, "date", _FrozenDate)


CHROME_LITERALS: tuple[str, ...] = (
    # §2 scope / platforms
    "The solution includes:",
    "TBD — no platforms or external systems were named",
    "### In Scope",
    "### Out of Scope",
    "### Won't Have",
    "### Platforms and Systems",
    "### Key Business Objectives",
    "no in-scope items were confirmed",
    "nothing has been declared out of scope",
    "no business objectives were confirmed",
    "no reason was recorded",
    # §5 roles / personas / matrix
    "Role Summary Table",
    "Permission Matrix",
    "Actions recorded:",
    "no recorded action",
    "A dash means the ledger records no permission",
    "the summary records no need for the",
    "no capability was captured for the",
    "more permission(s) the ledger records for this role",
    "no permission boundary was confirmed for the",
    # §7 process flow + swimlane + status model
    "Process Flow Narrative",
    "Swimlane Summary",
    "No end-to-end flow was captured",
    "Read the diagram below in order",
    "_Mermaid source —",
    "No process diagram was produced for this run",
    "### Canonical Status Model",
    "### Status Model (recorded — awaiting human confirmation)",
    "### Status Model (proposed — derived from the diagram, not yet canonical)",
    "— (entry point)",
    "— (terminal)",
    "transitions quoted from ledger rows",
    "the record the stakeholder stood behind",
    "no stakeholder has confirmed it",
    "recorded states the figure never reaches",
    "figure states the record does not name",
    "The run's figure disagrees with the recorded model",
    "no status set could be read",
    "no ledger row states the lifecycle",
    "Flags kept out of the status set",
    # §9 stories
    "No standalone user stories were captured",
    "no acceptance captured for",
    "derived — not sponsor-captured",
    "derived — no acceptance criteria captured",
    "no user story has been captured for the",
    "### Generated stories (derived — not sponsor-captured)",
    "### No story captured for",
    "no role evidence in the ledger",
    "appear in these stories but not in the role personas",
    "| ID | Role as stated | User story | Acceptance criteria |",
    # §3 functional
    "relocated from the section-3 draft",
    "Requirements",
    # §6 boundary spine
    "### Assumptions",
    "### Constraints",
    "### Dependencies",
    "### Risks and Mitigations",
    # §10 kpis
    "### Core KPIs",
    "### Reporting Cadence",
    "### Dashboard Requirements",
    "Display obligations, each stated once",
    "metric(s) were captured but none says what a report or dashboard must show",
    "have no stated review rhythm",
    "Cadence not stated",
    "will not be looked at",
    "TBD — see evidence",
    # §11 integrations
    "### Integration Summary",
    "### Integration Dependencies",
    "no external system was named during the interview",
    "with no system named, no interface, credential or failure behaviour",
    "Every system listed above has its purpose",
    # generic register chrome
    "no acceptance criteria captured for this row",
)

#: The English-style bare compound "### {role} Persona". The es fix keeps "Persona" (established
#: vocabulary — the §5 H2 reads "Roles de Usuario y Personas") but breaks the compound with an
#: em-dash apposition, which this pattern deliberately does not match.
PERSONA_COMPOUND_RE = re.compile(r"^### [^—–\n]+ Persona\s*$", re.M)

#: English §2 spine titles, for the dual-set structural check.
_ENGLISH_SCOPE_TITLE_RE = re.compile(
    r"(?i)\b(in|out of) scope\b|won't have|platforms and systems|key business objectives"
)


def _rich_state(language: str) -> SessionState:
    """A synthetic session rich enough to fire every chrome class the assembly path can reach.

    Mirrors the live es leg's shape: drafted English §2 headings beside ledger-driven content,
    stakeholder roles with and without needs, an FR without acceptance or role evidence, a wont
    row without a reason, a metric, an integration system, decision rows giving one role four
    permissions, a lifecycle fact read off a non-human channel, a diagram whose states disagree
    with the recorded model, and stories — one naming a role outside the personas.
    """
    st = SessionState(
        session_id=f"s-{language}-census",
        brief="Portal de reclamos.",
        language=language,  # type: ignore[arg-type]
        title="Portal de reclamos",
    )
    st.plan = PlanResult(
        project_name="Portal de reclamos",
        objective="Reducir el tiempo de procesamiento de reclamos.",
    )
    st.summary = SummaryDoc(
        project_name="Portal de reclamos",
        objective="Reducir el tiempo de procesamiento de reclamos.",
        stakeholders=["Claims clerk — registra y sigue reclamos", "Supervisor — aprueba reclamos", "Auditor"],
        scope_in=["Registro de reclamos", "Consulta de estados"],
        scope_out=["Pagos automáticos"],
        objectives=["Reducir el tiempo de procesamiento"],
    )
    st.ledger = [
        LedgerItem(
            id="FR-001",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority.MUST,
            title="Registrar reclamo",
            body="El claims clerk registra un reclamo en el portal.",
            acceptance=[],
        ),
        LedgerItem(
            id="FR-002",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority.MUST,
            title="Aprobar reclamo",
            body="El supervisor aprueba el reclamo registrado.",
            acceptance=["El reclamo cambia a aprobado"],
        ),
        LedgerItem(
            id="FR-003",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority.SHOULD,
            title="Exportar reporte mensual",
            body="El sistema genera un reporte mensual de reclamos.",
            acceptance=[],
        ),
        LedgerItem(
            id="FR-004",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority.SHOULD,
            title="Resumen semanal de reclamos",
            body="El supervisor exporta un resumen semanal de los reclamos.",
            acceptance=[],
        ),
        LedgerItem(
            id="FR-005",
            kind="requirement",
            category=RequirementCategory.FUNCTIONAL,
            priority=Priority.WONT,
            title="Pagos automáticos",
            body="El portal no realiza pagos automáticos a los reclamantes.",
        ),
        LedgerItem(
            id="INT-001",
            kind="requirement",
            category=RequirementCategory.INTEGRATION,
            priority=Priority.SHOULD,
            title="Core banking API",
            body="Integración con el core bancario.",
            subject="Core banking",
        ),
        LedgerItem(
            id="DEC-001",
            kind="decision",
            title="Aprobación de supervisor",
            body="El supervisor puede aprobar reclamos.",
        ),
        LedgerItem(
            id="DEC-002", kind="decision", title="Rechazo de supervisor", body="El supervisor puede rechazar reclamos."
        ),
        LedgerItem(
            id="DEC-003",
            kind="decision",
            title="Edición de supervisor",
            body="El supervisor puede editar reclamos registrados.",
        ),
        LedgerItem(
            id="DEC-004",
            kind="decision",
            title="Exportación de supervisor",
            body="El supervisor puede exportar reportes.",
        ),
        LedgerItem(
            id="KPI-001",
            kind="requirement",
            category=RequirementCategory.REPORTING,
            priority=Priority.SHOULD,
            title="Tiempo de procesamiento",
            body="Medir el tiempo de procesamiento de reclamos.",
        ),
        LedgerItem(
            id="FACT-001",
            kind="fact",
            title="Lifecycle",
            body="The claim lifecycle has exactly 2 states: Submitted and Closed. Transitions: Submitted -> Closed.",
            source_channel="simulated",
        ),
    ]
    st.sections = {
        "scope": (
            "### In Scope\n- Registro de reclamos\n\n"
            "### Out of Scope\n- Pagos automáticos\n\n"
            "### Won't Have\n- Nada excluido\n\n"
            "### Key Business Objectives\n- Reducir el tiempo\n\n"
            "### Dentro del Alcance\n- Contenido redactado por el modelo en español\n"
        ),
        "roles_personas": "",
        "functional_requirements": "### Notas sobre la implementación acordada por el equipo\nEl equipo acordó usar Docker para los despliegues.\n",
        "assumptions_constraints": "",
        "kpis": "",
        "integrations": "",
        "use_cases": (
            "US-001: Como Claims clerk, quiero registrar un reclamo, para iniciar el proceso. "
            "Acceptance criteria: el reclamo queda registrado.\n"
            "US-002: Como Auditor externo, quiero consultar el historial, para revisar la trazabilidad.\n"
        ),
        "user_stories": "",
        "non_functional_requirements": "",
        "glossary": "",
    }
    st.diagrams = [{"code": "flowchart TD\n  A[Inicio] --> B[Fin]", "title": "Flujo de reclamos"}]
    return st


def _poor_state(language: str) -> SessionState:
    """A session with nothing captured: fires the gap-fallback chrome (the TBD notes)."""
    return SessionState(
        session_id=f"s-{language}-poor-census",
        brief="",
        language=language,  # type: ignore[arg-type]
        title="Portal de reclamos",
    )


def _chrome_hits(doc: str) -> dict[str, int]:
    # D1 (task 2.2): the §2 structural check below strips the ordinal prefix from drafted
    # headings; the census must strip it too, or a numbered leftover ("### 2.6 Exclusions")
    # reads as a miss while the inventory's literals are the bare heading cores.
    normalized = re.sub(r"(?m)^### \d+(?:\.\d+)*\.?\s+", "### ", doc)
    hits = {literal: normalized.count(literal) for literal in CHROME_LITERALS}
    personas = PERSONA_COMPOUND_RE.findall(normalized)
    if personas:
        hits["### {role} Persona (compound pattern)"] = len(personas)
    return {literal: count for literal, count in hits.items() if count}


def _report(hits: dict[str, int]) -> str:
    return "\n".join(f"  x{count} {literal!r}" for literal, count in sorted(hits.items()))


def test_es_rich_assembly_has_no_fixed_english_chrome() -> None:
    doc = spec.assemble_spec(_rich_state("es"))
    hits = _chrome_hits(doc)
    assert not hits, "fixed-English chrome in the es rich assembly:\n" + _report(hits)


def test_es_poor_assembly_has_no_fixed_english_chrome() -> None:
    doc = spec.assemble_spec(_poor_state("es"))
    hits = _chrome_hits(doc)
    assert not hits, "fixed-English gap-fallback chrome in the es poor assembly:\n" + _report(hits)


def test_es_scope_has_a_single_spanish_heading_set() -> None:
    """§2 ships one heading set: the five canonical subsections, in Spanish, no dual set.

    Pre-fix the es document carried the English canonical spine (2.1-2.5) beside the Spanish
    model-drafted leftovers (2.6+). Post-fix the model-drafted headings — English or Spanish —
    merge into the Spanish canonical set and the leftover block is re-homed, never duplicated.
    """
    doc = spec.assemble_spec(_rich_state("es"))
    match = re.search(r"^## 2\..*?$\n(.*?)(?=^## 3\.|\Z)", doc, re.M | re.S)
    assert match, "section 2 not found in the es assembly"
    headings = [heading.strip() for heading in re.findall(r"^### (.+)$", match.group(1), re.M)]
    cores = [re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", heading) for heading in headings]
    english = [heading for heading in cores if _ENGLISH_SCOPE_TITLE_RE.search(heading)]
    assert not english, f"English §2 headings in the es document: {english}"
    assert len(headings) == 5, f"expected the 5 canonical es §2 subsections, got {len(headings)}: {headings}"


def test_en_rich_assembly_is_byte_identical(frozen_clock: None) -> None:
    """The en twin of the census fixture must not change by one byte (task 2.1 invariant).

    The clock is frozen to :data:`PIN_REFERENCE_DATE` (task 2.3): the title page embeds
    ``date.today()``, so an unfrozen pin fails on every calendar rollover — the recorded
    baseline is only meaningful against the date it was taken on.
    """
    doc = spec.assemble_spec(_rich_state("en"))
    digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()
    assert digest == EN_RICH_BASELINE_SHA256, (
        "en assembly drifted from the pre-fix baseline — routing must not change English output.\n"
        f"  baseline: {EN_RICH_BASELINE_SHA256}\n  actual:   {digest}"
    )


def test_en_poor_assembly_is_byte_identical(frozen_clock: None) -> None:
    """The en poor-fixture twin must not change by one byte (task 2.3, D2)."""
    doc = spec.assemble_spec(_poor_state("en"))
    digest = hashlib.sha256(doc.encode("utf-8")).hexdigest()
    assert digest == EN_POOR_BASELINE_SHA256, (
        "en poor assembly drifted from the recorded baseline — routing must not change English output.\n"
        f"  baseline: {EN_POOR_BASELINE_SHA256}\n  actual:   {digest}"
    )


def test_es_gap_fallbacks_appear_localized() -> None:
    """Task 2.2: gap marking stays visible in es — the localized fallback ships, silence does not.

    The census asserts fixed-English chrome is absent; this asserts the positive half: every gap the
    fixtures exercise still names its gap, in Spanish. Fragments probe-verified against the frozen
    fixtures (rich + poor) before being pinned here.
    """
    poor = spec.assemble_spec(_poor_state("es"))
    rich = spec.assemble_spec(_rich_state("es"))
    expected = {
        "missing acceptance (requirement tables)": (
            "sin criterios de aceptación capturados para esta fila",
            rich,
        ),
        "no standalone stories note": ("No se capturaron historias de usuario independientes", poor),
        "role-without-story note": ("no se ha capturado ninguna historia de usuario", rich),
        "role-without-evidence line": ("sin evidencia de rol en el registro", rich),
        "dependencies gap note": ("no se capturaron sistemas externos ni cuentas", poor),
        "assumptions gap note": ("no se registraron supuestos", poor),
        "constraints gap note": ("no se han capturado límites", poor),
        "risks gap note": ("no se registraron riesgos", poor),
        "terminal lifecycle marker": ("— (estado terminal)", rich),
        "unstated-cadence label (§10.2)": ("Ritmo de revisión no declarado", rich),
        "unstated-rhythm note (§10.2)": ("nadie las revisará", rich),
        "metric trace no-match cell (§10.1)": ("TBD — evidencia: ninguna fila del registro", rich),
    }
    for label, (fragment, doc) in expected.items():
        assert fragment in doc, f"es gap fallback absent ({label}): {fragment!r}"
