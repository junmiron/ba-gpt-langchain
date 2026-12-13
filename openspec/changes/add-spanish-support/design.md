# Design

## Context

See `proposal.md` for motivation and scope. Currently, English assumptions are distributed across:
1. `SessionState`, `CreateSessionRequest`, and `Store` (`schemas.py`, `store.py`, `server/app.py`), which carry no language field.
2. Prompt infrastructure (`prompt_context.py`, `prompts.py`, `prompts/*.md.j2`), where `tests/test_prompt_contracts.py` enforces exact bidirectional field-to-AST parity (`extra == set()` and `unused == set()`) and `prompts.py` splits 19 of 20 active templates on `---USER---`.
3. Elicitation, chat, and workflow orchestration (`workflow.py`, `roles/*.py`, `context.py`, `agent_loop.py`, `tools/chat_tools.py`), which hardcode English agendas, gap questions, confirm options (`accept`/`defer`), undecided regexes, and status strings.
4. Deterministic FSD assembly, linting, title stripping, and consistency diffing (`spec.py`, `sanitize.py`, `consistency.py`), which rely on English headings, table column names, MoSCoW/severity literals, NFR topic needles, and ASCII-only (`[a-z0-9]`) regexes that strip Spanish diacritics (plus pre-existing bugs in `sanitize.py:242` `\.\?` and `spec.py:4963` missing `.split()`).
5. Diagram IR emitters (`process_ir.py`, `c4_ir.py`, `graphviz_swimlane.py`, `diagram_renderers.py`), HTML/PDF renderers (`export.py`, `artifacts/{html,typst,reportlab_pdf}.py`), and the QA gate (`artifacts/qa.py`), which hardcode English labels, `lang="en"`, Helvetica WinAnsi fonts in ReportLab, local `language` fence variables that would shadow a parameter, and English figure/continuation regexes (`qa.py:330`).
6. The single-page Web UI (`web/{index.html,app.js}`), which reads `X-Total-Count` from raw `fetch()` in `loadSessions()` and has static-source tests (`test_settings_ui_parity.py`, `test_web_ui_contract.py`) pinning `const SETTING_LABELS = { ... };`, `ACTIONS`, `openSession`..`refreshSnapshot`, and `"Approval required — review the summary below."`.

Hard repository constraints:
- Do not modify `corpus/` or frozen `prompts/personas/` (`AGENTS.md` §13), and keep `prompts/human.md.j2` unchanged so its `metadata.json["simulator_persona"]` hash stays identical for English E2E baselines.
- Do not create new top-level directories (`scripts/check_workspace.py`).
- Do not bump SQLite `SCHEMA_VERSION = 4` (`store.py` one-way ratchet).
- Do not add dead or unmirrored `config.yaml` fields (`config_audit.py`).

## Goals / Non-Goals

**Goals:**
- Provide end-to-end neutral formal Spanish (`es`) alongside English (`en`) across the Web UI, interview elicitation, prompt pipeline, FSD assembly/linting, diagram IRs, HTML/Typst/ReportLab PDF deliverables, and PDF/HTML QA.
- Keep `language="en"` behavior, outputs, and English E2E baseline prompt hashes unchanged and backward-compatible across all existing APIs, stored sessions, and tests.
- Keep technical identifiers (`FR-001`, `NFR-001`, `UC-001`, `KPI-001`, etc.), enum tokens, JSON schema keys, and deliverable filenames canonical ASCII.

**Non-Goals:**
- Translating the pinned English reference corpus (`corpus/`) or adding/editing frozen E2E personas (`prompts/personas/`).
- Translating internal diagnostic strings (`finding.message`, internal LLM prompt scaffolding in `final_pass.py`, internal `ToolMessage` strings in `chat_tools.py`, `lessons` table entries, or transport-neutral `EventFanout` logs).
- Supporting languages beyond `en` and `es` in this change.
- Adding a `--language` override flag to `ba-agent export` (contradicts immutable per-session language) or running live LLM E2E tests automatically (`AGENTS.md` §13).

## Decisions

### D1. Centralized Python localization module (`src/ba_agent/i18n.py`) with `SPEC_TEMPLATE` as single English source
- **Choice:** Create `src/ba_agent/i18n.py` with typed `Language = Literal["en", "es"]`, neutral formal Spanish catalogs, bilingual matcher tables, Unicode-aware normalization/accent-folding helpers, Spanish NFR display names + evidence needles, and unified cover-label tables (`COVER_LABELS`, `COVER_HEADER_LABELS`).
- **Single source of truth for sections:** Keep `spec.py:SPEC_TEMPLATE` as the authoritative English source for all 16 `SectionSpec` IDs (`"title"` with empty `title`/`guidance` plus 15 titled sections). Store only Spanish `(title, guidance)` overrides in `i18n.py:SECTION_ES` (verified 1:1 by unit test) and compute `SECTION_ID_BY_LOCALIZED_TITLE` programmatically from `SPEC_TEMPLATE` + `SECTION_ES`.
- **Alternative considered:** GNU `gettext`/`.po` catalogs or duplicating English `SPEC_TEMPLATE` inside `i18n.py`. Rejected to avoid new runtime dependencies, top-level `locales/` dirs, and English guidance drift.

