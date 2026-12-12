# ba_agent

## Overview
Business Analyst interview agent implemented with LangChain (no LangGraph): LangChain-core Runnables for the tool-calling chat loop, a deterministic multi-phase workflow engine, SQLite persistence, hybrid knowledge retrieval, and FastAPI web UI. Package root contains the core modules; subpackages handle artifacts, roles, server, tools, and web assets.

## Interface
- `__init__.py`: `__version__` (= "1.0.0")
- `__main__.py`: entrypoint (`main`)
- `agent_loop.py`: `MAX_TOOL_RESULT_CHARS`, `DEFAULT_HISTORY_CHARS`, `ToolCallRecord`, `AgentTurn`, `AgentResult`, `context_policy`, `tool_executor`, `build_agent_chain`, `run_agent`
- `cli.py`: `apply_saved_settings`, `configure_console`, `main`, `_doctor`, `_format_ladder`, `_format_doctor`
- `config.py`: `configure_logging`, `_find_project_root`, `PROJECT_ROOT`, `load_dotenv`, `ServerConfig`, `LMStudioConfig`, `StrataConfig`, `RoleParams`, `InterviewConfig`, `ReviewConfig`, `DiagramConfig`, `KnowledgeConfig`, `PathsConfig`, `AppConfig`, `load_config`, `get_config`, `log`
- `config_audit.py`: `config_sections`, `dead_config_fields`, `config_drift`, `report`, `main`
- `context.py`: `coverage_table`, `requirements_rendered`, `facts_lines`, `risks_lines`, `assumptions_lines`, `open_questions_lines`, `known_facts_lines`, `ledger_digest`, `render_summary_markdown`, `transcript_lines`, `spec_excerpt`
- `diagram_renderers.py`: `DiagramRenderer`, `RenderResult`, `Attempt`, `Outcome`, `MmdcRenderer`, `RemoteRenderer`, `build_renderer_chain`, `render_with_chain`
- `events.py`: `EventType`, `NullEmitter`, `null_emitter`, `now_iso`, `DEFAULT_FANOUT_CAPACITY`, `EventFanout`, `Emitter`, `EventPayload`
- `export.py`: `WrittenArtifact`, `write_deliverables`, `build_metadata`, `build_html`, `document_status` (re-exported from `spec.py`), `write_pdf`, `metrics_summary`
- `jsonx.py`: `iter_top_level_blocks`, `_map_outside_strings`, `_outside_fix`, `_fix_common`, `_escape_inner_newlines`, `_single_to_double`, `extract_json`, `dumps`
- `knowledge.py`: `TEXT_SUFFIXES`, `PDF_SUFFIXES`, `DOCX_SUFFIXES`, `ALLOWED_UPLOAD_SUFFIXES`, `MAX_UPLOAD_BYTES`, `MAX_FETCH_BYTES`, `MAX_REDIRECTS`, `chunk_text`, `_heading_chunks`, `_paragraph_chunks`, `load_text_file`, `load_pdf_file`, `load_docx_file`, `load_file`, `extract_main_content`, `UnsafeURLError`, `check_fetch_url`, `fetch_url`, `Retrieved`, `KnowledgeService`, `fit_blocks`, `tokenize`
- `mermaid_utils.py`: `DIAGRAM_KEYWORDS`, `RESERVED_IDS`, `MermaidReport`, `strip_fences`, `clean_mermaid`, `validate_mermaid`, `quote_risky_labels`, `close_open_blocks`, `mermaid_cli`, `render_svg_local`, `render_svg`, `VECTOR_MERMAID_CONFIG`, `LABEL_WRAP_AT`, `LABEL_WRAP_WIDTH`, `LINE_BREAK_RE`, `unwrap_label`, `wrap_labels`, `normalize_svg_root`
- `models.py`: `ModelInfo`, `StructuredResult`, `TextResult`, `build_messages`, `no_model_message`, `NO_MODEL_MESSAGE`, `ModelGateway`, `get_gateway`, `T`, `log`
- `prompt_context.py`: `SubjectRef`, `PlanContext`, `QuestionContext`, `TurnContext`, `HumanContext`, `TriageContext`, `GapContext`, `SummaryContext`, `SectionContext`, `UseCasesContext`, `GlossaryContext`, `CriticContext`, `DiagramContext`, `MermaidReviewContext`, `ChatAgentContext`, `FinalPassContext`, `template_source`, `template_variables`, `undeclared_variables`, `PROMPT_CONTRACTS`
- `prompts.py`: `PromptContextError`, `render`
- `retriever.py`: `to_document`, `document_citation`, `KnowledgeRetriever`
- `runtime.py`: `_model_choices`, `apply_stored_model_choices`, `apply_stored_run_settings`, `SessionRuntime`, `SessionManager`, `get_manager`, `TRANSIENT_EVENTS`, `log`
- `sanitize.py`: `SVG_NS`, `sanitize_svg`, `split_pipe_row`, `is_table_separator_row`, `ensure_table_separators`, `table_headers_without_separator`, `separator_first_tables`, `register_id_header_rows`, `strip_title_block`
- `schemas.py`: `utcnow`, `coerce_enum`, `one_of`, `match_canonical`, `question_is_duplicate`, `Phase`, `AwaitKind`, `RunStatus`, `RequirementCategory`, `Priority`, `SubjectSpec`, `PlanResult`, `QuestionDraft`, `ProbeDecision`, `TriageResult`, `RequirementDraft`, `RiskSeverity`, `RiskDraft`, `ConstraintDraft`, `GapItem`, `GapAnalysis`, `SummaryDoc`, `ApprovalResult`, `Issue`, `CriticVerdict`, `DiagramDraft`, `DiagramSet`, `MermaidReviewResult`, `SubjectState`, `LedgerItem`, `QuestionState`, `ArtifactRef`, `SessionState`, `QAPair`, `clean_markdown`, `AWAITING_USER_PHASES`, `LedgerKind`, `NEAR_DUPLICATE_RATIO`, `QUESTION_DUPLICATE_CONTAINMENT`, `QUESTION_DUPLICATE_CONTAINMENT_UNWEIGHTED`, `QUESTION_DUPLICATE_EXACT_RATIO`, `QUESTION_DUPLICATE_MIN_OVERLAP`, `QUESTION_DUPLICATE_NOVELTY`, `QUESTION_DUPLICATE_NOVELTY_UNWEIGHTED`, `QUESTION_DUPLICATE_RATIO`, `QUESTION_DUPLICATE_SUBSET_CONTAINMENT`, `QUESTION_DUPLICATE_SUBSET_NOVELTY`, `QUESTION_STOPWORDS`, `QuestionKind`, `QuestionPurpose`, `SubjectStatus`
- `services.py`: `session_model`, `Services`
- `spec.py`: `SectionSpec`, `LLM_SECTIONS`, `SECTION_BY_ID`, `section_title`, `outline_text`, `document_version`, `document_status`, `cover_fields`, `TBD`, `render_title`, `render_open_questions`, `render_traceability`, `render_platforms`, `render_process_flow`, `render_swimlane_summary`, `swimlane_unattributed_steps`, `ensure_kpi_subsections`, `kpi_subsections_filled`, `ensure_integration_subsections`, `integration_subsections_filled`, `render_user_stories_by_role`, `render_acceptance_summary`, `resolved_section_body`, `ensure_scope_subsections`, `scope_subsections_filled`, `ensure_role_personas`, `role_personas_filled`, `ensure_functional_tables`, `ensure_boundary_blocks`, `ensure_use_case_acceptance`, `glossary_to_table`, `glossary_term_count`, `assemble_spec`, `number_subsections`, `demote_headings`, `LintFinding`, `NFR_TOPICS`, `NFR_SUBSECTIONS`, `nfr_topics_mentioned`, `ensure_nfr_subsections`, `near_duplicate_rows`, `ensure_notation_rows`, `lint_spec`, `deterministic_gaps`, `spec_stats`, `NFR_UNCOVERED_THRESHOLD`, `SPEC_TEMPLATE`, `STATIC_RENDERERS`, `SectionKind`
- `store.py`: `SCHEMA_VERSION`, `_migrate_v2`, `_migrate_v3`, `DEFAULT_EVENT_RETENTION`, `new_session_id`, `sha256_text`, `Store`, `_pack_vector`, `_unpack_vector`, `ledger_from_items`, `MIGRATIONS`, `SCHEMA`, `log`
- `workflow.py`: `MAX_STEPS_PER_ADVANCE`, `WorkflowHalt`, `WorkflowEngine`, `StepHandler`
- Subpackages: `artifacts` (./artifacts/README.md), `roles` (./roles/README.md), `server` (./server/README.md), `tools` (./tools/README.md), `web` (./web/README.md)

## Invariants
- No LangGraph dependency; control flow is deterministic in `WorkflowEngine`.
- Config validated with Pydantic; provider is `lmstudio` or `strata`.
- Structured output ladder: `json_schema` -> `function_calling` -> prompt+repair.
- Events persisted (except token/reasoning) and fanned out live; reconnects replay.
- Model calls serialized by a global semaphore; timeouts/retries bounded.
- SVG is sanitized before embedding.

## Side Effects
- SQLite database read/write (`state/ba_agent.db`).
- Model calls to configured backend (LM Studio/Strata).
- Filesystem writes under `outputs/<session_id>/` and logs.
- Network fetches for knowledge ingestion and optional diagram validators.
- Background asyncio tasks for workflow advancement.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
