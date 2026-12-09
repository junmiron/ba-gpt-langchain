# ba_agent.server

## Overview
FastAPI application factory and HTTP/SSE API for the BA agent: session lifecycle, answers/approvals, chat, settings/models, knowledge index/upload/search, ledger edits, export bundle, artifacts, and event streaming.

## Interface
- `server/__init__.py`: re-exports `create_app`, `run` (declared in `__all__`)
- `server/app.py`: `_parse_cursor(value)`, request models `CreateSessionRequest`, `AnswerRequest`, `ApproveRequest`, `RenameRequest`, `LedgerEditRequest`, `ChatRequest`, `ModelsRequest`, `IndexRequest`, `SettingsRequest`; `create_app(config=None)`; route handlers `health`, `models`, `set_models`, `get_settings`, `patch_settings`, `reset_settings`, `list_lessons`, `list_sessions`, `create_session`, `get_session`, `rename_session`, `delete_session`, `answer`, `approve`, `resume`, `cancel`, `chat`, `events`, `stream`, `knowledge_status`, `knowledge_index`, `knowledge_upload`, `knowledge_search`, `edit_ledger`, `export_bundle`, `artifact`; helpers `_read_capped_uploads`, `_sanitize_inline_svg`, `_sse`, `_session_summary`, `_run_facts`, `_summary_markdown`, `run`; constants `DELIVERABLE_CSP`, `MAX_UPLOAD_BYTES`, `MAX_UPLOAD_FILES`, `REPLAY_PAGE_SIZE`, `WEB_DIR`
- Middleware: `require_token` (optional bearer), `_require_same_origin`, `_allowed_origins`, `lifespan`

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
