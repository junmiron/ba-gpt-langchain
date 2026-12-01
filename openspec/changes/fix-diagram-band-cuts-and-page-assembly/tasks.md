# Tasks

Three commits, in group order; every box states what proves it. The step numbers in
`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md` ("WP1 step 1" …) are kept in brackets so
the plan and this ledger stay reconcilable.

## 1. The scan sees label rows and label blocks, and the gate can see it

- [ ] 1.1 Add a length resolver next to `_attribute_number` (`src/ba_agent/artifacts/typst.py:578-581`) that
      resolves `px`/`pt`/unitless/`%`/`em`/`ex` against a reference length, resolving em/ex against the
      effective font size (own attribute → own `style` → enclosing `<text>` → the shipped 14.0 default).
      *Verification:* `test_svg_geometry.py` unit cases — `dy="1.1em"` at `font-size:16` is 17.6 user units; an
      unresolvable unit falls back to the shipped leading-number behaviour, never to 0.
- [ ] 1.2 Replace the text branch of `_shape_bboxes` (`src/ba_agent/artifacts/typst.py:646-653`) so label rows
      are boxes at their painted extent using that resolver, and add one weight-3 block box per `<text>` with
      two or more rows spanning first row top to last row bottom; single-row labels get no block box.
      *Verification:* `tests/test_svg_geometry.py:30-136` updated; the oracle fixture's label boxes fall from
      165 to 80 and the total from 266 to 181 (`scratch_e2e/diagram_split/shape_fix_repro.py` is the harness
      that measured it).
- [ ] 1.3 Introduce `element_boxes(svg) -> list[ElementBox]` carrying element identity (`id` attribute, else
      class+ordinal, else tag name); `_shape_bboxes` becomes a projection of it, so the picker and QA read one
      scan. *Verification:* existing `_ink_profile` tests stay green (`tests/test_pdf_export.py:244-257`).
- [ ] 1.4 Move QA's bad-cut threshold from `> 6` to `>= 3` (`src/ba_agent/artifacts/qa.py:352`) in **this**
      commit, because the repaired scan scores 11-27-D's worst cut at exactly 6.
      *Verification:* `tests/test_pdf_export.py:292-304` threshold case; `tests/test_pdf_export.py:202` and
      `:372` change state as expected and are updated here, not later.
- [ ] 1.5 Add the stored-shape case: a diagram whose labels carry `dy="1em"` on `<text>` (18 of 38 stored
      sources have it; 2 of them banded) is scanned at the painted rows. *Verification:* new `test_svg_geometry`
      case on a committed sequence fixture.

## 2. Fixtures and the golden cut manifest

- [ ] 2.1 Commit three diagram SVGs and their Mermaid source under `tests/fixtures/diagrams/`: a wrapped-label
      flowchart (the 11-27-D shape), the oracle flowchart, a stored sequence diagram with `em` offsets.
      *Verification:* the fixtures render through `prepare_diagrams` in a test without network or a browser.
- [ ] 2.2 Generate `tests/fixtures/diagrams/cuts.json` from the first implementation run — per fixture:
      `bands`, `cut_rows`, `label_rows`, `label_blocks` — and review every row against the rendered fixture
      page before committing it. *Verification:* a screenshot of each fixture page in the PR description; the
      assertions compare against the file, never against a re-derived scan.
- [ ] 2.3 Replace the allow-list line for `tests/fixtures/diagrams/cuts.json` in `docs/.link-check-allow`
      (delete it once the file exists, per that file's own rule) and drop the stale
      `src/ba_agent/roles/final_pass.py` line now that the file exists. *Verification:*
      `scripts/doc_link_check.py` exits 0.
- [ ] 2.4 Assert the properties on the committed fixtures: no chosen cut clears a manifest label row or block;
      the band count equals the product's own `max(2, ceil(height*scale / MAX_DIAGRAM_HEIGHT_PT))` formula, so a
      probe that forces bands cannot leak into acceptance. *Verification:* new
      `tests/test_pdf_export.py` manifest test.

## 3. Cut ranking (commit 2)

- [ ] 3.1 Change the picker key in `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:796-814`) to
      `(max(0, _window_weight(profile, row) - window_min), abs(row - nominal_row), row)`.
      *Verification:* `tests/test_pdf_export.py:205-216` and `:217-243` stay green unedited — measured, both
      rankings pick 1200 and 822 with `cut_ink` 0 and 3 (`scratch_e2e/diagram_split/picker_rule_probe.py`).
- [ ] 3.2 Add the balance assertion (`sum(|band_pt − nominal_band_pt|)` must not increase). *Verification:* new
      assertion in `tests/test_pdf_export.py:217-243`; measured reference 321 → 269 (oracle), 271 → 112 (11-27-D).

## 4. Band box geometry (commit 2)

- [ ] 4.1 Thread `element_boxes` from `prepare_diagrams` to the band writer (today only `_ink_profile` is
      computed, `src/ba_agent/artifacts/typst.py:794`). *Verification:* no second scan of the same SVG anywhere
      in the band path (assert the scan count in a test).
- [ ] 4.2 Give `_crop_svg` the horizontal axis (`_crop_svg(svg, y0, y1, x0, x1)`) and compute each band's
      `x0`/`x1` from the elements overlapping its span, widened by `BAND_PAD_USER = 8.0` and clamped to the
      declared viewBox. *Verification:* `tests/test_svg_geometry.py:123-136` updated for the signature.
