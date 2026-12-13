# ba_agent.web

## Overview

The single-page frontend for the FastAPI web UI — vanilla JavaScript with no build step,
served as package data. Commands go to the backend over REST; everything the agent produces
arrives over SSE. The timeline is rebuilt from stored events when a session is opened, then
kept live by the event stream (token/reasoning frames are live-only). The server mounts this
directory at `/` with `StaticFiles(html=True)`. The interface chrome is bilingual
(English / Spanish): static labels resolve from `app.js`'s `I18N` tables against a
browser-stored UI-language preference, while each session keeps the language it was created
with.

Assets: `index.html` (page shell), `styles.css` (styling), `app.js` (client logic), and
`vendor/` (third-party minified libraries — `marked.min.js`, `mermaid.min.js` — outside this
contract).

## Interface

### index.html

The page shell: panels, forms and composer controls. Includes `/styles.css`, then (all
`defer`) `/vendor/marked.min.js`, `/vendor/mermaid.min.js` and `/app.js`. The static English
text doubles as the default content; translatable labels carry `data-i18n` keys resolved by
`app.js`'s `t()`. The topbar carries a `#lang-toggle` group (buttons tagged
`data-ui-lang="en"` / `data-ui-lang="es"`); the new-session dialog carries a `#new-language`
select (English / Español) whose value is posted as the session's `language` at creation
(defaults to the active UI language, overridable before submitting).

### styles.css

Layout and component styling (timeline cards, suggestion chips, approval/busy states), plus
the language toggle (`.lang-toggle`, `.lang-btn`) and the per-session language badge
(`.lang-badge`).

### app.js

Client logic, grouped by responsibility:

- **State** — `S`: the session id and snapshot, loaded models and overrides, the SSE cursor
  (`lastEventId`), the set of already-rendered event ids, and the open stream map.
- **API and auth** — `api(path, options)`: the `fetch` wrapper (JSON body, bearer token,
  prompt-and-retry on `401`); `authToken()`; `TOKEN_KEY`.
- **i18n (UI language)** — `UI_LANG_KEY`, `I18N` (the `en`/`es` label tables), `uiLang()`,
  `setUiLang(lang)`, `t(key, params)` (`{param}` interpolation; unknown keys fall back to
  English, then to the key itself), `phaseLabel(id)`, `settingLabel(key)` with
  `SETTING_LABELS_ES` (the Spanish mirror of `SETTING_LABELS`), and `applyUiLanguage()`,
  which re-renders the live chrome (`data-i18n` labels, toggle state, the `#new-language`
  default, settings grid, session header, session list) without touching any session's
  language.
- **Streaming** — `connectStream(sessionId)`, `disconnectStream()`, `handleEvent(event)`;
  `STREAM_EVENT_TYPES` is the SSE listener list. `handleEvent` renders `log` events carrying a
  `message` as a muted engine line tagged with the payload `event` discriminator (the
  consistency signal family rides `log`; message-less lines stay unrendered). Fan-out drop
  warnings (`payload.source === "fanout"`) render through `t("warning.fanout_dropped")` —
  the events stay stateless and the UI owns their text.
- **Rendering** — `renderStepper`, `renderHeader`, `renderQuestionCard`, `renderApprovalCard`,
  `renderFinalGateCard`, `renderSpec`, `renderLedger`, `renderArtifacts`, `renderDiagrams`,
  `renderMetaFromStats`, `renderSettingsGrid`, `buildRoleGrid`; HTML sanitised through
  `escapeHtml`, `safeHTML` and the `ALLOWED_TAGS` whitelist.
- **Loaders** — `loadSessions` (session rows carry an ES/EN `lang-badge` from the row's
  `language`), `loadModels`, `loadSettings`, `loadHealth`, `refreshSnapshot`,
  `refreshArtifacts`.
- **Actions** — `submitAnswer`, `approve`, `sendChat`, `renameSession`, `openSession`,
  `saveProvider`, `saveModels`, `saveRoleOverrides`, `openLedgerEditor`.
- **Bootstrap** — `wire()` (event wiring, including the `[data-ui-lang]` toggle buttons, the
  new-session `language` field, and `beforeunload` → `disconnectStream`) and `init()`, which
  runs on `DOMContentLoaded`, calls `applyUiLanguage()` after `wire()`, then loads models,
  health and sessions.
- **Constants** — `PHASES` (the 10 workflow phases, intake → done), `ROLE_LABELS`,
  `SESSION_PAGE` (20), `EVENT_PAGE_SIZE` (500), `SETTING_LABELS`, `UI_LANG_KEY`
  (`"ba-agent-ui-lang"`), `I18N`, `SETTING_LABELS_ES`.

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
- The UI language is a browser preference, not a session property: it lives in `localStorage`
  under `UI_LANG_KEY = "ba-agent-ui-lang"` and `applyUiLanguage()` never mutates
  `S.snapshot.language` — a session keeps the language it was created with (the modal's
  `#new-language` defaults to the UI language but the user may override it before submitting).
  Pinned by `tests/test_spanish_support.py`.
- English stays byte-identical to the pre-change strings: every `t()` call site the change
  replaced renders the same English text, and the C10-preserved anchors (approval-card string,
  raw sessions `fetch`, `SETTING_LABELS`) are untouched. Pinned by
  `tests/test_spanish_support.py`'s offline Node check.
- `I18N.en` and `I18N.es` hold the same keys 1:1, `SETTING_LABELS_ES` mirrors
  `SETTING_LABELS` 1:1 (and the server settings allow-list), every `data-i18n` key in
  `index.html` exists in both tables, and the English phase labels mirror `PHASES`.
- `t()` degrades safely: unknown key → English table → the raw key; `uiLang()` / `setUiLang()`
  treat `localStorage` as best-effort (storage can throw in private modes — the UI then simply
  stays English).

## Side Effects

- Browser DOM mutations; `fetch` to `/api/*`; SSE subscriptions.
- `localStorage` read/write for the auth token (`TOKEN_KEY`) and for the UI language
  preference (`UI_LANG_KEY`); switching the UI language also sets
  `document.documentElement.lang` and refetches the session list (`applyUiLanguage` →
  `loadSessions`).
- In-browser rendering of markdown (`marked`) and diagrams (`mermaid`).

## Verification

- The frontend is contract-tested from the Python side:
  `tests/test_web_ui_contract.py` (UI behaviour asserted against `app.js` / `index.html` /
  `styles.css`), `tests/test_stream_event_types.py` (`STREAM_EVENT_TYPES` ↔ server
  `EventType` parity, and that `app.js` parses as valid JavaScript),
  `tests/test_settings_ui_parity.py`, `tests/test_provider_switch.py` and
  `tests/test_consistency_ui.py` (the `log`-event render: the message shows, a message-less
  line stays silent, the message is escaped, `app.js` parses).
- `tests/test_spanish_support.py` (`test_web_ui_i18n_offline_node_check`, skipped without
  Node.js): `I18N` en/es key parity, `data-i18n` coverage in `index.html`,
  `SETTING_LABELS_ES` parity, English byte-identity at every replaced dynamic site,
  `applyUiLanguage` behaviour (chrome follows the UI language; sessions never do), and the
  C10-preserved anchors.
- Full offline suite: `uv run pytest` (`pyproject.toml` `addopts` carries `-m 'not live'`).