### D2. Per-session language in `SessionState` (`state_json`); strict API validation vs lenient load
- **Choice:** Add `language: Language = "en"` to `SessionState` in `src/ba_agent/schemas.py` with lenient `normalize_language()` on load (legacy/corrupt rows default to `"en"` without bumping `SCHEMA_VERSION = 4`). Expose `"language"` in `_session_summary` and `Store.list_sessions` (`COALESCE(json_extract(state_json, '$.language'), 'en') AS language`).
- **API input validation:** `CreateSessionRequest.language` normalizes known `en`/`es` aliases (`"en"`, `"en-*"`, `"english"`, `"es"`, `"es-*"`, `"spanish"`, `"español"`) before `Literal["en", "es"]` validation and returns HTTP 422 on unsupported values (e.g., `"fr"`).
- **CLI & Lessons:** `ba-agent sessions` displays `row["language"]`; `ba-agent export` always renders in persisted `state.language` with no `--language` flag. `_record_lessons` stays canonical English so global `lessons` never cross-contaminate English and Spanish runs.

### D3. Independent Web UI language (`localStorage`) + pagination-safe & DOM-safe `app.js`
- **Choice:** Persist UI language in `localStorage` (`ba-agent-ui-lang`, default `"en"`). Add `<div id="lang-toggle" class="lang-toggle" role="group" aria-label="Language">` with `<button type="button" data-ui-lang="en">EN</button><button type="button" data-ui-lang="es">ES</button>` in the topbar (`web/index.html`, no `data-action` or `data-section` attributes) and `<select id="new-language">` inside `#dlg-new` defaulting to the active UI language.
- **DOM & XSS safety:** Wrap `<label>` text in `<span data-i18n="...">` so `applyUiLanguage()` only writes `.textContent` (never wiping nested `<input>`/`<select>` children or injecting unescaped `innerHTML`). `applyUiLanguage()` updates all `[data-i18n*]` static nodes, `document.documentElement.lang`, and re-renders live views (`S.snapshot`, sidebar list, health pill, model selector) without mutating `S.snapshot.language`.
- **Contract & pagination preservation:**
  - Leave `loadSessions()` using raw `fetch()` so `response.headers.get("X-Total-Count")` session pagination remains intact (no unrelated `api()` refactor).
  - Keep `const SETTING_LABELS = { ... };` untouched 1:1 with `SessionManager.SETTABLE` (`tests/test_settings_ui_parity.py`), adding a separate `const SETTING_LABELS_ES = { ... };` lookup.
  - Keep `"Approval required — review the summary below."` verbatim inside `I18N.en` and preserve the `async function openSession` .. `async function refreshSnapshot` boundary (`tests/test_web_ui_contract.py`).
  - Send `transcript_source: transcript ? (S.transcriptSource || "") : ""` at `app.js:1276` so `store.py` supplies the localized default (`"transcripción cargada"` for `es`).
  - Leave `events.py` stateless; render `payload.source === "fanout"` drop warnings in `app.js` using `t("warning.fanout_dropped", { dropped: payload.dropped })`.

### D4. Contract-safe system prompt injection in `prompts.render()`
- **Choice:** Do **not** add `language_instruction` to `_Contract` or paste boilerplate into 20 templates. Declare `language: Language = "en"` ONLY on the 9 contracts whose templates branch on `{% if language == 'es' %}` for structural format examples (`PlanContext`, `TriageContext`, `TurnContext`, `SummaryContext`, `SectionContext`, `UseCasesContext`, `GlossaryContext`, `DiagramContext`, `FinalPassContext`), keeping `tests/test_prompt_contracts.py` (`unused == set()`) green and leaving `prompts/human.md.j2` untouched.
- **Injection mechanics:** In `prompts.render(name, **context)`: pop/read `language` (default `"en"`), compute `lang = normalize_language(raw_lang)`, re-inject `language=lang` into `context` ONLY if `"language" in contract.model_fields`, validate `contract(**context)` and render, partition on `---USER---`, and append `prompt_language_instruction(lang)` to **`system_part`** (above `---USER---` in split templates; at EOF in system-only `chat_agent.md.j2`) when `lang != "en"`. English prompts remain byte-identical.

