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

The §10–§11 register rows exceed a page's content box (measured open bands 220–676 pt; tallest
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
