# Tasks

Group order is the sequencing in `docs/designs/2026-12-01-print-parity-and-label-markup.md` section 11; the decision
ids in brackets are that document's sections 2-8. Every box states what proves it. Group 4 is independent and may land
first if review drags.

## 1. One figure plan, and who writes the files (D1, D2, D3, D4)

- [ ] 1.1 `prepare_diagrams` writes the parent SVG in the band path too (grown viewBox, matching `typst.py:1289`),
      and `export.py:91` stops writing parents — same commit. Proof: a banded fixture bundle still holds
      `process_diagram_1.svg` plus its bands, and no `*_band_*` file survives from an earlier run.
- [ ] 1.2 The export step computes `figures = prepare_diagrams(diagrams, directory)` at the head of the artifact loop,
      wrapped: a raise records `figure_plan_error` in `metadata.json` and the run continues with `figures=None`.
      Proof: a malformed-SVG fixture still produces `deliverable.html`.
- [ ] 1.3 `export.build_html` and `artifacts.html.build_html` accept the plan; `artifacts.render_spec_pdf` /
      `_render_spec_pdf` pass it to both renderers; `typst.render_pdf` and `reportlab_pdf._diagram_block` accept it and
      skip their own preparation when given one. Proof: a spy on `prepare_diagrams` shows one call for the render lanes
      on a Typst-present machine and one on a fallback-only machine.
- [ ] 1.4 The plan's files are registered in the artifact manifest the way the PNG is (`export.py:95-97`). Proof: the
      manifest lists parent + each band for a banded figure, and the parent only for a single-mode figure.
- [ ] 1.5 `audit_pdf` keeps its own derivation with no plan, and with a plan compares the two and warns
      `figure_plan_mismatch` naming figure and band. Proof: a deliberately mismatched plan produces the warning; the
      shipped plan produces none; the cut and page records stay QA's own.
- [ ] 1.6 `src/ba_agent/artifacts/README.md` symbol list updated for the new signatures. Proof: the README names
      `prepare_diagrams`, `audit_html(html_path, *, figures=…)`, `unwrap_label`.

## 2. HTML print emits the plan (D5, D6, D7)

- [ ] 2.1 `_diagram_figure` takes the plan entry by `diagram_index` and emits one `.diagram-band` block per file: band
      image, plan caption, `part k of n`. Proof: the three-band fixture produces three blocks whose captions equal
      `DiagramFigure.captions` after `html.unescape`.
- [ ] 2.2 Single-mode figures emit one block and no continuation line. Proof: the single fixture's HTML has one block and
      zero `.figure-continue` elements.
- [ ] 2.3 The renderer-suppressed branch (`html.py:366-372`) keeps its current markup and is exempt from the band rules.
      Proof: a fixture with an executable SVG still renders and passes the audit.
- [ ] 2.4 Print CSS: `@page { size: A4; margin: 14mm 16mm }`, `max-width:100%` beside `max-height:240mm`,
      `break-after: page` on `.diagram-band:not(:last-of-type)`, and print-hidden `.screen-only` plus
      `details.mermaid-src`. Proof: the stylesheet string contains each rule, and the pan/zoom hint sits inside a
      `.screen-only` caption.
- [ ] 2.5 Each print image declares its plan width (`data-plan-w-pt` = `widths[i]/100*CONTENT_WIDTH_PT`). Proof: for the
      fixture whose plan fits at 52.7 %, the attribute is 247.2.

## 3. The shipped audit sees the print lane (D8, D9)

- [ ] 3.1 `audit_html(html_path, *, figures=None)` adds the seven print rules (count, targets, cap values, size parity,
      caption parity, continuation parity, screen furniture), keyed on classes not wording. Proof: each rule has a unit
      test that fails on a mutated copy of the passing fixture.
- [ ] 3.2 Committed negative control `tests/fixtures/deliverables/pre_fix_diagram_print.html` — the as-shipped pattern
      (parent print image, hint in the caption, disclosure visible, no `max-width`, no `@page`). Proof: the audit reports
      every expected defect on it and returns `ok: false`.
- [ ] 3.3 With no plan, the plan-dependent checks report `skipped` rather than passing. Proof: the existing
      `audit_html(path)` call shapes (`tests/test_artifact_rendering.py:168-192`) still pass and the checks record says
      which rules were skipped.
