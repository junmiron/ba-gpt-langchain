# 11 — Table pagination geometry: the pre-fix control and the post-fix re-render

Covers `openspec/changes/fix-pdf-table-orphan-rows/` tasks 1.1 (control) and 2.2 (post-fix
re-render). Everything here is measured by the new geometry lane
(`src/ba_agent/artifacts/qa.py`, `_table_pagination_audit`) over PDFs already on disk plus one
offline Typst re-render of the frozen December store. No model leg was run to write it.
Numbers were re-derived 2026-12-03 after goldfish #26 finding 1 (parent-fragment misattribution);
the first version of this document carried the pre-fix detector's numbers.

## Instrument

Stroke-rule geometry over the PDF content streams (hand-written CTM-tracking interpreter, no
PyMuPDF/pdfplumber), classifying adjacent-page fragment pairs. A continuation fragment's parent is
the **bottom-most** x-matching fragment on the page above — a page can carry several same-width
fragments, and the first-listed one mislabels real orphans as row cuts (frozen p31→32).

- `table_orphan_rows` — a continuation fragment (repeated header flush with the content top) with
  an x-matching parent reaching near the page bottom, holding **≤ 2 ruled bands incl. the header**,
  i.e. at most one data row under a repeated header.
- `table_split_row_tails` (was `table_rows_split_across_pages` before the class split) — a floor
  clip border at the content floor (±3 pt) with an unruled band above it on the whole x-cluster,
  the next page opening flush under the same header words, **and** the source cell text continuing
  word-for-word across the break (text-flow proof, goldfish #28; the earlier ≥150 pt slack and
  ≥90 pt band definitions were both measured wrong by #27/#28 and are retired here — historical
  regimes: row-boundary breaks leave 0–42 pt slack, pre-reflow split rows 31–156 pt bands).
- `table_unverified_continuations` — shape says continuation, repeated header text says no (the
  identity rule of `harden-table-pagination-instrument`); and `table_geometry_pages` records
  measured / no_rules / lane_error per page.
- `table_geometry: measured | not measured` — document-level: no rules in any stream means
  *not measured*, never a silent zero.

Calibration, re-measured over four shipped PDFs: widest intra-fragment rule gap **88.5 pt**
(n = 2140), narrowest inter-table gap **92.0 pt** (n = 86) — the 90 pt clustering threshold sits in
a 3.5 pt window, pinned from both sides by
`test_the_fragment_gap_threshold_sits_inside_the_measured_window`.

Known limits, honestly booked: `row(s)` counts ruled bands, so a body drawn without interior rules
(the RACI matrix style) reads as one short fragment on a continuation page — findings name pages,
not a row census; and a fresh table starting at a page top under a previous table that ran to the
bottom is a continuation *candidate*, not a proof. Findings are report-only, never warnings, and
`pdf_qa.ok` is untouched by them.

Page model: A4 841.89 pt, template margins 2.4 cm → content box y ∈ [68, 774] (top-down). If the
template margins change, `_PAGE_TOP_PT`/`_PAGE_BOTTOM_PT` must be re-derived with it.

## Control — the check sees the defect before anything is fixed (task 1.1)

On the shipped, pre-fix PDFs the checker reports the review-25 vision finding (the §7.3 swimlane
`…` disclosure row orphaned under a repeated header), plus the sibling-class candidates:

| pre-fix PDF | §7.3 orphan reported | orphan candidates total | mid-cell cuts |
|---|---|---|---|
| `scratch_e2e/final_oracle_review_20261202` (frozen leg) | **page 40: 2 rows** | 18 | 23 |
| `scratch_e2e/rearm_20261202` | **page 41: 2 rows** | 14 | 29 |
| `scratch_e2e/rearm2_20261202` | **page 41: 2 rows** | 14 | 29 |
| `scratch_e2e/rearm3_20261202` | **page 41: 2 rows** | 15 | 29 |
| `scratch_e2e/rearm4_20261202` | **page 41: 2 rows** | 14 | 29 |
| `e2e_outputs/baseline/…/ba-20261111-221203` (37 pp) | n/a (no swimlane grid) | 2 | 0 |

Tables that complete within one page form no continuation pair and were manually confirmed silent;
that silence claim covers this class only. The sibling orphan candidates and the mid-cell cuts are
the long-cell register-table class (§2/§10–§11 rows taller than a page) — review 25 measured the
same physical class at p27 ("row [70] … 66 pt"); explicitly out of this change's scope.

## Header identity proven (filed as `harden-table-pagination-instrument`, tasks 1.1–1.3, landed 2026-12-03)

