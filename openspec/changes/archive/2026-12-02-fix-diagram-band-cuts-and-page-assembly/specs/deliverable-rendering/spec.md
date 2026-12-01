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
- **THEN** that row scores the label's block weight, and the packing chooses a row that clears the block
  instead — the shipped picker searched only half a nominal band either side, which is where this defect
  survived

#### Scenario: A single-row label gets no block box
- **WHEN** a `<text>` element carries one row only
- **THEN** the scan records its row boxes alone, so the block rule adds no phantom weight

### Requirement: Cut rows are chosen as one packing, not one row at a time
The bander SHALL choose all cut rows of a banded figure together, costing the ink each slice passes near and the
deviation of every band from the nominal band height, subject to every band fitting the page box and no band
being a sliver.

#### Scenario: Bands stay close to equal height
- **WHEN** a tall diagram is banded by the packing
- **THEN** every band is between the sliver floor and the page box, and the summed deviation from the nominal
  band height stays inside the bound that floor implies

### Requirement: A chosen cut row is moved off the element it lands inside
Before drawing a band, the bander SHALL move a chosen cut row to a row that crosses no node box or label,
staying inside the bounds that keep both neighbouring bands a legal height.

#### Scenario: A row that looks clean in the row grid is snapped off the element
- **WHEN** a chosen cut row scores a clean window while a node box ends four tenths of a unit past the slice
- **THEN** the row moves to the nearest row that crosses no element, staying inside the bounds that keep both
  neighbouring bands a legal height (measured on the `tall_flowchart` fixture: row 417, box
  `basic label-container#3` ending at y=744.8, cut at 744.4)

### Requirement: An extra band is preferred to a slice through a node
Where no legal packing at the nominal band count leaves every node and label whole, the bander SHALL add a
band rather than cut through an element, up to a fixed small ceiling; past that ceiling it SHALL keep the
packing with the fewest crossings at the smaller band count.

#### Scenario: A page is cheaper than a sliced node
- **WHEN** no legal packing at the nominal band count leaves every node and label whole
- **THEN** the bander adds a band (within the ceiling) and reports the resulting band count, instead of
  shipping a diagram with a decision node cut through its vertex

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
A banded diagram SHALL be numbered as one figure across all of its pages, captioned
"Figure *i* — <title> — page k of n" with *i* the diagram's position in the deliverable, one figure page to a
sheet,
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

#### Scenario: A figure page owns its sheet
- **WHEN** two band pages of one figure would otherwise fit on the same sheet
- **THEN** the typesetter starts each band page on a new sheet, so "page k of n" and the From/Continue numbers
  mean the same sheet to the reader and to the audit
