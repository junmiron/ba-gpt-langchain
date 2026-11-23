# Phase 1d assessment (v2) — UX and code quality

Read 2026-11-12 on commit `604fbfd`, working tree `D:\Code\Ba_gpt\Ba_langchain`. Read-only: no source file was changed by this audit; the only file written is this one.
Scope: the static UI (`src/ba_agent/web/`), its server wiring (`src/ba_agent/server/app.py`), the CLI entry (`src/ba_agent/cli.py`), README, and the test suite as the coverage map. RAG internals and MCP stay on `t_c980a4ae`.
Labels: **fact** (read in code or observed in a command I ran), **assumption** (inferred, with the check that would confirm it), **recommendation**. Severity: Critical / Major / Minor.

Commands actually run in this session, with the output I read:

| Command | Result |
|---|---|
| `uv run ruff check src tests scripts` | `All checks passed!` |
| `uv run ruff format --check src tests scripts` | `105 files already formatted` |
| `uv run mypy src` | exit 1 — `ModuleNotFoundError: No module named '6ec57f84c680d3a3778b__mypyc'` |
| `PYTHONPATH= uv run pytest --collect-only -q` | `590/591 tests collected (1 deselected) in 0.60s` |
| `grep -rcE "^(async )?def test_" tests/*.py` (summed) | 538 test functions → 590 collected cases (parametrisation accounts for the gap) |
| `grep -rn "except Exception" src/ba_agent --include="*.py" \| wc -l` | 46 |
| `grep -l "ba_agent.<module>" tests/*.py` per module | reachability table in §7.3 |
| `grep -c "focus-visible" src/ba_agent/web/styles.css` | 1 |
| `grep -n "panel" src/ba_agent/web/app.js` | 2 hits, both prose (app.js:326, app.js:642) |
| `git ls-files \| grep -c "^scratch_e2e/"` and `^vendor/` | 0 each — scratch and vendored binaries are not tracked |

No browser was launched. UI behaviour in §6 is derived from the CSS/JS source plus the server routes, not from an observed render; where that matters it is marked.

---

## 6. UX

### 6.1 What a new user sees before the first question

**Fact — the landing state is a single three-pane shell with a prose welcome.** `index.html:14-120` is the whole app: sidebar (brand, `＋ New interview` at `index.html:26`, session list, knowledge-base form, health dot at `index.html:45`), main column (topbar with model select, `⋯`, Settings, Resume, Stop at `index.html:56-65`; a `#stepper` nav at `index.html:68`; a `#timeline` at `index.html:70-82`), and a right panel with five tabs — Spec, Diagram, Ledger, Files, Trace (`index.html:105-110`).

The welcome block names the three things that matter before the first click (`index.html:71-81`): deterministic control flow, resumability, local-first models. It ends with "Press **New interview** to start." That is the entire onboarding.

**Fact — the first-run dialog is well designed.** `index.html:123-151` asks for a brief with a concrete worked example ("We need a portal for insurance brokers to submit and track claims… around 300 brokers, peak in winter, must integrate with the existing policy system (REST) and respect GDPR"), an optional title, a model select, reference URLs, and a transcript field with a file attach button. The transcript field explains what it does before the user uses it (`index.html:136-145`), and the attach path guards the 200 KB server limit with an actionable message: `"That transcript is larger than 200 KB — paste the relevant part instead."` (`app.js:1204-1207`).

**Fact — the interview itself is the strongest part of the UX.** Each question card shows subject · purpose · question text · rationale, plus optional suggestion chips that append to the answer box (`app.js:295-317`), and the input is auto-focused (`app.js:317`). Approval is a distinct card with two buttons, "Approve & draft the FSD" and "Request changes…", the latter opening a notes dialog (`app.js:319-333`, `index.html:197-208`). A running phase gets a live elapsed-time indicator announced to assistive tech (`index.html:85`, `app.js:248-270`). Scroll history is protected: cards are appended without yanking the timeline (`timelineIsNearBottom`, `app.js:161-173`). Ledger edits are explicit and their blast radius is stated in the dialog ("Editing the ledger clears the drafted spec so it is regenerated from the corrected entries", `index.html:222`).

