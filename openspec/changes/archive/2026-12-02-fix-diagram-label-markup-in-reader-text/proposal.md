# Proposal

## Why

A live, no-fixtures oracle leg (`ba-20261201-170611-f4d40c`, measured in
`docs/baseline/17-live-oracle-leg-findings.md` §4) shows Mermaid line-break markup reaching the text a reader reads.
The diagrammer wraps long node labels by joining segments with `<br/>` (`_wrap_label`,
`src/ba_agent/mermaid_utils.py:145-167`) because Mermaid stacks a label on that tag — that part is correct and stays.
The leak is on the other side: `_mermaid_graph` (`src/ba_agent/spec.py:1041-1070`) re-reads those labels (line 1056) and
the connector branch text (line 1062) and hands them, tag and all, to three prose builders — the swimlane table
(`_swimlane_rows`, def `:1101`, call `:1117`), the process-flow narrative (`:1167`) and the status model
(`status_model_rows`, def `:1304`, call `:1322`).

Measured in that one bundle: 112 occurrences in `functional_specification.md`, **96 of them reader-visible** — 94 inside
table rows and 2 in a sentence (`Broker logs in via corporate<br/>SSO with`), 16 inside the fenced Mermaid source where
they are correct. The same 96 print: the Typst PDF text layer and the HTML both carry them on four and three sheets.
Read on screen, which is what the HTML deliverable is for, they are noise inside a table the sponsor is meant to skim:

> `| Adjuster updates claim<br/>status using the 11 approved<br/>status values — status visible within 15 minutes |`

And the shipped audit does not see it: `audit_html` returns `text_leaks: []` and `ok: true` over that bundle, because
`_text_leaks` (`src/ba_agent/artifacts/qa.py:182-191`, markers at `qa.py:41`) has no line-break pattern in any form. A
fix would therefore regress silently.

The class is also older than the mechanism: 63 stored deliverables under `e2e_outputs/` carry none, but
`outputs/ba-20261124-051342-4b9832/deliverable.html` (2026-11-24, before `_wrap_label` landed in `c03f48e`) carries 9,
7 of them inside swimlane cells. So the guard belongs in the audit, not only in the generator.

## What Changes

- One inverse helper beside the wrapping helper (`_unwrap_label`), using the **same** pattern `_wrap_label` splits on
  (`mermaid_utils.py:152`), applied at the single point where diagram labels enter prose: `_mermaid_graph`. The fenced
  source, the `.mmd` file and every rendered SVG stay byte-identical — the diagrams are not to change.
- The two audits learn the rule: a raw `<br/>` in reader-visible text is a text leak, with deliberately shown diagram
  source (the fenced block, `details.mermaid-src`, `<pre>`/`<code>`) removed from the scanned region **before** the
  scan unescapes it, and with the PDF lane matching the tag even where the text layer splits it across lines.
- Committed acceptance controls: the two diagram-fixture prose surfaces, pinned source counts
  (`tall_flowchart.mmd` 16, `wrapped_label_flowchart.mmd` 35, `sequence_labels.mmd` 0), and a small HTML pair — one
  deliverable excerpt with visible markup (must fail the audit), one whose only markup sits in the source disclosure
  (must pass).

## Capabilities

- `functional-specification-document`: **ADDED** — diagram labels reach prose as text; the diagram and its shown source
  keep their line breaks. It does not modify the promoted "Process diagram appears inside the document" requirement; it
  constrains only the prose echo of a label, and says so as an interaction note.
- `deliverable-qa`: **ADDED** — the audits flag line-break markup in reader text, exempt deliberate source, and survive
  a text layer that splits the tag. `deliverable-qa` is promoted nowhere yet: its only requirements live in the applied
  but **unarchived** `fix-diagram-band-cuts-and-page-assembly` delta, so this delta adds rather than modifies, and both
  deltas must be archived together for the capability to promote whole.

## Out of scope (owner ruling, 2026-12-01)

`deliverable.html` is for reading on a PC or mobile device and the PDF is for sharing, printing and signing. Printing
HTML is not a supported route, so the HTML print-parity work designed in
`docs/designs/2026-12-01-print-parity-and-label-markup.md` (band images in HTML, print size caps, print-media
furniture rules, a Chromium print-lane gate) is **withdrawn**, including every change to the HTML figure markup and
CSS. Also out: the `open_issues` reader-facing appendix (a document-content decision), the rung-timeout cost, and
source-level label segments, which would change diagram rendering.

## Impact

- Code: `src/ba_agent/spec.py` (`_mermaid_graph`), `src/ba_agent/mermaid_utils.py` (new helper),
  `src/ba_agent/artifacts/qa.py` (marker, source carve-out, PDF text-layer matching).
- Tests: `tests/test_artifact_rendering.py` (HTML audit rules), `tests/test_pdf_export.py` (PDF audit, diagram
  fixtures), a new prose-surface test over the three diagram fixtures, and a byte-identity guard on the fixtures.
- Deliverables: swimlane/status/narrative/flags text loses markup; the diagram, its `.mmd` and the shown source do not
  change at all.
