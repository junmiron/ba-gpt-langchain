# Proposal: Add Prototype Renderer (`add-prototype-renderer`)

## Why
Validated Prototype IR models need a deterministic, offline-safe HTML renderer and QA gate before LLM authoring or stakeholder delivery can run. Rendering from vendored daisyUI 5.8.3 CSS and own CSS-variable layout classes avoids Tailwind CDN/build scripts, guarantees zero external requests from `file://` or `/api/artifacts`, enforces archetypes with named slots, and provides anchored review/export without arbitrary script execution.

## What Changes
- Vendor pinned `daisyui@5.8.3` (MIT) per-component/base/theme CSS and `LICENSE` into `src/ba_agent/prototype_vendor/daisyui/` with a SHA-256 `manifest.json` and `scripts/vendor_daisyui.py` (`--verify`).
- Add `PrototypeConfig(skin="wireframe")` in `src/ba_agent/config.py` and mirror `prototype.skin: wireframe` in `config.yaml` (keeping `prototype` fields added only as consumed).
- Implement pure-Python HTML renderer and archetype/component gallery (`src/ba_agent/prototype_renderer.py`) using `html.escape`, language-keyed UI string table (`lang` parameter, default `"en"`, independent of `add-spanish-support`), all 7 archetypes with named slots, sticky overlay bar and left-aligned timeline polish, closed 7-action inline runtime with `try/catch` `localStorage` and `"Copy feedback"` fallback, `#_overview` Graphviz screen flow, and CSP meta.
- Implement QA Gates 1–7 (`src/ba_agent/prototype_qa.py` + `src/ba_agent/prototype_qa_chromium.mjs`, excluding axe-core in v1) plus FastAPI `/api/artifacts` survival and integrity tests.

## Capabilities

### New Capabilities
- `prototype-rendering`: Deterministic self-contained HTML rendering, vendored `daisyui@5.8.3` integrity checks, archetype slots, language-keyed UI chrome, component/archetype gallery, and offline/Chromium QA gates.

### Modified Capabilities
- None. FastAPI `/api/artifacts` and `deliverable-qa` remain unchanged; integration tests verify compatibility with existing `DELIVERABLE_CSP` and `_sanitize_inline_svg`.

## Impact
- **Code**: `src/ba_agent/{config.py,prototype_renderer.py,prototype_qa.py,prototype_qa_chromium.mjs}`, `src/ba_agent/prototype_vendor/daisyui/*`, `scripts/vendor_daisyui.py`, `config.yaml`, `pyproject.toml`.
- **Tests**: `tests/test_prototype_renderer.py`.
- **Verification**: Offline unit/adversarial tests, Chromium (`headless: "shell"`) QA & screenshots, FastAPI artifact-route CSP/SVG verification; Safari and Firefox interactive controls explicitly documented `unverified`.