Findings below.

### F-F1 — Major — fact (code) / assumption (rendered effect): below 1180 px the deliverable panel is unreachable

`styles.css:257-260`:

```css
@media (max-width: 1180px) {
  #app.layout { grid-template-columns: 220px minmax(360px, 1fr); }
  .panel { position: fixed; … transform: translateX(100%); transition: .2s }
  .panel.open { transform: none }
}
```

The `.panel.open` rule has no producer. `grep -n "panel" src/ba_agent/web/app.js` returns only two prose strings (`app.js:326`, `app.js:642`); `index.html:104` is `<section class="panel">` with no toggle button, and there is no tab button outside it. So at any window width ≤ 1180 px, the Spec, Diagram, Ledger, Files and Trace panes — where the FSD and the downloads live — are translated off-screen with no way to bring them back.

*Assumption:* that the panel is actually invisible at, say, 1152 px. Confirm by opening the page in a browser at 1150 px and clicking the tabs, or with a Playwright viewport test.
*Recommendation:* add a `Panel` toggle in the topbar that flips `panel.classList.toggle('open')`, wired to a keyboard shortcut, and keep it as a third column down to ~1000 px. This is Critical for users on 1024-1180 px screens, which is a common laptop range.

### F-F2 — Major — fact: there is no layout for anything narrower than a desktop

`styles.css:30-33` sets `grid-template-columns: 260px minmax(420px, 1fr) minmax(380px, 46%)` with `height: 100vh; overflow: hidden`. Minimum content width is ~1060 px. `grep -n "@media" src/ba_agent/web/styles.css` returns exactly two hits: `163` (reduced motion) and `257`. No breakpoint exists below 1180 px, so a phone or a narrow side-by-side window gets horizontal clipping of a grid whose overflow is hidden.

*Recommendation:* a second breakpoint at ~700 px that stacks sidebar/main/panel as tabs. If mobile is not a target, say so in the README ("desktop only, ≥ 1200 px") instead of shipping a broken layout.

### F-F3 — Major — fact: keyboard focus is visible on exactly one control

`grep -c "focus-visible" src/ba_agent/web/styles.css` → 1, at line 172 (`.chip:focus-visible`). The tab buttons (`styles.css:183-185`), `.btn`, `.icon-btn` (`styles.css:264-266`), and the shared `select, input[type=text], textarea` rule (`styles.css:90`) carry no focus style. `index.html:70` gives the timeline `tabindex="0"` and `aria-label`, but focusing it produces no visible change. `test_web_ui_contract.py:7-11` asserts the chip rule exists and nothing else.

*Recommendation:* one `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }` applied to `button, select, input, textarea, a`, and add it to the UI contract test.

### F-F4 — Major — fact + recommendation: 24 budget knobs, zero explanation

`SETTING_LABELS` (`app.js:1003-1027`) defines 24 entries: `max_questions_per_subject`, `min_subjects`, `max_subjects`, `max_gap_rounds`, `max_gap_questions_per_round`, `max_summary_rejections`, `max_total_questions`, `max_transcript_chunks`, `transcript_chunk_chars`, `max_review_rounds`, `min_functional_requirements`, `require_acceptance_criteria`, `max_revision_rounds`, `max_diagrams`, `local_renderer`, `docs_dir`, `chunk_size`, `chunk_overlap`, `heading_aware`, `top_k`, `min_score`, `subject_coverage_threshold`, `render_timeout_seconds`, `emit_png`.

`renderSettingsGrid` (`app.js:1071-1089`) renders each as a bare `<input type="number">` or `<input type="text">` under a section heading: no units, no valid range, no description of what changing it does, no indication of what the default is. The only prose in the dialog is one sentence (`index.html:169`). `subject_coverage_threshold` is the worst offender — it decides which subjects are skipped (`README:104-106`), and a business analyst has no way to predict the effect of moving it.

