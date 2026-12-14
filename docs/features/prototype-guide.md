# Stakeholder & BA Guide — Interactive Prototypes (On-Demand)

This guide explains how to generate an offline clickable HTML prototype from a completed specification, share it with stakeholders, collect structured comments, and ingest feedback back into the session output folder without mutating the specification state database.

> [!NOTE]
> Prototype generation is **on-demand only** and does not alter existing FSD/PDF/HTML deliverables or `SessionState`. Customer-wide enablement stays gated on T4 rubric sign-off.

---

## 1. Generating a Prototype

Once an interview session reaches `Phase.DONE`:

```bash
# CLI (from repo root, local model running)
python -m ba_agent prototype generate <session-id>

# Optional flags:
#   --skin wireframe|plain
#   --lang en|es
#   --review        (runs optional self-review; disabled by default)
```

Or trigger via the web API:

```http
POST /api/sessions/<session-id>/prototype
```

*(The HTTP endpoint returns `409 Conflict` if a workflow task or another prototype run is already active for that session.)*

Four flat artifacts are written alongside the specification deliverables in `outputs/<session-id>/` and automatically included in **Download all (.zip)** (`GET /api/sessions/<session-id>/export`):

| File | Purpose |
|---|---|
| `prototype.html` | Single self-contained offline prototype (`wireframe` or `plain` theme, closed-vocabulary interactive states & modal dialogs, Graphviz screen-flow overview SVG, zero network requests) |
| `prototype_ir.json` | Canonical JSON Prototype IR |
| `prototype_coverage.json` | Deterministic coverage counts (`shown`, `noted`, `non-ui` audit list, `gap`) |
| `prototype_metadata.json` | Model ID, renderer & `daisyUI 5.8.3 (MIT)` versions, IR/HTML SHA-256 hashes, QA gates, Chrome version, and open T4 status |

Every generated `prototype.html` displays a deterministic coverage summary banner (`#proto-coverage-note`) at the top of the main view:

> *Shows X of Y requirements; Z are not shown because they are not interface behaviour.*

All `non-ui` classifications (`Z`) and the planner's one-line rationale for each row are listed inside the requirements panel (`#proto-req-box` under **Not shown as interface behaviour (Z)**) and recorded in `prototype_coverage.json`. Note that in `prototype_coverage.json`, **`"shown"` means referenced by at least one non-note element's `req_refs` (set membership) — it does not mean the behaviour itself is interactively demonstrated or simulated**. Any `US-` user story that Stage 1 originally marked `"non-ui"` is reclassified in code to `"noted"` (`forced_noted: true`) with its original rationale preserved in `non_ui_audit`. If the 12-screen cap (`prototype.max_screens: 12`) leaves any `UI`-relevant requirements uncovered (`gap_count > 0`), the banner switches to a yellow warning and appends:

> *Partial coverage: covers N of M UI-relevant requirements (G uncovered in this K-screen view; see prototype_coverage.json).*

When a wide or large screen flow exceeds the flow diagram budget (`737.0 pt` / `24` nodes), the **Screen Flow Overview** deterministically collapses tail/sibling screens into a customer-readable `"+N more screens"` node and renders an on-page clickable **Additional screens not expanded in this diagram** list below the SVG (backed by `prototype_metadata.json["flow_ledger"]`).

---

## 2. Sending `prototype.html` to a Stakeholder

Send **`prototype.html` alone** (or the full `.zip` bundle from **Download all**).

- **Offline & zero network**: CSS (`daisyUI 5.8.3`, MIT), layout styles, screen-flow SVG, and interaction JS are all inline behind `Content-Security-Policy: default-src 'none'`.
- **Two ways to open**:
  1. Double-click `prototype.html` directly from disk (`file://...`).
  2. Serve from the local app route `/api/artifacts/<session-id>/prototype.html`.

---

## 3. Stakeholder Review & Exporting Feedback

1. **Navigate screens**: Use the left sidebar **Screens** list or click interactive buttons/links (`goto` actions) and **Screen Flow Overview**.
2. **Inspect states**: Use the top sticky **State** dropdown (`default`, `empty`, `loading`, `error`) to preview alternate states declared on each screen.
3. **Comment on any element**:
   - Click **Comment mode** in the sticky top bar (elements highlight with dashed outlines).
   - Click the element or section you want to annotate.
   - Choose a kind (`change`, `question`, `bug`, `approve`), enter your comment, and click **Save**.
4. **Export `feedback.json`**:
   - Click **Export feedback.json** in the top bar to download `<prototype-id>-feedback.json`.
   - **Strict `file://` fallback**: If a browser blocks Blob downloads or `localStorage` under `file://`, expand **Copy feedback (JSON fallback)** at the bottom of the page and click **Copy feedback** (or copy from the read-only text box) into a `.json` file.

---

## 4. Ingesting Feedback Back Into the Session Folder

```bash
python -m ba_agent prototype ingest-feedback <session-id> path/to/feedback.json
```

This writes three read-only review artifacts in `outputs/<session-id>/` and **never mutates `state/ba_agent.db` (`SessionState`)**:

- `prototype_feedback_report.json` / `prototype_feedback_report.md` — groups comments by specification requirement (`req_refs`), screen, and element (`el-{screen}--{el}`), and warns clearly if the feedback file's `ir_sha256` does not match the current `prototype_ir.json`.
- `prototype_open_questions.md` — concise list of actionable questions/changes ready for BA follow-up.

---

## 5. Minimum Supported Browsers

| Browser | Status | Notes |
|---|---|---|
| Chromium / Chrome / Edge (`>= 120` / `HeadlessChrome/156.0.8078.47`) | **tested** | Rendering, CSP, comments, `localStorage`, JSON export, geometry QA verified |
| Firefox | **partially unverified** | Static wireframe layout tested in spike PS1; interactive comment mode, `localStorage`, and export are **unverified** (use the **Copy feedback** fallback if restricted) |
| Safari (macOS / iOS) | **unverified** | Not tested; treat rendering and `file://` export behaviour as unverified |

---

## 6. Known Limitations & Future Scoping Proposal

- **No auto-enable / no default flip**: Feature remains strictly on-demand (`prototype.skin: wireframe`, `max_screens: 12`, `max_fix_rounds: 2`, `review: false`) while T4 human rubric evaluation remains open.
- **Shared-model caveat (`prototype.review`)**: Enabling `prototype.review: true` runs grounded self-review on the **same local model** (`Qwen4-35B-A3B`) that authored the IR; catch rate should be treated as optimistic.
- **Spanish UI strings**: Draft `UI_STRINGS["es"]` labels require native-speaker review and reconciliation with `add-spanish-support` (`i18n.py`) before merging localization.
- **Proposed large-spec scoping (not yet implemented)**: PS2 benchmarks covered small synthetic specs; on real 186–273 coverage-row sessions, Qwen4 packed UI workflows into 10–12 screens by classifying backend/metrics rows as `non-ui`. For specs with >12 distinct UI screens, a future OpenSpec change should add `--actor <id>` or `--scope <epic/module>` filtering before Stage 1 outline planning so `max_screens=12` can focus deeply on one role or workflow slice at a time.
