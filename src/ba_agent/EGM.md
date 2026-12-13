# ba_agent

## Overview
The `ba_agent` package is the business-analyst interview agent, built on LangChain (no LangGraph): LangChain-core Runnables drive the tool-calling chat loop, a deterministic multi-phase workflow engine sequences the interview, SQLite persists sessions and events, hybrid knowledge retrieval grounds the questions, and a FastAPI server plus a no-build web client expose the UI. Sessions carry a first-class language (`en` | `es`, default `en`): `i18n.py` is the single catalog for user-facing strings, QA needles and detection patterns, and every rendering surface threads the session language through. The package root holds the core modules mapped below; five subpackages (artifacts, roles, server, tools, web) carry their own contracts, linked under Interface. The `README.md` beside this file is the human-facing per-module overview.

## Interface

### Package root
- `__init__.py` — exposes `__version__`.

### Configuration and entry
- `config.py` — the pydantic `AppConfig` tree loaded from YAML with `.env` overrides: `load_config`, `get_config`, `AppConfig`, `ServerConfig`, `ConsistencyCheckConfig` (the consistency-review flags `enabled` / `mode3_post_edit` / `mode2_final_gate`, all default off), `configure_logging`.
- `config_audit.py` — the offline audit of dead and drifted config fields: `config_drift`, `dead_config_fields`, `report`.
- `cli.py` — the console entry point: `main`, `apply_saved_settings`, `configure_console`; the read-only `consistency show <session_id> [<report_id>]` verb lists a session's reports or prints one by id; the owner-initiated `re-seal <session_id>` verb seals the latest rebuild — exit 0 with the landed `(seq, sha256, act_record_id)`, 2 on a usage error, 3 plus the stable `re-seal refused (code=<code>): <detail>` stderr token on a refusal.
- `__main__.py` — the `python -m ba_agent` shim.