### D5. State-derived language rule, Unicode accent folding, and bilingual matchers
- **Strict signature rule:** Every function receiving `state: SessionState` (`assemble_spec`, `lint_spec`, `own_table_ids`, `cover_fields`, `document_status`, `deterministic_gaps`, `coverage_gap_lines`, `nfr_category_census`, `render_open_questions`, `render_traceability`, `render_process_flow`, `render_user_stories_by_role`, `ensure_*`, `build_consistency_report`, etc.) resolves `lang = normalize_language(language if language is not None else state.language)` (`language: Language | None = None`), NEVER defaulting `language="en"`. Reserve `language: Language = "en"` strictly for stateless helpers.
- **Unicode & accent folding:** Replace ASCII-only regexes (`[^a-z0-9]+`, `[a-z]+`, `[A-Za-z]`) with Unicode-preserving word extraction (`[^\W_]+` / `[^\W\d_]`), and apply `fold_accents()` in internal matching/stemming keys (`_normalise`, `_question_terms`, `subject_terms`, `transcript_covered_subjects`, `_text_agrees`, `_role_key`) so Spanish accent-shifting plurals (`integración` / `integraciones`) and unaccented user input match reliably while display text keeps full diacritics.
- **Coercion precedence:** In `schemas.py` (`coerce_enum`, `one_of`, `match_canonical`, `_coerce_origin`, `ApprovalResult`, `QuestionDraft`, `SubjectSpec`, `RiskDraft`, `Issue`, `CriticVerdict`, `FinalFixItem`, `DiagramDraft`), accent-fold input and check exact alias dictionaries first, then longest-first / negated-before-positive patterns (`no funcional` before `funcional`, `no tendrá`/`no se incluirá` before `debe`).
- **Placeholder & confirm separation:** Keep single-word `"Pendiente"` / `"Ninguno"` strictly inside `_LINT_PLACEHOLDER_CELL_RE` (full-cell check) and keep `_TBD_RE` (prose scan) limited to unambiguous placeholders (`TBD`, `TBC`, `TODO`, `N/A`, `por definir`, `por confirmar`, `pendiente de definir`, `\[por definir\]`). Add explicit `_DEFER_CONFIRM_RE` alongside bilingual `_UNDECIDED_RE` in `workflow.py:505` so clicking `"Diferir"` never records `accepted = True`.

### D6. Cross-lingual NFR census, duplicate canonicalization, and corpus-leak guard
- **Choice:** Keep `corpus/nfr_categories.yaml` and `corpus/nfr_category_needles.yaml` untouched. Map all 19 canonical NFR category titles to Spanish display titles and Spanish evidence needles in `i18n.py` (plus Spanish needles for the 6 fallback `NFR_TOPICS`).
- **Deduplication (`question_is_duplicate`):** Allow `distinct_subjects` in `schemas.question_is_duplicate()` to accept `Mapping[str, Sequence[str]]` (canonical key -> EN/ES aliases) in addition to `Sequence[str]`, matching against accent-folded text so EN and ES names for the same NFR category map to one canonical key before `.isdisjoint()`. Pass this map from **both** `roles/interview.py:247` (`gap_candidate_questions`) and `workflow.py:2591` (`_already_asked`).
- **No verbatim English corpus leak:** Update `interview.corpus_question_lines()` to strip `"¿¡"` alongside bullet chars and support multi-word Spanish starters (`"por qué"`, `"en qué"`, `"de qué"`) via prefix match. When `state.language == "es"`, exclude English-only corpus lines from `gap_candidate_questions()` / `_deterministic_items()` so raw English `corpus/` text never surfaces verbatim to Spanish stakeholders.

### D7. ReportLab `Inter` TTF font embedding, unified cover filtering, and Typst safety
- **Choice:** Register `vendor/fonts/Inter-{Regular,Bold,Italic,BoldItalic}.ttf` in `reportlab_pdf.py` under a module-level `_FONTS_LOCK` + `_REGISTERED_FONT_FAMILY` guard, applying `"Inter"` / `"Inter-Bold"` across `body`, `h1`, `h2`, `h3`, `cover_title`, `meta`, `toc.levelStyles` (`L130-131`), and `TableStyle` `FONTNAME` (`L201`), falling back to `Helvetica` only if `bundled_font_dir()` is absent. Escape `title` with `_paragraph(title)` (`L135`) and call `sanitize.strip_title_block()`.
- **Fence variable & cover filtering:** Rename the Markdown code-fence local variable `language` -> `fence_lang` in `reportlab_pdf.py:159-175`, `typst.py:567-574`, and `html.py:281-289`. Keep `cover: list[tuple[str, str]] | None` backward-compatible (`test_pdf_export.py:1221`) and filter template-rendered header rows (`Version`/`Date`/`Status` and `Versión`/`Fecha`/`Estado`) via shared `i18n.COVER_HEADER_LABELS`. In `typst.py:build_typst_source`, add `language: Language = "en"` after `cover` (preserving 6 positional arguments) and substitute static locale placeholders before user-controlled `__TITLE__`, `__COVER_ROWS__`, and `__BODY__`.

