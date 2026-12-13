# Prototype Generator — Verification, Live E2E & Promotion Report

**Branch**: `q7-verify-and-docs` (worktree `D:\Code\Tools\scratch\Ba_langchain\prototype-wt`)  
**Base Stack Origin**: `main` (`04edf82`) -> `add-prototype-ir` (`931af22`) -> `add-prototype-renderer` (`88ee2f9`) -> `add-prototype-authoring` (`051fe46`) -> `add-prototype-feedback` (`b24406f`) -> `q7-verify-and-docs`  
**Local Endpoint**: `Qwen4-35B-A3B` at `http://127.0.0.1:8080/v1` (zero cloud calls, zero customer specs)  
**Default / Flip Policy**: Strictly **on-demand**; no default auto-enable (`t4_rubric_status: "open"`).

Evidence tags follow the ground rules: **`tested`** (directly executed & observed), **`read-from-source`** (inspected in files), **`unverified`** (not executed in this sprint).

---

## 1. Per-Phase Outcomes (Q0–Q7)

| Phase | Branch / Commit | Outcome | Key Evidence | Tag |
|---|---|---|---|---|
| **Q0** | `main` (`04edf82`) | Confirmed `FR-`/`US-`/`INT-`/`NFR-`/`DAT-`/`KPI-` IDs, SQLite `SessionState`, strict `json_schema` on `Qwen4-35B-A3B`, mmdc Puppeteer Chromium, Graphviz `16.1.0` | Live schema probe `3/3` HTTP 200; G0 decisions 1–8 locked | `tested` / `read-from-source` |
| **Q1 (PS1)** | `spike-prototype-ps1` | Proved offline `file://` rendering with vendored `daisyui@5.8.3` CSS + own layout CSS; detected no Tailwind `bg-*` classes -> own `.proto-surface-*`; checked static Firefox layout | Chromium headless verified 0 external reqs, `localStorage` & Blob export + Copy fallback; Firefox interactive & Safari `unverified` | `tested` / `unverified` |
| **Q2** | `add-prototype-ir` (`931af22`) | Implemented Pydantic IR, list-with-`id` wire models, `strict_json_schema`, lint/budgets, `FR-`/`US-`/`KPI-` coverage, `plan_to_flow_ir` -> `ProcessDiagram` | `22 passed` (`test_prototype_ir`); full suite `1198 passed, 1 skipped` | `tested` |
| **Q3** | `add-prototype-renderer` (`88ee2f9`) | Implemented vendored `daisyui@5.8.3` (MIT), 7 archetypes, 22 elements, `UI_STRINGS` (`en`/`es`), gallery, QA gates 1–7, scoped DOM IDs (`el-{screen}--{el}`), `.stats` wrapping + Chromium geometry QA | `1221 passed, 1 skipped [AutoGen ref], 1 deselected`; `HeadlessChrome/156.0.8078.47`; broken `.stats` proved fail-before-fix & pass-after-fix | `tested` |
| **Q4 (PS2)** | `spike-prototype-ps2` (`239e191`) | Held-out evaluation (**small synthetic specs only**): `B_ir` vs `A_html` | Held-out `B_ir` **11/12 (91.7%)**, `0/12` external leaks, `100%` coverage; `A_html` **4/12 (33.3%)** (`8/12` EOF token truncation). T4 human rubric **open** | `tested` / `unverified` (T4) |
| **Q5** | `add-prototype-authoring` (`051fe46`) | Implemented `PrototypeConfig`, two-stage authoring + `<= 2` fix loop, optional grounded review (`default: false`), flat `prototype_*` bundle, CLI `generate`, HTTP `POST /prototype` (`409` busy/concurrency guard), ZIP bundle | `1229 passed, 1 skipped, 1 deselected`; `test_prototype_authoring` `10 passed`; live Q5 smoke on `ba-20261213-154051-8d667f` kept intact | `tested` |
| **Q6** | `add-prototype-feedback` (`b24406f`) | Implemented feedback bundle schema, `ir_sha256` mismatch warning, scoped `el-{screen}--{el}` normalisation, non-mutating `ingest-feedback` CLI, Chromium export -> ingest round-trip | `1234 passed, 1 skipped, 1 deselected`; `HeadlessChrome/156.0.8078.47` round-trip asserted byte-identical SQLite `state_json` | `tested` |
| **Q7** | `q7-verify-and-docs` (tip `101c98e` + docs) | Fixed Chromium scrollable wrapper geometry (`790db7b`), batched Stage 1 (`<= 60` rows, `4253e93`), bounded retry cap + wall-clock timeout + partial-coverage banner (`4384799`), CRLF-invariant daisyUI hashes (`e36befe`), unused-lane pruning (`101c98e`), live E2E on `dedbfe` + 3 archived sessions, docs & report | Full Tier 2 & live verification on `ba-20261213-173600-dedbfe` + 3 earlier real sessions (details below) | `tested` |

