# Proposal

## Why

BA Agent currently operates only in English across its web UI, LLM prompt templates, deterministic FSD assembly and linting, diagram labels, HTML/PDF deliverables, and QA checks. Spanish-speaking stakeholders and analysts cannot conduct interviews or ship Spanish Functional Specification Documents without manual translation or broken deterministic gates (English regexes, heading matchers, NFR topic stems, and PDF QA assumptions). Adding first-class Spanish (`es`) support alongside English (`en`) enables end-to-end Spanish elicitation, specification generation, and artifact delivery while preserving English defaults and existing contracts.

## What Changes

- Add a centralized localization module (`src/ba_agent/i18n.py`) with neutral formal Spanish (`es`) overrides for `SPEC_TEMPLATE`, bilingual heading/table/placeholder matchers, Spanish NFR category display labels and evidence needles, cover/status/renderer strings, and QA labels.
- Add `language: Literal["en", "es"] = "en"` to `SessionState` (persisted in `state_json` with zero SQLite schema version bump) and `CreateSessionRequest.language` (strict API alias validation returning HTTP 422 on unsupported codes), exposing `language` on session list, detail, and `ba-agent sessions` outputs while keeping `ba-agent export` flagless.
- Add an independent Web UI `EN / ES` language toggle (`localStorage`, default `"en"`) and a per-session language selector in `#dlg-new` (defaulting to the active UI language and locked at creation), plus Spanish UI copy, live dynamic re-render, and session language badges in `src/ba_agent/web/{index.html,app.js}` while preserving `SETTING_LABELS`, `loadSessions()` pagination, and contract strings.
- Inject Spanish system-level directives centrally in `prompts.render()` above `---USER---` and add `language` + `{% if language == 'es' %}` format guidance only on the 9 format-branching `prompts/*.md.j2` templates, leaving `human.md.j2`, `prompts/personas/`, and `corpus/` untouched.
- Localize and make Unicode-safe all elicitation, summary, role, workflow, chat-tool alias, FSD assembly/lint (`spec.py`), title-stripping (`sanitize.py`), consistency splitting (`consistency.py`), and diagram IR fallback (`process_ir.py`, `c4_ir.py`, `graphviz_swimlane.py`, `diagram_renderers.py`) code paths while leaving `events.py` stateless and keeping register IDs (`FR-001`, `NFR-001`, `UC-001`, `KPI-001`, etc.), enum keys, and deliverable filenames canonical.
- Localize HTML (`lang="es"`), Typst PDF (`lang: "es"`), and ReportLab PDF (thread-safe `Inter` TTF font embedding across body/TOC/tables), and make `src/ba_agent/artifacts/qa.py` locale-aware.

## Capabilities

### New Capabilities
- `localization`: Supported `en`/`es` session and UI language selection, canonical ID/filename preservation, centralized system-prompt language injection, Unicode-safe normalization, and Spanish token coercion.

### Modified Capabilities
- `interview-elicitation`: Spanish interview agenda/gap/confirm/handoff prompts, undecided and deferral detection, Spanish transcript subject matching, and cross-lingual NFR category census/deduplication without English corpus leakage.
- `functional-specification-document`: Spanish FSD assembly, static sections, bilingual heading/table/story/UC/glossary/KPI parsing, bilingual deterministic linting, Spanish title-block stripping, and Spanish consistency section/cover normalization.
- `deliverable-rendering`: Spanish HTML and Typst PDF localization, inline section-7 diagram splicing for localized headings, Spanish diagram IR fallbacks, and ReportLab `Inter` TTF font embedding + Spanish labels.
- `deliverable-qa`: Locale-aware PDF and HTML QA verification for English and Spanish figure captions, page continuations, outlines, and fallback notices.

## Impact

- Affected modules: `src/ba_agent/i18n.py` (new), `src/ba_agent/{schemas,store,runtime,cli,prompt_context,prompts,context,workflow,agent_loop,spec,sanitize,consistency,process_ir,c4_ir,graphviz_swimlane,diagram_renderers,export}.py`, `src/ba_agent/roles/*.py`, `src/ba_agent/tools/chat_tools.py`, `src/ba_agent/server/app.py`, `src/ba_agent/artifacts/{__init__,html,typst,reportlab_pdf,qa}.py`, `src/ba_agent/web/{index.html,app.js,styles.css}`, and 9 format-branching `prompts/*.md.j2`.
- Classification: **HIGH** risk per `AGENTS.md` §13 (implementation split cleanly into `LOW` / `MEDIUM` / `HIGH` commits, offline tests + `docs/e2e_pending.md` entry, no automatic live E2E).
- Unchanged assets: Zero SQLite `SCHEMA_VERSION` bump, zero changes to `corpus/`, `prompts/personas/`, `prompts/human.md.j2`, or `events.py`, zero new top-level directories, and English (`language="en"`) defaults remain unchanged.
