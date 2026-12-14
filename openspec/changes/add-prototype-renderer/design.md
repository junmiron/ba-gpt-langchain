# Design: Prototype Renderer (`add-prototype-renderer`)

## Context
With `Prototype` IR, linting, coverage, and `plan_to_flow_ir` validated in `add-prototype-ir`, Q3 introduces the deterministic pure-Python renderer, vendored `daisyui@5.8.3` CSS assets, interactive review/feedback runtime, archetype+component gallery, and offline QA Gates 1–7.

## Goals / Non-Goals
- **Goals**:
  - Render valid `Prototype` IRs deterministically using `html.escape` and pure-Python string assembly (no Jinja2, no Node runtime dependency in product code).
  - Vendor only the required `daisyui@5.8.3` (MIT) base, theme (`wireframe`, `light`), and ~30 shell+Catalog v1 component CSS files, SHA-256 verified against `manifest.json`.
  - Support all 7 archetypes with named slots (`list`, `detail`, `form`, `dashboard`, `wizard`, `auth`, `blank`) and all 22 Catalog v1 element types.
  - Keep UI overlay/runtime strings in `UI_STRINGS` keyed by `lang` (default `"en"`), avoiding any coupling to `add-spanish-support`.
  - Fix PS1 visual polish issues (`.proto-overlay-bar` sticky positioning; left-aligned `.timeline-vertical`).
  - Provide QA Gates 1–7 (with Gate 4 `axe-core` dropped in v1 per G0 #5) using dynamic Puppeteer resolution from `mmdc` (`headless: "shell"`), computed `overflow-x` scrollable-wrapper geometry QA, skipping cleanly when absent and never overclaiming coverage (`firefox_interactions` and `safari` marked `unverified`).
  - Render an always-visible coverage summary (`#proto-coverage-note`: `"Shows X of Y requirements; Z are not shown because they are not interface behaviour"`, appending partial warning when `gap_count > 0`) plus `#proto-non-ui-details` in `#proto-req-box`, and render customer-readable `"+N more screens"` / `#proto-overview-collapsed` clickable links on `#scr-_overview` when `flow_ledger` collapses screens.
- **Non-Goals**:
  - No LLM authoring loop (`add-prototype-authoring`) or feedback ingestion CLI (`add-prototype-feedback`).
  - No `prototype.enabled`, `max_screens`, `max_fix_rounds`, or `review` config knobs yet (to keep `config_audit.py` free of dead config fields).

## Decisions
1. **CSS Layering without Tailwind CDN**: Inline only `base/*.css`, selected theme (`wireframe` or `light`), `SHELL_COMPONENTS`, and components actually referenced by elements in the prototype, followed by `OWN_LAYOUT_CSS` defining `.proto-surface-*`, `.proto-grid-*`, `.proto-auth-wrap`, sticky `.proto-overlay-bar`, and left-aligned `.timeline-vertical` using daisyUI CSS custom properties (`--color-base-*`).
2. **UI Chrome Localization Table (`UI_STRINGS`)**: Keep a compact dictionary keyed by language code inside `prototype_renderer.py`, setting `<html lang="...">` and injecting the resolved strings into the `#proto-meta` JSON island so both server-rendered HTML and the inline JS runtime honor `lang` without depending on `add-spanish-support`.
3. **Closed Action Runtime**: The inline `<script>` parses `#proto-meta` JSON (`</script>`-safe `\u003c` escaping), handles the 7 closed action kinds (`goto`, `open_modal`, `close_modal`, `show_state`, `toggle`, `set_value`, `toast`), wraps `localStorage` in `try/catch`, and exposes both Blob download and a visible `"Copy feedback"` button/textarea fallback.
4. **Puppeteer Discovery**: `prototype_qa_chromium.mjs` resolves Puppeteer via `npm root -g` (`@mermaid-js/mermaid-cli/node_modules/puppeteer`) at runtime and launches `headless: "shell"`. When Node or Puppeteer is absent, `qa_chromium` returns `skipped=True` cleanly.

## Risks / Trade-offs
- **CSP compatibility with `/api/artifacts`**: App-served HTML enforces `DELIVERABLE_CSP` and `_sanitize_inline_svg`. Verified via FastAPI `TestClient` + headless Chromium integration tests.
- **Unverified browsers**: Firefox interactive controls (comment mode, `localStorage`, export) and Safari CSS/JS rendering remain `unverified` and are explicitly recorded in deliverable metadata and QA reports.
- **Spanish UI chrome (`UI_STRINGS["es"]`)**: Built-in `"es"` prototype overlay/runtime strings are draft translations that require native-speaker review and must be reconciled with `add-spanish-support`'s localization (`i18n.py`) when that change merges.