---

## 2. Q5 Live Smoke Metrics (`ba-20261213-154051-8d667f`, Kept Intact for T4 Rating)

Preserved untouched at `outputs/ba-20261213-154051-8d667f/` for owner T4 rubric rating (`tested`):
- **Wall time & config**: `122.15 s` CLI (`120.25 s` `run.jsonl`), language `"en"`, skin `"wireframe"`.
- **Tokens (`10` `Qwen4-35B-A3B` calls — total `prompt=10,272`, `reasoning=53,962`, `output=18,897`)**:
  - `stage1_r0`: `7.18 s`, `p=958`, `r=2,646`, `o=2,008`
  - `policyholder_signin`: `6.92 s`, `p=992`, `r=3,066`, `o=1,389`
  - `policyholder_claims_home`: `6.16 s`, `p=1,058`, `r=2,205`, `o=2,177`
  - `fnol_wizard`: `12.45 s`, `p=1,031`, `r=5,395`, `o=2,162`
  - `adjuster_claims_queue`: `10.94 s`, `p=1,085`, `r=4,597`, `o=2,324`
  - `claim_coverage_routing`: `23.94 s`, `p=999`, `r=12,288`, `o=1,847`
  - `medical_review_timeline`: `15.52 s`, `p=1,087`, `r=7,103`, `o=2,408`
  - `records_request_modal`: `4.64 s`, `p=1,004`, `r=1,531`, `o=1,228`
  - `finance_settlement_dashboard`: `7.03 s`, `p=1,067`, `r=2,843`, `o=2,115`
  - `finance_batch_disbursement`: `23.45 s`, `p=991`, `r=12,288`, `o=1,239`
- **Lint & fix rounds**: `lint_ok=True`, `0` errors, `1` warning (`unplaced_element` on `records_request_modal.elements.empty_state`), `stage1_fix_rounds=0`, `stage2_fix_rounds=0`, `flow_ledger=[]`.
- **Coverage**: `total=9`, `shown=8`, `noted=0`, `non_ui=1` (`KPI-001`), `gap=0`, `ui_coverage_ratio=1.0`, `supporting_refs=["INT-001"]`.
- **Bundle & ZIP**: `prototype.html` `698,985` B (`50,040` B gzip), `prototype_ir.json` `65,968` B, `prototype_coverage.json` `7,826` B, `prototype_metadata.json` `5,051` B; ZIP HTTP `200` (`190,348` B, 12 files), `audit_html(deliverable.html) ok=True`.
- **QA**: Initially failed `chromium_runtime` solely on `word_wider_than_container` inside two scrollable tables; re-probed after commit `790db7b` with `qa_chromium`: `ok=True`, `geometryIssues=[]`, `HeadlessChrome/156.0.8078.47`.

---

## 3. Formal Live E2E & Archived Real-Session Metrics (Launch SHA `101c98e`, `tested`)