### D8. Locale-aware `artifacts/qa.py`, `sanitize.py`, and `consistency.py`
- **Choice:**
  - `sanitize.strip_title_block`: fix pre-existing `\.\?` typo (`sanitize.py:242`) to `\.?` and match both English (`## Functional Specification Document`, `> **Objective.**`) and Spanish (`## Documento de Especificación Funcional`, `> **Objetivo.**`).
  - `consistency.py`: build `_COVER_DATE_RE` and `_COVER_STATUS_RE` dynamically from `i18n.COVER_LABELS`, map both EN and ES H2 headings via `spec.section_id_for_title()`, and thread `language` through `diff_section_bodies(..., language="en")`, `_section_title(section_id, language="en")` (`"Portada"` for `"title"`), and `build_consistency_report(state)`.
  - `artifacts/qa.py`: preserve existing capture-group indices via non-capturing `(?:Figure|Figura)` and `(?:page|página)` / `(?:of|de)`, update `qa.py:330` to `word in ("From Page", "De página")`, update `qa.py:1121` single-figure caption match for `Figura`, thread `language: Language = "en"` into `audit_pdf()` -> `prepare_diagrams(..., language=language)` (`qa.py:1109`), and detect both English and Spanish ReportLab undrawn notices (`qa.py:1318`).

---

## Pinned Spanish Literal Contracts

All Spanish user-facing strings live in `src/ba_agent/i18n.py` in neutral formal Spanish (`es`):

- **16 `SectionSpec` IDs (`SECTION_ES`):**
  - `title`: `("", "")`
  - `introduction`: `"1. Introducción"`
  - `scope`: `"2. Alcance"`
  - `functional_requirements`: `"3. Requisitos Funcionales"`
  - `non_functional_requirements`: `"4. Requisitos No Funcionales"`
  - `roles_personas`: `"5. Roles de Usuario y Personas"`
  - `assumptions_constraints`: `"6. Supuestos y Restricciones"`
  - `process_flow`: `"7. Flujo de Proceso de Extremo a Extremo y Diagrama de Proceso"`
  - `use_cases`: `"8. Casos de Uso e Historias de Usuario"`
  - `user_stories`: `"9. Historias de Usuario por Rol"`
  - `kpis`: `"10. KPIs, Métricas de Éxito y Frecuencia de Reporte"`
  - `integrations`: `"11. Integraciones y Sistemas Externos"`
  - `acceptance_summary`: `"12. Resumen de Criterios de Aceptación"`
  - `glossary`: `"13. Glosario"`
  - `open_questions`: `"14. Preguntas Abiertas y Brechas"`
  - `traceability`: `"Apéndice A — Trazabilidad de Requisitos"`
- **Cover & Status:**
  - Cover labels (`version`, `date`, `status`, `author`, `sponsor`, `related_area`): `("Versión", "Fecha", "Estado", "Autor", "Patrocinador", "Área relacionada")`; `author` value `"Agente BA (LangChain)"`.
  - `document_status`: `"Borrador aprobado"`, `"Borrador en revisión"`, `"Aprobado — en redacción"`, `"Borrador — pendiente de aprobación"`; renderer default `"Borrador"`.
  - Typst cover: `__KICKER__ = "ANÁLISIS DE NEGOCIO"`, fallback row `("Generado por", "Agente BA — implementación LangChain")`, footer `página X de Y`, outline `"Contenido"`, fallback heading `"== Diagramas de Proceso"`, captions `"Figura {index} — {title}"` / `"Figura {index} — {title} — página {band} de {total}"`, continuations `"De página"` / `"Continúa en página"`.
  - ReportLab cover & captions: `f"Versión {version} · {date} · {status}"`, `f"{figure.title} — parte {band_index} de {total}"`, undrawn fallback notice `f"{figure.title} no pudo ser dibujado por el motor alternativo; consulte process_diagrams.md para ver el código fuente."` (QA needles: `("could not be drawn by the fallback engine", "no pudo ser dibujado por el motor alternativo")`).
  - HTML: `<html lang="es">`, cover kind `"Documento de Especificación Funcional"`, TOC title `"Contenido"`, `meta` banner `"Generado {date} · sesión <code>{id}</code> · {n} preguntas de entrevista · {m} requisitos"`.
- **19 NFR Categories (`corpus/nfr_categories.yaml` order):**
  1. `Availability` -> `"Disponibilidad"`
  2. `Backup` -> `"Respaldo"`
  3. `Disaster Recovery` -> `"Recuperación ante Desastres"`
  4. `Supportability` -> `"Soportabilidad"`
  5. `Reliability` -> `"Fiabilidad"`
  6. `Maintainability` -> `"Mantenibilidad"`
  7. `Integration` -> `"Integración"`
  8. `Interoperability` -> `"Interoperabilidad"`
  9. `Compatibility` -> `"Compatibilidad"`
  10. `Portability` -> `"Portabilidad"`
  11. `Performance` -> `"Rendimiento"`
  12. `Capacity` -> `"Capacidad"`
  13. `Scalability` -> `"Escalabilidad"`
  14. `Elasticity` -> `"Elasticidad"`
  15. `Data Management` -> `"Gestión de Datos"`
  16. `Data Integrity` -> `"Integridad de Datos"`
  17. `Security` -> `"Seguridad"`
  18. `Usability` -> `"Usabilidad"`
  19. `Legal & Regulatory` -> `"Legal y Normativo"`
