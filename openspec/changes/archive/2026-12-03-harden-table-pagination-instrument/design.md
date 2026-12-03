# Design — harden the table-pagination instrument

## D1 — Continuation is proven by the repeated header, not by width

Every fragment already knows its two topmost rules (`ys[0]`, `ys[1]`): that band is the header. The
audit already reads page text (`_extract_pages`, pypdf); extend it with `visitor_text` to keep word
coordinates (pypdf is an existing dependency; still no PyMuPDF/pdfplumber). A pair classifies as a
continuation only when the right fragment's header-band text (whitespace-normalized, first ~120
chars) matches the left parent's header-band text. Measured effect expected on the frozen corpus:
the confirmed false candidates (fresh tables starting at page tops — frozen p12/p15/p25 class,
114/118 fragments share the 62–533 pt width) drop out; the true §7.3/§11 strands (p40 frozen,
p41 re-arm legs, p80/p81 vision-photographed) stay. If header text is unreadable (scanned/stream
oddity), the pair is reported `unverified-continuation` — visible, not silently promoted.

## D2 — Two physics, two keys

`table_orphan_rows` — parent's last rule within `_NEAR_BOTTOM_PT` of the page bottom, right fragment
flush-top, header-matched, ≤ 1 data band. `table_split_row_tails` — right fragment flush-top and
header-matched, parent left an open band ≥ `_CUT_MIN_GAP_PT` (the long-cell split tail; the current
"cut" census). Middle-band gaps stay unclassified by construction (review 25 ruling). Consumer
inventory to update in lockstep: `qa.py` checks block, `pdf_qa.json`, `export.py` metadata (wholesale
copy — no change), `scripts/e2e_lmstudio.py` census line, `docs/baseline/11-table-pagination.md`.

## D3 — Per-page honesty

`table_geometry_pages: {"measured": [..], "no_rules": [..], "lane_error": [..]}` (1-based). Prose
pages legitimately list under `no_rules`; the record's job is that absence is stated, not implied.
The existing whole-lane `not measured (lane error)` stays for total failure.

## D4 — The long-cell class: prototype the reflow, adopt only on measurement

The §10–§11 register rows exceed a page's content box (measured open bands 220–676 pt on the
pre-reflow renders; under the flow rule the proven cut bands run 31–156 pt; tallest
measured intra-row gap 88.5 pt for ordinary rows). Typst has no row-level keep/after control, so the
emitter reflows instead: for any ruled table row whose estimated drawn height exceeds
`CONTENT_HEIGHT_PT` (estimate from cell character counts × `GLYPH_ADVANCE_PT` — both already in
`typst.py`), split each over-tall cell at a word boundary into consecutive rows; continuation rows
repeat the table's id-bearing leading cell unchanged (they are the same register entry, and the QA
id sweep must keep finding the row on every page). Typst-lane only: the Markdown and HTML bytes stay
as they are (owner ruling); `requirements_expected` counters must stay exact.
Adopt gate (control-first, like review 25 demanded): on the five shipped pre-fix PDFs the prototype
must take the mid-cell census (`table_split_row_tails` after D2) to zero while the requirement-id
sweep stays at 295/295 and md/html hashes stay byte-identical. If it does not, the class stays
report-only and the prototype is booked in the baseline as measured evidence — no half-fix ships.

## D5 — Thresholds after the identity fix

With header identity doing the discrimination, `_FRAGMENT_GAP_PT` may widen for clustering; any
change re-runs the four-leg control corpus (frozen 18/23, rearm 14-15/29, leg3 13/25 as the
candidate baseline, and the post-identity true-positive counts once measured), not just the synthetic
fixture. Constants stay derived from `typst.py` (pinned by test since 3d97c8a).

## Verification plan

1. Offline corpus control before any adoption: the six shipped PDFs, counts and page lists recorded.
2. Unit: header-band matcher (positive, whitespace-folded, negative new-table case); key split;
   per-page record.
3. Prototype measurement for D4, numbers into `docs/baseline/11-table-pagination.md` (or a new
   section) — including a rejection if that is what the data says.
4. Full offline gates per commit: ruff, ruff format, mypy src, `pytest -q`, doc-link check,
   `openspec validate --strict`; then a Goldfish review pass before archiving.

## As landed (2026-12-03, tasks 1.1–1.3 + 2.1–2.2)

- 1.1 Header-band TEXT identity gates every continuation pair (word visitor + band text injected
  onto each fragment and cluster as `head`);
  on the frozen pre-fix PDF orphans collapse 18 → 1 — exactly the §7.3 page-40 strand — and 21
  shape-only pairs move to `table_unverified_continuations`. Never promoted silently.
- 1.2 Class split landed as `table_orphan_rows` (row-boundary strand, ≤1 data row, report-only)
  and `table_split_row_tails` (mid-cell split). Two measured facts re-shaped the tail rule after
  the first control run: (a) under `breakable: false`, a row moves whole and leaves tall empty
  slack below the parent — the tail branch now requires text in that open band; (b) the register
  and use-case tables of this family break in a shape geometrically identical to a cut — the
  branch then required ruled row bodies on both sides. (Both claims in this sentence were
  superseded the same day by review 27: those tables do draw interior rules, and fragment-level
  "ruled bodies" was an accident of the 90pt gap — see the correction addendum below for the
  floor-clip rule that replaced it. Provable cuts then 5–11; under the final rule 12–17.)