On the first attempt (`ba-20261213-173600-dedbfe` at `790db7b`), the full elicitation-to-deliverable pipeline passed in `25m41s` (`pdf_engine=typst`, `pdf_qa.json ok=True`, `0` diagram/SVG warnings), while `ba-agent prototype generate` exposed three real-world production issues resolved cleanly offline with regression tests before re-running from clean detached worktree `e2e\101c98e`:
1. **Stage 1 scaling & output cap** (`4253e93`, `4384799`): Real sessions carry `186`–`273` `FR-`/`US-`/`KPI-` rows, saturating a single `16,384`-token Stage 1 call; fixed via `RowClassificationBatchWire` (`<= 60` rows/batch) + `ScreenPlanOutlineWire`, bounded length retry `min(server_ctx - prompt - 1024, 65536)`, and `asyncio.wait_for` wall-clock timeout.
2. **Windows CRLF checkout hash invariance** (`e36befe`): `git worktree add` on Windows (`core.autocrlf=true`) checked out `LICENSE`, `theme/light.css`, `theme/wireframe.css` with CRLF; fixed `verify_vendored_daisyui` and `scripts/vendor_daisyui.py` to normalise `\r\n -> \n` before hashing.
3. **Unused swimlane pruning** (`101c98e`): `plan_to_flow_ir` now includes only actors owning `>= 1` screen, Stage 1 guides grouping into `<= 3` primary UI swimlanes, and `_route_lint_errors_to_screens` skips routing `flows` width errors to Stage 2 screen re-authoring.

### Real-Session Generation Metrics (`max_screens=12`, `Qwen4-35B-A3B`, Real Typst + Chromium + Graphviz)

| Session / Lane | Total Cov Rows | Batches (`<=60`) | Shown / Noted / Non-UI / Gap (`<=12` screens) | Wall Time (s) | Calls | Tokens `Prompt / Reasoning / Output` | Stage Breakdown (`calls: wall / p / r / o`) | Max Stage 2 Out (hit `4096`? / retried?) | Fix Rounds (`S1 / S2`) | Lint / QA / Size |
|---|---|---|---|---|---|---|---|---|---|---|
| `ba-20261213-173600-dedbfe` (**CLI**) | 272 | 5 | `74 / 4 / 194 / 0` (`100%`) | 294.0 s | 19 | `84,187 / 149,156 / 44,927` | S1c `5: 45.8s / 15.1k / 17.5k / 13.5k`; S1o `1: 16.4s / 6.0k / 9.9k / 2.7k`; S2 `12: 224.4s / 56.8k / 121.4k / 27.4k`; Fix `1: 2.1s / 6.2k / 0.5k / 1.4k` | **3,054** (`No` / `0`) | `0 / 1` | `lint=True`, `qa=True`, `702,072 B` |
| `ba-20261213-173600-dedbfe` (**HTTP**) | 272 | 5 | `82 / 4 / 186 / 0` (`100%`) | 293.5 s | 18 | `88,229 / 156,668 / 45,008` | S1c `5: 49.7s / 15.1k / 22.0k / 12.2k`; S1o `3: 52.8s / 24.9k / 33.7k / 8.3k`; S2 `10: 185.9s / 48.2k / 100.9k / 24.5k`; Fix `0` | **3,417** (`No` / `0`) | `2 / 0` | `lint=True`, `qa=True`, `612,594 B` |
| `ba-20261212-181942-a570ce` (`leg2-ir-mode`) | 273 | 5 | `98 / 1 / 174 / 0` (`100%`) | 307.6 s | 21 | `105,093 / 154,765 / 55,224` | S1c `5: 50.9s / 14.8k / 21.2k / 14.0k`; S1o `2: 32.5s / 16.6k / 21.3k / 6.8k`; S2 `12: 210.4s / 58.8k / 111.1k / 29.4k`; Fix `2: 6.5s / 14.8k / 1.2k / 4.9k` | **3,416** (`No` / `0`) | `1 / 1` | `lint=True`, `qa=True`, `637,287 B` |
| `ba-20261212-013656-894c11` (`leg_confirm_20261212`) | 186 | 4 | `60 / 1 / 125 / 0` (`100%`) | 277.7 s | 17 | `65,520 / 135,209 / 38,180` | S1c `4: 25.2s / 10.7k / 7.9k / 9.8k`; S1o `1: 17.8s / 5.0k / 10.2k / 2.6k`; S2 `11: 205.6s / 45.6k / 104.8k / 24.0k`; Fix `1: 22.4s / 4.3k / 12.3k / 1.7k` | **3,320** (`No` / `0`) | `0 / 1` | `lint=True`, `qa=True`, `642,591 B` |
| `ba-20261209-121438-526c30` (`leg_confirm_20261209`) | 255 | 5 | `79 / 4 / 172 / 0` (`100%`) | 266.0 s | 18 | `75,547 / 125,404 / 42,083` | S1c `5: 41.8s / 14.3k / 16.5k / 12.1k`; S1o `1: 16.9s / 6.0k / 9.9k / 3.0k`; S2 `11: 174.6s / 50.0k / 86.7k / 25.1k`; Fix `1: 24.1s / 5.3k / 12.3k / 1.9k` | **3,517** (`No` / `0`) | `0 / 1` | `lint=True`, `qa=True`, `669,587 B` |

