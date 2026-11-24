# Proposal

## Why

The 2026-11-24 live run (`outputs/ba-20261124-000624-b79116`) still reads worse than the AutoGen
deliverable the engine is held to. Six review findings, each traced to an assembler or stylesheet
rule rather than to model prose: section 3 invents subsections named after interview topics that
restate sections 2 and 4; user stories are printed twice; section 10 has no metric identifiers of
its own; section 11's Integration Summary is followed by another system subsection; and the HTML
caps the article at 820 px, so lists and tables never reach the margin the reference document uses.

## What Changes

- **Section 3 subsections are capabilities, not interview topics.** `ensure_functional_tables()`
  currently groups requirements by `LedgerItem.subject` — the topic the interview happened to be
  discussing — so the live document printed `3.1 Business Processes`, `3.2 Non-Functional
  Requirements`, `3.3 Scope In/Out`, `3.4 Project Scope Boundary` and `3.8 Specification Review`.
  Each functional row instead carries a capability label chosen from a small approved set; an
  uncategorised row falls into one flat `### Requirements` table. A subsection heading may never
  restate another section's subject.
- **BREAKING (document shape): user stories appear once, in section 9.** The drafted
  `### User Stories` bullet list in section 8 is dropped after the by-role tables are built from it;
  section 8 keeps only the use cases. Role headings come from the section 5 persona register, so the
  phantom roles `System owner` and `User` (invented by `As a …` regex scraping) no longer get a
  heading of their own.
- **Section 10.1 is assembler-owned and its id column is its own.** Every metric row shows the
  identifier of the ledger row the metric came from, and the requirement ids it measures move to a
  separate `Traces to` column. The writer's table (7 columns, first column `ID(s)` filled with
  `FR-011, FR-012, FR-013, INT-002 …`) is no longer kept under `### Core KPIs`.
- **Reporting cadence stops filing negations.** `REP-025` ("no real-time analytics in v1") was
  grouped under `**real-time**` because `_cadences_mentioned()` matches the word inside the sentence.
- **Section 11 order is fixed.** `ensure_integration_subsections()` emits every system subsection,
  then `### Integration Summary`, then relocates leftovers — so a drafted system (`Email Notification
  Service`) and `Integration Dependencies` landed *after* the summary. Leftovers are relocated before
  the summary; `Integration Dependencies` is always the last subsection.
- **HTML body uses the full measure.** `article { max-width: 820px; margin: 0 auto; }` becomes a
  fluid measure that fills the reading column, with bullets, numbering and tables ending at the same
  right margin, full-width tables, and a horizontal-scroll wrapper for wide tables at narrow
  viewports. The Typst/PDF A4 measure is untouched.

## Capabilities

### New Capabilities

None — both capabilities already exist and are being modified.

### Modified Capabilities

- `functional-specification-document`: section 3 capability grouping; section 8/9 single user-story
  rendering with persona-only role headings; section 10 metric identifiers, traceability column and
  cadence honesty; section 11 subsection ordering.
- `deliverable-rendering`: the HTML deliverable's body uses the available width responsively and
  aligns lists, numbering and tables to one right margin.

## Impact

- `src/ba_agent/spec.py`: `_capability_groups` / `ensure_functional_tables` (980–1008),
  `_story_roles` / `render_user_stories_by_role` (531, 827–875), `_kpi_fills` /
  `ensure_kpi_subsections` (1398–1472), `ensure_integration_subsections` (1979–2018), lint codes
  (2024+).
- `src/ba_agent/schemas.py`: `LedgerItem` gains a capability label (702+); `RequirementCategory`
  decides whether metrics keep `REP-` ids or gain a `KPI-` prefix (893–927) — see design.md.
- `prompts/*.md`: section 3, 8, 10 and 11 guidance must stop inviting the model to name capability
  groups, restate user stories, reuse `REP-` ids as KPI ids, or draft an integration summary.
- `src/ba_agent/artifacts/html.py`: the stylesheet (body measure, list indent, table width, sticky
  header, `@media` breakpoints). `src/ba_agent/artifacts/qa.py` if a layout assertion is added.
- Tests: `tests/test_fsd_generation.py`, `tests/test_artifact_rendering.py`; a live re-run compared
  against the 2026-11-24 baseline recorded in `docs/baseline/01-live-baseline.md`.
- Out of scope: reference sections 15–24 (parked by the owner), PDF/Typst typography, and the
  abandoned `docs/redesign` verdicts.