- 1.3 `table_geometry_pages` records `measured / no_rules / lane_error` per page (the frozen
  store's document-level `measured` hid 33 rule-free pages).
- 2.1 Reflow prototype: `_reflow_tall_rows` (word-boundary split of rows estimated over one page,
  id column repeated on every piece) + every body cell `table.cell(…, breakable: false)`. Budget
  measured, not guessed: 13.4pt line pitch, ≤56pt repeated header band, 45-line cap. Cell-level
  `breakable: false` alone does NOT fix over-tall rows — probed: a taller-than-page cell still
  force-splits — so reflow precedes it.
- 2.2 Adoption gate PASSED on all five shipped pre-fix stores
  (`scripts/table_pagination_control.py`, `GATE(2.2) → ADOPT`): provable tails 0 (from 5–11),
  requirements sweep exact (295/298/298/304/309, 0 missing), warnings 0, and the frozen md/html
  sha256 unchanged (`003c2cc6…`/`ad69f039…`) — the mechanism is PDF-only. Vision QA confirms the
  §11 p80/81 strand renders complete and the register zone rows close within pages; the only
  residual detector output is ambiguous-shape orphan candidates (rearm p125/p126), photographed
  clean — report-only candidates by design.

## Correction after goldfish review 27 (same day)

Review 27 measured that the first landed tail rule (fragment-level slack ≥150pt + ruled fragments)
was blind where it mattered: the reflow emitter stacks rows taller than the 90pt fragment-split
threshold, shattering the very clusters that carry cut evidence, and Typst draws a clipped row's
bottom border AT the page floor rather than leaving the fragment short. The class was re-specified
on whole x-clusters: floor clip rule ±3pt, unruled ≥90pt band above it, text in the band,
repeated-header match — and re-measured: old renders show 12–17 such pages under the band rule, new renders 0.
The "5–11" figure in the first addendum was fragment-based and is superseded
(docs/baseline/11-table-pagination.md carries the corrected numbers).

Also adopted from review 27: a footer-overflow class (`table_row_overflow`) so an unbreakable row
that escapes the estimator stays reported (cell-level `breakable:false` turns over-tall rows into
floor overflow, not splits — F2); markup-safe reflow splits (never inside `**…**`/backticks — F6);
an over-tall id column is split instead of duplicated (F7); CJK counted two columns wide plus a 1.3
wrap-slack factor in the estimator (F2); word-lane extraction failures are recorded per page and
cut-shaped pairs on those pages go to `unverified` instead of silence (F5); the control gate now
asserts warnings=0, overflow=0 and the frozen md/html hashes instead of printing "html-identical"
uncompared (F9); diagram-page strokes outside the media box are dropped so `table_rules` stops
counting clipped canvas lines (F10 adjacent). Disclosed as un-fixed instrument limits: header-text
identity is not table identity (F4 merge is a report-only candidate mode); the 90–150pt floor-band
ambiguity that #27 disclosed was RESOLVED by the #28 text-flow proof (band size is only a candidate
filter now); and rule-free-flow cuts remain
unclassifiable by design — the emitter plus the overflow tripwire cover that class. ("Rule-free
flow" is shorthand from an earlier draft, corrected by review 27: those tables DO draw interior
rules, 4–8 per page; what defeats shape-only classification is that every page break there has
the cut's shape.)

Gate honesty (implementation_readiness finding 5): across the five control stores the reflow
never fires (`_reflow_tall_rows` changes 0 of 39 tables per store — no cell exceeds the budget),
so what 2.2 measured is `breakable:false` plus the detector's floor-clip rule. Reflow itself is
proven by synthetic unit tests (word-for-word rejoin, markup safety, over-tall id split, CJK
width, and the overflow tripwire with reflow disabled); it exists as the guard for register-style
stores whose cells do exceed a page.

## Correction after goldfish review 28 (same day)

Review 28 measured two blind sides of the band-size rule that #27 had introduced: a COMPLETE tall
row can fabricate the whole floor-band signature (its adversarial `e3_m26.pdf` reported a 150pt
"cut" that vision confirmed defect-free), and REAL cuts leave bands under the 90pt threshold
(`i_ablated_m31/32.pdf` at 80.3/64.4pt reported nothing — recall 3/5 on the exact regression class
the lane exists to catch). Band size was therefore demoted to a candidate filter: the class now
requires a **text-flow proof** — the band's last words and the child page's first words under its
repeated header must be adjacent inside one source-markdown cell (space-joined and mid-token-joined,
since pre-reflow renders split words mid-syllable). Unprovable candidates are booked in
`unverified` with the reason. Re-measured with the final rule: old renders 13–22 proven cuts → 0 on
all five control renders, overflow 0, fixtures 4/4 correct. Also retracted here: "healthy reflow
pages carry no floor rule" — they carry them on 5 pages (frozen) / 3 (rearm); the flow proof is what
keeps them out of the findings. Disclosed residuals: single-`*`/`_` emphasis spans now stay closed
across reflow pieces (`test_reflow_boundaries_keep_single_emphasis_spans_closed`); reflow
continuation pieces mark untouched columns with an em-dash — a deliberate continuation marker;
the probe re-renders its own evidence dir (regenerable by the committed script).
