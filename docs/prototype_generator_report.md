# Prototype Generator — Verification, Live E2E & Promotion Report

**Branch**: `q7-verify-and-docs` (worktree `D:\Code\Tools\scratch\Ba_langchain\prototype-wt`)  
**Base Stack Origin**: `main` (`04edf82`) -> `prototype-pr1-ir` (`931af22`) -> `prototype-pr2-renderer` (`88ee2f9`) -> `prototype-pr3-authoring` (`051fe46`) -> `prototype-pr4-feedback` (`b24406f`) -> `prototype-pr5-q7` (`q7-verify-and-docs`)  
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

### Coverage Honesty & 25-Row Random `non-ui` Audit Sample (`ba-20261213-173600-dedbfe`)

Every `prototype.html` generated with coverage tracking now always renders `#proto-coverage-note` showing `"Shows X of Y requirements; Z are not shown because they are not interface behaviour"`, lists all `non-ui` `req_id` + rationale pairs inside `#proto-req-box` (`#proto-non-ui-details`), and appends the partial-coverage warning whenever `gap_count > 0` (`tested`).

To allow manual audit of the planner's `"non-ui"` boundary on a large real session, the table below records a deterministic seeded random sample (`seed=20261213`, `25` of `186` `"non-ui"` rows) from `.scratch/reports/e2e/proto-e2e-live-20261213-200325/outputs_dedbfe/prototype_coverage.json`, joined against `ba-20261213-173600-dedbfe`'s persisted ledger (`tested`):

| # | Spec ID | Spec Row Summary (`state/ba_agent.db`) | Planner Stated `non-ui` Reason |
|---|---|---|---|
| 1 | `KPI-042` | 99% of submissions completed without a browser-compatibility failure by 1 December: The system sh... | Post-go-live compatibility target; a measurement obligation, not a screen. |
| 2 | `FR-096` | Second reminder and escalation to the team leader at day 10: The system shall send a second remin... | Timed second reminder and escalation rule; no prototype screen surface. |
| 3 | `KPI-043` | Assisted submissions held below 10 a month by 1 December and 0 by 31 March: The system shall supp... | Assisted submission volume targets; reporting metric with no screen surface. |
| 4 | `KPI-071` | Provisioning progress reported by platform weekly: The system shall report provisioning progress ... | Weekly provisioning progress by platform is a delivery reporting metric, not a screen. |
| 5 | `FR-120` | Contacts suppressed after 12 months without portal login: The system shall suppress the contacts ... | Contact suppression after 12 months of no login is a backend data-retention rule with no visible screen. |
| 6 | `KPI-078` | Open claims re-keyed before cut-over reported weekly: The system shall report the number of claim... | Weekly count of mailbox claims still to re-key is a cut-over delivery metric, not a screen. |
| 7 | `KPI-063` | Migration reconciliation report issued daily then to declining cadence: A migration reconciliatio... | Migration reconciliation reporting cadence to the sponsor; a reporting/SLA rule with no prototype screen surface. |
| 8 | `US-022` | As a Head of IT security, I want the system shall require Head of IT security countersignature be... | Countersignature before sensitive-content changes go live is a governance control, not a screen. |
| 9 | `FR-021` | Training delivered by the broker liaison lead with handler second line and vendor walkthrough: Th... | Training delivery staffing is an operational arrangement, not a screen. |
| 10 | `KPI-006` | Weekly intake report owned by the claims desk team leader: The system shall report rework rate, c... | Report ownership and metric definition; no prototype screen surface. |
| 11 | `FR-093` | Information-request deadline of 5 working days: The system shall set the broker information-reque... | Deadline value is an SLA rule with no interactive surface. |
| 12 | `KPI-029` | New claims arriving by email reduced to zero from 1 November: The system shall report new claims ... | Target and reporting rule for email intake; a measurement obligation with no screen. |
| 13 | `FR-079` | Background refresh every 15 minutes for open claims: The system shall refresh status in the backg... | Scheduled background refresh job for open claims; no user-facing screen. |
| 14 | `US-020` | As a Head of IT security, I want the system shall not require Head of IT security countersignatur... | Conditional countersignature rule defines when approval is required; no prototype screen surface. |
| 15 | `FR-020` | All firms trained by 17 October: The system shall have every one of the ~300 firms trained on or ... | Training completion deadline is a delivery milestone, not a prototype surface. |
| 16 | `KPI-008` | All 300 firms live with at least one named submitter by go-live: The system shall report the numb... | Count of firms live with a named submitter is a rollout metric, not a screen. |
| 17 | `KPI-003` | Remove 60% of manual transcription effort: The system shall remove 60% of the claims desk's manua... | Manual effort and FTE reduction target is an operational outcome, not a visible screen element. |
| 18 | `KPI-010` | Identity and access queries reduced to zero within six months: The system shall report the volume... | Volume of identity and access query emails is an operational metric, not a screen. |
| 19 | `KPI-021` | Availability reported against the peak and off-peak targets: The system shall report portal avail... | Availability against peak and off-peak targets are SLA metrics, not screens. |
| 20 | `US-010` | As a Firm administrators, I want the system shall treat the firm administrator as the named conta... | Treating the firm administrator as named contact is a routing and data designation rule, not a screen. |
| 21 | `FR-094` | Unanswered claim held in 'awaiting broker' and never auto-closed: The system shall hold a claim o... | Workflow state rule holding the claim open and blocking auto-close; no screen. |
| 22 | `FR-125` | Browser support — Windows desktop and Android added to the boundary: The system shall support Win... | Extending the browser boundary to Windows desktop and Android is a platform constraint, not a screen. |
| 23 | `FR-009` | Claim viewer role is read-only: The system shall allow a user holding the claim viewer role to tr... | Read-only role entitlement is an access rule, not a screen element. |
| 24 | `KPI-039` | Browser-compatibility failures reported in the weekly intake report: The system shall report brow... | Browser-compatibility failures reported weekly; reporting metric, no screen. |
| 25 | `FR-147` | Reopened claim returns to Under assessment: The system shall return a reopened claim to the Under... | Reopen routing back to Under assessment is a workflow transition rule, not a distinct screen. |

