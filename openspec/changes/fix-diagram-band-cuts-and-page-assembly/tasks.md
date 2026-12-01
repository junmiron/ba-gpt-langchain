# Tasks

Three commits, in group order; every box states what proves it. The step numbers in
`docs/designs/2026-12-01-pdf-diagram-split-and-ink-aware-banding.md` ("WP1 step 1" …) are kept in brackets so
the plan and this ledger stay reconcilable. The commit map, since the commit messages name the work packages
rather than these groups: `746c0c2` = groups 1-2 (WP1), `21b0537` = groups 3-4 (WP2, message cites WP2's step
numbers), `10911d4` = groups 5-6 (WP3).

## 1. The scan sees label rows and label blocks, and the gate can see it

- [x] 1.1 `_resolve_length(raw, font_size)` sits next to `_attribute_number`
      (`src/ba_agent/artifacts/typst.py:578-581`): `em` multiplies the effective font size, `ex` half of it,
      `pt` converts at 96/72, `px`/bare stay user units, and `%` is left as user units on purpose — measured,
      0 of 38 stored and 12 re-rendered SVGs put a `%` on any shape dimension, so nothing in the corpus
      depends on the viewport axis. An unparseable value returns `None` and the caller falls back to the
      shipped default rather than to 0.
      *Verification:* `test_relative_lengths_resolve_against_the_font_size_they_apply_to`.
- [x] 1.2 The text branch is replaced, not extended: a label row is a box `[baseline - size, baseline]` at
      the row's real baseline, where the baseline accumulates `dy`. One correction the plan's probe missed:
      Mermaid sequence labels carry `dy="1em"` on the `<text>` **itself**, which the probe ignored — the
      as-built scan applies it, so the row sits on the ink instead of an em above it. A `<text>` of two or
      more rows also yields one weight-3 block box; a single-row label yields none.
      *Verification:* `test_a_wrapped_label_is_scanned_as_rows_and_as_one_block`,
      `test_a_single_row_label_gets_no_block_box`,
      `test_sequence_dy_offsets_are_read_as_offsets_not_as_unitless_numbers`; with product code only
      (`scratch_e2e/diagram_split/verify_product_scan.py`) the oracle diagram goes from 165 label slivers to
      80 label rows + 29 blocks and its cut moves 1370 → 1374 (0 labels sliced), and the 11-27-D flowchart's
      cut moves 1094 → 1157 with its worst cut score rising 1 → 6.
- [x] 1.3 `element_boxes(svg) -> list[ElementBox]` carries identity (`id` attribute, else class+ordinal, else
      tag name), `kind` (`shape` / `label` / `label-block`) and **x extents as well as y**, which WP2's box
      rewrite needs. `_shape_bboxes` is now a three-tuple projection, so `_ink_profile`, `cut_ink` and QA all
      read one scan.
      *Verification:* `test_element_identity_prefers_the_id_then_the_class_then_the_tag`; the profile and crop
      tests (`tests/test_svg_geometry.py`, `tests/test_pdf_export.py:244-257`) stayed green unedited.
- [x] 1.4 QA's bad-cut threshold moved from `> 6` to `>= 3` in this commit (`src/ba_agent/artifacts/qa.py:352`),
      with the measured reason in the comment. The plan predicted that `tests/test_pdf_export.py:202` and
      `:372` would change state here; measured, they do not — those fixtures' cuts stay clean under the
      repaired scan — so the threshold is pinned directly instead.
      *Verification:* `test_qa_warns_at_the_threshold_and_not_below_it` (weight 3 warns, weight 2 does not).
- [x] 1.5 The stored sequence shape is a committed fixture case, not a synthetic one:
      `tests/fixtures/diagrams/sequence_labels.svg` carries Mermaid's `dy="1em"` on `<text>` (the pattern 18
      of 38 stored sources use). *Verification:* `test_a_stored_sequence_fixture_is_scanned_at_its_drawn_rows`.

## 2. Fixtures and the golden cut manifest

