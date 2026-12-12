# ba_agent.web

## Overview

The single-page frontend for the FastAPI web UI — vanilla JavaScript with no build step,
served as package data. Commands go to the backend over REST; everything the agent produces
arrives over SSE. The timeline is rebuilt from stored events when a session is opened, then
kept live by the event stream (token/reasoning frames are live-only). The server mounts this
directory at `/` with `StaticFiles(html=True)`.

Assets: `index.html` (page shell), `styles.css` (styling), `app.js` (client logic), and
`vendor/` (third-party minified libraries — `marked.min.js`, `mermaid.min.js` — outside this
contract).

## Interface

### index.html

The page shell: panels, forms and composer controls. Includes `/styles.css`, then (all
`defer`) `/vendor/marked.min.js`, `/vendor/mermaid.min.js` and `/app.js`.

### styles.css

Layout and component styling (timeline cards, suggestion chips, approval/busy states).

### app.js

Client logic, grouped by responsibility:

- **State** — `S`: the session id and snapshot, loaded models and overrides, the SSE cursor
  (`lastEventId`), the set of already-rendered event ids, and the open stream map.
- **API and auth** — `api(path, options)`: the `fetch` wrapper (JSON body, bearer token,
  prompt-and-retry on `401`); `authToken()`; `TOKEN_KEY`.
- **Streaming** — `connectStream(sessionId)`, `disconnectStream()`, `handleEvent(event)`;
  `STREAM_EVENT_TYPES` is the SSE listener list. `handleEvent` renders `log` events carrying a
  `message` as a muted engine line tagged with the payload `event` discriminator (the
  consistency signal family rides `log`; message-less lines stay unrendered).
- **Rendering** — `renderStepper`, `renderHeader`, `renderQuestionCard`, `renderApprovalCard`,
  `renderFinalGateCard`, `renderSpec`, `renderLedger`, `renderArtifacts`, `renderDiagrams`,
  `renderMetaFromStats`, `renderSettingsGrid`, `buildRoleGrid`; HTML sanitised through
  `escapeHtml`, `safeHTML` and the `ALLOWED_TAGS` whitelist.
- **Loaders** — `loadSessions`, `loadModels`, `loadSettings`, `loadHealth`,
  `refreshSnapshot`, `refreshArtifacts`.
- **Actions** — `submitAnswer`, `approve`, `sendChat`, `renameSession`, `openSession`,
  `saveProvider`, `saveModels`, `saveRoleOverrides`, `openLedgerEditor`.
- **Bootstrap** — `wire()` (event wiring, including `beforeunload` → `disconnectStream`) and
  `init()`, which runs on `DOMContentLoaded`.
- **Constants** — `PHASES` (the 10 workflow phases, intake → done), `ROLE_LABELS`,
  `SESSION_PAGE` (20), `EVENT_PAGE_SIZE` (500), `SETTING_LABELS`.

### vendor/

Third-party minified libraries (`marked.min.js`, `mermaid.min.js`). Not part of this
contract; loaded by `index.html` before `app.js`.

## Invariants

- No build or bundler step: assets are served as-is from `WEB_DIR` (`StaticFiles(html=True)`
  at `/`).
- The auth token lives in `localStorage` under `TOKEN_KEY` and is attached as a bearer header
  on `/api/*`; the static page is always served (only `/api/*` is gated). Because
  `EventSource` cannot set headers, the token travels as a query parameter on the SSE URL.
- The SSE stream replays from the `after` cursor and de-duplicates already-rendered event
  ids; the browser reconnects automatically (sending `Last-Event-ID`).
- `STREAM_EVENT_TYPES` must list every `EventType` the server can publish and nothing else —
  a missing type is silently dropped, an extra one is dead weight. Pinned by
  `tests/test_stream_event_types.py`.
- Markdown and HTML are sanitised against the `ALLOWED_TAGS` whitelist (`safeHTML`) before
  being inserted into the DOM.

## Side Effects

- Browser DOM mutations; `fetch` to `/api/*`; SSE subscriptions.
- `localStorage` read/write for the auth token.
- In-browser rendering of markdown (`marked`) and diagrams (`mermaid`).

## Verification

- The frontend is contract-tested from the Python side:
  `tests/test_web_ui_contract.py` (UI behaviour asserted against `app.js` / `index.html` /
  `styles.css`), `tests/test_stream_event_types.py` (`STREAM_EVENT_TYPES` ↔ server
  `EventType` parity, and that `app.js` parses as valid JavaScript),
  `tests/test_settings_ui_parity.py`, `tests/test_provider_switch.py` and
  `tests/test_consistency_ui.py` (the `log`-event render: the message shows, a message-less
  line stays silent, the message is escaped, `app.js` parses).
- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).