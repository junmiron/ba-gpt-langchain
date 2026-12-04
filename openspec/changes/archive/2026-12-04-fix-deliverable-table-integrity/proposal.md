# fix-deliverable-table-integrity

## Why

The re-arm live leg (`ba-20261204-181552-1ee5a4`, docs/baseline/13-rearm-leg-20261204.md §6)
shipped a document whose section 4 contains two writer-table defects the instruments could
neither render correctly nor name:

- **R1 — separator-first blocks (no header row).** Four tables open with `| --- | --- | --- |`
  and never write a header. The HTML export refused them and printed **11 raw `<p>| … |`
  paragraphs** (QA "unrendered markup", capped display at 10); the Typst PDF absorbed them
  with no leak, so the two lanes disagreed about what the reader sees.
- **R2 — register-id header rows.** Section 4.1's header is
  `| NFR-020 | Target | Traces to |`: the model consumed NFR-020's data row AS the header,
  losing its text from that table (it survives only in Appendix A).
- **R6 — render-time dedupe drops content.** `render_open_questions` collapses near-duplicate
  register lines by fuzzy similarity; on that leg it silently removed OPEN-009/012/020 from
  §14 even though their texts cite different ids. Content-dropping at render time is a defect;
  dedupe belongs at booking.
- **R3 — front-matter fields stay TBD** although the record names the values (Sponsor
  "Dana Whitfield" observed three times, never filled).

## What changes

- Render separator-first blocks as **headerless tables** in BOTH export lanes (content
  preserved, nothing invented), and lint them (`table_without_header`) so the review loop,
  the gate and the QA lane agree on what happened.
- Lint `register_id_header_row`: a header row whose first cell is a register id — the row
  cannot be repaired without inventing content, but the document must not pretend the table
  is complete.
- Move register-line dedupe from render time to booking time; render every booked distinct
  row (R6).
- Front-matter evidenced-fill (Sponsor etc.) in the remediation writable surface (R3).

## Impact

- Affected specs: `deliverable-qa` (rendering + lint), `functional-specification-document`
  (register lifecycle).
- Affected code: `sanitize.py` (finders), `artifacts/html.py`, `artifacts/typst.py`
  (headerless rendering), `spec.py` (lint findings; register booking-side dedupe),
  `roles/final_pass.py` + `workflow.py` (front-matter fills).
- No md content hashes change for existing frozen baselines (frozen md `003c2cc6` untouched);
  this change affects documents generated from here on.