*Recommendation:* put the range and the consequence in a `title` attribute or a `<small>` under each field, add `min`/`max` on the number inputs so a bad value is caught before the PATCH, and hide advanced fields behind "Advanced". A BA should be able to answer "how long will this take and how thorough will it be?" from that screen.

### F-F5 — Minor — fact + recommendation: "Skip" and "Not applicable" are different records with no definition

The two buttons (`index.html:92-93`) POST different fields (`app.js:864-869`: `skipped`, `not_applicable`), and the runtime stores both separately (`runtime.py:394-412`, `runtime.py:347-348`). Nothing in the UI says what the difference means or which one a stakeholder should press when they genuinely do not know the answer. Coverage and gap-round budgets are computed from these records, so picking the wrong one changes what the agent asks next.

*Recommendation:* one line of help text under the answer box, e.g. "Skip = you don't know yet; Not applicable = this subject doesn't apply to us."

### F-F6 — Minor — fact + recommendation: the PDF engine is surfaced only after a run has finished

`GET /api/health` returns the renderer the machine will use (`app.py:225-228`: `pdf.engine`, `pdf.typst_binary`). `grep -niE "pdf|engine|typst" src/ba_agent/web/app.js` finds no use of that health field — `pdf_engine` is rendered only inside the Files-tab facts block (`app.js:419-420`), i.e. after deliverables exist. Typst needs a binary that must be fetched (`README:65-69`, `scripts/fetch_typst.py`), so a user who never runs it silently gets the ReportLab fallback and learns about it at export time.

*Recommendation:* show "PDF: Typst ✓" or "PDF: ReportLab fallback — run `python scripts/fetch_typst.py`" in the sidebar footer next to the health dot (`index.html:44-46`), where it is visible before the first interview.

### F-F7 — Minor — fact + recommendation: token onboarding is a raw browser prompt

`app.js:64-80`: on a 401 the UI calls `window.prompt("API token (server.auth_token):", "")` and retries; the token is cached in `localStorage` (`app.js:56-58`). For SSE it travels as a query parameter (`app.js:492`, documented at `README:172`) because `EventSource` cannot set headers, which puts it in access logs. The middleware itself is sound and explicit (`app.py:166-192`).

*Recommendation:* replace the `prompt` with a small labelled sign-in card in the timeline that explains where the token comes from; the query-param transport is a tradeoff to note for the security pass, not something to fix in the UI.

### F-F8 — Minor — fact: a working shortcut nobody can discover

`app.js:1230-1234` submits the answer on Ctrl/⌘+Enter. The textarea placeholder (`index.html:89`) says only "Answer the question above…", and plain Enter inserts a newline. Every other submit path in the app is a visible button.

*Recommendation:* append " (Ctrl+Enter to send)" to the placeholder — one character-level change, zero risk.

### F-F9 — Minor — fact: 2.7 MB of Mermaid is loaded before a diagram exists

`index.html:10` loads `vendor/mermaid.min.js` with `defer` on every page open. The file is 2,748,992 bytes (`find src -type f -not -name "*.py"` listing). It is needed only on the Diagram tab, which is empty until the diagram phase runs (`app.js:453`: "No diagram yet.").

*Recommendation:* load Mermaid on first Diagram-tab open. On a machine also serving a 30B model from VRAM, a 2.7 MB parse at page load is not free.

### F-F10 — Minor — fact: reduced-motion and live-region coverage is partial

`styles.css:163` handles `prefers-reduced-motion` for the activity indicator only. The panel drawer transition (`styles.css:259`) and any other animation are unaffected. The live regions present are the activity indicator (`index.html:85`, `aria-live="polite"`) and the toast (`index.html:230`, no `aria-live`).

*Recommendation:* add `aria-live="polite"` to `#toast` and wrap the drawer transition in the reduced-motion block.

---

## 7. Code quality

### 7.1 What the quality gates actually enforce

**Fact — lint is real and clean.** `uv run ruff check src tests scripts` → `All checks passed!`; `uv run ruff format --check src tests scripts` → `105 files already formatted`. `pyproject.toml:69-72` selects `E4, E7, E9, F, I, UP, B, SIM, C4, RUF, BLE` and deliberately keeps `BLE001` selected so the `# noqa: BLE001` markers stay meaningful — that is a good convention, not a loophole.