- [x] 2.1 Three SVGs and their Mermaid source under `tests/fixtures/diagrams/`: `wrapped_label_flowchart`
      (the measured `ba-20261127-184925-8978b1` first diagram, re-rendered under the shipped config — copied,
      not regenerated, so the defect's own geometry is in the repo), `tall_flowchart` and `sequence_labels`
      (rendered through the product's own `render_svg_local`, i.e. `mmdc` + `VECTOR_MERMAID_CONFIG`).
      *Verification:* all three are read by `prepare_diagrams` in tests with no network and no browser.
- [x] 2.2 `tests/fixtures/diagrams/cuts.json` generated from this implementation run by
      `scratch_e2e/diagram_split/make_manifest.py` (bands, product-formula bands, cut rows, label rows, label
      blocks) and reviewed against the rendered fixture pages in
      `docs/baseline/assets/16-diagram-band-cuts/` (`fixtures-after-wp1.pdf`, 11 pages, plus the four page
      images kept as evidence).
      *Verification / finding:* the pixel review found a **new defect** the metrics missed — at two cuts a
      decision node is sliced through its vertex (`pg05-tall-flowchart_part_2_of_5_w.png`,
      `pg10-wrapped-label-flowchart_part_2_of_3_w.png`) because the picker only searches ±half a nominal band
      and a busy diagram has no clean row there. That is group 3's widened-window work, and this file is
      regenerated once the picker changes.
- [x] 2.3 Both dead allow-list lines are gone: `tests/fixtures/diagrams/cuts.json` (the file now exists) and
      `src/ba_agent/roles/final_pass.py` (the file has existed since the post-leg change landed).
      *Verification:* `scripts/doc_link_check.py` reports 0 broken citations over 33 documents, and
      `tests/test_units.py::test_evidence_documents_cite_paths_that_exist` passes.
- [x] 2.4 Properties asserted on the committed fixtures: band counts equal the product's own
      `max(2, ceil(height*scale / MAX_DIAGRAM_HEIGHT_PT))` formula, cuts equal the manifest's, no chosen cut
      crosses a manifest label row or block, and the scan's label rows/blocks equal the manifest's — so the
      assertion grades the scan against reviewed pixels rather than against itself. *Verification:*
      `test_band_cuts_match_the_committed_manifest_and_no_cut_clears_a_label`.

## 3. Cut ranking (commit 2)

- [x] 3.1 Change the picker key in `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:796-814`) to
      `(max(0, _window_weight(profile, row) - window_min), abs(row - nominal_row), row)`.
      *Verification:* `tests/test_pdf_export.py:205-216` and `:217-243` stay green unedited — measured, both
      rankings pick 1200 and 822 with `cut_ink` 0 and 3 (`scratch_e2e/diagram_split/picker_rule_probe.py`).
      *As built:* the ranking became a dynamic program over the whole feasible row range (`_pack_band_cuts`)
      plus a snap off any node box the row grid hides (`_snap_off_boxes`) — the ±half-band window the key sits
      inside was the constraint that still sliced a decision node in the WP2 pixel pass (design D9).
- [x] 3.2 Add the balance assertion (`sum(|band_pt − nominal_band_pt|)` must not increase). *Verification:* new
      assertion in `tests/test_pdf_export.py:217-243`; measured reference 321 → 269 (oracle), 271 → 112 (11-27-D).
      *As built:* balance is a cost term inside the DP and the assertion is the imbalance bound in the tiling
      test; the two references above were measured against the old picker, which no longer exists to compare to.

## 4. Band box geometry (commit 2)

- [x] 4.1 Thread `element_boxes` from `prepare_diagrams` to the band writer (today only `_ink_profile` is
      computed, `src/ba_agent/artifacts/typst.py:794`). *Verification:* no second scan of the same SVG anywhere
      in the band path (assert the scan count in a test).
- [x] 4.2 Give `_crop_svg` the horizontal axis (`_crop_svg(svg, y0, y1, x0, x1)`) and compute each band's
      `x0`/`x1` from the elements overlapping its span, widened by `BAND_PAD_USER = 8.0` and clamped to the
      declared viewBox. *Verification:* `tests/test_svg_geometry.py:123-136` updated for the signature.
- [x] 4.3 Never Y-trim the last band's bottom, with the reason in the comment (the extent pass under-reads the
      lowest box because `look=neo` shadows hang past it). *Verification:* the hang-below fixture renders the
      lowest box whole.
- [x] 4.4 Compute `widths[]` from the rewritten box; cap at 100% and at `1 / MIN_PAGE_SHRINK` (≈1.54× the
      untrimmed fit), promoting `MIN_PAGE_SHRINK` to a named constant in `typst.py`. *Verification:* a fixture
      whose trim would exceed the cap draws at the cap.
      *As built:* banded figures are fitted to `SPLIT_FIGURE_CAP_PT` (the page box less the 28 pt the
      continuation lines need) while the band *count* stays on `MAX_DIAGRAM_HEIGHT_PT` — charging the 28 pt to
      the count instead cost a whole extra sheet on two fixtures (design D9).