### Workflow engine and agent loop
- `workflow.py` — the deterministic phase machine: `WorkflowEngine`, `WorkflowHalt`, `MAX_STEPS_PER_ADVANCE`; the feature-flagged Mode 3 hook in its deliver step builds the post-edit consistency report and signals the dedupe outcome; the Mode 2 final-gate advisory at the gate-recording boundary computes the assembled-vs-assembled report against the latest stored baseline (`select_stored_baseline_row`) and rides it with the gate row's save — a deduped or baseline-less gate signals `consistency_gate_no_change` / `consistency_gate_no_baseline` on the `log` event, and the advisory never blocks. The undecided/deferred detection patterns are per-language (`_UNDECIDED_RE` / `_DEFER_CONFIRM_RE` keyed by `Language`).
- `agent_loop.py` — the LangChain tool-calling loop: `run_agent`, `build_agent_chain`, `AgentResult`, `ToolCallRecord`.
- `runtime.py` — the session runtime and the process-wide manager: `SessionRuntime`, `SessionManager` (`create_session` takes the session `language` (default `en`) and threads it into the stored state; its ledger edit logs the additive `fields` diff on the LEDGER `edited` event — the Mode 3 report's edit context; `re_seal` is the owner-initiated re-seal entry — pre-lock existence check, the session lock, the busy refusal (matrix row 7), then the single store primitive, returning `(seq, sha256, act_record_id)` once the act has landed), `get_manager`.
- `services.py` — the service-turn wrapper: `Services`, `session_model`.

### Model gateway
- `models.py` — the provider abstraction and structured-output handling: `ModelGateway`, `get_gateway`, `build_messages`, `StructuredResult`.

### Knowledge, retrieval and embeddings
- `knowledge.py` — file/URL ingestion, chunking and the fetch guards: `KnowledgeService`, `load_file`, `chunk_text`, `fetch_url`, `Retrieved`.
- `retriever.py` — corpus retrieval: `KnowledgeRetriever`, `to_document`, `document_citation`.
- `embeddings.py` — the embedding gateway and its local/onnx fallback: `resolve_embedder`, `EmbeddingGateway`, `LocalOnnxEmbedder`.

### Spec rendering, export and sanitisation
- `spec.py` — the deterministic spec assembler and its QA: `assemble_spec`, `lint_spec`, `coverage_counts`, `CoverageFloors`, `claim_provenance`, `SectionSpec`; the assembly and lint entry points take `language` (`None` resolves the session language via `_session_language`) and the heading/status helpers (`section_title`, `section_id_for_title`, `outline_text`, `document_status`) are bilingual.
- `export.py` — writing the deliverables and the QA record: `write_deliverables`, `build_html`, `write_pdf`, `metrics_summary`.
- `sanitize.py` — title-block and table-separator sanitisation: `strip_title_block`, `ensure_table_separators`, `sanitize_svg`; the title-block and objective detection matches the en and es label forms (built from `RENDERER_STRINGS`).
- `mermaid_utils.py` — mermaid cleaning/validation and SVG rendering: `clean_mermaid`, `validate_mermaid`, `render_svg`, `render_svg_local`.

### Diagram IRs and renderers
- `process_ir.py` — the process-diagram IR and its deterministic tooling: `ProcessDiagram`, `Lane`, `Node`, `Edge`, `FidelityLedgerEntry`, `lint_process_diagram`, `enforce_node_budget` (language-aware tail collapse), `canonical_json`, `ir_sha256`, `to_mermaid`, `derived_process_steps`, `step_link_verdicts` and `coverage_errors`; the mermaid and step projections take `language`.
- `c4_ir.py` — the C4 diagram IR and its checks: `C4Diagram`, `C4Element`, `C4Boundary`, `C4Relationship`, `normalise_c4_boundaries`, `lint_c4_diagram`, `enforce_c4_element_budget`, `canonical_c4_json` and `to_mermaid_c4` (language-aware).
- `graphviz_swimlane.py` — the swimlane DOT builder: `build_dot` (lane names come from the IR, so language flows through it), `GeometryReport`, `find_neato`, `graphviz_version`, `graphviz_semver`, `rank_nodes` and `measure_process_width`.
- `diagram_renderers.py` — the renderer chain behind the diagram roles: the `DiagramRenderer` protocol, `RenderResult`, `Attempt`, `Outcome`, the `MmdcRenderer`, `RemoteRenderer` and `GraphvizRenderer` implementations, `build_renderer_chain` and `render_with_chain`.

### Schemas and prompt context
- `schemas.py` — the pydantic domain models and the question-dedup helpers: `SessionState`, `LedgerItem`, `GapAnalysis`, `CriticVerdict`, `DiagramSet`, `question_is_duplicate`, `Phase`; the persisted consistency-report contract `ChangedSectionsReport`, `ConsistencyFinding`, `ConsistencySectionDiff`, `ConsistencyStatement` (stored inside `consistency_reports.report_json`; not `SessionState` fields). `SessionState` carries `language` (default `en`); the lenient coercion helpers `one_of` and `match_canonical` accept Spanish alias tables, and subject matching folds accents (`_canonical_subject_key`, `_subject_named`).
- `context.py` — the markdown/ledger rendering helpers the roles consume: `render_summary_markdown`, `coverage_table`, `transcript_lines`, `spec_excerpt`; `render_summary_markdown` and `transcript_lines` take `language` (default `en`).
- `prompt_context.py` — the per-role context objects and the prompt-contract check: `PROMPT_CONTRACTS`, `template_variables`, `undeclared_variables`; the format-branching contexts extend `_LanguageContract`, which declares `language` (normalised through `normalize_language`), while `prompts.render` accepts `language` on every call and injects the system directive from it.
- `prompts.py` — template rendering: `render`, `template_identity`, `PromptContextError`.

### Localization
- `i18n.py` — the locale catalog and language helpers, the single source for es/en: the `Language` literal (`"en"` | `"es"`), `DEFAULT_LANGUAGE`, `SUPPORTED_LANGUAGES`, `normalize_language` and `parse_api_language` (the API-boundary normalisation — aliases and locale tags fold to `en`/`es`, anything else raises for the 422), `fold_accents`, `unicode_words`, `and_join`, `prompt_language_instruction`; the string tables `SECTION_ES`, `COVER_LABELS`, `COVER_HEADER_LABELS`, `COVER_AUTHORS`, `STATUS_LABELS`, `MOSCOW_LABELS`, `CATEGORY_LABELS`, `SEVERITY_LABELS`, `SUMMARY_HEADINGS`, `DIAGRAM_LABELS`, `RENDERER_STRINGS`, `INTERVIEW_STRINGS`, `WORKFLOW_STRINGS`, `ASSEMBLY_STRINGS`, `CONTEXT_STRINGS`, `ROLE_STRINGS`, `COVERAGE_LABELS_LOCALE` and `NO_CATEGORY_LEFT`; the classification tables `NFR_CATEGORY_ES`, `NFR_NEEDLES_ES`, `NFR_TOPICS_ES`, `STOPWORDS_ES`, `QA_NEEDLES`, `GAP_REGISTRY` (with `GapPattern`), `UNDECIDED_PATTERNS`, `DEFER_CONFIRM_PATTERNS`, `OPEN_GAP_MARKERS`, `CLEAN_MARKDOWN_PREAMBLES` and `COVERAGE_KINDS`.

### Storage, events and JSON
- `store.py` — the SQLite session store and its migrations (schema v4 adds the append-only `document_versions` table and its version API; the idempotent `SCHEMA` script also carries the append-only `consistency_reports` table with NO version bump): `Store`, `SCHEMA`, `MIGRATIONS`, `new_session_id`, `save_state_and_version` (its optional `report_row` inserts in the same transaction as the version row it rides — the deliver row for Mode 3, the final-gate row for Mode 2), `list_versions`, `get_version`, `current_seal`, `document_is_current`, `ConsistencyReportRow`, `get_consistency_report`, `list_consistency_reports`, `find_consistency_report_by_target`; the re-seal primitive: `Store.re_seal` (the row-only append — BEGIN IMMEDIATE, the merged fail-closed precondition matrix, the required in-transaction act-record), `ReSealCode` (the closed eight-code refusal enum), `ReSealRefused`, `RE_SEAL_PRECONDITION_CODES`, `seal_act_type` (the tolerant structured-`notes` read: `gate` / `re-seal` / `"(unknown)"`). `Store.create_session` takes `language` (default `en`): it rides in `state_json` like the rest of the state — no schema migration — and the default titles and `transcript_source` follow the session language via `WORKFLOW_STRINGS`.
- `versioning.py` — the passive document-version recorder behind that table: `VersionRecorder`, `BOUNDARIES`, `KINDS`, `BOUNDARY_KIND`, `SealIntent`, `VersionRow`.
- `consistency.py` — the deterministic, model-free change-impact review behind the consistency reports: the section diff (`split_document`, `diff_section_bodies`), the baselines (`select_baseline_row`, `select_stored_baseline_row`, `next_version_seq`), the canonical ids (`make_report_id`, `make_finding_id`), the three slice-1 detectors (`detect_section_changed`, `detect_ledger_field_conflict`, `detect_duplicate_agreement`), the edit context (`collect_edited_rows`) and the report builder (`build_consistency_report`); constants `REPORT_SCHEMA_VERSION`, `LINEAGES`, `PRODUCER_KINDS`. `split_document` takes `language` (default `en`) — the cover-label and section-title matching is bilingual.
- `events.py` — event taxonomy and fan-out bus: `EventType`, `EventFanout`, `NullEmitter`.
- `jsonx.py` — JSON extraction and top-level block parsing: `extract_json`, `iter_top_level_blocks`, `dumps`.

### Subpackages (contracts beside the code)
- `artifacts/` — [`./artifacts/EGM.md`](./artifacts/EGM.md): HTML/PDF rendering, the QA gate, and the Typst/ReportLab engines.
- `roles/` — [`./roles/EGM.md`](./roles/EGM.md): the interview, analysis, diagram, review, writing and final-pass roles.
- `server/` — [`./server/EGM.md`](./server/EGM.md): the FastAPI JSON/SSE surface over the session manager.
- `tools/` — [`./tools/EGM.md`](./tools/EGM.md): the LangChain `@tool` surface and the sandbox.
- `web/` — [`./web/EGM.md`](./web/EGM.md): the no-build single-page client (REST commands, SSE events).

## Invariants
- The workflow is deterministic: the phase order and the ledger state machine (`Phase`, `ALLOWED_TRANSITIONS` in `schemas.py`) are fixed; the LLM never decides the phase.
- Configuration is loaded once through `load_config` (YAML + `.env`); no module reads configuration ad hoc.
- All LLM access goes through the model gateway (`models.py`); no module calls a provider directly.
- Session state and events persist in SQLite (`store.py`), the source of truth for a run; the event bus (`events.py`) fans events out to subscribers.
- The spec is assembled deterministically by `spec.py`; the lint and coverage QA (`lint_spec`, `coverage_counts`) gate it before export.
- Document bytes are recorded append-only at the six engine boundaries (`versioning.py`, `store.py`): `document_versions` rows are never edited, superseded or erased in place, a FINAL-gate accept seals the shipped bytes with `source`/`approved_at`/`notes`, and staleness (`current`/`stale`/`unsealed`) is derived from the rows, never stored on one. The shipped bytes are re-sealed only owner-initiated: `re_seal` appends a new shipped row (row-only, never in place) carrying the `seal_act` act in its structured `notes`, with the act-record written in the same transaction; refusals are the closed `ReSealCode` enum, never message strings.
- The consistency review is deterministic and never gates the rebuild: Mode 3 computes only on `post_edit`/`rebuilt` passes with `consistency_check.enabled` AND `mode3_post_edit` on (both default off; flag-off preserves the exact current path), stays within one byte lineage (cross-lineage diffs are refused), and a deduped rebuild always signals (`consistency_no_change` / `consistency_report_recorded` on the `log` event — never silence).
- Mode 2 computes the final-gate advisory at the gate-recording boundary with `consistency_check.enabled` AND `mode2_final_gate` on (both default off; flag-off preserves the exact current path): the baseline is the latest prior `stored` row only (no shipped-family fallback), the advisory is persisted with the gate row and is additive, a deduped or baseline-less gate always signals (`consistency_gate_no_change` / `consistency_gate_no_baseline` on the `log` event — never silence), and the advisory never blocks sign-off.
- `consistency_reports` rows are append-only, keyed `(session_id, report_id)`, and insert in the same transaction as the version row they ride — the deliver row for Mode 3, the final-gate row for Mode 2 (composite FK `target_seq` → `document_versions(session_id, seq)`); the summary rides the `version` event's additive `consistency` block, and every read surface (store helpers, the CLI verb, the REST endpoint) is read-only. The capability adds no `SessionState` field, no await kind, no `EventType` member and no `SCHEMA_VERSION` bump.
- Uploaded and fetched content is size- and type-guarded (`MAX_UPLOAD_BYTES`, `ALLOWED_UPLOAD_SUFFIXES`, `check_fetch_url`, `MAX_FETCH_BYTES`, `MAX_REDIRECTS`).
- Language is a first-class session property: `SessionState.language` (`en` | `es`, default `en`) is fixed at creation and threaded through every rendering surface; the English output is byte-identical to the pre-i18n behaviour (pinned by `tests/test_spanish_support.py`).
- All user-facing strings, QA needles and detection patterns resolve through the language-keyed `i18n.py` catalogs, with the design-fixed document literals in `spec.py`; English behaviour is the default everywhere.
- Canonical identifiers stay locale-invariant: register IDs (`FR-`/`NFR-`/`UC-`/`KPI-`), enum tokens, JSON schema keys and deliverable filenames are canonical ASCII; the session language rides in `state_json`, so `SCHEMA_VERSION` stays 4 — no migration.

## Side Effects
- SQLite writes for sessions, events, the ledger and the append-only `document_versions` / `consistency_reports` rows (`store.py`).
- Outbound LLM and embedding-provider calls (`models.py`, `embeddings.py`).
- Filesystem writes for the deliverables and the QA record (`export.py`).
- Network fetches for corpus URLs, guarded by `check_fetch_url` and the redirect/byte caps (`knowledge.py`).
- Mermaid SVG rendering may shell out to the mermaid CLI (`mermaid_utils.mermaid_cli`).

## Verification
- Run: `uv run pytest` — the offline suite; the `pyproject.toml` `addopts` already exclude the live tests (`-m 'not live'`).
- `tests/test_spanish_support.py` pins the localization contract: the Spanish full-session workflow, English byte-identity, catalog parity and the API-boundary language validation.