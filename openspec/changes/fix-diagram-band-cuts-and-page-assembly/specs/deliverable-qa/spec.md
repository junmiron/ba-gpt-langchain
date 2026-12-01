# deliverable-qa — delta spec

## Purpose

This capability is what the PDF audit is allowed to claim about a rendered deliverable. It exists because the
diagram checks today report one aggregate number per document — a worst-cut weight with no figure, page or
element attached, warning only past a threshold that the measured corpus never reaches — so a diagram cut
through a label can ship with `"ok": true`. The capability owns the finding records, the thresholds, and the
coverage the audit must disclose; it does not own how diagrams are cut, which is `deliverable-rendering`.

## ADDED Requirements

### Requirement: A diagram cut through ink names the figure, page and elements
The audit SHALL flag a band cut whose scored window reaches the warning threshold (three or more on the shipped
weight scale), and SHALL record for each banded figure page the cut row and the elements it straddles, each
identified by its SVG identity (an `id` attribute, else class and position, else the tag name) with its weight.

#### Scenario: A cut that scores the threshold warns
- **WHEN** a deliverable's worst band cut scores six on the repaired scan
- **THEN** the audit reports a bad-cut warning naming that figure and page, where the previous threshold of
  "above six" reported nothing

#### Scenario: The finding is attributable
- **WHEN** `pdf_qa.json` is read back for a diagram with a cut through a label
- **THEN** the record states which diagram, which figure page, which cut row, and which label or stroke the cut
  crosses, rather than one number for the whole document

#### Scenario: A clean diagram still warns nobody
- **WHEN** every cut in a banded diagram lands in a clean window
- **THEN** no bad-cut warning is emitted and the per-cut records still list the cut rows examined

### Requirement: Figure pages are counted and page references are verified
The audit SHALL compare the document's page count against the figure pages the diagram pass emitted, SHALL
extract text per page, and SHALL verify on each captioned figure page that its "From Page" line cites that
page's own number minus one and its "Continue on Page" line its own number plus one. The page numbers the
document footer prints SHALL NOT be counted as figure markers.

#### Scenario: A figure page that silently doubles is caught
- **WHEN** a banded figure's page renders across two document pages
- **THEN** the citation arithmetic fails for that page, because its From or Continue reference no longer names
  the adjacent page

#### Scenario: Bands and pages are not conflated
- **WHEN** a deliverable reports more document pages than diagram bands
- **THEN** the audit states both counts per figure rather than treating the band count as the page count, as
  the stored records do today

### Requirement: The audit discloses what the diagram scan could not see
The audit SHALL report the label coverage of the diagram scan — label rows read against label rows present —
and per figure page the mode (band or single), the applied scale and the figure box in points. Ink the scan has
no branch for SHALL be recorded as a named blind spot rather than reported as clean.

#### Scenario: Labels the renderer cannot see are not counted as checked
- **WHEN** a stored diagram carries its labels as embedded HTML boxes that the typesetter draws as empty
  rectangles
- **THEN** the coverage line reports zero scanned label rows against the rows present, instead of a clean pass

#### Scenario: The page geometry a reader sees is recorded
- **WHEN** a banded diagram is audited
- **THEN** each figure page records its scale and its box extents, so a band drawn far below the page's usable
  height is visible in the record rather than inferred from a screenshot
