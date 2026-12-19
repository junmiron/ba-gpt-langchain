# prototype-rendering Specification

## Purpose

Defines the deterministic pure-Python HTML prototype renderer using pinned, MIT-licensed vendored daisyUI 5.8.3 assets, offline interactive review runtime, screen-flow overview integration, archetype gallery, and QA gates 1–7.

## Requirements

### Requirement: Vendored daisyUI 5.8.3 assets are pinned, MIT-licensed, and hash-verified
The system SHALL bundle pinned `daisyui@5.8.3` base, theme (`wireframe` and `light`), and Catalog v1 component CSS files alongside its MIT `LICENSE` and a SHA-256 `manifest.json`, and SHALL detect any missing or modified vendored file via `verify_vendored_daisyui` and `scripts/vendor_daisyui.py --verify`.

#### Scenario: Vendored daisyUI manifest passes verification cleanly
- **WHEN** `verify_vendored_daisyui()` or `scripts/vendor_daisyui.py --verify` runs against the shipped assets
- **THEN** all listed CSS and `LICENSE` files match their recorded SHA-256 digests and version `5.8.3` (`MIT`)

#### Scenario: Tampered vendored CSS fails verification
- **WHEN** any vendored CSS file's SHA-256 digest differs from `manifest.json`
- **THEN** `verify_vendored_daisyui()` returns `ok=False` naming the mismatched file

### Requirement: Deterministic pure-Python renderer escapes strings and implements all 7 archetypes
The system SHALL render any valid `Prototype` IR via pure-Python string building with `html.escape` into a self-contained HTML document implementing all 22 Catalog v1 element types and all 7 archetypes (`list`, `detail`, `form`, `dashboard`, `wizard`, `auth`, `blank`) with named slots, using only used daisyUI CSS plus own `.proto-*` surface/layout CSS.

#### Scenario: Rendered output is deterministic and byte-identical across repeated calls
- **WHEN** `render_prototype` renders the same `Prototype` twice with identical configuration
- **THEN** both runs produce byte-identical HTML and matching SHA-256 hashes

#### Scenario: All 7 archetypes and 22 element types render cleanly with escaped text
- **WHEN** the renderer renders golden prototypes and `render_gallery()` containing XSS payloads in labels
- **THEN** every archetype uses its named-slot layout, all 22 element types render, and `<script>` payloads appear escaped with zero executable tags

#### Scenario: Sticky overlay bar, left-aligned timeline, and wrapping stats prevent visual collisions
- **WHEN** the rendered prototype applies shipped `.proto-*` CSS
- **THEN** `.proto-overlay-bar` uses `position: sticky; top: 0` so content stays unobscured, `.timeline-vertical` aligns items cleanly left, and `.stats` uses `grid-auto-flow: row; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr))` so 4+ KPIs wrap cleanly without squeezing words

#### Scenario: Chromium geometry QA detects horizontal overflow and mid-word line wrapping
- **WHEN** `qa_chromium` visits active screens in `1280x900` Chromium
- **THEN** it checks for document/container horizontal overflow, words wider than their container, and tokens wrapped mid-word across multiple visual lines, failing `chromium_runtime` on any violation

#### Scenario: Config skin selection controls theme choice without dead knobs
- **WHEN** `PrototypeConfig.skin` is `"wireframe"` or `"plain"` (or overridden via `skin=`)
- **THEN** `"wireframe"` embeds `theme/wireframe.css` (`data-theme="wireframe"`), `"plain"` embeds `theme/light.css` (`data-theme="light"`), and `config_audit.py` reports 0 dead fields

### Requirement: Self-contained runtime, feedback overlay, language table, and Graphviz overview operate offline
The system SHALL embed a closed 7-action inline script (no `eval`), a language-keyed UI string table with `<html lang>` support (default `"en"`), `try/catch` `localStorage` persistence plus `"Copy feedback"` and Blob export fallbacks, a CSP meta tag blocking network loads, a `"PROTOTYPE — NOT FINAL DESIGN"` banner, and an `#_overview` Graphviz screen flow when available.

