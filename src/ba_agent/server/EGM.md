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
    `ModelsRequest`, `IndexRequest`, `SettingsRequest`, `PrototypeGenerateRequest`
    (`app.py:145-151` — `skin`, `language`, `review`, `run_chromium`). `CreateSessionRequest` carries
    `language: Language = "en"` (`app.py:86`), normalised by the `_validate_language` field
    validator (`app.py:88-93`) through `i18n.parse_api_language`: known aliases and locale
    tags (`english`, `ES`, `es-MX`) resolve to the canonical code; anything else raises
    `ValueError`, which FastAPI renders as HTTP 422.
  - App state & constants: `app.state.prototype_in_flight: set[str]` (`app.py:173`, per-session
    concurrency guard), `WEB_DIR` (the SPA served from `ba_agent/web`), `_SVG_BLOCK_RE`
    (`app.py:41`), `_sanitize_inline_svg` (`app.py:805-812`), `REPLAY_PAGE_SIZE`
    (1000 events per keyset page), `MAX_UPLOAD_BYTES` (25 MiB), `MAX_UPLOAD_FILES` (20),
    `DELIVERABLE_CSP`.
  - HTTP route surface, all declared inside `create_app` (`app.py:250-755`):
    - `GET /api/health`; `GET|POST /api/models`; `GET|PATCH /api/settings`,
      `POST /api/settings/reset`; `GET /api/lessons`.
    - sessions: `GET|POST /api/sessions` (the POST body's `language` defaults to `"en"`; an
      unsupported code is a 422 before the handler runs),
      `GET|PATCH|DELETE /api/sessions/{id}`; session summaries publish `language`
      (`_session_summary`, `app.py:843`) and the detailed view's `summary_markdown` renders in
      the session's language (`_summary_markdown`, `app.py:868, 939-942`).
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
    - `POST .../{id}/ledger/{item_id}`; `POST .../{id}/prototype` (`app.py:653-696` — on-demand
      prototype generation: `_require_same_origin`, path-separator check -> 400, unknown session ->
      404, busy runtime or active `prototype_in_flight` -> 409, `PrototypeAuthoringError` -> 409;
      returns `{ok, session_id, language, html_url, written, lint_ok, qa_ok, metadata}`);
      `GET .../{id}/export` (packages session deliverables including flat `prototype_*` files,
      excluding `_*` scratch dirs such as `_render/`);
      `GET /api/artifacts/{session_id}/{name}` (HTML artifacts pass through `_sanitize_inline_svg`
      and receive `DELIVERABLE_CSP`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
      `app.py:736-745`); and the SPA at `GET /`.

External imports: `fastapi` (plus its middleware / responses / staticfiles), `pydantic`, and
`uvicorn` (imported inside `run`). Intra-package imports: `runtime.SessionManager`, `config`,
`i18n` (`Language`, `parse_api_language`), `prototype_authoring` (`PrototypeAuthoringError`,
`generate_prototype_for_session`), `sanitize.sanitize_svg` (lazy import inside
`_sanitize_inline_svg`), `schemas`, `services`, `spec`, `artifacts`
(`pdf_engine`, `typst.find_typst`), `tools.sandbox` and the package `__version__`.

## Invariants

- Auth is opt-in and rejects weak tokens: `server.auth_token` / `BA_AGENT_TOKEN` must be at
  least 16 characters or empty (empty disables auth), enforced by a `ServerConfig` field
  validator (`config.py:95-100`); the request check compares in constant time
  (`secrets.compare_digest`, `app.py:212`) so a guess against a local port cannot become a
  length oracle, and returns 401 on a missing or invalid bearer (`app.py:216-227`).
- State-changing routes enforce a same-origin CSRF check (`app.py:230-240`); CORS is
  limited to the configured origins with credentials enabled (`app.py:193-197`).
- Uploads are capped: 25 MiB per request body and per file, at most 20 files per request
  (`MAX_UPLOAD_BYTES`, `MAX_UPLOAD_FILES`).
- Workflow handlers never block on the model: commands queue through `SessionManager.schedule`
  (`app.py:646`) and progress is read back over SSE, replayed from the SQLite backlog in
  keyset pages of `REPLAY_PAGE_SIZE` ordered by `Last-Event-ID`. On-demand
  `POST /api/sessions/{id}/prototype` is the single explicit exception: it awaits
  `generate_prototype_for_session` directly in the request handler, guarded per-session against
  overlap by `runtime.busy` and `app.state.prototype_in_flight` (`app.py:667-686`).
- A served HTML deliverable passes `_sanitize_inline_svg` (`app.py:740, 805-812`) and carries
  `DELIVERABLE_CSP` (`app.py:742`): same-origin resources only, no framing, no form posts, no
  plugins, while preserving Graphviz `#_overview` / chart `<text>` nodes.
- Session language is validated at the API boundary: `language` on `POST /api/sessions`
  defaults to `"en"`, known aliases and locale tags normalise to `"en"` / `"es"`, and any
  other value is a `ValueError` rendered as HTTP 422 before the handler runs — no silent
  downgrade to English (owner-confirmed preference P1, `app.py:86-93`;
  `i18n.parse_api_language`). The resolved language is threaded into
  `manager.create_session` (`app.py:365-372`), published on every session summary (`app.py:843`)
  and selects the language of `summary_markdown` (`app.py:868, 939-942`).

## Side Effects

- Network I/O: JSON/HTML responses and a streaming SSE endpoint.
- Session state and the event backlog are read and written through `SessionManager` and the
  store (SQLite); the stream and `/events` replay from that backlog.
- Filesystem: serves the static SPA from `WEB_DIR`, reads artifacts for the artifact and
  export routes, and writes the export bundle; `POST .../prototype` writes flat `prototype_*`
  artifacts to `config.session_dir(session_id)` via `generate_prototype_for_session`.
- Knowledge routes ingest uploads and index documents and URLs into the knowledge base.
- Scheduling a command queues background workflow work on the `SessionManager`.

## Verification

- Run: `uv run pytest` — the offline suite; `pyproject.toml` `addopts` already excludes
  `-m live`, and `testpaths = ["tests"]`.
- Direct coverage for this package: `tests/test_api.py` (end-to-end HTTP — session lifecycle,
  model/settings persistence, SSE replay and resume), plus `tests/test_api_error_contract.py`,
  `tests/test_server_fixes.py`, `tests/test_settings_reset_api.py`,
  `tests/test_document_versions_api.py` (the versions timeline endpoints and the
  consistency-report endpoint: report + findings, read-only, 404s on unknown ids), and
  `tests/test_prototype_authoring.py` / `tests/test_prototype_renderer.py` (`POST .../prototype`
  busy/double-start 409 guard and `DELIVERABLE_CSP` + `_sanitize_inline_svg` parity).
- Language coverage for this package: `tests/test_spanish_support.py` — `CreateSessionRequest`
  validation and alias normalisation, HTTP 422 on an unsupported code through
  `POST /api/sessions`, and `language` on the manager state and session summary.