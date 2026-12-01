# deliverable-qa — delta spec

## Purpose

This capability is what the audits are allowed to claim about a rendered deliverable. The requirements below extend it
to the HTML print surface, which today is audited for structure only — the measured live bundle passed
(`ok: true`) while printing a 146 pt-tall figure thumbnail and a figure cut at the column edge. It also owns the parity
check between the plan the export step ships and what an auditor derives independently, and the browser-backed print
lane that text checks cannot replace. It does not own how figures are prepared or printed, which is
`deliverable-rendering`.

## ADDED Requirements

### Requirement: The HTML audit checks the printed figure lane
The HTML audit SHALL verify, from the deliverable's markup and the run's figure plan, that a banded figure prints one
image per band pointing at a band file, that the print stylesheet bounds figures on both axes at the declared values,
that each printed image declares the width the plan fitted it to, that captions and continuation wording match the
plan, and that no interaction hint or diagram-source control is visible in print media.

#### Scenario: The as-shipped pattern fails
- **WHEN** the audit runs over a deliverable with one print image of a parent SVG, no width cap, a pan-or-zoom hint in
  the caption and an unhidden diagram-source disclosure
- **THEN** the audit reports those defects and the deliverable is not `ok`

#### Scenario: The fixed pattern passes
- **WHEN** the audit runs over a deliverable whose print blocks, caps, declared widths and captions match the plan
- **THEN** the print checks pass, and a figure whose renderer output was suppressed is exempt from the band-count check

### Requirement: An audit without a plan says what it skipped
Plan-dependent HTML checks SHALL NOT be counted as passing when the audit has no figure plan to compare against; the
checks record SHALL name what was skipped.

#### Scenario: No plan, no silent pass
- **WHEN** the HTML audit runs with no figure plan available
- **THEN** the plan-dependent checks are reported as skipped in the checks record instead of counted as passing

### Requirement: The leak scan flags printed line-break markup without eating the source
A line-break tag in text a reader sees SHALL count as an unrendered-markup leak in both the HTML and the PDF audit.
Source that is deliberately shown — the diagram's Mermaid block in the document and the HTML source disclosure —
SHALL be removed from the scanned region before escaping is reversed, and the scan SHALL match the form the reader
actually sees rather than an escaped spelling it can never observe.

#### Scenario: Printed markup fails
- **WHEN** a deliverable's visible text contains `<br/>` inside a table cell or a sentence
- **THEN** the audit names it as a leak and the deliverable is not `ok`

#### Scenario: Shown source does not fail
- **WHEN** a deliverable's only line-break tags sit inside its diagram source disclosure or fenced Mermaid block
- **THEN** the audit reports no leak, and the source keeps its markup

### Requirement: QA grades the shipped plan against its own banding
The PDF audit SHALL keep deriving its own diagram banding, and when it is handed the plan the deliverable was rendered
from it SHALL compare the two and record a mismatch naming the figure and band, rather than auditing the plan against
itself.

#### Scenario: A wrong plan is caught
- **WHEN** the plan handed to the audit bands a figure differently from the audit's own derivation
- **THEN** the audit records a plan-mismatch warning naming the figure and the band, and the cut and page records stay
  the audit's own

#### Scenario: Agreement is silent
- **WHEN** the handed plan matches the audit's derivation
- **THEN** no mismatch warning is recorded

### Requirement: The print checks that need a renderer are a named lane
The repo SHALL provide a print lane, marked and skipped when no browser is available, that renders a committed fixture
deliverable and asserts what markup cannot show: one sheet per band located by its caption, no sheet without text and
without ink, and printed image width matching the declared plan width.

#### Scenario: Lane runs when the browser is present
- **WHEN** the print lane is requested with a browser installed
- **THEN** it renders the fixture, and a figure whose plan has three bands is found on exactly three sheets, one band
  each, with no empty sheet in the print run

#### Scenario: Lane skips without a browser
- **WHEN** the default test run executes on a machine with no browser
- **THEN** the lane is skipped, the default run stays green, and the skip is reported rather than a silent absence