**End-to-End Integration Checks on `ba-20261213-173600-dedbfe` (`tested`)**:
- `GET /api/artifacts/ba-20261213-173600-dedbfe/prototype.html`: HTTP `200`, `Content-Security-Policy == DELIVERABLE_CSP`, inline Graphviz `<svg>` present.
- `GET /api/sessions/ba-20261213-173600-dedbfe/export`: HTTP `200`, `1,747,976` bytes (`21` files incl. all 4 `prototype*` + deliverables); `audit_html(deliverable.html) ok=True`.
- Chromium comment export + `ba-agent prototype ingest-feedback`: `ir_sha256_match=True`, comment on `el-claim_submission--submission_intro` mapped cleanly to `FR-001`, `FR-013`, `FR-064`, `FR-065`; `prototype_feedback_report.{json,md}` and `prototype_open_questions.md` generated.
- **SQLite immutability**: `state_json` SHA-256 `2d927600ed3abf672e3d6992767b1dd7a64700bea880d9aad8b394449f52b3f6` identical before & after CLI, HTTP POST, and `ingest-feedback` (same immutability verified across all 3 earlier archived DBs).

---

## 4. PS2 Benchmark Scope & Large-Ledger Scoping Proposal

- **Scope disclaimer**: All spike PS2 metrics (`T1`: `B_ir` **11/12** held-out vs `A_html` **4/12**; `T2`: **100%** UI coverage; `0/12` external leaks) apply strictly to **small synthetic specs**. `A_html` failed via one-shot HTML output token truncation (`8/12`), so we do **not** claim IR beats a per-screen HTML authoring pipeline. Large-ledger behaviour (`186`–`273` coverage rows) is measured **only** by the four real archived E2E sessions above.
- **Proposed large-spec scoping option (unimplemented, design proposal)**:
  In these four insurance-portal sessions, Qwen4 packed all `"ui"`/`"noted"` items into `10`–`12` screens (`0` gaps) while classifying `125`–`194` backend/SLA/metric rows as `"non-ui"`. For genuinely large enterprise systems exceeding `12` distinct UI workflows (where `#proto-coverage-note` discloses uncovered UI rows), add an optional pre-planning filter without raising `max_screens=12`:
  - CLI `--actor <actor_id>` / HTTP `{"actor": "..."}` or `--scope <epic/subject>` / HTTP `{"scope": "..."}` passed to `extract_prototype_spec_input(...)`.
  - Records out-of-scope `FR-`/`US-`/`KPI-` rows explicitly in `prototype_coverage.json` (`out_of_scope_audit`) while keeping the 12-screen prototype deep and coherent for one stakeholder group at a time.

---

## 5. Deviations from `2026-12-12-design-prototype-generator.md`