**Fact — the type-check gate does not run on this machine.** `uv run mypy src` exits 1 with `ModuleNotFoundError: No module named '6ec57f84c680d3a3778b__mypyc'` (the compiled mypy entry point in `.venv\Scripts\mypy.exe` is broken). README:183 advertises `uv run mypy src   # 39 source files, strict`. Two problems: the command is not runnable here, and `pyproject.toml:74-78` sets no `strict` flag — it has `warn_unused_ignores`, `check_untyped_defs` and `ignore_missing_imports`. `ignore_missing_imports = true` plus no `strict` means untyped third-party calls are unchecked, which is not "strict". CI does run it (`ci.yml:42`, ubuntu), so the claim is partly honest, but a new contributor following the README on Windows gets a crash and no type checking.
*Recommendation:* reinstall mypy without the mypyc build (or run `uv run python -m mypy src`), and either set `strict = true` or change the README wording.

**Fact — coverage is never measured.** `pyproject.toml:80-83` declares `pytest-cov>=7.1.0` in the dev dependency group; `ci.yml` has no coverage step and there is no `.coveragerc`. So "590 tests" is a count, not a coverage signal, and nobody can say which lines of `workflow.py` or `models.py` the suite never touches.
*Recommendation:* add one CI step `pytest -q --cov=ba_agent --cov-report=term-missing`, no threshold, run it for a month, then set a gate. Until then the reachability table in F-G7 is a proxy, not a measurement.

### F-G1 — Major — fact: `ModelGateway.structured` is a 287-line method on the hottest path

`models.py:412` (`async def structured(`) runs to `models.py:699` (`async def stream_text(`), so 287 lines containing the ladder (`json_schema → function_calling → prompt + repair`), retries, transport-error triage and the fallback construction. Every structured step of every role goes through it (`README:93-95`). `_ladder` (`models.py:364`), `_is_transport_error` (`models.py:391`) and `_is_timeout_error` (`models.py:403`) are already extracted, which shows the intent; the body was not split.
*Recommendation:* extract `_attempt_rung(rung, messages, schema)` and `_repair(text, schema)` so each rung is independently testable. `test_model_gateway.py` (19 functions, 59 asserts) currently has to drive the whole method to exercise one rung.

### F-G2 — Major — fact: `workflow.py` is a 1,253-line module with a 123-line entry method

`workflow.py:76` `async def advance` spans 123 lines to the next definition; `_step_clarify` 93, `_step_plan` 89, `_step_draft` 63 (awk def-gap over `workflow.py`). Module sizes in `src/ba_agent`: `workflow.py` 1253, `schemas.py` 884, `models.py` 852, `typst.py` 792, `server/app.py` 777, `runtime.py` 759, `knowledge.py` 743, `store.py` 662. `app.py` alone defines 24 routes (`grep -nE "^\s*@(app|router)\.(get|post|delete|put)" src/ba_agent/server/app.py`).
*Assumption:* that this is a redesign liability rather than merely large. Part 1a already traced the phase dict (`workflow.py:76-88`), so the fix is cheap: one handler per phase file, same signatures. `git log --name-only -40` shows `workflow.py`, `runtime.py`, `knowledge.py` and `app.py` each touched 4 times in the last 40 commits — the four most-changed files are the four largest.

### F-G3 — Major — fact: the web UI has no behavioural test, and its tests cannot fail for the right reasons

The UI is 232 lines of HTML + 1,377 lines of JS + 269 lines of CSS + 2.7 MB of vendored Mermaid. The suite touches it in three files, all of which read the source as a string:

