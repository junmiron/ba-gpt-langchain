# Consolidated EGM Code Review Report: `Ba_langchain` vs. `TFM_BA_GPT`

**Target:** `Ba_langchain` (repo root)  
**Reference Baseline:** `TFM_BA_GPT` and `TFM_BA_GPT/examples/sample_session`  
**Date:** 2026-11-28

## Reviewer Status

| Reviewer Persona | Scope | Status |
| :--- | :--- | :--- |
| `egm-codebase-details` (Artifact & PDF Pipeline Auditor) | HTML, Typst PDF, ReportLab fallback, Mermaid rendering, QA gate | completed |
| `egm-design` (Workflow & Latency Design Critic) | State machine, triggers, loops, ModelGateway, call/latency economics | completed |
| `egm-codebase-details` (Agent & Prompt Design Auditor) | All 15 prompts, roles, schemas, RAG wiring, `spec.py` assembly & lint | completed |
| `egm-zoom-out` (Skeptical Architecture Reviewer) | High-altitude simplification, YAGNI audit, minimal target architecture | completed |
| `egm-inventive-catalyst` (TRIZ Architecture Catalyst) | Contradiction analysis across latency, simulator honesty, diagrams, and ledger/prose | completed |
| `egm-design` (LangGraph Design Critic) | LangGraph vs. `WorkflowEngine`, `store.py`, `runtime.py`, `interrupt()`, `Send()` | completed |
| `egm-zoom-out` (LangGraph Zoom Out Reviewer) | Root-problem alignment, YAGNI audit, `test_architecture_rules.py` | completed |

---

## Executive Comparison & Quantitative Evidence

### Artifact & Session Comparison (`TFM_BA_GPT` Reference vs. `Ba_langchain`)

| Dimension | `TFM_BA_GPT` (`TFM_BA_GPT/examples/sample_session`) | `Ba_langchain` (`outputs/ba-20261126-191505-26f6bf` & [11-confirmation-loop-benchmark.md](11-confirmation-loop-benchmark.md)) |
| :--- | :--- | :--- |
| **Live Simulated Wall Time** | ~44m (93 agent messages, 18 answers; separate remote `opencode` human lane) | **48m 32s** (98 calls, 1.335M prompt chars, 21 answers) up to **3h 09m** (Arm D with confirmation pass ON) |
| **Spec Depth & Body TBDs** | 99.8 KB spec, ~60+ FRs / 59 NFRs, **0 body TBDs** (5 TBDs only in sign-off table), ~12 open items | 44–65 KB spec, **3 FRs / 0 NFRs / 1 INT / 0 KPI** (sample run), **134–199 body TBDs**, 39–66 open items |
| **PDF Diagrams** | Readable `<text>` vector labels (`htmlLabels: false`), stage/rank graph split with `Ref A` flags, bundled Inter 4.1 font | **Completely blank boxes** (`foreignObject: 54, <text: 0`), diamonds sliced mid-shape, negative `viewBox` unscaled, stale pre-revision SVGs |
| **HTML Diagrams** | Unique `tfm-*` SVG IDs, scrollable `figure.diagram` containers (`max-height: 760px`), natural readable width | Duplicate `id="my-svg"` CSS/filter collisions, `max-height: 70vh` squishes flowchart to ~175px wide, no iframe isolation, stale SVGs |
| **PDF Typography & Tables** | Bundled Inter 4.1 sans-serif, crisp non-hyphenated tables, working zebra stripes, clean cover + Contents | Falls back to Libertinus Serif, broken all-gray zebra fill (`y / 2 * 2 == y`), duplicate cover/title block with black bar, leaked `_..._` underscores, justified/hyphenated narrow cells |
| **Governance & Traceability** | Missing Appendix A traceability matrix; simpler 3-column KPI table; analyst assumptions promoted without origin tags | **Superior** structured tables (§1.3, §2.1, §2.3, §6.2, §6.4, 8-col §10.1 KPIs, §11.5–11.6, Appendix A), deterministic SQLite state, ledger-owned IDs |

### Reconciled Phase-by-Phase Latency Breakdown (`ba-20261126-191505-26f6bf`)

Because [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L209-L222) calls `_record_metrics` *after* the step handler mutates `state.phase`, `outputs/ba-20261126-191505-26f6bf/metadata.json` (`metrics.by_phase`) shifts every phase's cost onto its successor:

| Reported `by_phase` Key | Reported Calls / Wall | Actual Producer(s) | Attribution Defect |
| :--- | :--- | :--- | :--- |
| *(intake missing)* | 0 / 0s | `_step_plan` (1 call) | Mutated `phase -> INTERVIEW` before `_record_metrics` |
| `interview` | 32 / 387.3s | 1 `plan` + 1 `Q1 next_question` + 10×3 (`human` + `triage` + `probe`) | `probe` chained Q2–Q10; worst-case without chaining is 4 calls/Q |
| `clarify` | 11 / 191.6s | 2 `gap_analysis` + ~4–5 gap Qs × 2 (`human` + `triage`) | Up to 22 calls in worst case (2 rounds × 5 gaps) |
| `summary` | 2 / 23.6s | `approver` rejection #1 + clarify/approval exit | Rejection routed to `SUMMARY` |
| `approval` | 2 / 158.9s | **2× `_step_summary`** (`summarise` calls, ~79s each) | `_step_summary` mutated `phase -> APPROVAL` before recording |
| `draft` | 13 / 260.1s | 1 `approver` sign-off + **6 review Q answers × 2 (`human` + `triage`)** | `_record_answer` mutated `phase -> DRAFT` on every review reply |
| `review` | **34 / 1,557.6s** | **10 initial `_step_draft` calls + ~22 thrashing re-draft calls + 2 `critic` calls** | **53.5% of total runtime** was drafting and per-answer re-draft thrashing |
| `diagram` | 1 / 68.8s | **Final `critic` call** | `_step_review` mutated `phase -> DIAGRAM` |
| `deliver` | 3 / 264.1s | **`_step_diagram`** (`generate` + 2× `review_diagram`) | `_step_deliver` makes 0 LLM calls; its own PDF/HTML wall time is unrecorded |