- **§4 NFR Subsections:** `"Disponibilidad y Fiabilidad"`, `"Seguridad y Cumplimiento"`, `"Rendimiento y Capacidad"`, `"Usabilidad"`, `"Mantenibilidad y Ciclo de Vida de Integración"`.
- **Summary (`render_summary_markdown`):** `# Resumen de Requisitos — {project_name}`, `> **Objetivo.** {objective}`, and 9 `###` headings: `"Antecedentes"`, `"Objetivos"`, `"Actores y Personas"`, `"Dentro del Alcance"`, `"Fuera de Alcance"`, `"Requisitos Clave"`, `"Requisitos No Funcionales"`, `"Supuestos"`, `"Preguntas Abiertas"`.
- **Static Registers, Subheadings & Enums:**
  - MoSCoW (`must`/`should`/`could`/`wont`): `"Debe tener"`, `"Debería tener"`, `"Podría tener"`, `"No tendrá"`.
  - Categories: `"Funcional"`, `"No funcional"`, `"Integración"`, `"Datos"`, `"Reportes"`. Severity: `"Alta"`, `"Media"`, `"Baja"`.
  - Unassigned role: `"Sin asignar"`; unattributed lane: `"Sin atribuir"`; §5 Permission Matrix cell: `"puede"`.
  - §7.2 heading: `"### Diagrama de Proceso"`; §7.3 swimlane disclosure row: `("…", "", "", "_truncado en {shown} de {total} pasos — consulte el diagrama en la sección 7.2._")`.
  - Tables: §2.3 `| ID | Requisito | Motivo registrado |`, §3 `| ID | Requisito | Prioridad |`, §4 `| ID | Requisito | Objetivo |`, §5 `| Rol | Responsabilidad principal | Alcance de acceso | Acciones clave |` & `| Acción | ... |`, §6 `| Restricción | Tipo | Impacto | Fuente |` & `| ID | Riesgo | Impacto | Severidad |`, §7.3 `| Etapa | Actor | Acción del sistema | Estado |`, §7.4 `| Estado | Ingresa desde | Sale hacia |`, §9 `| ID | Historia de usuario | Criterios de aceptación |`, §10 `("ID", "Métrica", "Línea base", "Objetivo", "Cómo se mide", "Responsable", "Frecuencia", "Traza a")`, §11 `| Integración | Propósito | Comportamiento clave | Prioridad | Filas del registro |`, §13 `| Término | Definición |` + `### Notación` (RFC-2119 rows `must`/`should`/`may`/`—` keeping canonical keyword + Spanish definition), Appendix A `| ID | Requisito | Categoría | Prioridad | Criterios de aceptación | Pregunta de origen |`.
  - `_recount_gap_line` & `COVERAGE_LABELS` (`es`): `("requisitos funcionales", "requisitos no funcionales", "requisitos de reporte (KPI)")`, co-located per-language gap template/regex pairs so `deterministic_gaps()` and `_recount_gap_line()` cannot drift.
  - Diagram IR fallbacks (`es`): `process_ir` (`Inicio`, `Fin`, `¿Decisión?`, `Paralelo`, `(decisión)`, `vuelve a {dst}`), `c4_ir` (`Servicio`, `Módulo`), `graphviz_swimlane` (`Sistema`, `"{label} + verificación agrupada"`).

---

## Detailed Implementation

### 1. Localization Module (`src/ba_agent/i18n.py`)
- Create `src/ba_agent/i18n.py` holding `Language`, `DEFAULT_LANGUAGE`, `SUPPORTED_LANGUAGES`, `normalize_language()`, `parse_api_language()` (strict alias normalization before `Literal["en", "es"]`), `unicode_words()`, `fold_accents()`, `STOPWORDS_ES`, `prompt_language_instruction()`, `SECTION_ES`, `COVER_LABELS`, `COVER_HEADER_LABELS`, `STATUS_LABELS`, `MOSCOW_LABELS`, `CATEGORY_LABELS`, `SEVERITY_LABELS`, `NFR_CATEGORY_ES`, `NFR_NEEDLES_ES`, `NFR_TOPICS_ES`, `COVERAGE_LABELS_LOCALE`, `GAP_REGISTRY`, `SUMMARY_HEADINGS`, `DIAGRAM_LABELS`, `RENDERER_STRINGS`, `QA_STRINGS`, and `INTERVIEW_STRINGS`.

### 2. Schemas, Store, Runtime, Server API & CLI
- **`src/ba_agent/schemas.py`**:
  - Add `language: Language = "en"` (leniently normalized) to `SessionState`.
  - Update `_normalise()`, `_question_terms()`, and `match_canonical()` to preserve Unicode letters and use `fold_accents()` + `STOPWORDS_ES` for matching.
  - Update `question_is_duplicate()` so `distinct_subjects` accepts `Mapping[str, Sequence[str]]` canonical alias groups alongside `Sequence[str]` with accent-folded matching.
  - Add exact-alias-before-longest-first Spanish coercion across `coerce_enum`, `one_of`, `_coerce_origin`, `ApprovalResult.decision`, `QuestionDraft.kind`, `SubjectSpec.priority`, `RiskDraft._lenient_severity`, `Issue._lenient_*`, `CriticVerdict._lenient_status`, `FinalFixItem.field`, and `DiagramDraft.diagram_type`.
  - Extend `clean_markdown()` for Spanish preambles (`Aquí tienes/está...`, `A continuación...`), define `OPEN_GAP_MARKERS = ("open gap:", "brecha abierta:")`, and add `open_gap_note(answers, language="en")`.