- `tests/test_web_ui_contract.py` (6 functions, 20 asserts): e.g. `assert "answerForm.hidden = !showQuestion" in app` (line 31), `assert "Approval required — review the summary below." in app` (line 32), `assert "while (true)" in restore` (line 49). These are change-detectors: rename `answerForm` and the test fails while the UI is unchanged; break the drawer and the test stays green.
- `tests/test_settings_ui_parity.py` (3 functions): parses `SETTING_LABELS` out of `app.js` with `str.index` and compares against `SessionManager.SETTABLE`. This is a genuine drift guard and it is worth keeping.
- `tests/test_stream_event_types.py` (3 functions): regex-extracts `STREAM_EVENT_TYPES` and compares with `EventType`, plus `subprocess.run(["node", "--check", …])`. Also a real guard.

Nothing boots the page. CI's only JS gate is `node --check src/ba_agent/web/app.js` (`ci.yml`, "Frontend syntax check") — syntax only. Consequence: F-F1, the panel drawer that can never open, is invisible to 590 tests.
*Recommendation:* one Playwright smoke test — open `/`, click `＋ New interview`, submit the example brief against the scripted gateway, answer one question, approve, then assert the Spec pane text and the Files tab list are present at viewport 1100x800. That single test would catch F-F1, the health-dot path and the SSE listener wiring.

### F-G4 — Major — fact: exactly one test reaches a real model, and it is deselected by default

`grep -rn "pytest.mark.live" tests/*.py` → 1 hit, `tests/test_provider_profiles.py:146`. `pyproject.toml:59` sets `addopts = "-m 'not live'"`, so the default run excludes it and CI excludes it too. Everything else runs against `FakeGateway` (`tests/conftest.py:36-60`), which is correct for state-machine and budget testing but means the ladder's real behaviour against quantised local models — the thing `README:198` tells users to expect — has no automated net.
*Recommendation:* record real provider responses (a cassette of 5-10 recorded completions from the actual 5090 model) and add contract tests that replay them through the real `ModelGateway` parsing path with no network. That is the gap most likely to bite v2, since v2 changes model lanes.

### F-G5 — Minor — fact: 46 broad `except Exception`, two with no stated reason

`grep -rn "except Exception" src/ba_agent --include="*.py" | wc -l` → 46, all `# noqa: BLE001`. Most carry a reason ("QA must not crash the deliverable", `qa.py:34,67,90`; "one unreadable PDF page must not abort the whole document", `knowledge.py:191`). Two do not: `knowledge.py:487` and `knowledge.py:536` are bare `except Exception as exc:  # noqa: BLE001`.
*Assumption:* that swallowed exceptions in `qa.py` and the renderers can produce a deliverable whose QA verdict is empty without the user being told. Confirm by checking whether the engine emits a `warning` event when `_render_spec_pdf` returns `ok: False` — `app.js:676` does render warning cards, so the plumbing exists; the question is whether every render failure emits one.
*Recommendation:* the rule should be "a broad except must emit an event or record a reason in `metadata.json`"; add the two missing reason comments now.

### F-G6 — Minor — fact: two independent Markdown-to-layout dialects, and CI exercises only the fallback

`typst.py:149 inline_markdown` and `typst.py:266 markdown_to_typst` convert the FSD Markdown for Typst. `reportlab_pdf.py:142-198` re-implements the same job with its own regexes for fenced code, pipe tables, blockquotes and lists. `artifacts/__init__.py` picks one and passes identical arguments to both. `ci.yml` states Typst is absent in CI, so the end-to-end acceptance step (`python scripts/e2e_offline.py`, `ci.yml`) always exercises the ReportLab dialect, while the engine users actually get on this machine is Typst. Both dialects are unit-tested — `test_typst_markup.py` has 10 functions, `test_reportlab_fallback.py` 3 — but the acceptance gate never runs the primary engine.
*Recommendation:* vendor the typst binary in CI (it is a single static binary) so the acceptance gate tests the path shipped to users, or make the fallback share one parsed document model instead of re-parsing Markdown twice.

### F-G7 — Minor — fact: nine modules are reached by a single test file

Per-module reachability (`grep -l "ba_agent.<module>" tests/*.py`):