Continuation pairs now require a matching repeated-header-band text (`_page_words` visitor +
`table_orphan_rows` / `table_split_row_tails` / `table_unverified_continuations` + per-page
`table_geometry_pages`). Measured on the OLD shipped PDFs, per detector generation (orphans / proven split tails /
unverified notes) — orphans collapse toward the strands a human also sees, and candidates the
current rule cannot prove move to `unverified`:

| PDF (old, pre-reflow render) | 77bae4a fragment rule¹ | cluster band-≥90 (ad68b2e)² | text-flow (final)³ |
|---|---|---|---|
| frozen pre-fix | 1 / 5 / 21 | 1 / 12 / 21 | 9 / 22 / 43 |
| fresh leg3 | 1 / 7 / 25 | store pruned from scratch | store pruned from scratch |
| rearm | 2 / 10 / 16 | 2 / 16 / 16 | 11 / 13 / 37 |
| rearm2 | — | 2 / 16 / 16 | 11 / 13 / 37 |
| rearm3 | — | 4 / 16 / 16 | 13 / 14 / 38 |
| rearm4 | 2 / 11 / 16 | 2 / 17 / 16 | 11 / 20 / 38 |

¹ Recorded output of `scratch_e2e/harden_measure_old.py` at the 77bae4a tree
(`scratch_e2e/harden_1x_measure_old_pdf.txt`; frozen page 40 is the §7.3 fragment vision QA
photographed). Re-running it today prints the CURRENT tree's rule, so the recorded file is the citation.
² Recorded at the ad68b2e tree via `scratch_e2e/g28_measure.py` (a re-run today prints the flow-rule
column instead); the #28 review showed that rule both
fabricates on complete tall rows and misses real cuts below 90pt, so it was superseded the same day.
³ `scripts/qa/pagination_flow_acceptance.py` — floor-band candidate + source-text continuity proof (see the
final section); orphan counts rise because pairs the band rule had suppressed as cuts now fall
through to the strand class unproven.