### Visual Evidence (Reference vs. `Ba_langchain`)

**1. PDF Diagram Comparison (`cur_p13.png` vs. `ref_p45.png`)**

![Ba_langchain PDF diagram page 13: blank flowchart boxes caused by mmdc foreignObject HTML labels and diamond sliced at band boundary](assets/12-egm-review/cur_p13.png)

![Reference TFM_BA_GPT PDF diagram page 45: crisp selectable vector text labels from htmlLabels: false and clean stage framing](assets/12-egm-review/ref_p45.png)

**2. PDF Cover, Table & Typography Comparison (`cur_p4.png`, `cur_p21.png` vs. `ref_p7.png`)**

![Ba_langchain PDF page 4: duplicated title block after cover page, solid black empty header bar, Libertinus Serif fallback, and all-gray zebra rows](assets/12-egm-review/cur_p4.png)

![Ba_langchain PDF page 21: leaked raw _TBD: ..._ underscores, hyphenated justified narrow cells, and orphaned table fragment](assets/12-egm-review/cur_p21.png)

![Reference TFM_BA_GPT PDF page 7: Inter 4.1 typography, non-hyphenated left-aligned requirement tables, and clean alternating row shading](assets/12-egm-review/ref_p7.png)

---

## Prioritized Findings (Blockers → Majors → Nits)

### Domain A — Diagrams (HTML & PDF)

#### CR-01 · PDF flowchart labels render completely blank (`<foreignObject>` dropped by Typst) — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/mermaid_utils.py`](../../src/ba_agent/mermaid_utils.py#L277-L282), [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L527-L534), `outputs/ba-20261126-191505-26f6bf/process_diagram_1.svg` (`foreignObject count: 54`, `<text count: 0`)
* **Discrepancy Description:** `render_svg_local` runs `mmdc` without `-c <config>`. Mermaid defaults to `htmlLabels: true` for flowcharts, emitting `<foreignObject>` XHTML labels. Typst's SVG engine drops `<foreignObject>`, rendering every flowchart box blank. `_shape_bboxes` in `typst.py` also ignores `<foreignObject>`, blinding `_ink_profile()` to all flowchart text.
* **Rationale & Recommendation:** Pass a Mermaid config JSON (`-c`) with `{"htmlLabels": false, "flowchart": {"htmlLabels": false, "rankSpacing": 20, "nodeSpacing": 12}}` as `TFM_BA_GPT/mcp_servers/Final_deliverable_MCP_server/typst_render.py` (`511-554`) does, emitting native `<text>` elements.

#### CR-02 · Negative `viewBox` origins, discarded `origin_y`, missing root `height`, and geometric slicing break PDF diagrams — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L343-L348), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L563-L709), `outputs/ba-20261126-191505-26f6bf/process_diagram_2.svg`, `outputs/ba-20261126-191505-26f6bf/process_diagram_1_band_1.svg`
* **Discrepancy Description:**
  1. `svg_native_size()` and `_crop_svg()` match `[0-9.]+` instead of `[-\d.]+`, failing on `sequenceDiagram` SVGs like `process_diagram_2.svg` (`viewBox="-50 -10 1254.5 1055"`) so scaling and banding are skipped.
  2. `prepare_diagrams()` builds `cut_rows` in `[0, height]` instead of `[origin_y, origin_y + height]`, and `cut_ink()` ignores `origin_y`.
  3. `_crop_svg()` skips setting `height` when the root `<svg>` has no `height` attribute (`if 'width="' not in root:` is false because `width="100%"` was already replaced), leaving `process_diagram_1_band_1.svg` with no `height` attribute and stale `style="max-width: ..."`.
  4. Geometric slicing cuts connectors mid-stroke and varies band heights wildly (`band_3` shrunk to `width: 80.5%` while `band_1`/`band_2` are `100%`).
* **Rationale & Recommendation:** Reuse `_svg_viewbox()` (`[-\d.]+`), track `(origin_x, origin_y, width, height)` consistently, always write explicit `width` and `height` attributes while stripping `max-width`, and port `TFM_BA_GPT/mcp_servers/Final_deliverable_MCP_server/diagram_split.py` so tall flowcharts split by subgraph/rank with paired `Ref A` off-page connector flags.

#### CR-03 · Stale pre-revision SVGs and PNGs shipped after Mermaid review revises code — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L1356-L1372), [`src/ba_agent/roles/diagram.py`](../../src/ba_agent/roles/diagram.py#L93-L126)
* **Discrepancy Description:** `generate_diagrams()` renders `item["svg"]` and `item["png_path"]` before `review_diagram()` runs. When `_step_diagram()` applies `verdict["revised_code"]`, it updates `item["code"]` without re-rendering SVG or PNG. Verified in `outputs/ba-20261126-191505-26f6bf`: both `process_diagram_1.svg` and `process_diagram_2.svg` (plus HTML/PDF) show pre-revision labels and structure while `.mmd` files carry revised code.
* **Rationale & Recommendation:** Move SVG/PNG rendering in `_step_diagram()` to run *after* the revision loop finishes, and store a `code_sha256` with each rendered SVG for QA freshness verification.

#### CR-04 · HTML diagrams lack isolated frame/iframe, unique SVG IDs, scroll/zoom, and sanitization — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/html.py`](../../src/ba_agent/artifacts/html.py#L66-L68), [`html.py`](../../src/ba_agent/artifacts/html.py#L312-L319), [`src/ba_agent/sanitize.py`](../../src/ba_agent/sanitize.py#L172-L204)
* **Discrepancy Description:**
  1. Multiple inline SVGs share `id="my-svg"` and `#my-svg` `<style>` blocks, causing diagram 2's styles and markers to collide with diagram 1.
  2. `figure svg { width: 100%; max-height: 70vh; }` crushes tall flowcharts (`648 x 2583`) down to ~175px wide.
  3. `sanitize_svg()` is never called by `html.py` (and would strip `<style>` and `<foreignObject>` if called naively).
  4. All `<figure>` elements are dumped together above detached `<details class="mermaid-src">` blocks.