| module | test files | reached by |
|---|---|---|
| `roles/analysis.py` | 1 | `test_phase3_persistence.py` |
| `roles/interview.py` | 1 | `test_question_dedup.py` |
| `roles/writing.py` | 1 | `test_role_recovery_paths.py` |
| `roles/review.py` | 1 | `test_role_recovery_paths.py` |
| `context.py` | 1 | `test_roles_fixes.py` |
| `sanitize.py` | 1 | `test_server_fixes.py` |
| `prompt_context.py` | 1 | `test_prompt_contracts.py` |
| `tools/chat_tools.py` | 1 | `test_chat_tools.py` |
| `config_audit.py` | 1 | `test_config_audit.py` |
| `agent_loop.py` | 2 | `test_agent_loop.py`, `test_langchain_core.py` |
| `retriever.py` | 2 | `test_retriever.py`, `test_langchain_core.py` |
| `artifacts/html.py` | 2 | via `test_artifact_rendering.py`, `test_svg_geometry.py` |
| `server/app.py` | 7 | api, auth, session parity, settings, server fixes… |

No source module is untested — the earlier "no test imports it" appearance is an artifact of package-level imports (`from ba_agent.artifacts import render_spec_pdf`). The real weakness is depth: each role module has one file's worth of tests, and `roles/interview.py` (240 lines) is exercised only through question dedup.
*Recommendation:* for v2, give each role module its own test file with the recovery path and the budget edge as named cases, rather than folding role behaviour into `test_roles_fixes.py` (489 lines, 29 functions, spans 9 modules).

### F-G8 — Minor — fact: `test_units.py` is a grab-bag

496 lines, 30 functions, importing `events`, `jsonx`, `knowledge`, `mermaid_utils`, `models`, `schemas`, `services`, `spec` and `tools` in one file. The name says nothing about what it covers, which makes "is X tested?" unanswerable by filename. `test_phase3_persistence.py` and `test_server_fixes.py` carry the same naming pattern — they are named after a milestone and a bug batch, not a behaviour.
*Recommendation:* split by behaviour (`test_sse_replay.py`, `test_ledger_edit.py`), which is what the rest of the suite already does.

### F-G9 — Minor — fact: assertion density is high; no test file asserts nothing

Across the 57 test files, the minimum is 3 assertions (`test_settings_ui_parity.py`, `test_stream_event_types.py`); `test_pdf_export.py` has 113, `test_server_fixes.py` 84, `test_session_parity.py` 82. There is no file that runs code and checks no outcome. The weak spots are the three UI source-grep files in F-G3 and the shape-only assertions in `test_units.py` (5 `assert isinstance` / `assert len(` occurrences in a 496-line file).

### F-G10 — Minor — fact: 199 gitignored scratch scripts sit in the working tree

`ls scratch_e2e | wc -l` → 199. `.gitignore` covers `scratch_e2e/`, `vendor/`, `scratch_pdf/`, so none are tracked (`git ls-files | grep -c "^scratch_e2e/"` → 0) and none are collected (`pyproject.toml:54` sets `testpaths = ["tests"]`). They are the residue of prior debugging — `dedup_calibrate2.py`, `dup_ratio_only.py`, `band_snap.py`, `workflow_fixed2.py`. They are not debt in the repository, but they are a hazard for anyone reading the project locally, and two of them (`scratch_e2e/app_sse_fixed.py`, `workflow_guard_saved.py`) look like live code that was patched and saved rather than merged.
*Recommendation:* delete them or move the ones worth keeping into `scripts/experiments/` with a one-line header each saying what they proved.

### F-G11 — Minor — verified, no defect: the documented API surface matches the code

**F-G11 · verified, no defect: the documented API surface matches the code.** `app.py` defines 24 route decorators; README:156-169 lists them accurately, including `PATCH /api/settings`, which exists at `app.py:273`. `_require_same_origin` (`app.py:194-210`) is applied to every state-changing handler I traced (create, rename, delete, answer, models, settings patch, settings reset). Recorded so the "Not assessed" list is honest about what was checked rather than assumed.

---

## Orchestrator verification of part C (independent re-check, same session)

