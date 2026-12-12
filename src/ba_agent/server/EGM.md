# ba_agent.server

## Overview

The HTTP layer for the BA agent: a FastAPI application factory exposing REST commands, a
resumable SSE event stream, and the static single-page UI. The browser never waits on the
model — commands are queued by `SessionManager` and progress arrives over
`GET /api/sessions/{id}/stream`, replayed from SQLite via `Last-Event-ID` so refreshes and
network hiccups lose nothing (`app.py` module docstring). This file is the generated EGM
contract; the human-maintained `README.md` beside it is left untouched.

## Interface

- `server/__init__.py` — re-exports `create_app`, `run` (`__all__`).
- `server/app.py`
  - `create_app(config: AppConfig | None = None) -> FastAPI` — the app factory: builds the
    `FastAPI` app (title `"BA Agent (LangChain)"`, `version=__version__`), wires the lifespan,
    CORS middleware, optional bearer auth, the static UI mount and every `/api/...` route.
  - `run(config=None, *, host=None, port=None) -> None` — entry point: serves `create_app`
    under uvicorn on `cfg.server.host` / `cfg.server.port` (explicit overrides win), log level
    `"info"`.
  - Request bodies (Pydantic models the routes consume): `CreateSessionRequest`,
    `AnswerRequest`, `ApproveRequest`, `RenameRequest`, `LedgerEditRequest`, `ChatRequest`,
    `ModelsRequest`, `IndexRequest`, `SettingsRequest`.
  - Module constants: `WEB_DIR` (the SPA served from `ba_agent/web`), `REPLAY_PAGE_SIZE`
    (1000 events per keyset page), `MAX_UPLOAD_BYTES` (25 MiB), `MAX_UPLOAD_FILES` (20),
    `DELIVERABLE_CSP`.
  - HTTP route surface, all declared inside `create_app` (`app.py:228-681`):
    - `GET /api/health`; `GET|POST /api/models`; `GET|PATCH /api/settings`,
      `POST /api/settings/reset`; `GET /api/lessons`.
    - sessions: `GET|POST /api/sessions`, `GET|PATCH|DELETE /api/sessions/{id}`.
    - session actions: `POST .../{id}/answer`, `.../approve`, `.../resume`, `.../cancel`,
      `.../chat`.
    - progress: `GET .../{id}/events`, `GET .../{id}/stream` (SSE).
    - versions: `GET .../{id}/versions` (metadata-first timeline, seal and staleness; each sealed
      row's `seal_act` read through the tolerant `seal_act_type` discriminator — an additive key,
      `None` on unsealed rows), `GET .../{id}/versions/{seq}` (the full row with markdown).
    - consistency: `GET .../{id}/consistency/reports/{report_id}` (the full stored report and
      findings, read-only; 404 on an unknown session or report id).
    - knowledge: `GET .../knowledge/status`, `POST .../knowledge/index`, `.../corpus`,
      `.../upload`, `.../search`.
    - `POST .../{id}/ledger/{item_id}`; `GET .../{id}/export`;
      `GET /api/artifacts/{session_id}/{name}`; and the SPA at `GET /`.

External imports: `fastapi` (plus its middleware / responses / staticfiles), `pydantic`, and
`uvicorn` (imported inside `run`). Intra-package imports: `runtime.SessionManager`, `config`,
`schemas`, `services`, `spec`, `artifacts` (`pdf_engine`, `typst.find_typst`),
`tools.sandbox` and the package `__version__`.

## Invariants

- Auth is opt-in and rejects weak tokens: `server.auth_token` / `BA_AGENT_TOKEN` must be at
  least 16 characters or empty (empty disables auth), enforced by a `ServerConfig` field
  validator (`config.py:95-100`); the request check compares in constant time
  (`secrets.compare_digest`, `app.py:190`) so a guess against a local port cannot become a
  length oracle, and returns 401 on a missing or invalid bearer (`app.py:194-205`).
- State-changing routes enforce a same-origin CSRF check (`app.py:170`, `208-219`); CORS is
  limited to the configured origins with credentials enabled (`app.py:171-174`).
- Uploads are capped: 25 MiB per request body and per file, at most 20 files per request
  (`MAX_UPLOAD_BYTES`, `MAX_UPLOAD_FILES`).
- Handlers never block on the model: a command is queued through `SessionManager.schedule`
  (`app.py:623`) and progress is read back over SSE, replayed from the SQLite backlog in
  keyset pages of `REPLAY_PAGE_SIZE` ordered by `Last-Event-ID`.
- A served deliverable carries `DELIVERABLE_CSP`: same-origin resources only, no framing, no
  form posts, no plugins.

## Side Effects

- Network I/O: JSON/HTML responses and a streaming SSE endpoint.
- Session state and the event backlog are read and written through `SessionManager` and the
  store (SQLite); the stream and `/events` replay from that backlog.
- Filesystem: serves the static SPA from `WEB_DIR`, reads artifacts for the artifact and
  export routes, and writes the export bundle.
- Knowledge routes ingest uploads and index documents and URLs into the knowledge base.
- Scheduling a command queues background workflow work on the `SessionManager`.

## Verification

- Run: `uv run pytest` — the offline suite; `pyproject.toml` `addopts` already excludes
  `-m live`, and `testpaths = ["tests"]`.
- Direct coverage for this package: `tests/test_api.py` (end-to-end HTTP — session lifecycle,
  model/settings persistence, SSE replay and resume), plus `tests/test_api_error_contract.py`,
  `tests/test_server_fixes.py`, `tests/test_settings_reset_api.py` and
  `tests/test_document_versions_api.py` (the versions timeline endpoints and the
  consistency-report endpoint: report + findings, read-only, 404s on unknown ids).