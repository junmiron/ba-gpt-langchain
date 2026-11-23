# Proposal

## Why

Testing the LangChain rewrite against the original AutoGen deliverable (`TFM_BA_GPT/examples/sample_session/functional_specification.html`) surfaced ~20 regressions in the Functional Specification Document (FSD): missing sections and subsections, a broken title page, mis-numbered lists ("everything is 1."), unnumbered subsections, and prose where AutoGen had tables. The document is a primary deliverable, so these regressions read as lost capability compared to v1.

Note: AutoGen's own code/prompt only defines **9** FSD sections; its sections 10–24 were one gap-closure LLM round, not committed logic. So several "missing" sections are new capabilities for LangChain, specified as prompt + generator + validator behavior rather than ported from AutoGen code.

## What Changes

- **HTML deliverable**: replace the flat in-`<main>` Contents block with a two-column layout (sticky `aside.toc` sidebar + scroll-spy + per-level indent + print/mobile rules), matching the AutoGen `.layout` model.
- **Markdown→HTML list fix (root cause)**: group consecutive list items into a single `<ol>`/`<ul>` with nested `<li>`s instead of one list per item. This alone fixes the "all items are 1." defect in both *In Scope* and *Open Questions & Gaps*.
- **Subsection numbering**: number FSD subsections deterministically (e.g. `2.1 In Scope`) across Markdown, HTML anchors/TOC, Typst outline, and ReportLab bookmarks.
- **Title page**: add `Sponsor:` and `Related Area:` fields with backing data; reconcile the markdown vs PDF status/version strings.
- **New/extended FSD sections**: `Platforms and Systems` (scope subsection), `KPIs, Success Metrics, and Reporting Cadence`, `Integrations and External Systems`, `Acceptance Criteria Summary`, an in-document `Process Diagram` subsection, and the five NFR subsections (Availability and Reliability / Security and Compliance / Performance and Capacity / Usability / Maintainability and Integration Lifecycle).
- **Table parity**: one FR table per subsection; `Constraints` as a table; `User Stories` as one table per role; `Glossary` as a table; Risk Register with a text `Impact` column plus a new `Severity` column; Use Cases gain `Acceptance Criteria`.
- **Deferred (flagged, not in this change)**: AutoGen's gap-closure-only sections — `Revision 1.1 — Gap Closure and Reconciliation`, `Document Information`, `Reconciliation of Contradictions`, `RBAC Matrix`, and sections 18–24 — are large new behaviors needing new state; captured as a follow-up capability, not silently built here.
- **BREAKING** for downstream consumers: FSD section numbering shifts (new sections renumber), the glossary moves from `- **Term**` bullets to a `| Term | Definition |` table (linter `thin_glossary` and `write_glossary` normalizer must change together), and title-page fields change.

## Capabilities

### New Capabilities
- `functional-specification-document`: The FSD's observable document content and structure — section set and order, subsection numbering, title-page fields, per-subsection tables, use-case/user-story/glossary/constraints/risk shapes, and coverage linting of the named subsections.
- `deliverable-rendering`: How the FSD renders into the HTML and PDF deliverables — HTML sidebar/TOC layout, Markdown→HTML list grouping, heading numbering parity across renderers, and the cover/title-page block.

### Modified Capabilities
<!-- None: OpenSpec was just initialized; there are no existing specs under openspec/specs/. -->

## Impact

- Code: `src/ba_agent/spec.py` (SPEC_TEMPLATE, render_title, assemble_spec/numbering, lint_spec, NFR_TOPICS, render_open_questions, STATIC_RENDERERS), `src/ba_agent/artifacts/html.py` (markdown_to_html list grouping, `_CSS`, build_html TOC), `src/ba_agent/artifacts/typst.py` and `reportlab_pdf.py` (heading numbering/outline), `src/ba_agent/roles/writing.py` (write_glossary, write_use_cases), `src/ba_agent/roles/analysis.py` (risk/ledger fields), `src/ba_agent/schemas.py` (sponsor/related_area, risk severity, glossary), `src/ba_agent/context.py`, prompts `section.md.j2`/`use_cases.md.j2`/`glossary.md.j2`, and `prompt_context.py` (PROMPT_CONTRACTS).
- Tests: `tests/test_artifact_rendering.py`, `tests/test_pdf_export.py`, `tests/test_typst_markup.py`, `tests/test_reportlab_fallback.py`, `tests/test_units.py`, `tests/test_pipeline.py`, `tests/test_prompt_contracts.py`, `tests/test_session_parity.py`.
- No new dependencies. No API/DB migration except optional new ledger/schema fields. `config.yaml`/budgets unchanged.