| Finding | Check run | Outcome |
|---|---|---|
| F-F9 2.7 MB Mermaid | `ls -l src/ba_agent/web/vendor/mermaid.min.js` → 2,748,992 bytes | confirmed |
| F-F2 only two `@media` rules | `grep -n "@media" src/ba_agent/web/styles.css` → 163 (reduced motion), 257 (1180 px) | confirmed |
| F-F4 24 budget knobs | `runtime.py:588-604` SETTABLE = 10 interview + 3 review + 5 diagram + 6 knowledge = 24 | confirmed exactly |
| F-G5 46 broad excepts | `grep -rn "except Exception" src/ba_agent --include=*.py \| wc -l` → 46 | confirmed |
| F-G1 `structured()` size | AST method-span measurement: `structured` = 284 lines (models.py:412) | confirmed within 3 lines |
| F-G2 `advance()` size | AST: `advance` = 122 lines (workflow.py:76); `_step_review` = 130 lines | confirmed within 1 line |
| F-G4 one live test | `grep -rn pytest.mark.live tests/` → `test_provider_profiles.py:146`; `pyproject.toml:59 addopts = "-m 'not live'"` | confirmed |
| F-G10 199 scratch files | `ls scratch_e2e \| wc -l` → 199; `git ls-files \| grep -c "^scratch_e2e/"` → 0; `pyproject.toml:54 testpaths = ["tests"]` | confirmed exactly |
| F-G3 CI is syntax-only | `.github/workflows/ci.yml:50 run: node --check src/ba_agent/web/app.js` | confirmed |

**One correction to F-F3.** Keyboard focus is not visible on exactly one control. `styles.css:94` is `select:focus, input:focus, textarea:focus { border-color: var(--accent-dark) }` - three control types get a focus border. The accurate statement is: *text inputs, selects and textareas change border colour on focus (subtle, no outline); buttons, tab chips and the timeline (`index.html:70`, `tabindex="0"`) have no focus indicator at all.* The recommendation stands unchanged, and is still Major: a border-colour delta is not a reliable focus indicator for low-vision users, and the highest-traffic controls (the tab buttons) have none.

**Line-reference drift:** F-F3 cites the shared input rule at `styles.css:90`; it is at `:94`. Cosmetic, but a reader following the citation lands two lines off. Worth fixing when the parts are merged.

---

## Not assessed

- **RAG and retrieval internals** — deliberately out of scope (Phase 1b, `t_c980a4ae`). I read only `knowledge.py` function sizes and the `except Exception` sites.
- **MCP** — out of scope for this card; no MCP code was read.
- **Live latency and throughput** — Phase 0b (`t_e382e90a`). Nothing in this audit ran a real model.
- **Database layer** — `store.py` (662 lines) was not read line by line; no schema, migration or concurrency review.
- **Prompt content** — `prompts/` Jinja files were not read; only `prompts.py` (66 lines) and `prompt_context.py` (230 lines) structurally, plus `test_prompt_contracts.py`.
- **Security beyond the UI wiring** — the token middleware and CSRF guard were read (`app.py:166-210`); upload limits (`app.py:43-45`), CSP for the served deliverable (`app.py:48-52`) and the sandbox were noted but not audited. Route to `awesome-security-audit` for a real pass.
- **Rendered UI behaviour** — no browser was launched, so F-F1, F-F2 and F-F9 are code-derived, not observed. The confirming checks are named in each finding.
- **Docs vs. code drift** — README claims were spot-checked (mypy, test count, API surface); `docs/DESIGN.md`, `docs/ANALYSIS.md` and `docs/REDESIGN_PLAN.md` were not compared against the code.

## Verdict

The engine's UX is genuinely good where it matters — the interview loop, the approval gate, resumability and the transcript seeding are all designed around how a BA actually works, and the drift guards in the test suite (`settings parity`, `stream event parity`) show real engineering discipline.

The three things to fix before v2 inherits this UI: the panel drawer that can never open at ≤ 1180 px (F-F1), the absence of any test that boots the page (F-G3), and a type-check gate that does not run on the machine it is documented for (F-G1/F-G3 cluster). `ModelGateway.structured` (F-G1) is the structural debt the v2 redesign will trip over first.