- [ ] 3.4 `_text_leaks` gains a raw `<br/>` marker, and `audit_html` removes `details.mermaid-src`, `<pre>` and `<code>`
      contents from the scanned region **before** `html.unescape` (`qa.py:215-219`). Proof: the as-shipped pattern fails
      with the reader-visible count; a fixture whose only tags are inside the source disclosure stays `ok: true`.
- [ ] 3.5 Remove the two forward-reference lines from `docs/.link-check-allow`
      (`scripts/check_print_lane.py`, `tests/fixtures/deliverables/pre_fix_diagram_print.html`) once both files exist.
      Proof: `scripts/doc_link_check.py` reports 0 broken citations with 5 allow-listed patterns.

## 4. Label markup stops reaching readers (D10)

- [ ] 4.1 `unwrap_label(text)` in `mermaid_utils.py`, mirroring `_wrap_label`'s pattern (`<br\s*/?>`), then collapsing
      space runs. Proof: unit tests for `<br/>`, `<br>` and `<br />` spellings, and that an unwrapped label keeps its
      words.
- [ ] 4.2 Applied where labels and edge text leave the diagram in `_mermaid_graph` (`spec.py:1056` labels, 1062 edge
      branch). Proof: `_swimlane_rows`, the process-flow narrative, `status_model_rows` and `_canonical_status_block`'s
      excluded-flags sentence each assert no `<br/>` in their output for a wrapped-label fixture.
- [ ] 4.3 `_cell` keeps a defence-in-depth unwrap before whitespace collapse and pipe escaping. Proof: a cell string
      containing a tag sanitises it.
- [ ] 4.4 Full-document assertion: a `SessionState` whose diagram carries wrapped labels assembles to zero reader-visible
      occurrences, while fenced/disclosure counts equal **that fixture's own** measured counts (`tall_flowchart.mmd` 16,
      `wrapped_label_flowchart.mmd` 35, `sequence_labels.mmd` 0). Proof: the test fails if the unwrapping is removed.

## 5. The print lane that needs a browser (D8, section 8)

- [ ] 5.1 `pyproject.toml`: `print_lane` marker added, `print-lane` optional extra with `playwright` and `pypdfium2`.
      Proof: `pytest -m print_lane --collect-only` lists the lane on a machine with the extra and collects nothing by
      default.
- [ ] 5.2 `scripts/check_print_lane.py`: renders a committed fixture deliverable through Chromium print and asserts, per
      figure, sheets-located-by-caption == band count, one band per sheet, no sheet without text and without ink, and
      printed width matching `data-plan-w-pt` within 2 pt. Proof: green on the fixed fixture, red on the negative control.
- [ ] 5.3 A `print_lane`-marked pytest wrapper with `pytest.importorskip("playwright.sync_api")`. Proof: the default run
      (`pytest -q`) skips it with a reported skip, matching CI's two commands.

## 6. Verification

- [ ] 6.1 Offline suite green (`pytest`, which already carries `-m 'not live'`), plus `ruff`, `ruff format --check`,
      `.venv/Scripts/python -m mypy src`, `node --check` where the HTML script changed, and
      `.venv/Scripts/python scripts/doc_link_check.py`.
- [ ] 6.2 Offline end-to-end (`python scripts/e2e_offline.py`) produces a bundle whose `pdf_qa.json` carries the new
      print checks and no mismatch, and whose HTML passes `audit_html` with the plan attached.
- [ ] 6.3 Print lane (`pytest -m print_lane -q`) green on the committed fixture.
- [ ] 6.4 One live oracle leg (no fixtures, `--deadline-minutes 210`), then the loop's own audit of the new bundle:
      Chromium print + vision on the figure sheets (one band per sheet, no hint text, no clipped right-edge label, no
      zero-ink sheet), the PDF lane unchanged (band cuts still weight 1 only, continuation lines exact), and
      `scripts/parity_check.py` against the reference spine.
- [ ] 6.5 Record the outcome in a new `docs/baseline/` measurement note, including whether the trailing blank sheet
      survived the fix — the design's first open question.

## Workflow follow-up

Deliberately not in this change, with their homes:

- Rung-hang cost and the 120 s timeout policy (`_learned_rung` not penalised by hangs): findings §1.1 + plan item 4.
- Phase-budget / timeout calibration to measured latency: findings "Alternatives considered".
- Per-band re-layout to fill the column, and sequence-diagram paging: Change B
  (`add-source-level-diagram-splitting`) and the predecessor's `tasks.md`.
- A printed-label legibility floor with a named owner constant: findings §3.5, Q1.
- The reader-facing open-issues appendix the review warning promises: findings §5, and the next change.