#### Scenario: Language parameter switches `<html lang>` and UI chrome strings cleanly
- **WHEN** `render_prototype` is invoked with `lang="es"` or an unknown locale
- **THEN** `<html lang>` reflects the normalized tag and UI chrome comes from `UI_STRINGS` with clean fallback to `"en"`

#### Scenario: Prototype survives FastAPI deliverable CSP and inline SVG sanitization
- **WHEN** rendered `prototype.html` is served through `/api/artifacts/{session_id}/prototype.html`
- **THEN** `DELIVERABLE_CSP` triggers 0 console or security-policy errors in headless Chromium and `_sanitize_inline_svg` preserves Graphviz `#_overview` and chart SVG text nodes

### Requirement: Gallery showcase and QA gates 1-7 verify structure, runtime, determinism, and size
The system SHALL provide a gallery generator displaying every Catalog v1 element and all 7 archetypes, and SHALL enforce QA Gates 1-7 (excluding `axe-core` in v1) with graceful Chromium skip reporting and explicit `unverified` browser disclosures for Firefox interactions and Safari.

#### Scenario: Gallery includes all 22 Catalog v1 types and all 7 archetype screens
- **WHEN** `render_gallery()` generates the visual regression gallery
- **THEN** the gallery IR passes `lint_prototype` and contains one catalog screen plus 7 dedicated archetype screens (`arch_list` through `arch_blank`)

#### Scenario: Headless Chromium QA verifies file:// load, navigation, zero external requests, and gallery PNG stability
- **WHEN** Chromium via `mmdc` Puppeteer is present and `run_prototype_qa` runs with `headless: "shell"`
- **THEN** prototypes load from `file://` with 0 external HTTP(S) requests, 0 console/page errors, valid `goto` targets, working Comment/localStorage/export controls, byte-identical consecutive gallery PNGs, recorded Chrome version, and sizes under 1 MB

#### Scenario: Gate 1 and Gate 7 reject active content, duplicate IDs, missing CSP, and oversized HTML
- **WHEN** `qa_html_structure` or `qa_size_budget` evaluates HTML containing `<script src>`, `https://`, `javascript:`, `eval(`, duplicate IDs, missing CSP meta, or >3 MB size
- **THEN** the gates fail with explicit violation codes while reporting Firefox interactions and Safari as `unverified`

### Requirement: Concept prototypes render distinct exploratory banners and brief-claim labels
When rendering a `Prototype` with `source_kind="idea_brief"`, the renderer SHALL overlay `CONCEPT_UI_STRINGS` (`"en"` or draft `"es"`) to display exploratory concept banners, brief-claim panel labels, concept-appropriate error text, and brief-claim coverage summaries, while keeping `"spec"` HTML and `boot_json` byte-identical to prior rendering.

#### Scenario: English and Spanish concept prototypes display exploratory concept chrome
- **WHEN** `render_prototype` renders an `"idea_brief"` prototype with `lang="en"` or `lang="es"`
- **THEN** the banner starts with `"CONCEPT PROTOTYPE (FROM IDEA BRIEF) — EXPLORATORY, NOT FINAL REQUIREMENTS"` (or the Spanish equivalent) followed by the prototype title, the reference panel labels brief claims instead of spec rows, `#proto-coverage-note` references brief claims and `concept_prototype_coverage.json`, and error-state copy refers to the requirements interview rather than specification acceptance rules

#### Scenario: Spec prototypes remain byte-identical after concept-mode changes
- **WHEN** `render_prototype` renders an existing `source_kind="spec"` prototype
- **THEN** the emitted HTML bytes and SHA-256 digest match the pre-change output exactly, with no `concept_*` keys or `"source_kind"` key injected into `boot_json`