* **Rationale & Recommendation:** Isolate each diagram in its own viewport (either a sandboxed `<iframe srcdoc="...">` with pan/zoom/fit controls + `@media print` fallback, or a namespaced `figure.diagram` container with `overflow: auto`), namespace `my-svg` per diagram, pair each diagram directly with its title and `<details class="mermaid-src">`, and apply safe sanitization once `htmlLabels: false` is enabled.

---

### Domain B — PDF Rendering & QA Pipeline

#### CR-05 · Typst zebra table fill condition is always true (`y / 2 * 2 == y`) — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L259), `outputs/ba-20261126-191505-26f6bf/functional_specification.typ`
* **Discrepancy Description:** `/` in Typst is floating-point division, so `y / 2 * 2 == y` is true for every row `y`, painting every body row gray (`#f6f8fa`).
* **Rationale & Recommendation:** Replace with `calc.even(y)` (or `calc.rem(y, 2) == 0`).

#### CR-06 · Raw `_italic_` underscores leak verbatim into both PDF and HTML — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L131-L162), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L204), [`src/ba_agent/artifacts/html.py`](../../src/ba_agent/artifacts/html.py#L108-L114), [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L470)
* **Discrepancy Description:** `spec.py` emits `_TBD: ..._` and `_Mermaid source — ..._` in 25+ places. Neither `typst.py` (`inline_markdown`, `_INLINE_TOKEN_RE`) nor `html.py` (`_inline`) converts `_..._` italics (`inline_markdown` escapes `_` to `\_` before emphasis parsing).
* **Rationale & Recommendation:** Support word-boundary `_italic_` (`(?<!\w)_([^_\s][^_]*?)_(?!\w)`) in both renderers while preserving intra-word `snake_case`.

#### CR-07 · Broken Typst code blocks, inline code, links, and invalid string escapes — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L136-L137), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L160-L161), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L201), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L291)
* **Discrepancy Description:**
  1. `raw(block: true, ...)` (L291), `raw(...)` (L160), and `link("\2", \1)` (L161) are emitted in markup mode without `#` (and `link` omits `[...]` around body text), printing literal source syntax in PDFs.
  2. `_typst_string()` calls `_escape()` inside Typst double-quoted strings, generating illegal escapes (`\#`, `\$`, `\_`) that cause Typst compilation to fail and fall back to ReportLab whenever titles, headers, or code contain `#`, `$`, or `_`.
* **Rationale & Recommendation:** Fix `_typst_string()` to escape only `\\`, `"`, `\n`, `\r`, `\t`; tokenize inline Markdown cleanly and prefix markup calls with `#` (`#raw(...)`, `#link("...")[...]`).

#### CR-08 · Unescaped Typst markup characters (`//`, `@`, `<`, `>`, `[`, `]`, `*`, `~`) corrupt or crash compilation — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L131-L133)
* **Discrepancy Description:** `_escape()` only escapes `\`, `#`, `$`, `_`. Any `https://...` or `//` starts a Typst line comment and truncates the rest of the line; `@` in emails triggers citation lookup failures; `<role>` parses as a label; stray `[` / `]` / `*` cause syntax errors.
* **Rationale & Recommendation:** Escape all Typst markup metacharacters on plain-text segments after tokenizing inline Markdown (or convert via `pandoc`).

#### CR-09 · Duplicate cover/title block and solid black empty table header bar in PDF and HTML — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L321-L337), [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L80-L96), [`src/ba_agent/artifacts/html.py`](../../src/ba_agent/artifacts/html.py#L285-L296)
* **Discrepancy Description:** `assemble_spec()` prepends `render_title()` (H1 + H2 + headerless `| | |` table). Both `typst.py` and `html.py` build their own cover from `cover_fields()`, then render `render_title()` again into the body — polluting the PDF TOC and drawing a solid black empty header bar (`<th></th>`) above the metadata table.
* **Rationale & Recommendation:** Strip the leading `render_title()` block when rendering HTML and Typst bodies (keeping it in `functional_specification.md`), and suppress empty `<thead>`/`table.header` rows when all header cells are blank.

#### CR-10 · Degraded PDF typography: missing bundled Inter font, justified/hyphenated narrow table cells, unpadded rows — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L64-L65), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L99), [`typst.py`](../../src/ba_agent/artifacts/typst.py#L258-L264)
* **Discrepancy Description:** `_TEMPLATE` specifies no `font:` and no fonts exist under `vendor/fonts/`, falling back to `Libertinus Serif` instead of reference Inter 4.1. Global `#set par(justify: true)` applies inside narrow 6–8 column tables without `hyphenate: false`, breaking words across lines (`ment to confirm`). `#outline` lacks `indent: 0.6em`, and `_table_to_typst` does not pad/clamp ragged rows to `len(header)`.
* **Rationale & Recommendation:** Bundle SIL-OFL Inter fonts, set `#set text(font: ("Inter", ...))`, add `#show table: set text(size: 8.5pt, hyphenate: false)` and `#show table: set par(justify: false)`, add `indent: 0.6em`, and normalize table row lengths.

#### CR-11 · Wrong document status and run status stamped into delivered artifacts — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L1396-L1424), [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L271-L277), [`src/ba_agent/export.py`](../../src/ba_agent/export.py#L64-L124)
* **Discrepancy Description:** `write_deliverables()` and `build_metadata()` execute before `state.phase = Phase.DONE` and `state.status = RunStatus.DONE` are set. Finished artifacts ship with `Status: Draft — awaiting approval` and `metadata.json` records `"phase": "deliver", "status": "running"`.
* **Rationale & Recommendation:** Set `phase = DONE` / `status = DONE` (or pass explicit `delivering=True`) before assembling final cover metadata and `metadata.json`.