- [x] 4.5 Grow the box where drawn extent exceeds the declared viewBox — for bands **and** single figures
      (`src/ba_agent/artifacts/typst.py:779-782`, `:787-789`). *Verification:* on the committed sequence
      fixture, the grown box's bottom edge is at or below the lowest drawn box's bottom.
- [x] 4.6 Rewrite the tiling test (`tests/test_pdf_export.py:132-145`): cut rows tile the source exactly, band
      boxes may be narrower or wider than their span, and every scanned element in a span lies inside that
      band's box. *Verification:* the rewritten test plus the box-containment assertion.

## 5. Figure pages the reader can follow (commit 3)

- [x] 5.1 Build captions in `prepare_diagrams` (`src/ba_agent/artifacts/typst.py:824-833`): banded figures get
      "<title> — page k of n", single figures keep the bare title.
      *Verification:* `tests/test_pdf_export.py:92-103` updated, including the caption assertion at line 101
      that currently pins `"part 1 of"`.
- [x] 5.2 One figure number per diagram: `#set figure(numbering: none)` and a caption-borne "Figure i".
      *Verification:* offline assertion on the emitted Typst source (same number on all pages of one diagram, a
      different one for the next diagram) plus the text check in the live lane.
- [x] 5.3 Label each figure page (`<diagram-i-page-k>`) and emit From/Continue lines resolving absolute pages
      with `counter(page).at(<label>)`. *Verification:* the emitted source contains the labels and the
      `.at()` calls; the arithmetic itself is asserted against a rendered PDF (5.6).
      *As built:* the call needs `#context` (Typst refuses a counter read outside one), `.first()` (the page
      counter's state is a per-level array and printed as `(2,)`) and `#block(breakable: false)` — without the
      last, a `From Page` line was stranded on the sheet before its figure (design D11).
- [x] 5.4 Keep the ReportLab fallback honest: "<title> — part k of n" from the zip index, no page citations
      (`src/ba_agent/artifacts/reportlab_pdf.py:253-254`). *Verification:* `tests/test_pdf_export.py:648-678`.
- [x] 5.5 Add `mode: "band" | "single"` to `DiagramFigure` (`src/ba_agent/artifacts/typst.py:710-721`) and set
      it at all three construction sites (`:781`, `:789`, `:824-833`). *Verification:* a test asserting mode and
      page count for one banded and one single diagram.
- [x] 5.6 Live-lane assertions (marked `live`): a rendered banded diagram shows one figure number, correct
      "page k of n", and From/Continue numbers that match the pages they name. *Verification:* the offline
      lane's `-m 'not live'` default keeps the suite green without a provider.
      *As built:* these assertions run in the default lane on a Typst-rendered PDF (no provider needed, only the
      vendored binary), alongside a fabricated page that doubles two figure pages on one sheet and must fail.

## 6. QA records, page arithmetic, and the change's own evidence

- [x] 6.1 Per-cut record `{figure, page, cut_row, straddlers: [{id, weight}]}` from `element_boxes`
      (`src/ba_agent/artifacts/qa.py:287-292`). *Verification:* `tests/test_pdf_export.py:292-304` payload shape.
- [x] 6.2 Per-page record `{figure, page, mode, shrink_pct, box_pt}`. *Verification:* new assertion on a banded
      fixture's `pdf_qa.json`.
- [x] 6.3 Coverage line in the rows form (`label_rows_scanned` vs `label_rows_present`) with `<use>` recorded as
      a blind spot. *Verification:*      a fixture with `foreignObject`-only labels reports zero scanned rows.
      *As built:* the counters always ship (`label_rows_scanned`, `label_groups_present`, `use_elements`); the
      warning fires on `<use>` only, because 85 of the 103 stored legacy SVGs are the HTML-label case and that
      one is already a hard failure through `foreign_object_svgs` — warning on it too would be noise.
- [x] 6.4 Per-page text extraction in `_extract_text` (`src/ba_agent/artifacts/qa.py:55-61`) with the joined
      string still available to existing callers, and the citation arithmetic check (From = own − 1,
      Continue = own + 1) — never counting the footer's "page N of M". *Verification:* a synthetic PDF whose
      figure page doubles fails the check; existing text assertions stay green.
- [x] 6.5 Commit the before/after figure pages under `docs/baseline/assets/` in the pattern of
      `docs/baseline/15-diagram-pagination-evidence.md`, and update that evidence document's §3 with the
      as-built numbers. *Verification:* `scripts/doc_link_check.py` and
      `tests/test_units.py::test_evidence_documents_cite_paths_that_exist` pass.
- [x] 6.6 Statics and suite: `ruff`, `ruff format --check`, `mypy src`, `scripts/doc_link_check.py`, and the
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