The "23/29 cuts" figures above (shape-only detector, 2026-12-02) were inflated: the register and
use-case tables of this document family break across pages in a shape geometrically identical to a
cut — a fresh row under the repeated header, identical header words, text flowing to the floor
(measured p14–p18: 4–8 full-width rules per page — p14 4, p15–18 8 — row bands 43–137pt, 124–139
words per page inside the table span; `scripts/qa/pagination_confirm_numbers.py`). Neither "rule-free flow" (they do draw interior rules — goldfish #27 correction) nor shape
alone separates their breaks from real cuts; the whole-x-cluster floor-clip rule below (final
section) is what does.

## Post-fix offline re-render (task 2.2, orphan change; shape-only detector, superseded below)

Same store read-only, Markdown rebuilt with `own_table_ids(state, state.spec_markdown or
assemble_spec(state))` exactly as `write_deliverables` does, rendered offline through Typst into
`scratch_e2e/orphan_fix_20261202/`:

- md sha256 `003c2cc6…29b3` **identical** before and after the change (spec.py pre-change stashed
  and re-measured) — the `…` row stays in the Markdown lane byte-for-byte.
- html sha256 `ad69f039…6897` **identical** between `1772777` (pre-land) and the current tree with
  the goldfish fixes, re-derived 2026-12-03 via `scratch_e2e/orphan_fix_hashonly.py` (the earlier
  `1e4eba1e…43e9` figure came from the first parity script's different `build_html` call form and
  is superseded by this reproducible one).
- render: typst, 125 pages; `pdf_qa ok: true`, warnings 0;
  `requirements_expected: 295`, `requirements_missing: 0` (this store's id population is 295, not
  the 298 the change text estimated from the older leg).
- disclosure sentence `truncated at 25 of 28 steps` now renders once, as the caption **on page 38 —
  the swimlane grid's first page** (grid pages 38–39).
- `table_orphan_rows`: the §7.3 fragment **gone** (frozen hit at page 40; the rebuilt list is
  12,15,17,18,21,22,25,27,32,50,51,52,55,56,58,60,62,70,72,81 — 20 candidates, with reflow moving
  sibling-class hits downstream; page 81 is a §11 tail fragment).
  `table_rows_split_across_pages`: 23, the sibling class, unchanged in kind.

## Fresh-leg confirmation (oracle leg `ba-20261203-013347-1471dc`, rendered with the fix)

Caption `truncated at 25 of 30 steps` on **page 45 = the swimlane grid's first page** (grid 45–46),
no orphan candidate near it; 13 orphan candidates + 25 cuts document-wide under that tree's
detector (historical — the leg3 store was later pruned from scratch and cannot be re-measured).
Vision QA of the rebuilt frozen PDF (2026-12-03, `scratch_e2e/orphan_fix_20261202/vision/`): p38
caption above the grid, p39 healthy continuation (repeated header + 16 rows), p80/p81 show the
§11 long-cell strands the geometry lane also reports.

Raw run records: `scratch_e2e/orphan_fix_measure.py` (scratch, re-runnable offline).

## Hardening landed (harden-table-pagination tasks 1.1–1.3 + 2.1–2.2, 2026-12-03; corrected after goldfish #27)

Emitter (PDF lane only, `typst.py`): every body cell is emitted `table.cell(…, breakable: false)`
— a row that fits a page moves whole instead of splitting mid-cell — and any row estimated taller
than one page is reflowed into consecutive rows at word boundaries (`_reflow_tall_rows`: leading
id cell repeated unless the id cell is itself the tall one, split never inside `**…**`/backtick
spans, CJK counted as two columns, 1.3 wrap-slack factor). Budget measured on shipped pages: 13.4pt
line pitch, ≤56pt repeated header band, 45-line cap. Typst probed: no table-level `breakable`;
cell-level false alone makes over-tall rows OVERFLOW the content box instead of splitting — which
is why reflow comes first and why the QA lane gained the footer tripwire below.

Detector physics, as re-derived through goldfish reviews 27–28 (`scratch_e2e/g27_clusters.py`,
`scratch/goldfish/28_adversarial/`): Typst draws a clipped row's bottom border **at the content
floor** — every old-physics cut page carries a rule at the floor tolerance — 773.9pt on frozen p16/p17/p27/p51/p52, 771.3pt on p15 (the clip
border lands within ±3pt of the content floor, never further). A floor
rule alone is not proof in either direction: reflow pages DO carry floor rules (frozen 5 pages,
rearm 3 — the earlier "healthy pages carry none" claim is retracted), band size separates nothing
(#28 fabricated a complete-row floor band at 150pt and proved real cuts at 64.4/80.3pt). So
`table_split_row_tails` requires, on the whole x-cluster (never fragments — tall rows shatter
fragments, F1): a rule at the floor ±3pt with a non-degenerate unruled band above it, the next page
opening flush under the same header words, **and a text-flow proof**: the band's last words and the
child page's first words under its header must sit adjacent inside one source-markdown cell —
joined without a space too, because pre-reflow renders cut words mid-syllable
(`test_the_flow_proof_survives_mid_syllable_word_cuts`). Proven old-render bands run 31–156pt (frozen p110→111 at 31pt is vision-confirmed a real cut;
`scripts/qa/pagination_confirm_numbers.py` re-derives the full list). The
old "last rule Npt above the page bottom" numbers were fragment artifacts.

Overflow tripwire (`table_row_overflow`, new class): an unbreakable row that escapes the reflow
estimate is drawn past the content box into the footer band; the cut class cannot see that mode, so
"travel whole **or** stay reported" is enforced here (`test_a_row_that_escapes_the_reflow_estimate_reports_footer_overflow`). The reflow path itself —
which never fires on the five shipped stores — is now exercised by a real render:
`test_reflow_fires_on_a_rendered_document_and_stays_whole` renders a 420-token single cell and
proves no content is lost to a clip (all 420 tokens present, the row id repeated per whole-row
piece) and the hardened lane reads the result with tails 0, overflow 0, orphans 0 (#27 F5 closed).
One honest wrinkle surfaced while writing it: on this fixture the QA lane's word *visitor* sees
~40 of the 420 tokens (typst run packing), while pypdf's `extract_text` sees all of them — so a
flow proof on reflow output could fall back to an `unverified` note even though the render is
clean. Failing toward a note, never toward a promotion, is the designed behaviour; the test
therefore asserts on `extract_text` and class cleanliness, not visitor words.

Honest limits (all report-only candidates, never warnings): the text-flow proof is what a band
size never was — an unprovable floor-band candidate (complete tall row, or a junction with fewer
than two tokens on either side, or no source markdown supplied) is booked in `unverified` with its
reason, never promoted and never silently dropped; header-band TEXT identity is not TABLE
identity — two different tables with identical headers one page apart can merge into one pair, but
only when the parent page also shows the floor-clip band pattern (the review's F4 fixture
`scratch_e2e/goldfish27/two_tables/` reports nothing under the final rule; the register candidate
frozen p15→16 is the live illustration); a rule-free-flow cut
has no floor border and stays unclassifiable (the emitter, not the lane, makes those breaks safe);
and pages where text extraction failed are named in `table_geometry_pages.text_error` and their
cut-shaped pairs go to `unverified` instead of silently passing (F5).

Control gate (task 2.2, `scripts/table_pagination_control.py` — asserts tails=0, **overflow=0**,
**warnings=0**, sweep exact, page count sane, and the frozen md/html hashes against the recorded
pre-change values; records `scratch_e2e/pagination_control_20261203.{json,out}`):

| store | pages | provable tails | overflow | orphans | unverified | requirements | md / html sha256¹ |
|---|---|---|---|---|---|---|---|
| frozen | 125→129 | **0** | **0** | 1 (p12) | 5 | 295 expected, 0 missing | `003c2cc6…29b3` / `e4100f53…3de0` |
| rearm | 125→130 | **0** | **0** | 3 (p12, p65, p125) | 4 | 298, 0 | `4af1e147…` / `58422afe…` |
| rearm2 | 125→130 | **0** | **0** | 3 (p12, p65, p125) | 4 | 298, 0 | same pair (same store state) |
| rearm3 | 126→130 | **0** | **0** | 2 (p12, p65) | 5 | 304, 0 | `67f12e47…` / `80fd7aa7…` |
| rearm4 | 126→131 | **0** | **0** | 3 (p12, p65, p126) | 1 | 309, 0 | `1c798f2b…` / `36168f7f…` |

¹ The html hashes are NORMALIZED: `build_html` stamps the render date twice (cover “Date” row and
the `Generated <iso>` meta line), so raw html bytes — and their hash — change across calendar days
with zero content change. The gate caught itself doing this when the control re-run crossed
midnight (raw frozen hash `ad69f039…6897` on 2026-12-03 vs `2785d5a9…e7f1` on 2026-12-04, differing
only in the two stamps); `scripts/table_pagination_control.py` now masks exactly those stamps and
compares the rest byte-strict. The md hash is byte-strict as always.

Unverified 5/4/4/5/1 (each store keeps exactly one genuine header-mismatch note) after the IR-F6
fix: header identity now accepts a child band that matches a REAL source-markdown table header
(`_md_table_headers` / `_heads_match`), which demotes the “topmost band is a data row after a
tall-row split” false mismatches — the promoted pairs surface in their right class (p12/p65
continuation strands; rearm p65 vision-checked clean: complete readable row under the repeated
header). The earlier columns (6/7/7/7/7 and 10/10/10/11/7) were the superseded cluster and
pre-F6 generations.
`GATE(2.2) → ADOPT`. Old-PDF baseline under the final (text-flow) rule — the before/after the
emitter is credited with: proven mid-cell cuts frozen 22 → 0, rearm/rearm2/rearm3/rearm4
13/13/14/20 → 0; orphan strands 9–13 → 0–1; the 37–43 `unverified` notes per old store are
candidates the flow proof declines (mostly rule-free register flow). `scripts/qa/pagination_flow_acceptance.py`
also re-runs the #28 adversarial fixtures: the complete-row 150pt fabrication now reports only an
unverified note, and the 64/80/96pt real cuts all prove. (The earlier cluster-generation figures —
frozen 12, rearm 16/17 — are kept in the table above as history, from
`harden_measure_old.py`/`g28_measure.py`.)
White-space cost, disclosed (goldfish #27 F3): breakable rows jump whole, so the document grows
125→129 (frozen), 125→130 (rearm, rearm2), 126→130 (rearm3), 126→131 (rearm4) with header bands repeated more often;
judged acceptable for the print/share lane against the alternative (rows cut mid-sentence).

Re-render determinism check (goldfish #29 prep): the control renders regenerated on the final tree
are **text-identical** to the #28-backed copies (`scratch/goldfish/28_backup_control/`: 129 pages,
extracted-text sha256 `f49a0e63c0ecbd38` for frozen on both trees, re-derivable with
`scripts/qa/pagination_rerender_determinism.py`) — raw-byte drift is typst stream serialization, not content — so the vision verdicts below carry over unchanged.

Vision QA (`scratch_e2e/pagination_control_20261203/vision/`): frozen p81 — the §11 row that was
cut at p80/p81 renders complete under the repeated header; frozen p52 — register zone rows closed,
none taller than a page; frozen p39 — the `truncated at 25 of 28 steps` caption binds the swimlane
grid's first page; rearm p125 — the ambiguous orphan candidate is one header + five complete closed
rows (report-only candidate, photographed clean).
