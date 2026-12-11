# ba_agent

## Overview
The `ba_agent` package is the business-analyst interview agent, built on LangChain (no LangGraph): LangChain-core Runnables drive the tool-calling chat loop, a deterministic multi-phase workflow engine sequences the interview, SQLite persists sessions and events, hybrid knowledge retrieval grounds the questions, and a FastAPI server plus a no-build web client expose the UI. The package root holds the core modules mapped below; five subpackages (artifacts, roles, server, tools, web) carry their own contracts, linked under Interface. The `README.md` beside this file is the human-facing per-module overview.

## Interface

### Package root
- `__init__.py` — exposes `__version__`.

### Configuration and entry
- `config.py` — the pydantic `AppConfig` tree loaded from YAML with `.env` overrides: `load_config`, `get_config`, `AppConfig`, `ServerConfig`, `configure_logging`.
- `config_audit.py` — the offline audit of dead and drifted config fields: `config_drift`, `dead_config_fields`, `report`.
- `cli.py` — the console entry point: `main`, `apply_saved_settings`, `configure_console`.
- `__main__.py` — the `python -m ba_agent` shim.

### Workflow engine and agent loop
- `workflow.py` — the deterministic phase machine: `WorkflowEngine`, `WorkflowHalt`, `MAX_STEPS_PER_ADVANCE`.
- `agent_loop.py` — the LangChain tool-calling loop: `run_agent`, `build_agent_chain`, `AgentResult`, `ToolCallRecord`.
- `runtime.py` — the session runtime and the process-wide manager: `SessionRuntime`, `SessionManager`, `get_manager`.
- `services.py` — the service-turn wrapper: `Services`, `session_model`.

### Model gateway
- `models.py` — the provider abstraction and structured-output handling: `ModelGateway`, `get_gateway`, `build_messages`, `StructuredResult`.

### Knowledge, retrieval and embeddings
- `knowledge.py` — file/URL ingestion, chunking and the fetch guards: `KnowledgeService`, `load_file`, `chunk_text`, `fetch_url`, `Retrieved`.
- `retriever.py` — corpus retrieval: `KnowledgeRetriever`, `to_document`, `document_citation`.
- `embeddings.py` — the embedding gateway and its local/onnx fallback: `resolve_embedder`, `EmbeddingGateway`, `LocalOnnxEmbedder`.

### Spec rendering, export and sanitisation
- `spec.py` — the deterministic spec assembler and its QA: `assemble_spec`, `lint_spec`, `coverage_counts`, `CoverageFloors`, `claim_provenance`, `SectionSpec`.
- `export.py` — writing the deliverables and the QA record: `write_deliverables`, `build_html`, `write_pdf`, `metrics_summary`.
- `sanitize.py` — title-block and table-separator sanitisation: `strip_title_block`, `ensure_table_separators`, `sanitize_svg`.
- `mermaid_utils.py` — mermaid cleaning/validation and SVG rendering: `clean_mermaid`, `validate_mermaid`, `render_svg`, `render_svg_local`.

### Schemas and prompt context
- `schemas.py` — the pydantic domain models and the question-dedup helpers: `SessionState`, `LedgerItem`, `GapAnalysis`, `CriticVerdict`, `DiagramSet`, `question_is_duplicate`, `Phase`.
- `context.py` — the markdown/ledger rendering helpers the roles consume: `render_summary_markdown`, `coverage_table`, `transcript_lines`, `spec_excerpt`.
- `prompt_context.py` — the per-role context objects and the prompt-contract check: `PROMPT_CONTRACTS`, `template_variables`, `undeclared_variables`.
- `prompts.py` — template rendering: `render`, `template_identity`, `PromptContextError`.

### Storage, events and JSON
- `store.py` — the SQLite session store and its migrations (schema v4 adds the append-only `document_versions` table and its version API): `Store`, `SCHEMA`, `MIGRATIONS`, `new_session_id`, `save_state_and_version`, `list_versions`, `get_version`, `current_seal`, `document_is_current`.
- `versioning.py` — the passive document-version recorder behind that table: `VersionRecorder`, `BOUNDARIES`, `KINDS`, `BOUNDARY_KIND`, `SealIntent`, `VersionRow`.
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
- Document bytes are recorded append-only at the six engine boundaries (`versioning.py`, `store.py`): `document_versions` rows are never edited, superseded or erased in place, a FINAL-gate accept seals the shipped bytes with `source`/`approved_at`/`notes`, and staleness (`current`/`stale`/`unsealed`) is derived from the rows, never stored on one.
- Uploaded and fetched content is size- and type-guarded (`MAX_UPLOAD_BYTES`, `ALLOWED_UPLOAD_SUFFIXES`, `check_fetch_url`, `MAX_FETCH_BYTES`, `MAX_REDIRECTS`).

## Side Effects
- SQLite writes for sessions, events, the ledger and the append-only `document_versions` rows (`store.py`).
- Outbound LLM and embedding-provider calls (`models.py`, `embeddings.py`).
- Filesystem writes for the deliverables and the QA record (`export.py`).
- Network fetches for corpus URLs, guarded by `check_fetch_url` and the redirect/byte caps (`knowledge.py`).
- Mermaid SVG rendering may shell out to the mermaid CLI (`mermaid_utils.mermaid_cli`).

## Verification
- Run: `uv run pytest` — the offline suite; the `pyproject.toml` `addopts` already exclude the live tests (`-m 'not live'`).