#### CR-12 · QA gate blind spots (`pdf_qa.json` reports `"ok": true, "warnings": []` on broken deliverables) — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/artifacts/qa.py`](../../src/ba_agent/artifacts/qa.py#L25), [`qa.py`](../../src/ba_agent/artifacts/qa.py#L100-L218), [`src/ba_agent/export.py`](../../src/ba_agent/export.py#L230)
* **Discrepancy Description:** `qa.py` does not check for `<foreignObject>` in PDF SVGs, SVG-vs-code freshness hashes, leaked `_..._` / `raw(` / `link(` / Mermaid syntax, rendered PDF images/fonts (`pymupdf`), or duplicate `id="my-svg"` in HTML. `export.py` L230 also returns `ok: True` when no PDF engine produces a file.
* **Rationale & Recommendation:** Add those checks to `audit_pdf()` and `audit_html()`, and fail `ok` on `diagram_render_failures` or missing PDF output.

#### CR-13 · Escaped pipes `\|` split table columns in both HTML and Typst renderers — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L396), [`src/ba_agent/artifacts/html.py`](../../src/ba_agent/artifacts/html.py#L117-L118), [`src/ba_agent/artifacts/typst.py`](../../src/ba_agent/artifacts/typst.py#L165-L166)
* **Discrepancy Description:** `spec.py` escapes literal pipes in cells as `\|`, but both `_cells()` implementations split naively on `|` with `.split("|")`, splitting single cells across columns.
* **Rationale & Recommendation:** Split with `re.split(r"(?<!\\)\|", ...)` and unescape `\|` to `|`.

#### CR-14 · ReportLab fallback fidelity regressions — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/artifacts/reportlab_pdf.py`](../../src/ba_agent/artifacts/reportlab_pdf.py#L28-L32), [`reportlab_pdf.py`](../../src/ba_agent/artifacts/reportlab_pdf.py#L155-L257)
* **Discrepancy Description:** Fallback dumps raw `mermaid` fences into the PDF body, double-escapes SVG fallback XML (`&lt;`), ignores `_italic_`/code/links, omits table `colWidths` and zebra styling, appends diagrams at the end, and drops `<foreignObject>`.
* **Rationale & Recommendation:** Either skip `mermaid` fences and align layout/table widths with `typst.py`, or adopt `TFM_BA_GPT`'s auto-downloading portable `typst` binary so Typst is always present.

---

### Domain C — Workflow Engine, State Machine & Live-Session Latency

#### CR-15 · Per-answer re-entry into `_step_draft` + uncleared coverage/issue hints causes massive re-draft thrashing — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L358-L363), [`workflow.py`](../../src/ba_agent/workflow.py#L949-L992), [`workflow.py`](../../src/ba_agent/workflow.py#L1687-L1721)
* **Discrepancy Description:**
  1. When `_step_review` queues multiple `purpose="review"` questions, `_record_answer` transitions `state.phase = Phase.DRAFT` immediately after the *first* answer instead of draining the review queue first.
  2. `_step_draft` skips a section only when `(state.sections.get(id) or "").strip() and not hint`. `_fix_hint_for` prepends `_coverage_hint_for` (non-empty whenever counts are below target 25/12/5) and reads `state.open_issues` (never cleared after drafting). Thus every queued review answer triggers a full multi-section re-draft (~22 wasted calls / ~20+ min in the sample run).
* **Rationale & Recommendation:** Drain all queued `purpose="review"` questions in `Phase.REVIEW` while accumulating `dirty_sections`, then transition to `Phase.DRAFT` once. Separate regeneration triggers (`section_id in dirty_sections`) from contextual prompt hints, and clear consumed `open_issues`.

