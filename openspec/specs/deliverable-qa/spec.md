# deliverable-qa Specification

## Purpose
This capability is what the PDF audit is allowed to claim about a rendered deliverable. It exists because the
diagram checks today report one aggregate number per document — a worst-cut weight with no figure, page or
element attached, warning only past a threshold that the measured corpus never reaches — so a diagram cut
through a label can ship with `"ok": true`. The capability owns the finding records, the thresholds, and the
coverage the audit must disclose; it does not own how diagrams are cut, which is `deliverable-rendering`.

Two additions widened what the capability claims, and the purpose now says so. The audits own the reader-visible
text surface as well as the geometry: a line-break tag printed inside a table cell or a sentence is a finding, while
diagram source the deliverable shows on purpose is exempt (promoted 2026-12-02 by
`2026-12-02-fix-diagram-label-markup-in-reader-text`). And "the audit" means both lanes: the PDF audit and the HTML
audit, whose leak scan sees unescaped text and therefore needs the source exemption applied first.

## Requirements

### Requirement: A diagram cut through ink names the figure, page and elements
The audit SHALL flag a band cut that passes through an element of weight three or more on the shipped weight
scale (a node box or a label), and SHALL record for each banded figure page the cut row and the elements it
straddles, each identified by its SVG identity (an `id` attribute, else class and position, else the tag name)
with its weight. The ink merely *near* a cut SHALL NOT trigger the warning: it is the ranking number for
candidate rows, not a defect.

#### Scenario: A cut that scores the threshold warns
- **WHEN** a deliverable has a band cut passing through a label or node box, as the repaired scan scores it
- **THEN** the audit reports a bad-cut warning naming that figure and page, where the previous threshold of
  "above six" reported nothing

#### Scenario: A clean cut near a label stays quiet
- **WHEN** a cut lands in a gap but within two scan rows of a wrapped label
- **THEN** no bad-cut warning is emitted, because nothing the reader can see is sliced: measured over the 38
  stored sources, 13 diagrams score three or more on nearby ink while only 1 has a cut through an element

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
- **WHEN** one document sheet ends up carrying two captioned figure pages of the same figure
- **THEN** the audit names the sheet and both figure pages as a fault, because each page's "page k of n"
  caption and its From/Continue references only read correctly when a figure page owns its sheet

#### Scenario: Bands and pages are not conflated
- **WHEN** a deliverable reports more document pages than diagram bands
- **THEN** the audit records each figure's own figure-page count alongside the document page count, rather
  than treating the band total as the page count as the stored records do, and the renderer keeps one figure
  page per sheet so the two counts stay comparable per figure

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

### Requirement: The audits flag line-break markup in reader text
The HTML audit and the PDF audit SHALL treat a diagram line-break tag in reader-visible text as a text leak, and SHALL
fail the audit verdict when one is found.

#### Scenario: a deliverable whose tables carry the markup
- **WHEN** the HTML audit scans a deliverable in which 96 occurrences of the markup are visible to a reader
- **THEN** the leak is reported with its count and the verdict is `ok: false`

#### Scenario: a deliverable with none
- **WHEN** the audits scan a deliverable whose prose and tables carry no line-break markup
- **THEN** no leak of this kind is reported, and unrelated leak kinds still are

### Requirement: Diagram source shown to the reader is exempt
The audits SHALL exclude deliberately shown diagram source — fenced blocks, the diagram-source disclosure element, and
preformatted or code regions — from the text they scan for this leak, removing it before the scan unescapes the page.

#### Scenario: the only markup sits in the disclosure
- **WHEN** a deliverable's only line-break markup is inside the diagram-source disclosure shown to the reader
- **THEN** the audit reports no leak, because shown source is not a defect

#### Scenario: the escaped form
- **WHEN** the audit strips HTML tags and then unescapes the remaining text before scanning
- **THEN** the leak is matched in the form a reader actually sees, and the escaped spelling is never the marker

### Requirement: The PDF text-layer scan counts markup the layer splits
The PDF audit SHALL detect a line-break tag in the text layer even when the renderer split the tag's characters across
text runs, and SHALL report one occurrence per tag rather than per spelling.

#### Scenario: the tag is split across runs
- **WHEN** the text layer holds 96 tags of which 39 are broken across run boundaries
- **THEN** the audit reports 96, not 57, because the count is taken from the tag's opening rather than a literal string

#### Scenario: the tag is intact
- **WHEN** every occurrence survives the text layer whole
- **THEN** the count is the same as the split-aware count, so the two instruments cannot disagree silently

### Requirement: Human review loops finish before machine-only remediation

Every stakeholder-facing question and approval budget SHALL be exercised to completion before any machine-only
remediation loop runs, and the machine loop SHALL never set the session waiting on a human.

#### Scenario: Machine loop after the last human gate

- **WHEN** remediation runs after the final human gate has completed
- **THEN** it applies only fixes the record evidences, and a newly discovered question only a person can answer is
  added to the listed open findings instead of asked

