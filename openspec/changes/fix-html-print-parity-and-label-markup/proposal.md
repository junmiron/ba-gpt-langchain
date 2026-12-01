# Proposal

## Why

The applied change `fix-diagram-band-cuts-and-page-assembly` taught the PDF lane to slice a tall diagram into
bands, caption each band page and cite its neighbours — and explicitly left "HTML diagram pagination (Q2)" open
(`tasks.md`; `docs/baseline/16-diagram-pagination-goldfish-review.md:187`). One live, no-fixtures oracle leg
(`ba-20261201-170611-f4d40c`, measured in `docs/baseline/17-live-oracle-leg-findings.md`) shows what that gap costs
on paper, in the format a sponsor actually prints:

- `deliverable.html` emits **one print image per figure, pointing at the parent SVG** (`html.py:379`), while the same
  bundle holds `process_diagram_1_band_1..3.svg`. The band plan reaches the Typst source (3 references) and not the
  HTML (0). The tall flowchart therefore prints as a 146 x 452.7 pt drawing — 29 % of the printed column, with node
  labels rated "not legible at print size" under vision review.
- Nothing caps the print image horizontally (`html.py:88` is `max-height` only), so the sequence diagram prints
  481.3 pt wide and is cut 0.8 pt past the printed column, losing two right-edge message labels.
- Printed pages carry screen furniture: the figcaption is the pan/zoom hint (`html.py:380`) and the Mermaid-source
  disclosure (`html.py:381`) prints as a control that does nothing on paper. The print run also ends on a sheet with
  no text and no ink (67 of 67).
- `audit_html` returned `ok: true` over that bundle. It has **no print rule at all**, so none of the above is
  detectable by the product, and the fix could regress silently.

Separately, the same leg shows diagram label markup reaching readers: `_wrap_label`
(`src/ba_agent/mermaid_utils.py:145-167`) joins wrapped label segments with `<br/>` so Mermaid stacks them, and those
labels are re-parsed into prose by `_mermaid_graph` (`src/ba_agent/spec.py:1041-1070`). One deliverable carries 96
reader-visible occurrences in **each** printed lane (4 sheets of the Typst PDF, 3 of the Chromium print; the Typst text
layer reads as 57 only to a literal-string count). The 63 stored deliverables under `e2e_outputs/` carry none, and one
stored deliverable from 2026-11-24 carries 9 — so label wrapping is the mechanism, not the origin of the defect class.
Either way the shipped gate reports nothing.

## What Changes

- **One figure plan, computed in export.** `prepare_diagrams`'s result (`list[DiagramFigure]`,
  `src/ba_agent/artifacts/typst.py:1158-1178`) is computed once in `write_deliverables` and threaded through
  `build_html`, the `render_spec_pdf` dispatcher, both renderers and `audit_pdf`. Renderers keep a compute-it-own
  fallback for library callers; the one-plan guarantee is scoped to the export path.
- **Figure-file ownership moves to `prepare_diagrams`.** The band path gains a parent-SVG write today only the two
  non-banded paths perform (`typst.py:1269`, `typst.py:1289`), and `export.py:91` stops writing parents; the export
  step registers the plan's files in the artifact manifest instead. A banded bundle keeps the parent it has today.
- **A banding failure never costs the HTML deliverable.** The moved call is wrapped; on failure export records
  `figure_plan_error` in `metadata.json` and continues with no plan.
- **HTML print emits one block per band** (`.diagram-band`: image, plan caption, `part k of n` wording), with the
  plan's fit declared on the image (`data-plan-w-pt`). HTML prints **no absolute page cites**, because it has no page
  counter and its pagination already differs from Typst's (67 sheets vs 102 on the same document).
- **Print CSS gains the missing cap and a deterministic page box**: `@page` (A4, 14 mm / 16 mm), `max-width: 100%`
  alongside the existing `max-height`, a page break after every band block but the last, and print-hidden screen
  furniture.
- **`audit_html` gains print rules** (browser-free): print-image count versus plan file count, no print image pointing
  at a parent of a banded figure, both caps present with the shipped value, declared size matching the plan's fit,
  caption and continuation parity, and no interaction hint or disclosure control in print media.