### Tightened Stage 1 `non-ui` Rubric & 5-Session Classification Evaluation (`tested`)

Commit `53fd1a7` tightened the Stage 1 `"non-ui"` rule in both `build_stage1_system_prompt()` and `build_stage1_classify_system_prompt()` (`src/ba_agent/prototype_authoring.py`):
- **`non-ui` ONLY**: KPI/SLA metrics, reporting/analytics obligations, rollout/staffing/training arrangements or milestones, platform/browser boundary constraints, and background/scheduled/batch/retention jobs with **no user-visible interface effect**.
- **Must be `ui` or `noted`**: Any row changing what a user sees or can do — roles, permissions, read-only entitlements, workflow statuses, workflow transitions/holds/reopens/escalations, approvals/countersignatures, validations, user-visible reminders/alerts, and user stories (`US-`).

#### Before vs After `non-ui` Counts by Prefix (`FR` / `US` / `KPI`) Across All 5 Archived Sessions
Read-only Stage 1 re-runs against `Qwen4-35B-A3B` (`2` reps per session, saved in `.scratch/changes/q7-verify-and-docs/stage1_rubric_eval/`):
*(For `a570ce`, `894c11`, and `526c30`, saved E2E artifacts stored only aggregate `non-ui` totals; per-prefix Before counts were measured via a 1-pass baseline Stage 1 probe under the pre-tightening prompt.)*

