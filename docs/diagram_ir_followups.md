# Diagram IR & Renderers — Post-Merge Follow-Up Items

Recorded after clearing **PR1–PR5** (`diagram.authoring` default stays `mermaid`; `diagram.semantic_review` default stays `false`). No behavior changes in this document.

## 1. Budget Collapse Disclosure & Pre-Render Regrouping

- **Current behavior (no reader-facing step list in PDF/HTML, post-hoc collapse)**:
  - `enforce_process_width_budget` (`src/ba_agent/roles/diagram.py:287`) and `enforce_c4_element_budget` (`src/ba_agent/roles/diagram.py:412`) write collapsed node/element IDs into `fidelity_ledger`, which `export.py` saves to `metadata.json` (`diagram_fidelity_ledger`, `src/ba_agent/export.py:142-146`).
  - Neither Markdown, HTML, nor Typst PDF currently renders `fidelity_ledger`; the reader only sees `"Collapsed N additional steps (see ledger)"` inside the figure/swimlane table, without the list of summarised step IDs/labels or dropped C4 elements.
  - Because `enforce_process_width_budget` runs before `lint_process_diagram` and `coverage_errors` (`src/ba_agent/roles/diagram.py:287-290`), over-budget IR graphs are deterministically truncated instead of feeding `node count > 24` or `natural width > 737.0 pt` back to `process_fix` so the author can regroup steps into higher-level phases before render.
- **Follow-up**:
  1. Render a compact fidelity-disclosure note/table beneath any collapsed diagram in Markdown, HTML, and Typst PDF listing the summarised node/element IDs and reason from `fidelity_ledger`.
  2. Run a pre-collapse budget check into `process_fix` (at most 1–2 regrouping rounds) so the author simplifies oversized flows semantically first, keeping deterministic collapse as a guaranteed hard-cap fallback.

## 2. C4 Traceability & Unlinked / Invented Elements

- **Current behavior (`unlinked` is folded into Section 7.2 footer and never flagged)**:
  - `element_link_verdicts` (`src/ba_agent/c4_ir.py:210-231`) counts elements with `element_ref: null` as `unlinked`, and `_step_link_verdicts` (`src/ba_agent/spec.py:1418-1420`) adds `c4_unlinked` into the aggregate `unlinked` count printed in the Section 7.2 swimlane footer (`"{N} steps fall back to inference"`, `src/ba_agent/spec.py:1539-1543`) without distinguishing C4 elements from process steps or naming the unlinked elements.
  - Neither `lint_c4_diagram` (`src/ba_agent/c4_ir.py:89-139`) nor `process_review` (`review_status: "skipped"` on C4, `src/ba_agent/roles/diagram.py:428`) checks unlinked C4 elements, so invented components (such as `claims_db` and `notification_service` among the `5/9` unlinked C4 elements in the P7 synthetic IR run) ship without warning.
- **Follow-up**:
  1. Report C4 element traceability separately from Section 7.2 process step-links and explicitly list any unlinked C4 elements in the deliverable's architecture section.
  2. Emit a deterministic warning/error in `lint_c4_diagram` when non-person C4 elements (`container`, `component`, `system`, `external_system`) lack a ledger `element_ref`, and wire C4 into a fix round or grounding review when enabled.

## 3. CI Binary Coverage (Graphviz, Typst, `mmdc`) & Check 11 Linux Data Point

- **Current state in `.github/workflows/ci.yml`**:
  - The required `test` job runs on `ubuntu-latest` (Python `3.11`/`3.13`) without installing Graphviz, Typst, or `mermaid-cli` (`mmdc`). As a result, CI exercises the ReportLab PDF fallback in `scripts/e2e_offline.py` and skips the Typst binary tests (11–12 tests depending on PR) and the 3 `_has_neato()`-gated Graphviz tests in `tests/test_bpmn_c4_kinds.py`.
- **Check 11 Linux vs Windows data point (`spike-ci-linux-graphviz` `7fad842`)**:
  - Verified locally in `ubuntu:24.04` via Docker with `apt-get install -y graphviz` (`graphviz 2.42.2-9ubuntu0.1`, `neato - graphviz version 2.43.0 (0)`) and locked `uv 0.13.7 --frozen`:
    - **`uv run pytest tests/test_bpmn_c4_kinds.py -v` → `9 passed, 1 skipped in 9.13s`** (exit `0`).
    - Geometry, normalisation, determinism, Check 8 adversarial lane/overlap/edge-crossing, width-budget, C4, and skip-guard tests all **`PASSED`** (`9/9`).
    - `test_graphviz_process_byte_hash_golden_matches_on_pinned_platform` cleanly **`SKIPPED`** (byte-hash golden is pinned to `Windows` + Graphviz `16.1.0`).
- **Follow-up**:
  1. Add a non-required (or nightly/containerized) CI job installing `apt` Graphviz (and optionally Typst + pinned `mmdc 12.2.0`) so geometry checks and Typst PDF gates execute continuously in CI without coupling byte-hash goldens to Ubuntu's packaged Graphviz `2.43.0`.
