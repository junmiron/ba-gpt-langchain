# Tasks: Add Prototype Renderer (`add-prototype-renderer`)

## 1. Config & Vendored Assets
- [x] 1.1 Add `PrototypeConfig(skin: Literal["wireframe", "plain"] = "wireframe")` to `src/ba_agent/config.py` (`AppConfig.prototype`) and `prototype.skin: wireframe` to `config.yaml` (`config_audit.py`: 82 declared fields, 0 dead, 0 drift).
- [x] 1.2 Implement `scripts/vendor_daisyui.py` supporting copy + `--verify`, vendor 39 pinned `daisyui@5.8.3` (MIT) files + `LICENSE` + `manifest.json` into `src/ba_agent/prototype_vendor/daisyui/`, and add package-data globs in `pyproject.toml`.
- [x] 1.3 Test `verify_vendored_daisyui()`, `scripts/vendor_daisyui.py --verify`, and adversarial CSS tamper detection (`test_vendored_daisyui_manifest_and_tamper_detection` passed).

## 2. Deterministic Renderer & Gallery (`src/ba_agent/prototype_renderer.py`)
- [x] 2.1 Implement `UI_STRINGS` keyed by language code (`en` default + `es` + `en` fallback), `get_ui_strings(lang)`, and `<html lang>` parameterization with zero coupling to `add-spanish-support` (`test_config_skin_and_language_table_fallback` passed).
- [x] 2.2 Implement all 22 Catalog v1 element renderers with `html.escape`, static inline SVG bar chart renderer, `#_overview` Graphviz screen flow (clean fallback if `neato` absent), and config/override `skin` selection (`wireframe` vs `plain`).
- [x] 2.3 Implement all 7 archetypes (`list`, `detail`, `form`, `dashboard`, `wizard`, `auth`, `blank`) with named slots plus `.proto-overlay-bar { position: sticky; top: 0 }` and left-aligned `.timeline-vertical`.
- [x] 2.4 Implement closed 7-action inline runtime, review overlay (`try/catch` `localStorage`, Blob download, `"Copy feedback"` fallback), CSP meta, `"PROTOTYPE — NOT FINAL DESIGN"` banner, and `daisyUI 5.8.3 (MIT)` attribution.
- [x] 2.5 Implement `render_gallery(skin=..., lang=...)` containing `catalog_components` (all 22 element types & variants) plus 7 dedicated archetype screens (`arch_list`..`arch_blank`) (`test_gallery_passes_lint_and_renders_all_22_elements_and_7_archetypes` passed).

## 3. QA Gates 1-7 & Tests (`src/ba_agent/prototype_qa.py`, `src/ba_agent/prototype_qa_chromium.mjs`, `tests/test_prototype_renderer.py`)
- [x] 3.1 Implement `qa_html_structure`, `qa_chromium` (Node helper via `mmdc` Puppeteer `headless: "shell"`, graceful skip when absent), `qa_determinism`, `qa_gallery_stability`, `qa_size_budget`, and `run_prototype_qa` (`a11y_axe` marked `dropped_v1`; `unverified_browsers=["firefox_interactions", "safari"]`).
- [x] 3.2 Write unit & adversarial tests for determinism twice, all 7 archetypes, 22 elements, XSS escaping, `skin="plain"` + `config.prototype.skin`, `lang` / `UI_STRINGS` fallback, Gate 1 rejections, and Gate 7 size warn/fail budgets (`test_prototype_renderer.py`: 13 passed).
- [x] 3.3 Write real Headless Chromium (`HeadlessChrome/156.0.8078.47`) QA tests on the 3 golden prototypes + gallery + FastAPI `/api/artifacts/{session_id}/prototype.html` `DELIVERABLE_CSP` & `_sanitize_inline_svg` survival (`13 passed, 0 skipped`).

## 4. Visual Review, Tier 2 & GATE G3
- [x] 4.1 Capture G3 screenshots of the 3 golden prototypes + `#_overview` + gallery (`catalog_components` + all 7 archetypes) into `.scratch/changes/add-prototype-renderer/screenshots/` and verify visually via `read_file` (moved sticky overlay bar to `top: 0` below banner so tall full-page screenshots have zero overlap; inline `State:` select; transitionless sidebar menu).
- [x] 4.2 Empty `.scratch/tmp/`, run Tier 2 in `prototype-wt` (`ruff check`, `ruff format --check` 210 files, `mypy src` 53 files, `config_audit.py` 82 fields / 0 dead / 0 drift, `check_workspace.py`, `openspec validate --all --strict` 12/12 -> exit 0; full offline `pytest -q` -> `1211 passed, 1 skipped [AutoGen sibling dir absent beside worktree], 1 deselected`, exit 0).
- [x] 4.3 Record `LOW` entry in `docs/e2e_pending.md`, commit cleanly on `add-prototype-renderer`, and STOP at GATE G3.