| Session (Total `FR/US/KPI`) | Before Total & Prefix Breakdown | After Rep 1 `FR / US / KPI` (Total) | After Rep 2 `FR / US / KPI` (Total) | Run-to-Run Variation (`Rep 1` vs `Rep 2`) |
|---|---|---|---|---|
| `ba-20261213-173600-dedbfe` (`272`: `155/27/90`) | Saved HTTP `186` (`81/15/90`), CLI `194` (`91/13/90`) | `27 / 5 / 90` (**122**) | `25 / 7 / 90` (**122**) | `0` net delta (`8/272` binary flips vs `14/272` before) |
| `ba-20261213-154051-8d667f` (`9`: `5/2/2`) | Saved smoke `1` (`0/0/1`) | `0 / 0 / 1` (**1**) | `0 / 0 / 1` (**1**) | `0` delta (`0/9` flips) |
| `ba-20261212-181942-a570ce` (`273`: `142/44/87`) | Archived `174`; Probe `180` (`71/22/87`) | `22 / 5 / 87` (**114**) | `23 / 5 / 87` (**115**) | `1` net delta (`3/273` binary flips) |
| `ba-20261212-013656-894c11` (`186`: `94/2/90`) | Archived `125`; Probe `127` (`36/1/90`) | `17 / 0 / 90` (**107**) | `17 / 0 / 90` (**107**) | `0` net delta (`2/186` binary flips) |
| `ba-20261209-121438-526c30` (`255`: `154/9/92`) | Archived `172`; Probe `173` (`80/2/91`) | `20 / 0 / 92` (**112**) | `17 / 0 / 91` (**108**) | `4` net delta (`8/255` binary flips) |

#### Impact on the 25 Sampled `non-ui` Rows from `ba-20261213-173600-dedbfe` (`seed=20261213`)
- **10 / 25 rows changed class** cleanly to `ui` or `noted`:
  - `FR-096` (`non-ui` -> `ui`/`ui`, broker reminder & day-10 escalation)
  - `FR-120` (`non-ui` -> `noted`/`noted`, 12-month inactivity contact suppression)
  - `US-022` (`non-ui` -> `ui`/`ui`, Head of IT security countersignature workflow)
  - `FR-093` (`non-ui` -> `noted`/`ui`, 5-working-day information-request deadline shown to broker)
  - `FR-079` (`non-ui` -> `ui` in Rep 1, `non-ui` in Rep 2, 15-min refresh updating displayed status)
  - `US-020` (`non-ui` -> `ui`/`ui`, conditional countersignature governance rule)
  - `US-010` (`non-ui` -> `noted`/`noted`, firm admin as named portal contact)
  - `FR-094` (`non-ui` -> `ui`/`ui`, claim held in `awaiting broker` state)
  - `FR-009` (`non-ui` -> `ui`/`ui`, read-only claim viewer role entitlement)
  - `FR-147` (`non-ui` -> `ui`/`ui`, reopened claim returns to `Under assessment`)
- **15 / 25 stayed `non-ui`** (`12` KPI/metrics `KPI-042/043/071/078/063/006/029/008/003/010/021/039`, `FR-020` training deadline, `FR-021` training staffing, `FR-125` browser platform boundary).

### Flow Overview Width-Budget Behaviour (`read-from-source` & `tested`)

Now that `_route_lint_errors_to_screens` (`src/ba_agent/prototype_authoring.py:674`) skips routing `budget_flow_width` / `budget_flow_nodes` errors to Stage 2 screen re-authoring:
- During rendering (`_render_screen_flow` in `src/ba_agent/prototype_renderer.py`), `plan_to_flow_ir(proto, enforce_budget=True)` invokes `enforce_process_width_budget(max_nodes=24, max_width_pt=737.0)` (`src/ba_agent/graphviz_swimlane.py`).
- Any overview diagram exceeding `737.0 pt` (`< 7.0 pt` effective font) is **deterministically collapsed** to `<= 737.0 pt` before `render_process_svg` runs, replacing the prototype summary node label with customer-readable wording **`"+N more screens"`** (`"+1 more screen"` / localized `"es"` `"+N pantallas más"`) and dropping internal `"Collapsed ... (see ledger)"` / `" + bundled check"` jargon (while FSD `ProcessDiagram` defaults remain unchanged).
- All collapsed screen IDs are normalized in `flow_ledger` (`prototype_metadata.json["flow_ledger"]`) **and rendered directly on `#scr-_overview`** in `#proto-overview-collapsed` / `#proto-overview-collapsed-list` as clickable `data-action="goto"` links to each omitted screen (`test_overview_collapsed_uses_customer_readable_label_and_lists_screens` passes Chromium geometry QA `geometryIssues == []`).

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