#### Scenario: No-progress stop

- **WHEN** a remediation round applies zero fixes, even below the configured machine-round cap
- **THEN** the loop ends and the remaining findings ship as listed

#### Scenario: Machine-resolvable findings are resolved before delivery

- **WHEN** a finding's missing field is empty in the register and evidenced by sibling register rows, a verified
  diagram link, or the pinned corpus
- **THEN** the field is filled with its citation before the document ships, instead of shipping as an open blocker

#### Scenario: A recorded value is never machine-overwritten

- **WHEN** a proposed fill targets a register field that already holds a value
- **THEN** no write happens, the clash (recorded value, proposed value, evidence) is listed for sign-off, and the
  listing consumes no further machine round

#### Scenario: Exhaustion names its cause

- **WHEN** the machine loop ends with findings still open
- **THEN** the run's §14 and metadata state which cause ended it (cap, no-progress, or missing lane), and that line
  is never phrased as the stakeholder having stopped answering

#### Scenario: Human-resolvable findings are listed, not looped

- **WHEN** a finding records a position nobody has taken (scope, legal regime, declaration authority)
- **THEN** it stays listed for sign-off and consumes no machine round

### Requirement: Machine remediation writes stay inside what its sources evidence

Machine remediation SHALL change only register fields its sources already evidence, SHALL keep the citation with
each applied fix, and SHALL never write a human attestation or a stakeholder-confirmed label.

#### Scenario: Every machine fix names its evidence

- **WHEN** a remediation round applies a field fill
- **THEN** the fill is one of the fields the final gate already permits, and its payload carries the sibling-row,
  verified-link or corpus citation it came from

#### Scenario: Machines never speak for humans

- **WHEN** any remediation write lands in the ledger
- **THEN** it is stamped on the engine channel, and no machine path sets a stakeholder-confirmed provenance or a
  human source channel

### Requirement: Long-table pagination is measured, not photographed

The PDF quality audit SHALL report, per document, `table_orphan_rows` (continuation fragments under a repeated
header holding at most one data row) and `table_split_row_tails` (mid-cell split rows) — report-only, never
warnings — SHALL prove pairs by repeated header-band text, not x-extent, SHALL prove a cut only by source-cell
text continuity across the break, and SHALL record the lane state per page (measured / no rules / errored).

#### Scenario: A fresh table is not a continuation

- **WHEN** a different full-width table legitimately starts at a page top below an unrelated fragment
- **THEN** the pair reports no orphan and no split tail, because the header bands do not match

#### Scenario: The orphan is caught before the human eye

- **WHEN** a continuation fragment matches its parent's header band and carries at most one data row
- **THEN** `pdf_qa.json` records that page in `table_orphan_rows` while leaving `ok` true

#### Scenario: A floor band alone is not a cut

- **WHEN** a page ends in a floor-clipped rule under a repeated header but the source cell text does
  not continue under the child page's header
- **THEN** the pair is booked in `table_unverified_continuations` with that reason and never in
  `table_split_row_tails`, while a real cut with a 64pt band is proven by the same text-flow rule

#### Scenario: Geometry absence is honest

- **WHEN** a page's content stream yields no table rules or fails to parse
- **THEN** that page is listed under the geometry page record (`no_rules` or `lane_error`) and no row
  counts are invented

### Requirement: A truncated table's disclosure travels with the table

In the PDF lane, a truncated table's disclosure note SHALL render bound to the table's start (its caption slot),
never as an unbound line that can strand alone, and the note SHALL repeat the markdown deliverable's disclosure
sentence verbatim; the markdown and HTML deliverables SHALL stay byte-identical.

#### Scenario: Caption with the table, never after the page

- **WHEN** a long table breaks across pages and its final disclosure row is recognised by the emitter's exact
  template
- **THEN** the disclosure sentence renders above the grid on the page where the table starts, the row itself is
  not emitted, its width is still counted in column sizing, and no register identifier is ever dropped

### Requirement: Over-tall table rows travel whole or the class stays reported

In the typst lane, every over-tall table row SHALL either travel whole — reflowed into consecutive
whole rows instead of splitting mid-cell — or stay reported: a row whose rendered text lands below
the content box SHALL yield a report-only `table_row_overflow` finding, never silence. Markdown and
HTML deliverable content SHALL stay byte-identical either way.

#### Scenario: The §11 tail ships readable

- **WHEN** a register table holds a row taller than a page
- **THEN** the rendered PDF shows whole rows carrying the row's id on each page — unless the id cell
  is itself the over-tall one, in which case every column splits instead of duplicating — and the
  geometry lane reports no mid-cell split tails for that table

#### Scenario: An escaped row is still reported

- **WHEN** a row escapes the reflow estimate (markup-heavy or wordless content) and its text is drawn
  below the content box
- **THEN** `pdf_qa.json` records the page in `table_row_overflow` while leaving `ok` true
