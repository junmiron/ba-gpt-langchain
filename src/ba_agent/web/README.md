# ba_agent.web

## Overview
Frontend assets for the FastAPI web UI: `index.html`, `styles.css`, and `app.js` (vanilla JS, no build step). Communicates with the backend via REST and SSE. `vendor/` holds third-party minified libraries (`marked.min.js`, `mermaid.min.js`) and is not documented here.

## Interface
Files:
- `index.html`: page shell, panels, forms, and script/style includes.
- `styles.css`: layout and component styling.
- `app.js`: client state (`S`), DOM helpers (`$`, `$$`), API helper (`api`), rendering functions (`renderStepper`, `renderHeader`, `renderQuestionCard`, `renderApprovalCard`, `renderSpec`, `renderLedger`, `renderArtifacts`, `renderDiagrams`, `renderMetaFromStats`, `renderSettingsGrid`, `buildRoleGrid`, `renderFinalGateCard`), event handling (`connectStream`, `handleEvent`), data loaders (`loadSessions`, `loadModels`, `loadSettings`, `loadHealth`, `refreshSnapshot`, `refreshArtifacts`), actions (`submitAnswer`, `approve`, `sendChat`, `renameSession`, `openSession`, `saveProvider`, `saveModels`, `saveRoleOverrides`, `openLedgerEditor`), and bootstrap (`wire`, `init`).
Key helpers: `authToken`, `toast`, `escapeHtml`, `safeHTML`, `fmtTime`, `bytes`, `card`, `scheduleRefresh`, `traceLine`, `startActivityIndicator`, `stopActivityIndicator`, `disconnectStream`, `appendToken`, `finalizeStream`.
- Additional helpers/constants: `ALLOWED_TAGS`, `EVENT_PAGE_SIZE`, `PHASES`, `ROLE_LABELS`, `SESSION_PAGE`, `SETTING_LABELS`, `STREAM_EVENT_TYPES`, `TOKEN_KEY`, `activityPhase`, `activityStartedAt`, `activityTimer`, `closeStreams`, `fillEmbeddingSelect`, `fillModelSelect`, `mermaidSeq`, `modelLabel`, `pushCard`, `refreshTimer`, `renderProviderSelect`, `runFacts`, `scheduleSessionListRefresh`, `sessionListTimer`, `timelineIsNearBottom`.

## Invariants
- No build/bundler step; assets served as package data.
- Auth token stored in `localStorage` (`TOKEN_KEY`); attached as bearer when present.
- SSE stream auto-reconnects and replays via `after` cursor.

## Side Effects
- Browser DOM mutations, `fetch` to backend, SSE subscriptions.
- `localStorage` read/write for auth token.
- Mermaid rendering in-browser for diagrams.

## Verification
- Run: `uv run pytest` (`pyproject.toml`: `addopts` carries `-m 'not live'`; `testpaths = ["tests"]`)
