# functional-specification-document delta — fix-deliverable-table-integrity

## ADDED Requirements

### Requirement: Register lines dedupe at booking, not at render

Near-duplicate suppression for open-question/register lines SHALL happen when the line is
booked into the ledger; section 14 SHALL render every booked line, so two lines citing
different ids can never be content-dropped at presentation time.

#### Scenario: Two observations differing only in cited ids

- **WHEN** final pass observes "Section 10 / KPI-071 …" and "Ledger / DAT-018 …" for the same
  theme (the leg's OPEN-009/012/020 collapse)
- **THEN** both lines stay booked and BOTH render in §14