- [ ] 4.3 Never Y-trim the last band's bottom, with the reason in the comment (the extent pass under-reads the
      lowest box because `look=neo` shadows hang past it). *Verification:* the hang-below fixture renders the
      lowest box whole.
- [ ] 4.4 Compute `widths[]` from the rewritten box; cap at 100% and at `1 / MIN_PAGE_SHRINK` (≈1.54× the
      untrimmed fit), promoting `MIN_PAGE_SHRINK` to a named constant in `typst.py`. *Verification:* a fixture
      whose trim would exceed the cap draws at the cap.
- [ ] 4.5 Grow the box where drawn extent exceeds the declared viewBox — for bands **and** single figures
      (`src/ba_agent/artifacts/typst.py:779-782`, `:787-789`). *Verification:* on the committed sequence
      fixture, the grown box's bottom edge is at or below the lowest drawn box's bottom.
- [ ] 4.6 Rewrite the tiling test (`tests/test_pdf_export.py:132-145`): cut rows tile the source exactly, band
      boxes may be narrower or wider than their span, and every scanned element in a span lies inside that
      band's box. *Verification:* the rewritten test plus the box-containment assertion.

## 5. Figure pages the reader can follow (commit 3)

- [ ] 5.1 Build captions in `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:824-833`): banded figures get
      "<title> — page k of n", single figures keep the bare title.
      *Verification:* `tests/test_pdf_export.py:92-103` updated, including the caption assertion at line 101
      that currently pins `"part 1 of"`.
- [ ] 5.2 One figure number per diagram: `#set figure(numbering: none)` and a caption-borne "Figure i".
      *Verification:* offline assertion on the emitted Typst source (same number on all pages of one diagram, a
      different one for the next diagram) plus the text check in the live lane.
- [ ] 5.3 Label each figure page (`<diagram-i-page-k>`) and emit From/Continue lines resolving absolute pages
      with `counter(page).at(<label>)`. *Verification:* the emitted source contains the labels and the
      `.at()` calls; the arithmetic itself is asserted in the live lane (5.6).
- [ ] 5.4 Keep the ReportLab fallback honest: "<title> — part k of n" from the zip index, no page citations
      (`src/ba_agent/artifacts/reportlab_pdf.py:253-254`). *Verification:* `tests/test_pdf_export.py:648-678`.
- [ ] 5.5 Add `mode: "band" | "single"` to `DiagramFigure` (`src/ba_agent/artifacts/typst.py:710-721`) and set
      it at all three construction sites (`:781`, `:789`, `:824-833`). *Verification:* a test asserting mode and
      page count for one banded and one single diagram.
- [ ] 5.6 Live-lane assertions (marked `live`): a rendered banded diagram shows one figure number, correct
      "page k of n", and From/Continue numbers that match the pages they name. *Verification:* the offline
      lane's `-m 'not live'` default keeps the suite green without a provider.

## 6. QA records, page arithmetic, and the change's own evidence

- [ ] 6.1 Per-cut record `{figure, page, cut_row, straddlers: [{id, weight}]}` from `element_boxes`
      (`src/ba_agent/artifacts/qa.py:287-292`). *Verification:* `tests/test_pdf_export.py:292-304` payload shape.
- [ ] 6.2 Per-page record `{figure, page, mode, shrink_pct, box_pt}`. *Verification:* new assertion on a banded
      fixture's `pdf_qa.json`.
- [ ] 6.3 Coverage line in the rows form (`label_rows_scanned` vs `label_rows_present`) with `<use>` recorded as
      a blind spot. *Verification:* a fixture with `foreignObject`-only labels reports zero scanned rows.
- [ ] 6.4 Per-page text extraction in `_extract_text` (`src/ba_agent/artifacts/qa.py:55-61`) with the joined
      string still available to existing callers, and the citation arithmetic check (From = own − 1,
      Continue = own + 1) — never counting the footer's "page N of M". *Verification:* a synthetic PDF whose
      figure page doubles fails the check; existing text assertions stay green.
- [ ] 6.5 Commit the before/after figure pages under `docs/baseline/assets/` in the pattern of
      `docs/baseline/15-diagram-pagination-evidence.md`, and update that evidence document's §3 with the
      as-built numbers. *Verification:* `scripts/doc_link_check.py` and
      `tests/test_units.py::test_evidence_documents_cite_paths_that_exist` pass.
- [ ] 6.6 Statics and suite: `ruff`, `ruff format --check`, `mypy src`, `scripts/doc_link_check.py`, and the
      offline pytest lane (`addopts` already carries `-m 'not live'`). *Verification:* all five exit 0.

## Workflow follow-up (deliberately not in this change)

- **Change B — `add-source-level-diagram-splitting`:** Mermaid-source pagination with off-page connector nodes,
  its caching by `code_sha256` + renderer version, and the rule that it must not re-run inside `audit_pdf`
  (`src/ba_agent/artifacts/qa.py:287-292`) or the ReportLab fallback (`src/ba_agent/artifacts/reportlab_pdf.py:251`).
  Its measured payoff today: one saved page on one of three diagrams; 11-27-D refuses to split at all (5 of 25
  cut points clean). Design D0/D8 and Q4.
- **The kroki render path never applies `VECTOR_MERMAID_CONFIG`** (`src/ba_agent/mermaid_utils.py:480-507`):
  recorded, not fixed here (design D7).
- **Sequence-diagram paging** (D8) and **HTML diagram pagination** (Q2) stay open.
- **Q1:** whether `MIN_PAGE_SHRINK = 0.65` should become a font-size legibility rule.