### Live CLI Verification of `53fd1a7` + `US-` `forced_noted` Enforcement (`40f2707`, 5/5 Sessions PASS, `tested`)

- **`US-` Enforcement (`40f2707`)**: Added `RowClassification.forced_noted: bool = False`, `RowClassificationWire` (3 fields so LLM strict JSON schemas stay unchanged), and `enforce_user_story_not_non_ui` in `src/ba_agent/prototype_ir.py` / `prototype_authoring.py` + `tests/test_prototype_authoring.py`. Any `US-` row marked `"non-ui"` is deterministically reclassified to `"noted"` with `forced_noted=True` and recorded with its original reason in `non_ui_audit` (while omitted from `#proto-non-ui-details` in `prototype.html`).
- **Pinned Live CLI Leg (`proto-e2e-40f2707-20261214`, launched SHA `40f27071bff5f4dd381eaa0a1254adef48c5a1d2`, real Typst + `HeadlessChrome/156.0.8078.47` + Graphviz `16.1.3` + `Qwen4-35B-A3B`)**:
  All 5 archived `Phase.DONE` sessions passed (`exit 0`, `lint_ok=True`, `qa_ok=True`, `0` `US-` remaining `non-ui`, `state_json` unmutated; total wall `24m06s`), closing `53fd1a7` (`HIGH`), `40f2707` (`MEDIUM`), `a44741c` (`LOW`), and `23c7cbc` (`LOW`) in `docs/e2e_pending.md`:

| Session | `ui / noted / non-ui / gap` | `forced_noted` (`US-`) | Screens (`max 12`) | Max El / Screen | Notes (`max`) | Fix (`S1/S2`) | Lint / QA | Raw / Gzip Bytes | Wall (s) | Partial Banner? | Max S2 Out Tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ba-20261213-173600-dedbfe` | `141 / 6 / 124 / 1` | `8` (`US-004,005,011,021,023,024,026,027`) | `12` | `18` (`claim_tracking_detail`) | `0..5` (**5**, `new_claim_submission`) | `0 / 0` | `True / True` | `728,870` / `59,919` | `309.37 s` | **True** (`gap=1`: `US-004`) | `4,267` (`claims_oversight_dashboard_r0`) |
| `ba-20261213-154051-8d667f` | `8 / 0 / 1 / 0` | `0` | `7` | `18` (`claim_detail`) | `0..2` (**2**, `claim_detail`) | `0 / 2` | `True / True` | `690,375` / `48,447` | `115.07 s` | `False` | `2,844` (`settlement_dashboard_r0`) |
| `ba-20261212-181942-a570ce` | `159 / 5 / 109 / 0` | `1` (`US-025`) | `12` | `18` (`new_claim`) | `0..2` (**2**, `brokerage_admin`) | `1 / 1` | `True / True` | `723,639` / `59,330` | `368.38 s` | `False` | `3,713` (`supervisor_oversight_r0`) |
| `ba-20261212-013656-894c11` | `76 / 2 / 108 / 0` | `0` | `12` | `18` (`new_claim`) | `0..2` (**2**, `claim_documents_upload`) | `0 / 1` | `True / True` | `711,487` / `56,403` | `294.10 s` | `False` | `2,970` (`desk_intake_queue_r0`) |
| `ba-20261209-121438-526c30` | `140 / 8 / 107 / 0` | `0` | `12` | `18` (`claim_submission_form`) | `0..3` (**3**, `broker_claim_list`) | `1 / 1` | `True / True` | `736,975` / `60,641` | `356.58 s` | `False` | `3,733` (`follow_up_queries_queue_r0`) |

- **Note-count observation**: No screen exceeded `8` notes (`max = 5` on `new_claim_submission` in `dedbfe`), because `MAX_ELEMENTS_PER_SCREEN = 18` kept note density bounded (`0..5` per screen). Should any future screen exceed `8` notes, group excess `note` elements into one collapsible `<details>` block (`"Described but not simulated (N)"`) in `_render_archetype_layout` without altering the IR.

#### `req_refs` Density Distribution & Prompt `18`-Element Cap (`read-from-source` on the 5 Generated Prototypes)
*(Measured read-only across `55` screens and `828` elements in `proto-e2e-40f2707-20261214/per_session_outputs/*/prototype_ir.json`; `"shown"` means referenced by at least one non-note element's `req_refs`, **not** that the behaviour is demonstrated or simulated.)*

| Session (`screens` / `elements`) | `req_refs` / Element (`max`, `med`, `mean`) | Top Element (`refs`) | `req_refs` / Screen `direct == union` (`min / med / max`) | Top Screen (`refs`) |
|---|---|---|---|---|
| `ba-20261213-173600-dedbfe` (`12` / `181`) | `max=13`, `med=2`, `mean=1.96` | `firm_claim_list.firm_claims_table` (`table`, `13`) | `5 / 12.5 / 28` | `claim_tracking_detail` (`28`) |
| `ba-20261213-154051-8d667f` (`7` / `93`) | `max=2`, `med=1`, `mean=1.06` | `settlement_dashboard.sla_alert` (`alert`, `2`) | `1 / 2 / 2` | `claim_home` (`2`) |
| `ba-20261212-181942-a570ce` (`12` / `180`) | `max=12`, `med=2.0`, `mean=1.84` | `desk_queue.queue_header` (`heading`, `12`) | `2 / 13.0 / 32` | `new_claim` (`32`) |
| `ba-20261212-013656-894c11` (`12` / `175`) | `max=6`, `med=1`, `mean=1.47` | `new_claim.policy_status_alert` (`alert`, `6`) | `1 / 5.0 / 20` | `desk_claim_work` (`20`) |
| `ba-20261209-121438-526c30` (`12` / `199`) | `max=9`, `med=1`, `mean=1.69` | `broker_claim_list.claims_table` (`table`, `9`) | `2 / 11.0 / 33` | `claim_submission_form` (`33`) |
| **Aggregate (`55` / `828`)** | **`max=13`, `med=1.0`, `mean=1.67`** (`{0:54, 1:425, 2:233, 3:55, 4:32, 5:8, 6:12, 7:2, 8:2, 9:2, 11:1, 12:1, 13:1}`) | `firm_claim_list.firm_claims_table` (`13`) | **`1 / 10 / 33`** | `claim_submission_form` (`33`) |

- **Origin of the `18` elements/screen ceiling**: Intentional **Stage 2 prompt soft cap** (`src/ba_agent/prototype_authoring.py:572`: *"Keep element count `<= 18`"*), whereas deterministic lint's hard cap in `src/ba_agent/prototype_ir.py:132` is `MAX_ELEMENTS_PER_SCREEN = 40`. All 5 live runs obeyed the `18`-element prompt instruction without reaching the `40`-element lint hard cap.

---

### Graphviz Version Drift Audit & Validated Allowlist (`93fe66a`, `16.1.0` + `16.1.3`, `tested` / `read-from-source`)

- **When and how it changed**: `C:\Program Files\Graphviz\bin` (`mtime: 2026-12-13 21:41:05`), `Uninstall.exe` (`21:41:05`), and `neato.exe` (`neato - graphviz version 16.1.3 (20261206.1658)`, binary `mtime 2026-12-06 18:10:54`) show Graphviz updated to `16.1.3` on **2026-12-13 at 21:41:05 local** (coinciding with a 21:36–21:41 local Windows package-update batch in the Application Event Log; Graphviz's NSIS updater wrote no MSI event record). Earlier P7 legs (`2026-12-12`) recorded `16.1.0`, while `lib` still carries `2026-04-18` and `include`/`share` carry `2025-10-31`.
- **Byte-hash golden on `16.1.3` & allowlist (`93fe66a`)**: Running `render_process_svg(_sample_process_ir(), slug="ba-diagram-1")` against `16.1.3` produced SHA-256 **`6b621b5d7a4238322ec2301cf5387b4abf6c3ac6cf5919340778e1a100c38afa`**, matching `PINNED_PROCESS_SVG_SHA256` with **0 byte difference** (neither cosmetic nor geometric) and `verify_svg_geometry(...)` `ok=True` (`node_count=7`, `edge_count=7`, `0` violations/overlaps/crossings). Instead of switching the single baseline or modifying the host package manager, `src/ba_agent/graphviz_swimlane.py` + `tests/test_bpmn_c4_kinds.py` (`93fe66a`) validate the byte-hash golden against **`VALIDATED_GRAPHVIZ_VERSIONS = ("16.1.0", "16.1.3")`** on Windows (skipping cleanly on any other version/platform) while keeping `PINNED_GRAPHVIZ_VERSION = "16.1.0"` reference semantics and recording the actual installed version in provenance.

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

## 6. Unverified Items Remaining & Follow-Ups (`unverified`)

### Unverified Items
- **T4 Human Rubric (`t4_rubric_status: "open"`)**: Owner scoring on 3 rendered prototypes (smoke output `outputs/ba-20261213-154051-8d667f/` kept intact for review). Feature remains gated on-demand.
- **Browsers**: Firefox interactive flows (`comment mode`, `localStorage`, JSON download) and all Safari behaviour are `unverified`.
- **Spanish localization**: `UI_STRINGS["es"]` needs native review and reconciliation with `add-spanish-support`; Spanish prototype generation has only been benchmarked on synthetic `ps2_10_licencias_ambientales_es`, not a real Spanish session.
- **CI runners & AutoGen sibling test**: `.github/workflows/ci.yml` lacks Typst/Chromium (those tests skip in CI), and `tests/test_units.py:3907` skips locally because the AutoGen reference repo is not beside `prototype-wt`.

### Pre-Agreed Follow-Ups (Next Changes)
1. **Web UI background job & polling**: Upgrade `POST /api/sessions/{id}/prototype` (currently blocking `~4–5 min` behind `_prototype_inflight` lock with `409 Conflict` guard) to enqueue a background job and poll status/progress from the Web UI.
2. **Spanish run on a real session**: Reconcile `UI_STRINGS["es"]` with `add-spanish-support` (`i18n.py`) after native review, and execute a live `prototype generate` + Chromium QA + `ingest-feedback` leg on a real Spanish session.
3. **Actor/epic scope option**: Implement `--actor <id>` / `--scope <epic/subject>` pre-Stage-1 filtering (`out_of_scope_audit` in `prototype_coverage.json`) so large enterprise specifications exceeding 12 distinct UI screens can be prototyped deeply one slice at a time.
4. **Firefox and Safari interactive verification**: Run end-to-end interactive verification (`comment mode`, `localStorage` persistence, `Blob` JSON download + fallback) in Firefox and Safari and remove or narrow the `"unverified_browsers"` metadata banner accordingly.

---

## 7. Promotion Plan, Merge Plan & Owner Decisions Needed

### Preserved Prototype Stack & Shared-Directory Inspection
- All five stack commits are preserved inside `prototype-wt` with annotated tags (create/verify from `prototype-wt` ONLY):
  1. `prototype-pr1-ir` -> `931af22` (PR1: `add-prototype-ir`)
  2. `prototype-pr2-renderer` -> `88ee2f9` (PR2: `add-prototype-renderer`)
  3. `prototype-pr3-authoring` -> `051fe46` (PR3: `add-prototype-authoring`)
  4. `prototype-pr4-feedback` -> `b24406f` (PR4: `add-prototype-feedback`)
  5. `prototype-pr5-q7` -> final `q7-verify-and-docs` tip (PR5: `q7-verify-and-docs`)
- **NEVER merge or fast-forward by the branch name `add-prototype-ir` or from `D:\Code\Ba_gpt\Ba_langchain`.** In the shared directory, `add-prototype-ir` currently points to `89190c6` (8 commits of another session's `add-spanish-support` work `835525f..89190c6` plus uncommitted workspace edits).
- **Inspection of `89190c6` (`read-from-source`)**: Commit `89190c6` (`docs(contracts): correct stale READMEs for add-spanish-support`) modifies `5` directory contracts only (`src/ba_agent/{artifacts,roles,server,tools,web}/README.md`) — **0 files in `89190c6` touch the prototype stack**. Across the full `931af22..89190c6` Spanish series, exactly `3` files overlap with the prototype stack: `docs/e2e_pending.md`, `src/ba_agent/cli.py`, and `src/ba_agent/server/app.py` (plus future reconciliation of `UI_STRINGS["es"]` with `i18n.py`).

### Merge Plan (Spanish Series Merged onto `main` First)

**Assumptions & Constraints**:
- Assume the owner moves the 8-commit `add-spanish-support` series currently on `add-prototype-ir` (`835525f..89190c6`) onto `main` and merges it first.
- **Prepare nothing in `D:\Code\Ba_gpt\Ba_langchain`**, never push or merge uninstructed, and **never merge by the `add-prototype-ir` branch name**. Operate solely from a clean worktree (`prototype-wt` or a dedicated rebase worktree) using tags `prototype-pr1-ir`..`prototype-pr5-q7`.

#### 1. Approved Rebase Strategy Onto Post-Spanish `main` (**Owner Preference: Case A**)
- **Case A (Approved Preference — Spanish moved onto `main` without `931af22`)**:
  Rebase the full 5-slice prototype stack from `931af22^` (`04edf82`) onto the new `main` tip:
  `git rebase --onto main 04edf82 prototype-pr5-q7` (re-anchoring PR1–PR5 cleanly onto `main`).
- **Case B (Fallback if Spanish merged `931af22..89190c6` so `931af22` is already on `main`)**:
  PR1 (`prototype-pr1-ir`, `931af22`) is already in `main`; rebase PR2–PR5 via `git rebase --onto main 931af22 prototype-pr5-q7`.

#### 2. Exact Resolution Plan for the 3 Overlapping Files (`read-from-source`)
Inspection of `git diff 931af22..89190c6` vs `git diff 931af22..HEAD` confirms overlap occurs in **exactly 3 files**:
1. **`src/ba_agent/cli.py`** *(disjoint hunks; minimal or zero conflict)*:
   - Keep Spanish's `sessions` listing update (`row['language']` column at lines 126–129) AND keep prototype's module docstring, `from pathlib import Path`, `prototype` subparser (`generate` / `ingest-feedback`), and both command handler blocks.
2. **`src/ba_agent/server/app.py`** *(adjacent import + independent routes)*:
   - **Imports (line ~29)**: Keep **both** `from ..i18n import Language, parse_api_language` AND `from ..prototype_authoring import PrototypeAuthoringError, generate_prototype_for_session` alphabetically, alongside `from typing import Any, Literal` and `field_validator`.
   - **Models & Routes**: Keep all Spanish hunks (`CreateSessionRequest.language` + validator, `create_session(..., language=...)`, `_session_summary` `"language"`, `_summary_markdown` `language=state.language`) **and** all prototype hunks (`PrototypeGenerateRequest`, `app.state.prototype_in_flight = set()`, and `@app.post("/api/sessions/{session_id}/prototype")`). Both share `state.language` seamlessly (`resolve_session_language` reads `state.language`).
3. **`docs/e2e_pending.md`** *(overlapping `## Pending` and count line)*:
   - Keep Spanish's `HIGH` entry `a07a7d0` if still pending after Spanish merges; drop `8894a73` (cleared on prototype side by `ba-20261213-173600-dedbfe`); retain prototype's `ba-20261213-173600-dedbfe` and `proto-e2e-40f2707-20261214` rows in `## Verified`; keep `## Pending` clean for the prototype entries cleared at `40f2707` (updating only post-leg docs/commit SHA if any new code/doc entry exists); and recompute the exact `Unverified HIGH entries` & `Pending entries` summary counts.

#### 3. Per-Slice Isolated Tier 2 Checklist (with `typst.exe`)
After rebasing PR1–PR5 (or PR2–PR5 in Case B) onto post-Spanish `main`, verify **every slice independently** in a clean detached worktree (`git worktree add --detach D:\Code\Tools\scratch\Ba_langchain\verify-slice <sha>`) with `typst.exe` available on `PATH`, `PYTHONPATH=<worktree>\src`, and `BA_CONFIG`/`BA_EVAL_ENABLED`/`BA_EVAL_DIR` unset:
1. `ruff check src tests scripts` (or `scripts/eval/ps2` on PR5) -> `exit 0`
2. `ruff format --check src tests scripts` -> `exit 0`
3. `mypy src` -> `exit 0`
4. `python scripts/config_audit.py` -> `exit 0`
5. `python scripts/check_workspace.py --strict` -> `exit 0`
6. `openspec validate --all --strict` -> `exit 0`
7. `python -m pytest -rs -q` -> `exit 0` (only `tests/test_units.py:3907` expected skip if AutoGen reference repo is absent; Graphviz byte-hash golden runs on Windows `16.1.0`/`16.1.3` and skips on other platforms/versions)
Clean up with `git worktree remove` after each slice, then merge slices consecutively onto `main` (`--ff-only`).

#### 4. Single Post-Merge OpenSpec Archive Commit
Once the final prototype slice (`prototype-pr5-q7`) is merged onto `main`:
- Archive all 4 prototype OpenSpec changes in **one single commit** using `openspec-archive-change`:
  1. `add-prototype-ir`
  2. `add-prototype-renderer`
  3. `add-prototype-authoring`
  4. `add-prototype-feedback`
- Re-run `openspec validate --all --strict` (must exit `0`) and full Tier 2 before finishing.

### Spike Asset Promotion Status (`tested`)
- **Promoted to `scripts/eval/ps2/`**: `specs.py` (all `10` synthetic specs: `6` original `PS2_CASES` + `4` held-out `PS2_HELDOUT_CASES`), `thresholds.md`, and `runner.py` pointing strictly at shipped `src/ba_agent/` (`B_ir` only, zero `src -> scripts` imports enforced by `tests/test_ps2_promoted.py`).
- **Not promoted (`spike-prototype-ps2` only)**: `daisyui_llms.txt`, `daisyui_llms.sha256`, `a_html_check.mjs`, and `prompts.py`. The **`A_html` baseline is NOT reproducible from the promoted code** because its pinned `daisyui_llms.txt` remains on scratch branch `spike-prototype-ps2` (`239e191`).

### Decisions Needed from Owner
1. **T4 Human Rubric & Flip/Enable Gate**: Rate 3 prototypes (incl. `outputs/ba-20261213-154051-8d667f/prototype.html`); confirm prototypes stay strictly on-demand (no default auto-enable).
2. **Non-UI 25-Row Audit Verdict**: Review the 25 sampled `non-ui` classifications above (notably boundary cases such as `FR-009` read-only role, `US-020`/`US-022` countersignature, `FR-147` workflow transition) to confirm `"non-ui"` scope matches stakeholder expectations.
3. **Merge Coordination**: Confirm when to execute Case A (`git rebase --onto main 04edf82 prototype-pr5-q7`) after Spanish lands on `main` (keeping `D:\Code\Ba_gpt\Ba_langchain` untouched). *(Item 3 Graphviz drift resolved via `VALIDATED_GRAPHVIZ_VERSIONS = ("16.1.0", "16.1.3")` in `93fe66a`.)*
