# fix-qa-diagram-records-and-wrapped-leaks

## Why

Two booked follow-ups from the archived changes (tasks 4.5 and 4.3 of
`fix-deliverable-table-integrity`):

- **4.5** — `pdf_qa.json`'s `diagram_cuts`/`diagram_pages` entries carry `page: <band number>`,
  a **figure-local** index. On `ba-20261204-210952-2b9ac6` the audit says the Figure-1 bands are
  on "page 1/2" while they are physically on PDF pages 41/42 (proven by doc 14 §2 and the
  caption scan). Anyone triaging from the JSON has to hunt for the real page.
- **4.3** — the PDF/HTML markdown-leak detector (`qa.py` `_PIPE_ROW_RE`) is anchored to whole
  lines, so a pipe row that **wraps** in the extracted text layer is invisible: the shipped
  leg-13 PDF text layer carried 44 `|` characters while `markdown_leaks` stayed `[]`
  (goldfish #34 F34-7). The typst lane's "absorbed with no leak" claim was a blind detector.

## What changes

- Each `diagram_cuts` and `diagram_pages` entry gains `pdf_page`: the physical PDF page whose
  text carries that figure's band caption (`Figure N — … — page k of m`); 0 when no caption
  line resolves (stated, not hidden).
- `_PIPE_ROW_RE` also matches a pipe-delimited row **inside** a line (two or more cells), so a
  wrapped raw-markup row lands in `markdown_leaks`/`text_leaks`. Prose containing isolated
  pipes still cannot match (two cells still required).

## Impact

- Affected spec: `deliverable-qa` (audit records name the real page; leak scan sees wrapped
  rows).
- Affected code: `src/ba_agent/artifacts/qa.py`; tests.
- No deliverable content changes — QA reporting only.