- **`src/ba_agent/store.py`**:
  - Thread `language: Language = "en"` in `Store.create_session()` (localized default `"Entrevista sin título"` / `"transcripción cargada"` when `es`).
  - Update `Store.list_sessions` SQL to `COALESCE(json_extract(state_json, '$.language'), 'en') AS language` (no `SCHEMA_VERSION` bump).
- **`src/ba_agent/runtime.py`**:
  - Thread `language: Language = "en"` in `SessionManager.create_session()`, pass `state.language` to `prompts.render("chat_agent", ..., language=state.language)` and `agent_loop.run_agent(..., language=state.language)`, and localize session-bound runtime notices.
- **`src/ba_agent/server/app.py`**:
  - Add `language: Language = "en"` with `parse_api_language` pre-validator to `CreateSessionRequest` (HTTP 422 on invalid codes), forward to `manager.create_session()`, include `"language": state.language` in `_session_summary()`, and update `_summary_markdown(state)` (`L866`) to pass `language=state.language`.
- **`src/ba_agent/cli.py`**:
  - Print `row["language"]` in `ba-agent sessions`; leave `ba-agent export` flagless reading persisted `state.language`.

### 3. Prompt Context Contracts & Templates
- **`src/ba_agent/prompt_context.py`**:
  - Add `language: Language = "en"` ONLY to `PlanContext`, `TriageContext`, `TurnContext`, `SummaryContext`, `SectionContext`, `UseCasesContext`, `GlossaryContext`, `DiagramContext`, and `FinalPassContext` (do not add `language_instruction` to `_Contract`).
- **`src/ba_agent/prompts.py`**:
  - In `render(name, **context)`: extract/normalize `lang`, pass `language=lang` only when `"language" in contract.model_fields`, validate `contract(**context)` and render, partition on `---USER---`, and append `prompt_language_instruction(lang)` to `system_part` when `lang != "en"`.
- **`prompts/*.md.j2` (9 format-branching templates only; leave `human.md.j2` and `prompts/personas/` untouched)**:
  - Add `{% if language == 'es' %}` Spanish format examples in `plan`, `triage`, `turn`, `summary`, `section`, `use_cases`, `glossary`, `diagram`, and `final_pass`. Keep `tests/test_prompt_contracts.py` green.

### 4. Spec Assembly, Linter, Sanitizer, Consistency & Diagram IRs
- **`src/ba_agent/spec.py`**:
  - Read `state.language` (with `language: Language | None = None`) in all state-taking functions (`assemble_spec`, `lint_spec`, `own_table_ids`, `cover_fields`, `document_status`, `deterministic_gaps`, `coverage_gap_lines`, `nfr_category_census`, `render_*`, `ensure_*`); add `language: Language = "en"` to stateless helpers (`section_spec_for` [new], `section_title`, `outline_text`).
  - Localize all static generators (`render_process_flow` -> `### Diagrama de Proceso`, `_role_permission_matrix`, `_role_summary_table`, `_canonical_status_block`, `_generated_story_text`, `_generated_story_block`, `render_acceptance_summary`, `ensure_functional_tables`, `_wont_have_table`, `_kpi_fills`, `_dashboard_table`, `_integration_*`, `_and_join`, `assemble_spec` simulation notice/pending placeholder, `align_register_rows`, `_provenance_suffix`, `SWIMLANE_DISCLOSURE_ROW`).
  - Update bilingual matchers: `section_id_for_title`, `_narrative_of_document`, `_GAP_SECTION_PATTERNS`, `_register_table_header`, `_attribute_nfr_rows` (`L2713`/`L2718`/`L2794`), `_PRIORITY_BY_LABEL`, `_SECTION2_MATCH`, `_CAPABILITY_REJECTS`, `_SECTION6_MATCH`, `_SECTION10_MATCH`, `_CADENCE_WORDS`, `_CADENCE_DENIAL_RE`, `_DISPLAY_VERBS`/`_DISPLAY_OBJECTS`, `_INTEGRATION_FIELDS`, `_INTEGRATION_SUMMARY_HEADING_RE`, `_INTEGRATION_DEPENDENCIES_HEADING_RE`, `_GLOSSARY_HEADER_WORDS`, `_NOTATION_WORDS`, `ensure_notation_rows` (`L3152`), `_STORY_ROLE_RE`, `_ACCEPTANCE_RE`, `_UC_ACCEPTANCE_RE`, `_STORY_REGISTER_HEADING_RE`, `is_swimlane_disclosure_row`, `subject_open_gaps` (`OPEN_GAP_MARKERS`), `_system_phrase` (add forward head-initial Spanish extraction), `_significant_words`, `_recorded_status_model`, `_kpi_trace_defects` (`L4608`/`L4617`), `_drafted_metric_rows` (`L3582`), `lint_spec` (`L5285`/`L5306`/`L5462`/`L5665`; English `finding.message` + Spanish `finding.question`), and co-located `_recount_gap_line` registry.
  - Fix `_WORD_STOP` (`L4963`) missing `.split()`, replace ASCII-only regexes with Unicode/accent-folded helpers, separate `_LINT_PLACEHOLDER_CELL_RE` from prose `_TBD_RE`, and wire Spanish NFR needles into `nfr_category_census` & `NFR_TOPICS`.