#### CR-16 · Critic `section_id` format mismatch silently kills internal auto-fix, `fix_hint` injection, and confirmation targeting — Severity: 🔴 Blocker
* **Affected Scope:** [`prompts/critic.md.j2`](../../prompts/critic.md.j2#L27-L39), [`src/ba_agent/schemas.py`](../../src/ba_agent/schemas.py#L673-L674), [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L1050-L1054), [`workflow.py`](../../src/ba_agent/workflow.py#L1715-L1721), `outputs/ba-20261126-191505-26f6bf/metadata.json` (`open_issues`)
* **Discrepancy Description:** Every critic issue in `metadata.json` emitted full headings (`"11. Integrations and External Systems"`) instead of canonical IDs (`"integrations"`). `Issue` has no validator mapping titles back to IDs, so `SECTION_BY_ID.get(i.section_id)` returns `None`, internal auto-fixes never run, `fix_hint`s never match in `_fix_hint_for`, and confirmation pass `row.target in SECTION_BY_ID` checks fail. Similarly, 8 `LintFinding` types in `spec.py` emit `section_id=""`.
* **Rationale & Recommendation:** Add a `@field_validator("section_id", mode="before")` on `Issue` normalizing titles via `section_id_for_title()`, constrain the schema, and populate `section_id` on all `LintFinding` instances.

#### CR-17 · `QuestionState.resolved` omits `not_applicable`, causing infinite deadlock on N/A answers — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/schemas.py`](../../src/ba_agent/schemas.py#L888-L890), [`schemas.py`](../../src/ba_agent/schemas.py#L1025-L1028), [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L298-L302)
* **Discrepancy Description:** `workflow.py` records N/A replies with `answer=None, skipped=False, not_applicable=True`, but `QuestionState.resolved` checks only `self.answer is not None or self.skipped`. `state.current_question` keeps returning the same question, stalling `_step_clarify` and looping in simulation.
* **Rationale & Recommendation:** Update `QuestionState.resolved` to `return self.answer is not None or self.skipped or self.not_applicable`.

#### CR-18 · Phase metrics are systematically misattributed by one phase — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L205-L224), [`workflow.py`](../../src/ba_agent/workflow.py#L1759-L1776), [`src/ba_agent/export.py`](../../src/ba_agent/export.py#L98-L145)
* **Discrepancy Description:** `_record_metrics` reads `state.phase.value` after the step handler has already transitioned `state.phase` to the next phase, misattributing every single-step and transition call. `metadata.json` is also written inside `_step_deliver` before `_record_metrics` updates it.
* **Rationale & Recommendation:** Capture `step_phase = state.phase.value` before invoking the handler and pass it explicitly to `_record_metrics`; tag simulated-human calls separately.

#### CR-19 · Confirmation deadline skips remediation cycles, untargeted rows starve the queue, and `unexplained_tbd_removals` sign is inverted — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L1188-L1198), [`workflow.py`](../../src/ba_agent/workflow.py#L1242-L1288)
* **Discrepancy Description:**
  1. `_confirmation_deadline_hit` runs before the `touched_sections` remediation check, discarding answered gaps (`fix_cycles=0` in Arm D despite 4 touched sections).
  2. `_enter_confirmation` queues rows in raw order instead of putting `row.target in SECTION_BY_ID` first.
  3. Line 1288 computes `max(0, (-conf.tbd_delta) - conf.closed)` — negating `tbd_delta` so unexplained removals read `0` and TBD additions read as removals.
* **Rationale & Recommendation:** Gate only *new asks* on the deadline so answered sections still regenerate, sort targeted rows first, and fix line 1288 to `max(0, conf.tbd_delta - conf.closed)`.

#### CR-20 · Structural call-count fan-out & single-lane thinking-model serialization (>2× latency) — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L140-L187), [`src/ba_agent/models.py`](../../src/ba_agent/models.py#L185), [`src/ba_agent/context.py`](../../src/ba_agent/context.py#L26-L81), [`config.yaml`](../../config.yaml#L40-L86)
* **Discrepancy Description:** Every interview question takes 3–4 serial structured calls (`next_question` + `human` + `triage` + `probe`), `DRAFT` runs 10 sequential section calls each replaying the entire ledger (1.335M prompt chars, 6.6:1 input/output ratio), and `ModelGateway` enforces a single global `Semaphore(1)` even across separate simulator endpoints while forcing JSON schema (`StakeholderAnswer`) and full thinking-token budgets on trivial roles.
* **Rationale & Recommendation:** Coalesce `triage + probe`, scope semaphores per `(base_url, model)`, use plain text for the `human` lane (and allow non-thinking fast models), slice ledger context per section, and consolidate drafting into 4–5 cohesive calls.

#### CR-21 · Critic 18k-char rotating window has >50% blind spot and never invalidates rewritten sections — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/roles/review.py`](../../src/ba_agent/roles/review.py#L46-L142), [`review.py`](../../src/ba_agent/roles/review.py#L170-L179)
* **Discrepancy Description:** Hardcoded 18,000-char cap omits >50% of a full spec per call; `critic_covered_mask` never clears bits when sections are regenerated; and `review_role.critique` inspects `state.spec_markdown` while `lint_spec` inspects `assemble_spec(state)`.
* **Rationale & Recommendation:** Pass the freshly assembled document to both, clear mask bits on dirty sections, and scale budget with `model_info.context_length`.

#### CR-22 · Singleton `ModelGateway` leaks cross-session usage, blocks rung learning, and omits token telemetry — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/models.py`](../../src/ba_agent/models.py#L189-L208), [`models.py`](../../src/ba_agent/models.py#L376-L393), [`src/ba_agent/export.py`](../../src/ba_agent/export.py#L162-L174)
* **Discrepancy Description:** `export.py` writes process-wide `gateway.usage` and `gateway.rung_counts` into each session's `metadata.json`; explicit `structured_output_rungs` bypasses `_learned_rung`; `tokens_in`/`tokens_out` are always `0`, hiding reasoning-token spend.
* **Rationale & Recommendation:** Track delta usage and actual `usage_metadata` token counts (including reasoning tokens) per step inside `SessionState.metrics`.

#### CR-23 · `_step_budget` omits confirmation steps and double-iteration simulated Q&As — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L1504-L1521)
* **Discrepancy Description:** In `--simulate-all` runs, every question takes 2 iterations of `advance()`'s loop, and confirmation adds up to 16+ iterations not counted in `_step_budget()`, risking premature `IDLE` stalls.
* **Rationale & Recommendation:** Account for `2 * (max_total_questions + confirmation_max_questions)` plus draft cycles and summary rejections.

#### CR-36 · Monolithic `_step_draft` loses all completed sections on mid-draft cancel or crash — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L943-L993), [`workflow.py`](../../src/ba_agent/workflow.py#L223)
* **Discrepancy Description:** `save_state(state)` executes only after `handler(state, emit)` returns. Because `_step_draft` generates all narrative sections, use cases, and glossary in a single handler invocation, any cancel or restart mid-draft discards 30+ minutes of completed sections on local thinking models.
* **Rationale & Recommendation:** Call `self.services.store.save_state(state)` immediately after each section, use-case block, and glossary lands.

#### CR-37 · Unfiltered `_drain_queue` cross-contaminates confirmation budgets & skipped/N/A rows stay stuck `"asked"` — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L340-L355), [`workflow.py`](../../src/ba_agent/workflow.py#L1249-L1255), [`workflow.py`](../../src/ba_agent/workflow.py#L1590-L1620)
* **Discrepancy Description:** `_step_confirmation` filters `pending` by `budget_class == "confirmation"`, marks `pending[0]` as `"asked"`, and increments `conf.asked`, then delegates to `_drain_queue` which pops `state.unasked_questions[0]` unfiltered — draining non-confirmation questions under the confirmation counter. Additionally, skipped or N/A confirmation answers bypass the `if usable:` block, leaving `row.status = "asked"` permanently.
* **Rationale & Recommendation:** Filter `_drain_queue` by `budget_class` (or pass the target `QuestionState`) and transition skipped/N/A confirmation rows cleanly.

#### CR-38 · Unsynchronized `runtime.lock` mutations & unmetered human answers — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/runtime.py`](../../src/ba_agent/runtime.py#L210-L258), [`runtime.py`](../../src/ba_agent/runtime.py#L418-L428), [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L267-L276)
* **Discrepancy Description:** `edit_ledger`, `rename_session`, and `resume` mutate `state` and write SQLite without acquiring `runtime.lock`. Separately, human `submit_answer` runs `triage` and `probe_coverage` outside `advance()`, so human answers are omitted from `by_phase` metrics while simulated answers are metered.
* **Rationale & Recommendation:** Serialize state mutations under `runtime.lock` (or reject with HTTP 409 while `runtime.busy`) and meter `submit_answer` through the same helper.

---

### Domain D — Agents, Prompts & Spec Assembly (`spec.py`)

#### CR-24 · `human.md.j2` forces "not decided" paralysis and `probe.md.j2` closes subjects empty at `asked=1` — Severity: 🔴 Blocker
* **Affected Scope:** [`prompts/human.md.j2`](../../prompts/human.md.j2#L3-L24), [`prompts/probe.md.j2`](../../prompts/probe.md.j2#L4-L9), [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L333-L399), `outputs/ba-20261126-191505-26f6bf/interview.jsonl` (`1-21`)
* **Discrepancy Description:** `human.md.j2` instructs the simulator to say *"it is not decided"* whenever the 3-sentence brief lacks specifics (20/21 answers in the sample run), receives no prior Q&A history, and gets mixed signals about the reference library. `probe.md.j2` immediately marks `covered: true` when the user does not know (closing all 10 subjects at `asked=1`), while `triage` extracts `"X is not decided"` into `FACT`/`RISK` rows, defeating `workflow.py`'s `landed` guard (`open_gaps_total: 0`) and leaving only **3 FRs, 0 NFRs, 0 KPIs**.
* **Rationale & Recommendation:** Separate BA anti-hallucination from realistic stakeholder simulation (use an explicit `ScenarioDossier` or reference-parity persona + prior Q&A history), propose confirmable industry defaults in `probe`/`question` when a stakeholder is unsure, and count only substantive requirements/decisions/concrete facts as `landed`.

#### CR-25 · Direct prompt-vs-code contradiction on `TBD` placeholders (`section.md.j2` vs. `SPEC_TEMPLATE.guidance` & `spec.py`) — Severity: 🔴 Blocker
* **Affected Scope:** [`prompts/section.md.j2`](../../prompts/section.md.j2#L8-L11), [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L78), [`spec.py`](../../src/ba_agent/spec.py#L138), [`prompts/diagram.md.j2`](../../prompts/diagram.md.j2#L15)
* **Discrepancy Description:** `section.md.j2:8` forbids `TBD`, `TODO`, and `to be confirmed` in prose, while `section.md.j2:23` injects `SPEC_TEMPLATE.guidance` from `spec.py:78,138` commanding *"mark an unknown target TBD"* and *"Mark unknowns TBD"*. The Section 4 writer obeyed `guidance`, generating 12 rows with ID `TBD — NFR ID not assigned`. Meanwhile `spec.py` injects `_TBD: ..._` across 12+ fallback renderers.
* **Rationale & Recommendation:** Enforce one unified policy: zero `TBD` in authored prose and never invent fake `TBD` ID rows; keep unresolved items in Section 14 (`OPEN-###`) and reference them cleanly.

#### CR-26 · `use_cases.md.j2` vs. `SPEC_TEMPLATE` contradiction leaves orphaned `Acceptance:` lines in Section 8 — Severity: 🔴 Blocker
* **Affected Scope:** [`prompts/use_cases.md.j2`](../../prompts/use_cases.md.j2#L19-L21), [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L112-L123), [`spec.py`](../../src/ba_agent/spec.py#L1435-L1458), `outputs/ba-20261126-191505-26f6bf/functional_specification.md` (`450-456`)
* **Discrepancy Description:** `writing.py` does not pass `section.guidance` to `use_cases.md.j2`, so `use_cases.md.j2` emits `### User Stories` with `US-01` bullets followed by indented `Acceptance:` lines. `_drop_duplicate_story_register()` strips only the `US-##` line, leaving 4 orphaned `Acceptance:` lines at the end of Section 8.
* **Rationale & Recommendation:** Strip the entire `### User Stories` subsection block (including `Acceptance:` continuation lines) cleanly or generate Section 9 without duplicating Section 8.

#### CR-27 · Section 5 persona builder corrupts titles, swaps persona bodies, and dumps 22+ unrelated bullets — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L552-L633), [`spec.py`](../../src/ba_agent/spec.py#L662-L715), [`spec.py`](../../src/ba_agent/spec.py#L910-L931), [`spec.py`](../../src/ba_agent/spec.py#L1715)
* **Discrepancy Description:**
  1. `_STAKEHOLDER_ROLE_RE` slices role names mid-word at `[:40]` (`5.1 Insurance company’s claims operations fu Persona`).
  2. `number_subsections()` strips `300` from `300 brokers Persona`.
  3. `_role_matches_heading()` matches on any single overlapping word (`len > 2`), pasting External Broker's body under `5.1` (`insurance`) and losing `5.5`'s drafted body.
  4. `_role_permissions()` injects every assumption/constraint/decision mentioning the role substring (22 bullets under `5.3`) and checks dedup before truncating to 200 chars.
* **Rationale & Recommendation:** Require atomic role titles from `summary.md.j2`, remove the 40-char truncation and leading-number stripping on role titles, use scored non-generic word matching, and filter permissions to actual access/RBAC rules.

#### CR-28 · Section 7.3 Swimlane Summary emits 16/18 `TBD` actors, 18/18 `TBD` statuses, and garbage actors — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L718-L856), [`src/ba_agent/roles/diagram.py`](../../src/ba_agent/roles/diagram.py#L38), [`src/ba_agent/context.py`](../../src/ba_agent/context.py#L134-L152)
* **Discrepancy Description:** `_lane_actor` fails on plurals and mis-parses `"Broker needs to"` as an actor; `_swimlane_rows` labels decision edges `TBD`; `Status` is hardcoded to `TBD` for all flowcharts; `_mermaid_graph` ignores `subgraph` lanes and `sequenceDiagram` edges; and `spec_excerpt` omits Sections 5, 8, and 11 from the diagrammer prompt.
* **Rationale & Recommendation:** Include Sections 5, 8, and 11 in `spec_excerpt`, emit `subgraph` lanes or structured swimlane steps alongside diagrams, and make Section 7 a real authored process narrative + canonical status model.

#### CR-29 · Wrong `source_q` stamped in Appendix A & ledger (`len(state.questions)` vs. `question.id`) — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/roles/analysis.py`](../../src/ba_agent/roles/analysis.py#L204), `outputs/ba-20261126-191505-26f6bf/metadata.json` (`140-158`)
* **Discrepancy Description:** `merge_triage` receives `q_index=len(state.questions)`. When Clarify or Review queues multiple questions at once, `FR-002` and `FR-003` (answered in Q16) falsely cite `Q19` in `metadata.json` and Appendix A.
* **Rationale & Recommendation:** Pass `question.id` explicitly from `workflow._record_answer` into `analysis.triage()`.

#### CR-30 · `lint_spec` `identifier_section_mismatch` contradicts `_nfr_rows_for_topic` on `DAT-###` — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L1101-L1115), [`spec.py`](../../src/ba_agent/spec.py#L3439-L3478)
* **Discrepancy Description:** `_nfr_rows_for_topic` places `DAT-###` items into Section 4, while `lint_spec` expects only `NFR-###` there and raises a `blocker/internal` mismatch.
* **Rationale & Recommendation:** Allow `{"NFR", "DAT"}` in Section 4 lint (or give Data requirements their own subsection/section).

#### CR-31 · `requirements_rendered(state, limit=60)` silently drops early requirements on rich specs — Severity: 🔴 Blocker
* **Affected Scope:** [`src/ba_agent/context.py`](../../src/ba_agent/context.py#L26-L34), [`src/ba_agent/roles/diagram.py`](../../src/ba_agent/roles/diagram.py#L39)
* **Discrepancy Description:** `state.requirements()[-60:]` (and `[:40]` in `diagram.py`) silently truncates `FR-001..` once total requirements exceed 60.
* **Rationale & Recommendation:** Filter requirements by section/category instead of slicing a fixed tail window.

#### CR-32 · 3,685-line `spec.py` dual-ownership & post-hoc Markdown surgery — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L55-L151), [`spec.py`](../../src/ba_agent/spec.py#L1260-L2750), [`spec.py`](../../src/ba_agent/spec.py#L3506-L3521)
* **Discrepancy Description:** Both the writer LLM and Python heuristics edit the same sections (§§2, 3, 4, 5, 6, 8, 10, 11), requiring ~2,500 lines of regex scraping, 600-line system-name NLP, `align_register_rows` collision stripping, and causing bugs: `ensure_functional_tables` discards writer framing prose; `ensure_boundary_blocks` suppresses ledger Risk/Constraint IDs when prose exists; `ensure_integration_subsections` repeats `INT-001` 4×; and `_AUTO_FILLABLE_SECTIONS` triggers false `auto_filled_subsections` warnings on static §§7 and 9.
* **Rationale & Recommendation:** Establish strict single ownership: Python renders all register tables/IDs from typed ledger objects; the writer authors only prose slots around them.

#### CR-33 · Provenance tracking (`said` / `confirmed` / `standard`) is broken — Severity: 🟡 Major
* **Affected Scope:** [`prompts/triage.md.j2`](../../prompts/triage.md.j2#L30-L36), [`src/ba_agent/schemas.py`](../../src/ba_agent/schemas.py#L503-L577), [`src/ba_agent/spec.py`](../../src/ba_agent/spec.py#L3539-L3546)
* **Discrepancy Description:** `assumptions` and `decisions` have no `origin` field; `triage` sees only `witness_knowledge_chars` (not the retrieved text), so 113/113 claims defaulted to `said`; and `summary review` decisions trigger false `ungrounded_claims` warnings.
* **Rationale & Recommendation:** Add `origin` to `AssumptionDraft`/`DecisionDraft`, pass retrieved convention topic summaries (or deterministic channel tags), and exempt `"summary review"` in `lint_spec`.

#### CR-34 · RAG wiring gaps & `glossary_corpus` truncation — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/roles/interview.py`](../../src/ba_agent/roles/interview.py#L46), [`interview.py`](../../src/ba_agent/roles/interview.py#L243-L340), [`src/ba_agent/roles/writing.py`](../../src/ba_agent/roles/writing.py#L54), [`writing.py`](../../src/ba_agent/roles/writing.py#L152-L157), [`src/ba_agent/roles/review.py`](../../src/ba_agent/roles/review.py#L184)
* **Discrepancy Description:** `probe_coverage` chains `next_question` without RAG, `options`, or length guard; `make_plan`/`next_question`/`write_section` bypass `answer_context` telemetry; `critic` reads `state.brief` instead of `state.seed` (blank in transcript mode); `glossary_corpus` slices `state.spec_markdown[:4000]`, missing all terms in §§3–12.
* **Rationale & Recommendation:** Route all RAG calls through `answer_context`, keep `next_question()` on one path, use `state.seed`, and build `glossary_corpus` across all sections.

#### CR-35 · Open-question bloat & duplicate raw-fact appends — Severity: 🟡 Major
* **Affected Scope:** [`src/ba_agent/roles/analysis.py`](../../src/ba_agent/roles/analysis.py#L131-L150), [`src/ba_agent/context.py`](../../src/ba_agent/context.py#L60-L64), [`src/ba_agent/workflow.py`](../../src/ba_agent/workflow.py#L346-L362)
* **Discrepancy Description:** Every `coverage_note` (>20 chars) becomes a permanent `OPEN-###` row (40 repetitive lines in §14); `open_questions_lines` does not exclude `status == "answered"` rows; and `_record_answer` appends raw answer prose to the ledger even after `triage` already extracted structured rows.
* **Rationale & Recommendation:** Promote `coverage_note` only after `clarify` or when nothing landed; filter out answered `open_question` rows in `context.py`; append raw prose only when `not landed`.

---

### Consolidated Nits

* **HTML syntax & fences:** [`html.py`](../../src/ba_agent/artifacts/html.py#L160) leaves sibling `<li>` tags unclosed, splits consecutive `>` lines into separate blockquotes, ignores fenced code blocks during heading scans (L280), and leaves `<details class="mermaid-src">` unstyled.
* **Typst & Mermaid polish:** [`typst.py`](../../src/ba_agent/artifacts/typst.py#L67-L69) omits level-4 heading styling, L665 omits `source_svg=svg`, and L695 leaves stale band SVGs from prior runs; [`mermaid_utils.py`](../../src/ba_agent/mermaid_utils.py#L108-L109) strips `%%{init:...}%%` directives and lacks `TFM_BA_GPT/mcp_servers/Mermaid-MCP/Mermaid-MCP.py` (`268-283`)'s `;` sequence-message fix; duplicate base64 `@font-face` WOFF2 rules bloat `deliverable.html` by ~360 KB; [`export.py`](../../src/ba_agent/export.py#L86-L88) reads `png_path` without an `.is_file()` guard.
* **Config, schema & YAGNI cleanup:** [`config.py`](../../src/ba_agent/config.py#L225-L228) comment says `3` while default is `2`, and `BA_MAX_CONCURRENCY`/`BA_REQUEST_TIMEOUT_S` (L446–455) ignore `strata`; [`config.yaml`](../../config.yaml) keeps deprecated `tbd_only_final_round`/`min_score` and `coverage:` quota-nagging floors (`min_functional: 25`, `min_non_functional: 12`); `pyproject.toml` lists unused `weasyprint>=62`; [`workflow.py`](../../src/ba_agent/workflow.py#L1448-L1500) `_record_lessons` persists unmeasured cross-session notes; [`knowledge.py`](../../src/ba_agent/knowledge.py#L932-L936) `invalidate()` skips `_vector_rows` and BM25 overlap truncates at 400 tokens; [`schemas.py`](../../src/ba_agent/schemas.py#L442-L645) and [`prompt_context.py`](../../src/ba_agent/prompt_context.py#L67-L119) docstrings/defaults lag `config.yaml`; `spec.py` keeps legacy `REP-` regexes and `src/ba_agent/roles/writing.py` (`81`) misses unnumbered headings; `prompts/glossary.md.j2` should forbid defining `FR-001`/`INT-001` or `TBD`.
* **Architecture guard-rail & LCEL boilerplate:** [`tests/test_architecture_rules.py`](../../tests/test_architecture_rules.py#L13-L60) conflates deterministic LangGraph `StateGraph` routing with v1's LLM-routed AutoGen `SelectorGroupChat`, and its `assert "Runnable" in loop` rule forced [`agent_loop.py`](../../src/ba_agent/agent_loop.py#L192-L196) to wrap plain Python functions in `RunnableLambda | RunnableParallel | RunnableLambda` inside a manual `for` loop.

---

## Traceability Matrix (Goldfish Reviewers → Findings)

| Reviewer Persona | Mapped Findings |
| :--- | :--- |
| `egm-codebase-details` (Artifact & PDF) | `CR-01`–`CR-14`, Nits (HTML, Typst, Mermaid, Export) |
| `egm-design` (Workflow & Latency) | `CR-03`, `CR-15`–`CR-25`, `CR-35`, Nits (`config.py`, `knowledge.py`) |
| `egm-codebase-details` (Agents & Prompts) | `CR-03`, `CR-11`, `CR-15`, `CR-16`, `CR-17`, `CR-19`, `CR-24`–`CR-35`, Nits (`schemas`, `REP-`, `glossary`) |
| `egm-zoom-out` (Zoom Out) | `CR-01`, `CR-02`, `CR-04`, `CR-12`, `CR-15`, `CR-20`, `CR-21`, `CR-32`, Nits (`weasyprint`, `coverage:`, `_record_lessons`) |
| `egm-inventive-catalyst` (TRIZ) | `CR-01`–`CR-04`, `CR-15`, `CR-19`, `CR-20`, `CR-24`, `CR-25`, `CR-32` |
| `egm-design` (LangGraph Evaluation) | `CR-15`, `CR-17`, `CR-18`, `CR-19`, `CR-23`, `CR-36`–`CR-38` |
| `egm-zoom-out` (LangGraph Evaluation) | `CR-01`–`CR-04`, `CR-15`, `CR-20`, `CR-24`, `CR-25`, Nits (`test_architecture_rules.py`, `agent_loop.py`) |

---

## Improvements in `Ba_langchain` That Must Be Preserved

1. **Deterministic Phase State Machine ([`workflow.py`](../../src/ba_agent/workflow.py)):** Code owns all transitions and loop ceilings; zero magic tokens (`READY`/`NEEDS_INFO`/`[ASSIGNMENT]`).
2. **SQLite Durability & Resumable SSE Event Stream ([`store.py`](../../src/ba_agent/store.py)):** Crash-safe session snapshots and replayable UI events.
3. **Structured Requirements Ledger & Gapless Per-Register IDs ([`schemas.py`](../../src/ba_agent/schemas.py)):** Server-minted `FR-`, `NFR-`, `INT-`, `DAT-`, `KPI-`, `RISK-`, `OPEN-` IDs and `align_register_rows` collision guard.
4. **Superior Structured Governance Tables:** §1.3 Business Objectives, §2.1 In Scope, §2.3 Platforms, §6.2 Constraints (`Constraint | Type | Impact | Source`), §6.4 Risks, 8-column §10.1 KPIs, §11.5–11.6 Integration Summary & Dependencies, and **Appendix A Requirements Traceability** (absent in `TFM_BA_GPT`).
5. **Provenance Tracking (`said` / `confirmed` / `standard`):** Prevents analyst/corpus conventions from silently masquerading as sponsor commitments.
6. **Hybrid RAG + CPU ONNX + Pinned Corpus Gate ([`knowledge.py`](../../src/ba_agent/knowledge.py)):** Content-hash dedup, SSRF guard, and BM25+vector fusion without ChromaDB/PyTorch fragility.
7. **Typed Prompt Contracts & Model Gateway ([`prompt_context.py`](../../src/ba_agent/prompt_context.py), [`models.py`](../../src/ba_agent/models.py)):** `StrictUndefined` validation, structured-output fallback ladder, and runtime model catalog.
8. **Evidence-Based QA Gate & Run Observability ([`qa.py`](../../src/ba_agent/artifacts/qa.py), [`export.py`](../../src/ba_agent/export.py)):** Machine-readable `pdf_qa.json` and `metadata.json` telemetry.
