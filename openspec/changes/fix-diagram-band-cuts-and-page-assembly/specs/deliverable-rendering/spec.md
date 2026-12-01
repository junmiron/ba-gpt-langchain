# Spec Delta

## ADDED Requirements

### Requirement: Diagram band cuts land between label rows
The geometry scan that chooses diagram band cuts SHALL resolve relative SVG length units against the font size
they apply to (own attribute, else own `style`, else the enclosing `<text>`, else the shipped default), and
SHALL represent a label of two or more rows as one block spanning all of its rows in addition to its per-row
boxes. A cut inside a wrapped label SHALL therefore carry that label's weight.

#### Scenario: An em offset is priced in user units
- **WHEN** the scan meets a label row offset written as `dy="1.1em"` on a 16 px label
- **THEN** it records a box roughly 17.6 user units tall at the row's painted position, not 1.1 units tall

#### Scenario: A cut inside a wrapped label is not free
- **WHEN** a candidate cut row falls between two rows of the same wrapped node label
- **THEN** that row scores the label's block weight, and the picker prefers a clean row within its search
  window instead

#### Scenario: A single-row label gets no block box
- **WHEN** a `<text>` element carries one row only
- **THEN** the scan records its row boxes alone, so the block rule adds no phantom weight

### Requirement: Band cuts stay near the nominal break when equally clean
Among candidate cut rows whose scored window is no worse than one above the window's minimum, the picker SHALL
choose the row nearest the band's nominal break, and the achieved cut score SHALL NOT be worse than the
previous ranking achieves on the same diagram.

#### Scenario: Cleanliness is not traded for balance
- **WHEN** the new ranking is applied to the existing picker fixtures
- **THEN** it chooses the same rows as the previous ranking (1200 and 822) with the same straddling ink
  (0 and 3)

#### Scenario: Bands come out closer to equal height
- **WHEN** a tall diagram is banded and the cuts are ranked by the new key
- **THEN** the sum of each band's deviation from the nominal band height is no larger than under the previous
  ranking, and on the measured diagrams it is smaller

### Requirement: A band's box is the ink it contains
Each band's viewport SHALL be rewritten from the elements drawn inside it: the horizontal box to their extent
plus a fixed pad, the vertical box to the cut span with its empty rows removed but never the last band's
bottom, and grown outward where drawn ink exceeds the source's declared viewport. The drawn size SHALL be
recomputed from that box, never above the page width and never above the shipped minimum-scale floor.

#### Scenario: Horizontal dead space stops shipping as whitespace
- **WHEN** a banded diagram's nodes occupy less width than its declared viewport
- **THEN** the band is drawn at the width of its content, recovering the column width the cut span wasted
  (measured 13–28% on the reference diagrams) up to the scale floor

#### Scenario: A box that hangs past the scanned extent renders whole
- **WHEN** the lowest drawn box in a diagram extends below the extent the scan measured
- **THEN** the last band's bottom edge stays at or below that box, and the box renders with all its borders

#### Scenario: Ink outside the declared viewport is not clipped
- **WHEN** a figure's drawn extent exceeds its declared viewport, including a figure too short to be banded
- **THEN** its box is grown to the drawn extent plus the pad, and no participant box border is cut off

### Requirement: Figure pages read as one figure
A banded diagram SHALL be numbered as one figure across all of its pages, captioned "<title> — page k of n",
and SHALL carry From/Continue lines in the text flow naming the **absolute** document page numbers of the
previous and next page of that figure. The ReportLab fallback, which places no page anchors, SHALL instead
caption its bands "part k of n" and SHALL NOT print page-number citations.

#### Scenario: One figure number, several pages
- **WHEN** a diagram is banded across three pages
- **THEN** all three captions carry the same figure number and pages 1, 2 and 3 of 3, and a second diagram in
  the same deliverable carries a different figure number

#### Scenario: A page reference names the right page
- **WHEN** the diagram's second page states where its previous and next pages are
- **THEN** it cites the absolute page numbers the typesetter resolved for those pages, not a page number
  relative to the diagram

#### Scenario: The fallback stays truthful
- **WHEN** the deliverable is produced by the ReportLab fallback
- **THEN** band captions say "part k of n" and no line cites a document page number