- **QA keeps its independence and gains a parity check.** `audit_pdf` re-derives its own banding when handed no plan;
  when handed one it compares the two and warns `figure_plan_mismatch` naming figure and band.
- **The leak scan learns about printed line-break markup**: `<br/>` in reader-visible text is a leak, with the
  deliberate Mermaid source (`details.mermaid-src`, `<pre>`, `<code>`) removed from the scanned region before it is
  unescaped — so the rule cannot fail a deliverable on its own source.
- **Labels stop carrying markup into prose at the one place it enters**: node labels and edge text are unwrapped in
  `_mermaid_graph` (whose only three callers are prose builders), with `_cell` keeping a defence-in-depth unwrap.
  Covers the swimlane table, the process-flow narrative, the status rows **and** the excluded-flags paragraph, which
  is built by a `repr()` join and never reaches `_cell` (`spec.py:1370-1376`).
- **A browser lane for what text checks cannot see**: `pytest -m print_lane` (new marker, new `print-lane` extra)
  prints a fixture deliverable through Chromium and asserts per-figure sheet counts, one band per sheet, no zero-ink
  sheet, and printed width against the declared plan width.

## Capabilities

### New Capabilities

None. Both capabilities already exist — one promoted, one as the predecessor change's unarchived delta.

### Modified Capabilities

- `deliverable-rendering` (promoted at `openspec/specs/deliverable-rendering/spec.md`): **ADDED** requirements only.
  None of its seven existing requirements (sidebar, list grouping, heading numbers, cover fields, reading column, wide
  tables, "Printed and PDF output keeps its own measure") states the behaviour being changed, and nothing here restates
  or relaxes that print-measure requirement — `@page` fixes the HTML print box rather than changing it.
- `deliverable-qa`: **ADDED** requirements only, and deliberately no MODIFIED blocks: this capability exists solely
  inside `openspec/changes/fix-diagram-band-cuts-and-page-assembly/specs/deliverable-qa/spec.md` and is not yet under
  `openspec/specs/`, so a MODIFIED delta would be a silent no-op.

**Interaction note.** Both changes add to `deliverable-qa`. At archive time the two deltas land in one capability: the
predecessor's cut-weight, figure-page-counting and coverage requirements stay untouched, and this change's HTML print
rules sit beside them. `audit_html` consumes the plan this change produces, so it must not be read as weakening the
PDF-side cut checks.

## Impact

- `src/ba_agent/export.py` — plan computed once and threaded; parents no longer written at `:91`; manifest registration
  follows the plan; banding failure recorded and degraded.
- `src/ba_agent/artifacts/typst.py` — band path writes the parent; `render_pdf` accepts a plan.
- `src/ba_agent/artifacts/reportlab_pdf.py` — `_diagram_block` accepts a plan.
- `src/ba_agent/artifacts/__init__.py` — `render_spec_pdf` / `_render_spec_pdf` pass the plan through.
- `src/ba_agent/artifacts/html.py` — per-band print blocks; print CSS (`@page`, both caps, break rule, hidden
  furniture); plan-aware `_diagram_figure`.
- `src/ba_agent/artifacts/qa.py` — `audit_html(html_path, figures=…)` print rules; the `<br/>` leak marker with the
  source carve-out; `audit_pdf(..., figures=…)` parity warning.
- `src/ba_agent/mermaid_utils.py` — `unwrap_label`; `src/ba_agent/spec.py` — applied in `_mermaid_graph`, defence in
  `_cell`.
- `src/ba_agent/artifacts/README.md` — symbol list updated with the new signatures (house rule: same commit).
- `pyproject.toml` — `print_lane` marker; `print-lane` optional extra (`playwright`, `pypdfium2`).
- Tests: new print-lane and label-markup tests; `tests/fixtures/deliverables/pre_fix_diagram_print.html` committed as
  the negative control; `docs/.link-check-allow` loses the two forward-reference lines once their files land.
- Related documents: `docs/designs/2026-12-01-print-parity-and-label-markup.md` is the **source of record** for the
  decisions and for the four-lens review that corrected them; the measures live in
  `docs/baseline/17-live-oracle-leg-findings.md`.