- **`src/ba_agent/sanitize.py` & `consistency.py`**:
  - Fix `sanitize.py:242` `_OBJECTIVE_QUOTE_RE` (`\.\?` -> `\.?`) and extend `_TITLE_SECTION_RE`/`_OBJECTIVE_QUOTE_RE` for Spanish.
  - In `consistency.py`: derive `_COVER_DATE_RE`/`_COVER_STATUS_RE` from `i18n.COVER_LABELS`, thread `language` through `diff_section_bodies(..., language="en")`, `_section_title(section_id, language="en")` (`"Portada"`), and `build_consistency_report(state)`.
- **`src/ba_agent/process_ir.py`, `c4_ir.py`, `graphviz_swimlane.py`, `diagram_renderers.py`**:
  - Add `mode="before"` `fold_accents()` ID normalization on `process_ir` / `c4_ir` IDs; clear C4 sentinel tokens (`none`, `null`, `ninguno`) only when undeclared.
  - Thread `language: Language = "en"` through `to_mermaid_c4`, `enforce_node_budget`, `to_mermaid`, `derived_process_steps`, `build_dot`, `measure_process_width`, `enforce_process_width_budget`, `render_process_svg`, and `GraphvizRenderer` / `build_renderer_chain` / `render_with_chain`.

### 5. Context, Roles, Workflow, Agent Loop & Chat Tools
- **`src/ba_agent/context.py`**:
  - Thread `state.language` through `coverage_table`, `requirements_rendered`, `ledger_digest`, `transcript_lines`, `_heading_for`, and `render_summary_markdown(summary, language="en")`.
- **`src/ba_agent/roles/{interview,analysis,writing,review,diagram,final_pass}.py`**:
  - Pass `language=state.language` to every `prompts.render(...)` call and diagram renderer chain.
  - `interview.py` & `analysis.py`: localize `DEFAULT_SUBJECTS`, `_fallback_plan`, `CATEGORY_QUESTION_PHRASE`, `_METRIC_FIELDS`, `metric_field_questions`, `_deterministic_items`, `deterministic_summary`; strip `"¿¡"` + prefix-match multi-word Spanish starters in `corpus_question_lines()`; exclude English `corpus/` questions when `state.language == "es"`; accent-fold `subject_terms()` / `transcript_covered_subjects()` with `STOPWORDS_ES`.
  - `writing.py`: localize `write_section` (`section_spec_for`, `outline_text`, repeated-heading stripping, empty placeholder), `write_use_cases`, and `render_summary_markdown` calls (`L29`, `L160`); `review.py`: localized `reset_covered_sections` matching; `diagram.py`: localized fallback titles/kind labels; `final_pass.py`: keep internal prompt scaffolding English.
- **`src/ba_agent/workflow.py`, `agent_loop.py`, `tools/chat_tools.py`**:
  - `workflow.py`: bilingual `_UNDECIDED_RE` + `_DEFER_CONFIRM_RE` (`L505`); pass canonical NFR alias map in `_already_asked()` (`L2591`); pass `language=state.language` to `render("human"/"approver")`, `render_summary_markdown`, `open_gap_note`, `section_title`, and `consistency.build_consistency_report`; localize `_end_interview`, `_propose_confirm` (`["Aceptar", "Diferir"]`), `_list_loop_findings`, `_remediate`, `_coverage_hint_for`, and Mermaid comment (`L1735`); keep `_record_lessons` English; leave `events.py` untouched.
  - `agent_loop.py`: localize user-facing step-cap fallback reply.
  - `tools/chat_tools.py`: add `resolve_category_filter()` (returning `None` for unknowns) for `list_requirements`, Spanish `kind` aliases in `add_ledger_note`, and accent-folded `skip_subject` matching while keeping internal `ToolMessage` returns English.

### 6. Export, HTML, Typst PDF, ReportLab PDF & QA
- **`src/ba_agent/export.py`**:
  - Thread `state.language` to `render_summary_markdown`, `build_html` (incl. localized `meta` banner `L268-271`), `write_pdf` (`render_spec_pdf`, `audit_pdf`), `metrics_summary`, Mermaid headers, and `"language": state.language` in `build_metadata()`.