1. **Flat bundle & no ZIP route change** (G0 #2): Shipped flat `prototype.html`, `prototype_ir.json`, `prototype_coverage.json`, `prototype_metadata.json` included automatically in `GET /api/sessions/{id}/export`.
2. **On-demand timing, no `prototype.enabled` flag** (G0 #3–#4): Runs after `Phase.DONE` via CLI/HTTP rather than inside `WorkflowEngine`; `PrototypeConfig` exposes `skin`, `max_screens`, `max_fix_rounds`, `review`.
3. **Wire schema list-with-`id`** (G0 #6): Strict JSON Schema requires `list[T]` (`id` field) converted in Python rather than arbitrary `dict[str, T]`.
4. **No Jinja2, no axe-core** (G0 #5, #7): Uses pure Python `html.escape` and omits `axe-core` in v1.
5. **Batched Stage 1 (`> 60` coverage rows) & bounded length retry** (Q7): Added after real 272-row session `dedbfe` overflowed single-call `16,384` tokens (`4253e93`, `4384799`), plus CRLF-normalised vendor SHA-256 verification (`e36befe`) and empty-lane pruning (`101c98e`).
6. **Typed IR patch application deferred** (Q6): `ingest-feedback` produces read-only reports & open questions; automated IR patching awaits a future change.

---

## 6. Unverified Items Remaining (`unverified`)

- **T4 Human Rubric (`t4_rubric_status: "open"`)**: Owner scoring on 3 rendered prototypes (smoke output `outputs/ba-20261213-154051-8d667f/` kept intact for review). Feature remains gated on-demand.
- **Browsers**: Firefox interactive flows (`comment mode`, `localStorage`, JSON download) and all Safari behaviour are `unverified`.
- **Spanish localization**: `UI_STRINGS["es"]` needs native review and reconciliation with `add-spanish-support`.
- **CI runners & AutoGen sibling test**: `.github/workflows/ci.yml` lacks Typst/Chromium (those tests skip in CI), and `tests/test_units.py:3907` skips locally because the AutoGen reference repo is not beside `prototype-wt`.

---

## 7. Promotion Plan & Owner Decisions Needed

### Critical Shared-Directory Warning
**DO NOT merge or fast-forward anything from `D:\Code\Ba_gpt\Ba_langchain` or by its `add-prototype-ir` ref.**  
In `D:\Code\Ba_gpt\Ba_langchain`, branch `add-prototype-ir` currently points to `f91676e` (carrying another session's 6 `add-spanish-support` commits `835525f..f91676e` plus uncommitted workspace changes), whereas the prototype stack branches cleanly from **`931af22`** in `prototype-wt`. Wait until the other session moves its commits and dirty working files onto its own branch/worktree and resets `add-prototype-ir` to `931af22` (or merge using explicit SHAs below from `prototype-wt`).

### Fast-Forward Stack Order (from `main` `04edf82`)
1. `931af22` (`add-prototype-ir` base commit — NOT `f91676e`)
2. `88ee2f9` (`add-prototype-renderer`)
3. `051fe46` (`add-prototype-authoring`)
4. `b24406f` (`add-prototype-feedback`)
5. `<Q7 tip>` (`q7-verify-and-docs` on `prototype-wt`)
6. Archive `add-prototype-ir`, `add-prototype-renderer`, `add-prototype-authoring`, and `add-prototype-feedback` via `openspec-archive-change` after merge.

**Per-PR Tier 2 Checklist**: `ruff check src tests scripts`, `ruff format --check src tests scripts`, `mypy src`, `python scripts/config_audit.py`, `python scripts/check_workspace.py --strict`, `openspec validate --all --strict`, `pytest -rs -q` (with `BA_CONFIG` unset and `typst` + Node/Puppeteer present on local Windows).

### Spike Asset Promotion Proposal (Decision Needed)
- **Propose PROMOTE**: Move `spike-prototype-ps2` (`239e191`)'s **10 synthetic PS2 specs** (6 original + 4 held-out), **`thresholds.md`**, and **`runner.py`** under `scripts/eval/ps2/`, pointing `runner.py` cleanly at shipped `src/ba_agent/` code (`src/` never imports `scripts/`).
- **Propose DROP**: Do **not** promote pinned `daisyui_llms.txt` / `A_html` prompt unless maintaining the HTML baseline, and do **not** promote `spike-prototype-ps1` throwaway scripts (superseded by `src/ba_agent/prototype_renderer.py`).

### Decisions Needed from Owner
1. **T4 Human Rubric & Flip/Enable Gate**: Rate 3 prototypes (incl. `outputs/ba-20261213-154051-8d667f/prototype.html`); confirm prototypes stay strictly on-demand (no default auto-enable).
2. **Spike Asset Promotion**: Approve promoting the 10 PS2 specs, `thresholds.md`, and `runner.py` to `scripts/eval/ps2/` (dropping `daisyui_llms.txt` and PS1 scripts).
3. **Merge Coordination**: Confirm before touching `D:\Code\Ba_gpt\Ba_langchain` or merging the 5-PR SHA stack.
