# Design

## Context

See `proposal.md` — Why. The FSD is assembled by `spec.py:assemble_spec` from `SPEC_TEMPLATE` (10 numbered `##` sections + a static title/appendix); the model writes the 7 prose sections and there are dedicated writers for use cases and glossary. The HTML deliverable is produced by `artifacts/html.py` (hand-rolled Markdown→HTML + `_CSS`), the PDF by `artifacts/typst.py` (preferred) or `reportlab_pdf.py` (fallback). AutoGen's reference HTML uses a `.layout` grid + sticky `aside.toc`; its numbered sections 10–24 came from an LLM gap-closure round, not committed code, so they are treated here as new behaviors to specify and generate, not port.

## Goals / Non-Goals

**Goals:**
- One shared definition of document structure that all four outputs (md/HTML/Typst/ReportLab) render consistently.
- Fix the list-grouping root cause before touching cosmetic numbering, because it underlies the "all 1." symptom in two sections.
- Add the requested sections/subsections and table shapes without breaking the linter and QA gates.

**Non-Goals:**
- AutoGen's gap-closure-only sections (Revision 1.1, Document Information, Reconciliation of Contradictions, RBAC Matrix, sections 18–24). These need new ledger kinds, an approvers/history model, and a contradiction-capture path; they are deferred to a follow-up change so the parity work here stays reviewable.
- Changing budgets, phases, retrieval, or the web SPA. The web UI (`src/ba_agent/web/`) is separate from `deliverable.html`.

## Decisions

- **Split into two capabilities** (`functional-specification-document` content vs `deliverable-rendering` rendering). Rationale: the "all 1." defect and the sidebar are rendering, while the section set and numbering are content; they change at different rates and can be tested independently. Alternative (one capability) rejected as a catch-all.
- **Fix `markdown_to_html` grouping first.** Current code wraps each item in its own `<ol>`/`<ul>` (`html.py:129-136`), which is why In Scope and Open Questions restart at 1. Grouping consecutive items (with nesting) is the single root cause behind items 3 and 19's HTML symptom; PDF (Typst/ReportLab) is already numerically correct.
- **Number subsections in a deterministic pass in `assemble_spec`**, not in the prompt. The model already emits numbers inconsistently; a code pass (`number_subsections`) guarantees md/HTML/Typst/ReportLab agree, and the renderers are kept from numbering on their own (`artifacts/typst.py` sets `heading(numbering: none)`) and keeps QA (`qa.audit_html`/`audit_pdf`) heading regexes valid. Alternative (prompt-only numbering) rejected — untestable and drifts.
- **New sections are a mix of static renderers and LLM sections**, chosen by data availability: Acceptance Criteria Summary is deterministic over `LedgerItem.acceptance` (cheap, like `render_open_questions`); KPIs and Integrations are LLM sections keyed off existing `REP-`/`INT-` categories with lint coverage. Glossary-to-table and FR-per-subsection require changing the normalizer (`write_glossary`) and linter (`thin_glossary`) in lockstep to avoid false "thin" reports.
- **New backing fields only where genuinely needed**: `sponsor`/`related_area` (title page) and a `severity` on risk items. Contradiction/RBAC/approver state is intentionally NOT added now (deferred).

## Risks / Trade-offs

- [Renumbering shifts break pinned test assertions] → Update `test_units.py`/`test_pipeline.py` section expectations in the same task group that adds the sections.
- [Glossary table change trips `thin_glossary`] → Change normalizer, prompt, and linter together; add a scenario-backed test for table glossaries.
- [New prompt/subsection templates break `test_prompt_contracts`] → Register every new template in `prompt_context.py:PROMPT_CONTRACTS` in the same task that adds it.
- [QA heading regexes only see h1–h3] → Keep numbered subsections at `###` so `qa.audit_html`/`audit_pdf` and PDF outline links still capture them; verify with existing QA tests.

## Open Questions

- ~~Where do `sponsor` and `related_area` come from at capture time?~~ Answered at apply time: they are `ProjectPlan` fields (`schemas.py`), captured with the project plan rather than by a dedicated subject, and the title page renders them with `TBD` when the plan left them empty (`spec.py`, title-page block). Capture was not touched; the FSD contract got the fields.