- **`src/ba_agent/artifacts/html.py`**:
  - Rename `language` fence var -> `fence_lang` (`L281-289`); pass `language: Language = "en"` to `build_html` and `_diagram_figure`; set `<html lang="es">` on document and iframe; localize cover kind, `Contenido` TOC, `_toc_title` exclusions, toolbar, captions, `<summary>`, footer; extend `_FIGURE_HEADING_RE` (`process diagram|diagrama de proceso`); accent-fold `_slug()`.
- **`src/ba_agent/artifacts/typst.py`**:
  - Rename `language` fence var -> `fence_lang` (`L567-574`); thread `language: Language = "en"` through `render_pdf` (`render_pdf_typst`), `build_typst_source` (after `cover` for 6-arg compat), `cover_rows_typst`, `markdown_to_typst`, `prepare_diagrams`, `figures_to_typst`, and `place_figures`; substitute static locale placeholders before user content; filter via `i18n.COVER_HEADER_LABELS`; match `process diagram|diagrama de proceso` in `_PROCESS_DIAGRAM_HEADING_RE`.
- **`src/ba_agent/artifacts/reportlab_pdf.py` & `__init__.py`**:
  - Rename `language` fence var -> `fence_lang` (`L159-175`); thread `language: Language = "en"` through `render_spec_pdf` and `render_pdf`; thread-safe `Inter` TTF registration across `body`, `h1`, `h2`, `h3`, `cover_title`, `meta`, `toc.levelStyles`, and `TableStyle`; escape `title` with `_paragraph(title)`; call `sanitize.strip_title_block()`; filter via `i18n.COVER_HEADER_LABELS`; localize cover line, `parte X de Y`, and undrawn notice.
- **`src/ba_agent/artifacts/qa.py`**:
  - Update `_FIGURE_PAGE_RE`, `_FIGURE_CAPTION_RE`, `_PAGE_CITE_RE`, `L330` (`word in ("From Page", "De página")`), `L1121` (`(?:Figure|Figura)`), `L1109` (`prepare_diagrams(..., language=language)` from `audit_pdf(..., language="en")`), and `L1318` (English + Spanish undrawn notice count).

### 7. Web UI (`src/ba_agent/web/index.html`, `app.js`, `styles.css`)
- Add topbar `<div id="lang-toggle">` (`data-ui-lang="en"|"es"`) and `#dlg-new` `<select id="new-language">` in `index.html`, wrapping `<label>` text in `<span data-i18n="...">`.
- Add `UI_LANG_KEY`, `I18N` (`en`/`es`), `SETTING_LABELS_ES`, `applyUiLanguage()` (re-rendering live chrome and active session panels without mutating `S.snapshot.language`), `ES`/`EN` session badges, fanout drop warning translation, `transcript_source` fix (`S.transcriptSource || ""`), and `language` in `POST /api/sessions` in `app.js`. Preserve `SETTING_LABELS`, `loadSessions()` `fetch()`, `openSession` slice, and `"Approval required — review the summary below."`.

## Risks / Trade-offs

- **[Local LLM emits Spanish enum keys or accented diagram IR IDs]** → Mitigation: system-level `language_instruction` keeping JSON keys/register IDs canonical English, longest-first Spanish schema coercion, and `fold_accents()` `mode="before"` IR ID normalization.
- **[Cross-lingual BM25 lexical mismatch against English `corpus/`]** → Mitigation: Spanish NFR needles in `i18n.py` decouple coverage scoring from `corpus/`, and English `corpus/` questions are filtered out of Spanish gap prompts. Live retrieval quality on BM25-only backends remains an explicit question for a future live E2E leg.
- **[Static UI contract tests (`test_settings_ui_parity.py`, `test_web_ui_contract.py`, `test_prompt_contracts.py`)]** → Mitigation: preserve `SETTING_LABELS`, `openSession` slice, and `"Approval required — review the summary below."`; put `language` only on the 9 templates that use it; add `SETTING_LABELS_ES`/`I18N` key-parity tests and an offline Node.js DOM test.

## Migration Plan

1. **Commit-slicing per `AGENTS.md` §13 (one risk class per commit):**
   - **Commit 1 (`LOW`):** `src/ba_agent/i18n.py`, `export.py`, `artifacts/{__init__,html,typst,reportlab_pdf,qa}.py`, `web/{index.html,app.js,styles.css}`, `cli.py`, and their unit/DOM tests.
   - **Commit 2 (`MEDIUM`):** `schemas.py`, `store.py`, `server/app.py`, `spec.py`, `sanitize.py`, `consistency.py`, `process_ir.py`, `c4_ir.py`, `graphviz_swimlane.py`, `diagram_renderers.py`, and their unit/contract tests.
   - **Commit 3 (`HIGH`):** `prompt_context.py`, `prompts.py`, 9 `prompts/*.md.j2`, `context.py`, `roles/*.py`, `workflow.py`, `runtime.py`, `agent_loop.py`, `tools/chat_tools.py`, offline Spanish E2E integration test, Tier 2 verification, and `docs/e2e_pending.md` `HIGH` entry.
2. **Rollback:** Clean revert; no database schema migration is applied, so v4 builds continue reading `state_json` safely.
