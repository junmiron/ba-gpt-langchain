"""Central localization catalog (en/es) for the BA agent.

Design contract (openspec change ``add-spanish-support``, decision D1):

* ``Language`` is the canonical type for every language decision in the codebase.
* Every Spanish user-facing string lives here. English literals stay at their
  original call sites unless this module deliberately unifies them into a
  bilingual table (cover labels, MoSCoW, status, categories, severity, summary
  headings) — a table here is the single source for both languages.
* Technical identifiers (``FR-001``, ``NFR-001``, ``UC-001``, ``KPI-001``, enum
  tokens, JSON schema keys, deliverable filenames) are never localized.
* ``SPEC_TEMPLATE`` in ``spec.py`` stays the single English source of truth for
  section structure; ``SECTION_ES`` holds only the Spanish ``(title, guidance)``
  overrides, keyed 1:1 by section id (a unit test pins the pairing).
* ``fold_accents`` and ``unicode_words`` power matching keys so accented Spanish
  input matches unaccented input; display strings are never folded.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Language = Literal["en", "es"]
DEFAULT_LANGUAGE: Language = "en"
SUPPORTED_LANGUAGES: tuple[Language, ...] = ("en", "es")

#: Alias table for ``normalize_language``/``parse_api_language``. Keys are matched
#: against the casefolded, stripped input; locale tags ("en-US", "es_MX") match by
#: prefix in the helpers below.
_LANGUAGE_ALIASES: dict[str, Language] = {
    "en": "en",
    "english": "en",
    "es": "es",
    "spanish": "es",
    "español": "es",
    "espanol": "es",
}

_LOCALE_TAG_RE = re.compile(r"^(en|es)([-_].+)?$")

#: Tag -> language for the locale-prefix branch of the normalizers.
_LANG_BY_TAG: dict[str, Language] = {"en": "en", "es": "es"}


def _canonical_language_key(value: object) -> str:
    if value is None or not isinstance(value, str):
        # Lenient path: ``normalize_language`` coerces anything unrecognized to
        # the default; ``parse_api_language`` rejects it via the empty key.
        return ""
    return value.strip().casefold()


def normalize_language(value: object) -> Language:
    """Lenient normalization for legacy state: known aliases map to their language,
    anything unrecognized coerces to ``DEFAULT_LANGUAGE`` ("en").

    Used when loading a persisted ``SessionState`` whose stored language predates
    this change or was written by an older build: an unknown value must never
    brick the session, it falls back to English.
    """
    key = _canonical_language_key(value)
    if key in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[key]
    tag = _LOCALE_TAG_RE.match(key)
    if tag:
        return _LANG_BY_TAG[tag.group(1)]
    return DEFAULT_LANGUAGE


def parse_api_language(value: object) -> Language:
    """Strict normalization for the HTTP/API boundary: known aliases normalize,
    anything unsupported raises ``ValueError`` (FastAPI renders it as HTTP 422).

    Owner ruling P1 (2026-12-12): an explicit ``"fr"`` on ``POST /api/sessions``
    is a client error, not a silent downgrade to English.
    """
    key = _canonical_language_key(value)
    if key in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[key]
    tag = _LOCALE_TAG_RE.match(key)
    if tag:
        return _LANG_BY_TAG[tag.group(1)]
    raise ValueError(f"unsupported language {value!r}; supported: {', '.join(sorted(_LANGUAGE_ALIASES))}")


# --------------------------------------------------------------------------- unicode helpers


def fold_accents(text: str, *, mode: str = "after") -> str:
    """Strip diacritical marks: NFD-decompose, drop combining marks, recompose (NFC).

    ``mode`` declares where the call sits in a normalization pipeline and is
    validated so a typo fails offline instead of silently mislabeling a key:
    ``"before"`` for identifier normalization (the caller slugs/validates the
    folded string afterwards), ``"after"`` for matching keys (the caller has
    already lowercased and split). The folding itself is identical in both modes.
    Display strings must never be folded — only internal matching keys.
    """
    if mode not in ("before", "after"):
        raise ValueError(f"fold_accents mode must be 'before' or 'after', got {mode!r}")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFC", stripped)


#: Unicode-preserving word extraction: letters and digits, no underscores, no
#: ASCII-only ``[a-z0-9]`` wall. Accented words survive whole ("integración").
_UNICODE_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


def unicode_words(text: str) -> list[str]:
    """All word tokens (letters+digits) in ``text``, diacritics preserved."""
    return _UNICODE_WORD_RE.findall(text or "")


#: Spanish function words for dedup/overlap matching, stored in folded form so
#: they match folded text keys ("está" folds to "esta", which is also the
#: demonstrative — matching keys fold both sides, display never changes).
STOPWORDS_ES: frozenset[str] = frozenset(
    {
        "a",
        "al",
        "con",
        "del",
        "de",
        "el",
        "ella",
        "ellas",
        "ello",
        "ellos",
        "en",
        "es",
        "esa",
        "esas",
        "ese",
        "eses",
        "esto",
        "estos",
        "ha",
        "han",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "muy",
        "nada",
        "ni",
        "no",
        "nos",
        "o",
        "onde",
        "os",
        "para",
        "por",
        "que",
        "se",
        "segun",
        "ser",
        "si",
        "sin",
        "sobre",
        "son",
        "su",
        "sus",
        "te",
        "todo",
        "toda",
        "todos",
        "todas",
        "un",
        "una",
        "unas",
        "unos",
        "y",
        # interrogatives and remaining function words a Spanish question leans on
        "como",
        "cuando",
        "cual",
        "cuales",
        "cuanto",
        "cuanta",
        "cuantos",
        "cuantas",
        "quien",
        "quienes",
        "este",
        "esta",
        "estas",
        "entre",
        "hasta",
        "desde",
        "porque",
        "tambien",
        "ya",
        "otro",
        "otra",
        "otros",
        "otras",
        "cada",
        "mismo",
        "misma",
    }
)


def prompt_language_instruction(language: Language) -> str:
    """System-level directive injected by ``prompts.render`` above the ``---USER---``
    separator for format-branching templates. English gets the empty string, so
    every English prompt stays byte-identical (pinned E2E baseline hashes).
    """
    if language == "es":
        return (
            "Escriba toda la salida destinada al usuario en español neutro y formal, sin regionalismos. "
            "Conserve sin cambios los identificadores técnicos: claves JSON, tokens de enumeración, ids "
            "de registro (FR-, NFR-, UC-, US-, KPI-, INT-, DAT-), nombres de archivo y fragmentos de "
            "código. El formato de salida requerido no cambia."
        )
    return ""


def and_join(words: Sequence[str], language: Language = "en") -> str:
    """Join a list with the language's conjunction: EN ", … and …", ES ", … y …"
    (ES switches to "e" before an i-/hi- sound, e.g. "Integración e Interoperabilidad")."""
    items = [w for w in words if w]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if language == "es":
        last = items[-1].lstrip()
        low = last.casefold()
        # "y" becomes "e" before an i-/hi- sound ("Integración e Interoperabilidad"),
        # except hie- words whose i forms the /je/ diphthong ("padres y hielo").
        conj = "e" if (low.startswith("i") or low.startswith("hi")) and not low.startswith("hie") else "y"
        return ", ".join(items[:-1]) + f" {conj} " + items[-1]
    return ", ".join(items[:-1]) + " and " + items[-1]


# --------------------------------------------------------------------------- section catalog

#: Spanish ``(title, guidance)`` overrides for every ``SPEC_TEMPLATE`` section id.
#: ``title`` strings are pinned by the change design; ``guidance`` mirrors the
#: English guidance faithfully in neutral formal Spanish. Static sections keep
#: empty guidance exactly as ``SPEC_TEMPLATE`` does. A unit test pins the 1:1
#: pairing with ``SPEC_TEMPLATE`` ids (no extra, no missing).
SECTION_ES: dict[str, tuple[str, str]] = {
    "title": ("", ""),
    "introduction": (
        "1. Introducción",
        "Propósito del documento, contexto del proyecto, objetivos de negocio y medidas de éxito.",
    ),
    "scope": (
        "2. Alcance",
        "Cuatro subtítulos, en este orden: ### Dentro del Alcance y ### Fuera del Alcance (lo que el "
        "proyecto asume y lo que explícitamente no, con límites frente a sistemas adyacentes), "
        "### Plataformas y Sistemas (las aplicaciones, dispositivos y canales que el producto toca) y "
        "### Objetivos Clave de Negocio (los resultados contra los cuales el patrocinador firma). "
        "Explique los límites y por qué están ahí; las listas mismas se llenan desde el resumen "
        "aprobado, así que no invente sistemas ni objetivos que el interlocutor nunca nombró.",
    ),
    "functional_requirements": (
        "3. Requisitos Funcionales",
        "Estructure la sección en un párrafo corto por grupo de capacidades y nombre los grupos con "
        "subtítulos ### — una capacidad que el producto ofrece (`Presentación de Reclamos y "
        "Adjuntos`), nunca el tema de la entrevista que reunió el requisito (`Alcance Dentro/Fuera`, "
        "`Revisión de la Especificación`) y nunca el título de otra sección. Cite cada requisito por "
        "su id de registro dentro del párrafo que lo discute (`Los brókeres presentarán reclamos "
        "(FR-001)`): las tablas | ID | Requisito | Prioridad | se generan por capacidad a partir de "
        "esas citas, así que una fila que su borrador nunca nombre queda fuera de toda subsección.",
    ),
    "non_functional_requirements": (
        "4. Requisitos No Funcionales",
        "Escriba las cinco subsecciones — Disponibilidad y Fiabilidad, Seguridad y Cumplimiento, "
        "Rendimiento y Capacidad, Usabilidad, Mantenibilidad y Ciclo de Vida de Integración. Una "
        "tabla por subsección (| Requisito | Objetivo |) cuya columna Objetivo indique un umbral "
        "medible y cómo se verificará; no escriba una columna ID, porque el ensamblador asigna a "
        "cada fila su id de registro (la sección 10 establece la misma regla para los KPI, y una "
        "fila sin id se lee, para el patrocinador, como un compromiso que nadie posee). Cuando un "
        "objetivo aún no esté verificado, enuncie el requisito solo hasta donde el registro lo "
        "respalde y deje la brecha a la sección 14 — nunca escriba la palabra TBD aquí.",
    ),
    "roles_personas": (
        "5. Roles de Usuario y Personas",
        "Un subtítulo ### <Rol> Persona por rol del resumen aprobado, cada uno con una línea "
        "**Persona:**, una lista de **Capacidades:** y una lista de **Permisos:** — lo que el rol "
        "puede cambiar y lo que no debe. La tabla resumen de roles final se genera desde el "
        "registro, así que no la repita como tabla propia.",
    ),
    "assumptions_constraints": (
        "6. Supuestos y Restricciones",
        "Cuatro subtítulos: ### Supuestos (supuestos de trabajo que deben validarse, cada uno con "
        "cómo se comprobará); ### Restricciones (cada una con su tipo — presupuesto, cronograma, "
        "regulatorio, técnico, recurso — y lo que exige o prohíbe); ### Dependencias (sistemas, "
        "equipos y datos de los que depende la entrega, con el responsable de cada uno); y ### "
        "Riesgos y Mitigaciones (cada riesgo con su consecuencia y una severidad Alta/Media/Baja). "
        "La tabla de restricciones y el registro de riesgos se generan desde el registro, así que "
        "explique en lugar de repetirlos.",
    ),
    "process_flow": (
        "7. Flujo de Proceso de Extremo a Extremo y Diagrama de Proceso",
        "",
    ),
    "use_cases": (
        "8. Casos de Uso e Historias de Usuario",
        "Casos de uso UC-01…UC-NN, cada uno con sus criterios de aceptación. Luego liste las "
        "historias de usuario como `US-01 — Como <rol>, quiero <objetivo>, para <beneficio>. "
        "Criterios de aceptación: …` — la sección 9 las publica agrupadas por rol, así que no "
        "escriba aquí un encabezado `### Historias de Usuario`; el ensamblador lo descarta.",
    ),
    "user_stories": (
        "9. Historias de Usuario por Rol",
        "",
    ),
    "kpis": (
        "10. KPIs, Métricas de Éxito y Frecuencia de Reporte",
        "Una tabla de métricas de éxito medibles: Métrica | Línea base | Objetivo | Cómo se mide | "
        "Reportado por | Frecuencia. No escriba una columna ID ni coloque ids FR-/NFR-/INT- donde "
        "corresponda una métrica — el ensamblador asigna a cada métrica su propio id KPI- y lista "
        "los ids de requisito a los que traza. La tabla de métricas es la única tabla cuyas "
        "columnas id y Traza a posee el ensamblador: la regla compartida de 'reutilizar los ids de "
        "requisito exactamente' no aplica dentro de ella (hallazgo de revisión M14). Una métrica "
        "que aún no tenga número corresponde a la sección 14, no a un marcador de posición aquí.",
    ),
    "integrations": (
        "11. Integraciones y Sistemas Externos",
        "Todo sistema externo que el producto toca, claveado a los ids del registro (INT-001 …): "
        "sistema, dirección del flujo de datos, mecanismo/protocolo, responsable, y qué sucede "
        "cuando no está disponible. No escriba una subsección de Resumen de Integraciones ni de "
        "Dependencias de Integración — el ensamblador cierra la sección con ambas, después de "
        "cada sistema.",
    ),
    "acceptance_summary": (
        "12. Resumen de Criterios de Aceptación",
        "",
    ),
    "glossary": (
        "13. Glosario",
        "Términos y siglas específicos del proyecto.",
    ),
    "open_questions": (
        "14. Preguntas Abiertas y Brechas",
        "",
    ),
    "traceability": (
        "Apéndice A — Trazabilidad de Requisitos",
        "",
    ),
}

# --------------------------------------------------------------------------- cover / status labels

#: Unified cover label table: one source for both languages. Renderers and the
#: markdown cover must agree on these labels (design D7).
COVER_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "version": "Version",
        "date": "Date",
        "status": "Status",
        "author": "Author",
        "sponsor": "Sponsor",
        "related_area": "Related Area",
    },
    "es": {
        "version": "Versión",
        "date": "Fecha",
        "status": "Estado",
        "author": "Autor",
        "sponsor": "Patrocinador",
        "related_area": "Área relacionada",
    },
}

#: The template-rendered cover header rows every renderer must filter out before
#: appending its own cover block — both languages, one frozenset (design D7).
COVER_HEADER_LABELS: frozenset[str] = frozenset({"Version", "Date", "Status", "Versión", "Fecha", "Estado"})

COVER_AUTHORS: dict[Language, str] = {
    "en": "BA agent (LangChain)",
    "es": "Agente BA (LangChain)",
}

#: Document status strings (pinned). ``default`` is the renderer fallback when no
#: approval state is recorded yet.
STATUS_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "approved_draft": "Approved draft",
        "draft_for_review": "Draft for review",
        "approved_drafting": "Approved — drafting",
        "draft_awaiting": "Draft — awaiting approval",
        "default": "Draft",
    },
    "es": {
        "approved_draft": "Borrador aprobado",
        "draft_for_review": "Borrador en revisión",
        "approved_drafting": "Aprobado — en redacción",
        "draft_awaiting": "Borrador — pendiente de aprobación",
        "default": "Borrador",
    },
}

# --------------------------------------------------------------------------- register label tables

#: MoSCoW priority display labels (pinned). Keys are the canonical enum tokens.
MOSCOW_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "must": "Must Have",
        "should": "Should Have",
        "could": "Could Have",
        "wont": "Won't Have",
    },
    "es": {
        "must": "Debe tener",
        "should": "Debería tener",
        "could": "Podría tener",
        "wont": "No tendrá",
    },
}

#: Requirement category display labels (pinned for ES). Keys are the canonical
#: ``RequirementCategory`` enum tokens.
CATEGORY_LABELS: dict[Language, dict[str, str]] = {
    "en": {
        "functional": "Functional",
        "non_functional": "Non-Functional",
        "integration": "Integration",
        "data": "Data",
        "reporting": "Reporting",
    },
    "es": {
        "functional": "Funcional",
        "non_functional": "No funcional",
        "integration": "Integración",
        "data": "Datos",
        "reporting": "Reportes",
    },
}

#: Risk severity display labels (pinned for ES). Keys are canonical tokens.
SEVERITY_LABELS: dict[Language, dict[str, str]] = {
    "en": {"high": "High", "medium": "Medium", "low": "Low"},
    "es": {"high": "Alta", "medium": "Media", "low": "Baja"},
}

# --------------------------------------------------------------------------- NFR catalogs

#: Spanish display names for the 19 pinned NFR categories (pinned by design).
#: Keys are the canonical English category titles from ``corpus/nfr_categories.yaml``.
NFR_CATEGORY_ES: dict[str, str] = {
    "Availability": "Disponibilidad",
    "Backup": "Respaldo",
    "Disaster Recovery": "Recuperación ante Desastres",
    "Supportability": "Soportabilidad",
    "Reliability": "Fiabilidad",
    "Maintainability": "Mantenibilidad",
    "Integration": "Integración",
    "Interoperability": "Interoperabilidad",
    "Compatibility": "Compatibilidad",
    "Portability": "Portabilidad",
    "Performance": "Rendimiento",
    "Capacity": "Capacidad",
    "Scalability": "Escalabilidad",
    "Elasticity": "Elasticidad",
    "Data Management": "Gestión de Datos",
    "Data Integrity": "Integridad de Datos",
    "Security": "Seguridad",
    "Usability": "Usabilidad",
    "Legal & Regulatory": "Legal y Normativo",
}

#: Spanish evidence needles per NFR category, mirroring the English needle sets in
#: ``corpus/nfr_category_needles.yaml``. Needles are matched against accent-folded
#: text (``fold_accents``), so they are stored in natural accented form and folded
#: at match time by the caller. Acronym needles (sla, rto, rpo, rbac, gdpr, mfa,
#: wcag, api, sftp, emr, wcag) are language-neutral and kept as-is.
NFR_NEEDLES_ES: dict[str, tuple[str, ...]] = {
    "Availability": (
        "disponibilidad",
        "caída",
        "caídas",
        "tiempo de actividad",
        "modo degradado",
        "fuera de servicio",
        "interrupción",
        "sla",
    ),
    "Backup": (
        "respaldo",
        "respaldos",
        "copia de seguridad",
        "restauración",
        "restaurar",
    ),
    "Disaster Recovery": (
        "recuperación ante desastres",
        "conmutación por error",
        "sitio alterno",
        "plan de recuperación",
        "rto",
        "rpo",
        "failover",
    ),
    "Supportability": (
        "soportabilidad",
        "soporte",
        "proceso de soporte",
        "equipo de soporte",
        "triaje",
        "escalamiento",
        "escalación",
    ),
    "Reliability": (
        "fiabilidad",
        "confiabilidad",
        "reintento",
        "reintentos",
        "letra muerta",
        "idempotencia",
    ),
    "Maintainability": (
        "mantenibilidad",
        "control de versiones",
        "configuración",
        "actualización",
        "mantenimiento",
    ),
    "Integration": (
        "integración",
        "llamada a api",
        "llamadas a api",
        "webhook",
        "sftp",
    ),
    "Interoperability": (
        "interoperabilidad",
        "interoperable",
        "emr",
        "contrato de api",
        "handshake",
        "intercambio",
    ),
    "Compatibility": (
        "compatibilidad",
        "navegador",
        "outlook",
        "dispositivo",
    ),
    "Portability": (
        "portabilidad",
        "instalación local",
        "on-premise",
        "on-prem",
        "proveedor de nube",
        "bloqueo de proveedor",
    ),
    "Performance": (
        "rendimiento",
        "latencia",
        "tiempo de respuesta",
        "throughput",
        "tiempo límite",
        "velocidad",
    ),
    "Capacity": (
        "capacidad",
        "almacenamiento",
        "volumen",
        "cuota",
        "plan de capacidad",
    ),
    "Scalability": (
        "escalabilidad",
        "escalable",
        "concurrentes",
        "concurrencia",
        "throughput",
        "crecimiento",
    ),
    "Elasticity": (
        "elasticidad",
        "autoescalado",
        "escalado automático",
        "pico",
        "burst",
    ),
    "Data Management": (
        "retención",
        "deduplicación",
        "calidad de datos",
        "entrada de datos",
        "punto único de verdad",
        "registro maestro",
        "gestión de datos",
    ),
    "Data Integrity": (
        "integridad",
        "manipulación",
        "pista de auditoría",
        "conciliación",
        "suma de verificación",
        "inmutable",
        "checksum",
    ),
    "Security": (
        "autenticación",
        "autorización",
        "cifrado",
        "control de acceso",
        "permiso",
        "mfa",
        "seguridad",
        "rbac",
    ),
    "Usability": (
        "usabilidad",
        "capacitación",
        "pantalla",
        "paso del flujo",
        "experiencia de usuario",
        "accesibilidad",
    ),
    "Legal & Regulatory": (
        "legal",
        "regulatorio",
        "gdpr",
        "cumplimiento",
        "retención legal",
        "estatutario",
        "normativo",
    ),
}

#: Spanish needles for the six fallback NFR topics (``spec.NFR_TOPICS`` keys stay
#: English — they are internal identifiers). Same folded-at-match-time contract.
NFR_TOPICS_ES: dict[str, tuple[str, ...]] = {
    "performance": (
        "rendimiento",
        "latencia",
        "tiempo de respuesta",
        "velocidad",
        "throughput",
        "tiempo límite",
        "escalab",
        "capacidad",
        "concurrent",
        "volumen",
    ),
    "security": (
        "seguridad",
        "autenticación",
        "autorización",
        "cifrado",
        "rbac",
        "gdpr",
        "auditoría",
        "registro",
        "retención",
        "sesión",
        "tiempo límite",
        "inactividad",
    ),
    "availability": (
        "disponibilidad",
        "tiempo de actividad",
        "sla",
        "recuperación",
        "respaldo",
        "rto",
        "rpo",
        "resiliencia",
    ),
    "scalability": (
        "escalab",
        "capacidad",
        "concurrent",
        "volumen",
        "crecimiento",
    ),
    "usability": (
        "usabilidad",
        "accesible",
        "accesibilidad",
        "wcag",
        "experiencia de usuario",
        "usab",
    ),
    "maintainability": (
        "mantenibil",
        "soportabil",
        "extensib",
        "modular",
        "observabil",
        "ciclo de vida",
        "despliegue",
        "ci/cd",
        "configuración",
    ),
}

# --------------------------------------------------------------------------- coverage & gaps

#: The three coverage-floor kinds, in the fixed order the locale tuples use.
COVERAGE_KINDS: tuple[str, str, str] = ("functional", "non_functional", "metrics")

#: Coverage gap labels per locale. The English values mirror ``spec.COVERAGE_LABELS``
#: byte-for-byte (a unit test pins the parity); the Spanish values are pinned by
#: the design. ``_recount_gap_line`` and the gap generators select by language so
#: generator and matcher can never drift (design D1).
COVERAGE_LABELS_LOCALE: dict[Language, dict[str, str]] = {
    "en": {
        "functional": "functional requirements",
        "non_functional": "non-functional requirements",
        "metrics": "reporting (KPI) requirements",
    },
    "es": {
        "functional": "requisitos funcionales",
        "non_functional": "requisitos no funcionales",
        "metrics": "requisitos de reporte (KPI)",
    },
}


@dataclass(frozen=True)
class GapPattern:
    """One co-located gap template + matcher regex for one language.

    ``template`` is a ``str.format`` template with the same placeholders in every
    language; ``regex`` (when present) must match the rendered output and carries
    the named groups ``_recount_gap_line`` reads. Fixed-sentence gaps have
    ``regex=None`` and are compared by identity.
    """

    template: str
    regex: re.Pattern[str] | None = None


#: Per-language gap registry (design D1): the deterministic gap generators and the
#: render-time recount read the same table, so template and regex cannot drift.
#: English templates/regexes mirror ``spec.py`` byte-for-byte; Spanish entries are
#: the pinned translations with parallel named groups.
GAP_REGISTRY: dict[Language, dict[str, GapPattern]] = {
    "en": {
        "full_shortfall": GapPattern(
            "We captured {have} {label}; the target is {floor}. Which {label} are still missing?",
            re.compile(
                r"^We captured \d+ (?P<label>.+?); the target is (?P<floor>\d+)\."
                r" Which (?P=label) are still missing\?$"
            ),
        ),
        "category_census": GapPattern(
            "Quality-attribute categories still untouched: {names} — the target is {floor} "
            "categories and the ledger touches {have}.",
            re.compile(
                r"^Quality-attribute categories still untouched: (?P<names>.+) — the target is "
                r"(?P<floor>\d+) categories and the ledger touches (?P<have>\d+)\.$"
            ),
        ),
        "boundary": GapPattern("The boundary of the project (what is in and out of scope) is still undefined."),
        "no_nfr_targets": GapPattern("No non-functional targets (performance, security, availability) were captured."),
        "no_decisions": GapPattern(
            "No explicit design decisions recorded yet — which options were ruled out matters to delivery."
        ),
        "functional_floor": GapPattern(
            "Only {n} functional requirement(s) captured (expected at least {floor}) — we need "
            "the main capabilities the system must provide.",
            re.compile(r"^Only \d+ functional requirement\(s\) captured \(expected at least (?P<floor>\d+)\)"),
        ),
        "quality_untouched": GapPattern(
            "These quality attributes are untouched: {names}.",
            re.compile(r"^These quality attributes are untouched: (?P<names>.+)\.$"),
        ),
    },
    "es": {
        "full_shortfall": GapPattern(
            "Capturamos {have} {label}; el objetivo es {floor}. ¿Cuáles {label} siguen faltando?",
            re.compile(
                r"^Capturamos \d+ (?P<label>.+?); el objetivo es (?P<floor>\d+)\."
                r" ¿Cuáles (?P=label) siguen faltando\?$"
            ),
        ),
        "category_census": GapPattern(
            "Categorías de atributos de calidad aún sin tocar: {names} — el objetivo es {floor} "
            "categorías y el registro toca {have}.",
            re.compile(
                r"^Categorías de atributos de calidad aún sin tocar: (?P<names>.+) — el objetivo es "
                r"(?P<floor>\d+) categorías y el registro toca (?P<have>\d+)\.$"
            ),
        ),
        "boundary": GapPattern("El límite del proyecto (qué está dentro y fuera del alcance) sigue sin definirse."),
        "no_nfr_targets": GapPattern(
            "No se capturaron objetivos no funcionales (rendimiento, seguridad, disponibilidad)."
        ),
        "no_decisions": GapPattern(
            "Aún no se registran decisiones de diseño explícitas — qué opciones se descartaron importa para la entrega."
        ),
        "functional_floor": GapPattern(
            "Solo se capturaron {n} requisito(s) funcional(es) (se esperan al menos {floor}) — "
            "necesitamos las capacidades principales que el sistema debe ofrecer.",
            re.compile(
                r"^Solo se capturaron \d+ requisito\(s\) funcional\(es\) \(se esperan al menos (?P<floor>\d+)\)"
            ),
        ),
        "quality_untouched": GapPattern(
            "Estos atributos de calidad siguen sin tocarse: {names}.",
            re.compile(r"^Estos atributos de calidad siguen sin tocarse: (?P<names>.+)\.$"),
        ),
    },
}

#: Fallback sentence when the category census has no names left to list.
NO_CATEGORY_LEFT: dict[Language, str] = {
    "en": "(no category left on the checklist to name)",
    "es": "(no queda ninguna categoría en la lista para nombrar)",
}

# --------------------------------------------------------------------------- summary headings

#: ``context.render_summary_markdown`` headings, both languages in one table so
#: the renderer has a single source. English values mirror the current literals
#: byte-for-byte (pinned E2E output).
SUMMARY_HEADINGS: dict[Language, dict[str, str]] = {
    "en": {
        "title": "Requirements Summary — {project_name}",
        "objective_label": "Objective.",
        "background": "Background",
        "objectives": "Objectives",
        "stakeholders": "Stakeholders & Personas",
        "scope_in": "In Scope",
        "scope_out": "Out of Scope",
        "key_requirements": "Key Requirements",
        "non_functional": "Non-Functional Requirements",
        "assumptions": "Assumptions",
        "open_questions": "Open Questions",
    },
    "es": {
        "title": "Resumen de Requisitos — {project_name}",
        "objective_label": "Objetivo.",
        "background": "Antecedentes",
        "objectives": "Objetivos",
        "stakeholders": "Actores y Personas",
        "scope_in": "Dentro del Alcance",
        "scope_out": "Fuera del Alcance",
        "key_requirements": "Requisitos Clave",
        "non_functional": "Requisitos No Funcionales",
        "assumptions": "Supuestos",
        "open_questions": "Preguntas Abiertas",
    },
}

# --------------------------------------------------------------------------- diagram labels

#: Diagram-IR fallback labels per language (pinned for ES). ``process_ir`` keys are
#: mermaid defaults; ``c4_ir``/``swimlane`` are element-name fallbacks.
DIAGRAM_LABELS: dict[Language, dict[str, dict[str, str]]] = {
    "en": {
        "process_ir": {
            "start": "Start",
            "end": "End",
            "decision": "Decision?",
            "parallel": "Parallel",
            "decision_marker": "(decision)",
            "returns_to": "returns to {dst}",
            "collapsed_steps": "Collapsed {count} additional steps (see ledger)",
        },
        "c4_ir": {"service": "Service", "module": "Module"},
        "swimlane": {"system": "System", "bundled_check": "{label} + bundled check"},
    },
    "es": {
        "process_ir": {
            "start": "Inicio",
            "end": "Fin",
            "decision": "¿Decisión?",
            "parallel": "Paralelo",
            "decision_marker": "(decisión)",
            "returns_to": "vuelve a {dst}",
            "collapsed_steps": "Se colapsaron {count} pasos adicionales (consulte el registro)",
        },
        "c4_ir": {"service": "Servicio", "module": "Módulo"},
        "swimlane": {"system": "Sistema", "bundled_check": "{label} + verificación agrupada"},
    },
}

# --------------------------------------------------------------------------- renderer strings

#: HTML / Typst / ReportLab / export chrome strings, one table for both languages.
#: English values mirror the current literals byte-for-byte; Spanish values are
#: pinned by the design. Placeholders use ``str.format`` keys.
RENDERER_STRINGS: dict[Language, dict[str, str]] = {
    "en": {
        "cover_kind": "Functional Specification Document",
        "toc_title": "Contents",
        "meta_banner": (
            "Generated {date} · session <code>{session_id}</code> · {questions} interview "
            "questions · {requirements} requirements"
        ),
        "footer": (
            "Generated by the BA agent (LangChain implementation). Items still needing sponsor "
            "input are listed as open questions in section 14."
        ),
        "caption": "Figure {index} — {title}",
        "caption_banded": "Figure {index} — {title} — page {band} of {total}",
        "kicker": "BUSINESS ANALYSIS",
        "outline_title": "Contents",
        "page_footer": "page {current} of {total}",
        "from_page": "From Page",
        "continue_on_page": "Continue on Page",
        "diagrams_heading": "== Process Diagrams",
        "generated_by_label": "Generated by",
        "generated_by_value": "BA agent — LangChain implementation",
        "cover_line": "Version {version} · {date} · {status}",
        "part_caption": "{title} — part {band} of {total}",
        "undrawn_notice": (
            "{title} could not be drawn by the fallback engine; see process_diagrams.md for the source."
        ),
        # HTML deliverable chrome (task 6.1): toolbar, disclosures, captions, title, sidebar.
        "toolbar_aria": "Diagram controls",
        "fit_title": "Fit the whole diagram",
        "zoom_in_title": "Zoom in",
        "zoom_out_title": "Zoom out",
        "readout_fit": "fit",
        "renderer_suppressed": "(renderer output suppressed)",
        "disclosure_mermaid": "Diagram source (Mermaid)",
        "disclosure_ir": "Diagram source (IR JSON)",
        "disclosure_dot": "Diagram source (DOT)",
        "fitted_caption": "fitted to the frame; drag to pan, +/− to zoom",
        "process_diagram_fallback": "Process diagram {position}",
        "kind_label_process": "process flow (BPMN-style)",
        "repair_pass": "Repair pass",
        "diagram_default_title": "Diagram",
        "title_suffix": "Functional Specification",
        "toc_aria": "Document contents",
        # Timeline metrics summary (task 6.1): export.metrics_summary lines.
        "model_calls": "Model calls: {count}",
        "model_time": "Model time: {duration}",
        "questions_asked": "Questions asked: {count}",
        "slowest_phases": "Slowest phases: {phases}",
        "phase_calls": "{phase} {duration} ({calls} calls)",
    },
    "es": {
        "cover_kind": "Documento de Especificación Funcional",
        "toc_title": "Contenido",
        "meta_banner": (
            "Generado {date} · sesión <code>{session_id}</code> · {questions} preguntas de "
            "entrevista · {requirements} requisitos"
        ),
        "footer": (
            "Generado por el agente BA (implementación LangChain). Los elementos que aún "
            "necesitan entrada del patrocinador se listan como preguntas abiertas en la "
            "sección 14."
        ),
        "caption": "Figura {index} — {title}",
        "caption_banded": "Figura {index} — {title} — página {band} de {total}",
        "kicker": "ANÁLISIS DE NEGOCIO",
        "outline_title": "Contenido",
        "page_footer": "página {current} de {total}",
        "from_page": "De página",
        "continue_on_page": "Continúa en página",
        "diagrams_heading": "== Diagramas de Proceso",
        "generated_by_label": "Generado por",
        "generated_by_value": "Agente BA — implementación LangChain",
        "cover_line": "Versión {version} · {date} · {status}",
        "part_caption": "{title} — parte {band} de {total}",
        "undrawn_notice": (
            "{title} no pudo ser dibujado por el motor alternativo; consulte "
            "process_diagrams.md para ver el código fuente."
        ),
        "toolbar_aria": "Controles del diagrama",
        "fit_title": "Ajustar todo el diagrama",
        "zoom_in_title": "Acercar",
        "zoom_out_title": "Alejar",
        "readout_fit": "ajuste",
        "renderer_suppressed": "(salida del renderizador suprimida)",
        "disclosure_mermaid": "Código fuente del diagrama (Mermaid)",
        "disclosure_ir": "Código fuente del diagrama (JSON IR)",
        "disclosure_dot": "Código fuente del diagrama (DOT)",
        "fitted_caption": "ajustado al marco; arrastre para desplazar, +/− para hacer zoom",
        "process_diagram_fallback": "Diagrama de proceso {position}",
        "kind_label_process": "flujo de proceso (estilo BPMN)",
        "repair_pass": "Pasada de reparación",
        "diagram_default_title": "Diagrama",
        "title_suffix": "Especificación Funcional",
        "toc_aria": "Contenido del documento",
        "model_calls": "Llamadas al modelo: {count}",
        "model_time": "Tiempo de modelo: {duration}",
        "questions_asked": "Preguntas realizadas: {count}",
        "slowest_phases": "Fases más lentas: {phases}",
        "phase_calls": "{phase} {duration} ({calls} llamadas)",
    },
}

# --------------------------------------------------------------------------- QA needles

#: QA detection needles as ``(english, spanish)`` pairs. The QA layer matches on
#: either side; pairs live here so renderer and QA cannot drift (design D8).
QA_NEEDLES: dict[str, tuple[str, str]] = {
    "undrawn_notice": (
        "could not be drawn by the fallback engine",
        "no pudo ser dibujado por el motor alternativo",
    ),
    "from_page": ("From Page", "De página"),
    "continue_on_page": ("Continue on Page", "Continúa en página"),
    "figure_word": ("Figure", "Figura"),
    "page_word": ("page", "página"),
    "of_word": ("of", "de"),
    "part_word": ("part", "parte"),
}

# --------------------------------------------------------------------------- interview & workflow

#: Interview elicitation strings (pinned set + faithful translations). ``subjects``
#: are the eight agenda subjects; ``category_question`` templates the checklist
#: category ask; ``metric_field_phrasings`` mirror ``interview._METRIC_FIELDS``.
INTERVIEW_STRINGS: dict[Language, dict[str, object]] = {
    "en": {
        "subjects": (
            "Product Overview",
            "Objectives & KPIs",
            "Scope In and Out",
            "Users, Roles & Personas",
            "Business Processes",
            "Data & Integrations",
            "Non-Functional Requirements",
            "Constraints, Assumptions & Risks",
        ),
        "fallback_agenda_why": "Standard elicitation agenda.",
        "category_question_phrase": "What has to hold for",
        "category_question": (
            "{phrase} {category} in this system, who decides when it is good enough, and how "
            "would we know we are meeting it?"
        ),
        "metric_field_phrasings": {
            "baseline": "what starting value does it improve on",
            "owner": "who is accountable for reporting it",
            "cadence": "how often is it reported to the sponsor",
        },
        "metric_question": (
            "For {item_id} ({item_title}): {fields}. Answer in the stakeholder's own terms, or "
            "say the metric has never been measured - an unmeasured metric is a decision the "
            "sponsor has not made yet."
        ),
        "question_starters": (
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
        ),
    },
    "es": {
        "subjects": (
            "Resumen del Producto",
            "Objetivos y KPIs",
            "Alcance Dentro y Fuera",
            "Usuarios, Roles y Personas",
            "Procesos de Negocio",
            "Datos e Integraciones",
            "Requisitos No Funcionales",
            "Restricciones, Supuestos y Riesgos",
        ),
        "fallback_agenda_why": "Agenda estándar de recolección de requisitos.",
        "category_question_phrase": "¿Qué debe cumplirse para",
        "category_question": (
            "{phrase} {category} en este sistema, quién decide cuándo es suficiente y cómo "
            "sabremos que se está cumpliendo?"
        ),
        "metric_field_phrasings": {
            "baseline": "cuál es su valor de partida",
            "owner": "quién es responsable de reportarla",
            "cadence": "cada cuánto se reporta al patrocinador",
        },
        "metric_question": (
            "Para {item_id} ({item_title}): {fields}. Responda con los términos del interlocutor, "
            "o indique que la métrica nunca se ha medido - una métrica sin medir es una decisión "
            "que el patrocinador aún no ha tomado."
        ),
        "question_starters": (
            "qué",
            "cómo",
            "como",
            "quién",
            "quiénes",
            "cuál",
            "cuáles",
            "cuándo",
            "dónde",
            "por qué",
            "en qué",
            "de qué",
            "a qué",
            "cuánto",
            "cuánta",
            "puede",
            "pueden",
            "debe",
            "deben",
            "es",
            "son",
            "hay",
            "tiene",
            "tienen",
            "cuenta",
            "cuentan",
            "describe",
            "enumera",
            "nombra",
            "indica",
            "menciona",
            "existe",
            "existen",
        ),
    },
}

#: Workflow / session strings (pinned set + faithful translations).
WORKFLOW_STRINGS: dict[Language, dict[str, str | tuple[str, str]]] = {
    "en": {
        "interview_handoff": (
            "The interview rounds are finished. Any remaining clarification gaps are asked now, "
            "and the summary and scope still get your confirmation; after that the review and fix "
            "passes run on their own, filling in everything the record already evidences, and "
            "anything only you can decide will be listed for sign-off in the final document."
        ),
        "propose_confirm": "The brief does not decide this. Accept these as the standard, or defer them: {names}.",
        "propose_confirm_options": ("accept", "defer"),
        "final_gate_finding": "Final-gate finding for sign-off: {item}",
        "remediation_conflict": (
            "Proposed fill for {item_id}.{field} ('{proposed}') conflicts with the recorded "
            "value ('{recorded}') — confirm or replace to change it (evidence: {evidence})."
        ),
        "final_pass_observation": "Final-pass observation for sign-off: {observation}",
        "machine_remediation_subject": "machine remediation",
        "coverage_hint": "Coverage: {have} of {floor} {label} captured — {missing} still missing.",
        "nfr_coverage_hint": (
            "Quality-attribute categories with no requirement behind them ({touched} of {expected} expected): {names}."
        ),
        "mermaid_comment": "%% {title} — generated by BA agent (LangChain)",
        "agent_step_cap_reply": ("I ran out of steps while looking that up — try asking in a narrower way."),
        "untitled_project": "Untitled project",
        "untitled_interview": "Untitled interview",
        "uploaded_transcript": "uploaded transcript",
    },
    "es": {
        "interview_handoff": (
            "Las rondas de entrevista terminaron. Ahora se preguntan las brechas de aclaración "
            "pendientes, y el resumen y el alcance aún reciben su confirmación; después, las "
            "pasadas de revisión y corrección se ejecutan por sí solas, completando todo lo que "
            "el registro ya evidencia, y todo lo que solo usted puede decidir se listará para "
            "aprobación en el documento final."
        ),
        "propose_confirm": ("El brief no decide esto. Acepte estos como el estándar o difiéralos: {names}."),
        "propose_confirm_options": ("Aceptar", "Diferir"),
        "final_gate_finding": "Hallazgo de la puerta final para aprobación: {item}",
        "remediation_conflict": (
            "El relleno propuesto para {item_id}.{field} ('{proposed}') entra en conflicto con el "
            "valor registrado ('{recorded}') — confirme o reemplace para cambiarlo "
            "(evidencia: {evidence})."
        ),
        "final_pass_observation": "Observación de la pasada final para aprobación: {observation}",
        "machine_remediation_subject": "remediación de la máquina",
        "coverage_hint": ("Cobertura: {have} de {floor} {label} capturados — faltan {missing}."),
        "nfr_coverage_hint": (
            "Categorías de atributos de calidad sin ningún requisito detrás ({touched} de "
            "{expected} esperadas): {names}."
        ),
        "mermaid_comment": "%% {title} — generado por Agente BA (LangChain)",
        "agent_step_cap_reply": (
            "Me quedé sin pasos mientras lo buscaba — intente preguntar de una forma más específica."
        ),
        "untitled_project": "Proyecto sin título",
        "untitled_interview": "Entrevista sin título",
        "uploaded_transcript": "transcripción cargada",
    },
}

#: Spanish detection patterns for the workflow answer analyzers (design C7). These
#: are regexes, not display strings, but they are language behavior, so they are
#: pinned here. ``_UNDECIDED_RE`` gains Spanish arms; ``_DEFER_CONFIRM_RE`` is new.
UNDECIDED_PATTERNS: dict[Language, str] = {
    "en": r"not (yet )?decided|undecided|no decision|has not chosen|unclear|tbd",
    "es": (
        r"no (a[nú]n )?decidido|no lo hemos decidido|sin decidir|indeciso|"
        r"no est[aá] claro|no se ha decidido|por definir|tbd"
    ),
}

DEFER_CONFIRM_PATTERNS: dict[Language, str] = {
    "en": r"\bdefer\b|\bdeferred\b|\bdeferring\b|\bcome back to this\b|\bpostpon",
    "es": (
        r"\bdiferir\b|\bdiferiré\b|\bdifiere\b|\bdifiéralo\b|\bdifiéralos\b|\bposponer\b|"
        r"\bposponga\b|\bpospongan\b|\bm[áa]s tarde\b"
    ),
}

#: Open-gap marker (design D2): the note ``open_gap_note`` stamps on a subject when
#: its questions closed with gaps. English keeps the current marker; Spanish adds
#: the parallel form.
OPEN_GAP_MARKERS: tuple[str, str] = ("open gap:", "brecha abierta:")

#: Spanish clean-markdown preambles (design C6): leading conversational filler the
#: writer must not emit; ``schemas.clean_markdown`` strips both language sets.
CLEAN_MARKDOWN_PREAMBLES: dict[Language, tuple[str, ...]] = {
    "en": (
        "here you are",
        "here is",
        "here's",
        "below is",
        "certainly",
        "sure",
    ),
    "es": (
        "aquí tienes",
        "aquí está",
        "a continuación",
        "por supuesto",
        "claro que",
    ),
}

# --------------------------------------------------------------------------- spec assembly prose

#: Fixed sentences ``spec.assemble_spec`` / ``spec.align_register_rows`` print around the generated
#: sections. English values mirror the current literals byte-for-byte (pinned E2E output); Spanish
#: values are faithful neutral-formal translations. ``{id}`` placeholders ride the ledger id and are
#: never localized. Kept in the catalog so the generator and the matcher tests share one source.
ASSEMBLY_STRINGS: dict[Language, dict[str, str]] = {
    "en": {
        "simulation_notice": (
            "**Simulation notice:** This document includes simulated stakeholder answers; "
            "they are test data and have not been validated by a real stakeholder."
        ),
        "section_pending": "_Section pending — see Open Questions._",
        "restated_note": "_Restated above, kept here rather than deleted:_",
        "stated_under_suffix": "(stated under {id} above)",
    },
    "es": {
        "simulation_notice": (
            "**Aviso de simulación:** Este documento incluye respuestas simuladas de los "
            "interlocutores; son datos de prueba y no han sido validadas por un interlocutor real."
        ),
        "section_pending": "_Sección pendiente — consulte Preguntas Abiertas._",
        "restated_note": "_Reformulado arriba, conservado aquí en lugar de eliminarse:_",
        "stated_under_suffix": "(declarado bajo {id} arriba)",
    },
}

# --------------------------------------------------------------------------- prompt-context chrome

#: Chrome around the deterministic prompt-context builders in ``context.py`` (task 5.1). Ledger
#: content itself is stakeholder/model text and is never translated (design D3); only the labels
#: and status tokens the builders wrap around it localize.
CONTEXT_STRINGS: dict[Language, dict[str, str]] = {
    "en": {
        "no_subjects": "(no subjects planned yet)",
        "questions_asked": "questions asked: {count}",
        "acceptance_label": "acceptance:",
        "empty_ledger": "(empty ledger)",
        "not_applicable": "(not applicable)",
        "skipped": "(skipped)",
    },
    "es": {
        "no_subjects": "(aún no hay sujetos planificados)",
        "questions_asked": "preguntas realizadas: {count}",
        "acceptance_label": "aceptación:",
        "empty_ledger": "(registro vacío)",
        "not_applicable": "(no aplica)",
        "skipped": "(omitida)",
    },
}

# --------------------------------------------------------------------------- role-layer fallbacks

#: Fallback strings the deterministic role paths emit when the model gives nothing back
#: (task 5.1): the completeness checker's gap items and the ledger-projected summary.
ROLE_STRINGS: dict[Language, dict[str, str]] = {
    "en": {
        "clarification_subject": "Clarification",
        "checker_why": "detected by the completeness checker",
        "functional_requirement_line": "Functional requirement {id}: {body}",
    },
    "es": {
        "clarification_subject": "Aclaración",
        "checker_why": "detectado por el verificador de integridad",
        "functional_requirement_line": "Requisito funcional {id}: {body}",
    },
}
