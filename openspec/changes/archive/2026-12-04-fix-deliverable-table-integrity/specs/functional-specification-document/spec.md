# functional-specification-document delta — fix-deliverable-table-integrity

## ADDED Requirements

### Requirement: Register lines dedupe at booking, not at render

Near-duplicate suppression for open-question/register lines SHALL happen when the line is
booked into the ledger; section 14 SHALL render every booked line EXCEPT an exact verbatim
repeat of a line already booked under an earlier id (the first occurrence carries the content),
so two lines citing different ids can never be content-dropped at presentation time. A refused
booking SHALL be counted in the run metrics (`open_question_duplicates_refused`), so the
suppression is not silent.

#### Scenario: Two observations differing only in cited ids

- **WHEN** final pass observes "Section 10 / KPI-071 …" and "Ledger / DAT-018 …" for the same
  theme (the leg's OPEN-009/012/020 collapse)
- **THEN** both lines stay booked and BOTH render in §14

#### Scenario: A verbatim repeat booked under a second id

- **WHEN** the identical body is booked again with a fresh id (an earlier run carried 45 such
  rows)
- **THEN** §14 renders the first occurrence only, once

## MODIFIED Requirements

### Requirement: Open questions are uniquely numbered

The Open Questions and Gaps section SHALL number its items sequentially and avoid near-duplicate
entries. Since R6 the near-duplicate decision happens at booking (ADDED requirement above), and
the render-time re-check (archived `fix-live-leg-instrument-defects`, task 4.3) closes a booked
gap line whose predicate no longer holds — so the rendered list is a re-checked subset of the
booked rows, not a fuzzy-folded one.

#### Scenario: Sequential unique open questions

- **WHEN** open questions and unresolved issues are collected
- **THEN** the section lists them with distinct sequential numbers and without exact-duplicate
  phrasing

#### Scenario: Residual count reconciles with rendered rows

- **WHEN** the document is assembled after the confirmation pass closed some items
- **THEN** the register row count (what `metadata.json` reports as OPEN) and the rendered §14
  list differ only by (a) lines the render-time re-check closed and (b) verbatim repeats folded
  into their first occurrence — every other booked row renders, and the run record reports the
  booked count
