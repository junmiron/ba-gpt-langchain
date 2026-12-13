# ba_agent.server

## Overview
FastAPI application factory and HTTP/SSE API for the BA agent: session lifecycle, answers/approvals, chat, settings/models, knowledge index/upload/search, ledger edits, export bundle, artifacts, and event streaming.

## Interface
- `server/__init__.py`: re-exports `create_app`, `run` (declared in `__all__`)
- `server/app.py`: `_parse_cursor(value)`, request models `CreateSessionRequest`, `AnswerRequest`, `ApproveRequest`, `RenameRequest`, `LedgerEditRequest`, `ChatRequest`, `ModelsRequest`, `IndexRequest`, `SettingsRequest`; `create_app(config=None)`; route handlers `health`, `models`, `set_models`, `get_settings`, `patch_settings`, `reset_settings`, `list_lessons`, `list_sessions`, `create_session`, `get_session`, `rename_session`, `delete_session`, `answer`, `approve`, `resume`, `cancel`, `chat`, `events`, `stream`, `list_document_versions`, `get_document_version`, `get_consistency_report`, `knowledge_status`, `knowledge_index`, `knowledge_corpus`, `knowledge_upload`, `knowledge_search`, `edit_ledger`, `export_bundle`, `artifact`, and `index_missing` (fallback route when the web UI folder is absent); helpers `_read_capped_uploads`, `_sanitize_inline_svg`, `_sse`, `_session_summary`, `_run_facts`, `_summary_markdown`, `_require_same_origin`, `_allowed_origins`, `run`; constants `DELIVERABLE_CSP`, `MAX_UPLOAD_BYTES`, `MAX_UPLOAD_FILES`, `REPLAY_PAGE_SIZE`, `WEB_DIR`
- Session language: `CreateSessionRequest.language: Language = "en"` (`app.py:85`), normalised by the `_validate_language` field validator (`app.py:87-92`) through `i18n.parse_api_language` (imported at `app.py:29`): known aliases and locale tags (`english`, `ES`, `es-MX`) resolve to the canonical code; anything else raises `ValueError`, which FastAPI renders as HTTP 422 before the handler runs. Session summaries publish `language` (`_session_summary`, `app.py:783`) and `summary_markdown` renders in the session's language (`_summary_markdown`, `app.py:879-882`).
- Middleware: `require_token` (optional bearer, registered via `@app.middleware("http")`) and the `lifespan` context manager; `_require_same_origin` and `_allowed_origins` are in-handler helpers called inside route bodies, not middleware.

## Invariants
- HTTP handlers never block on models; they schedule background tasks and return.
- Optional bearer token (`server.auth_token` / `BA_AGENT_TOKEN`) with >=16 chars; empty disables auth.
- CORS restricted to configured origins by default.
- Uploads capped (`_read_capped_uploads`); knowledge upload limit enforced.

## Side Effects
- Network I/O (HTTP/SSE), database via Store/SessionManager.
- Filesystem reads for artifacts; writes via export bundle.
- Spawns background workflow tasks.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
