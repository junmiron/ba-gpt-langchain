# deliverable-rendering Specification

## Purpose
Defines how the Functional Specification Document renders into the HTML and PDF deliverables — the navigable sidebar layout, correct Markdown list handling, and consistent heading numbering across every output format.

## Requirements

### Requirement: HTML deliverable has a navigable sidebar
The HTML deliverable SHALL present a two-column layout with a sticky table-of-contents sidebar beside the document body, indented to reflect heading level, with the current section highlighted, and the sidebar suppressed when printing and collapsed on narrow viewports.

#### Scenario: Sidebar lists document sections
- **WHEN** the deliverable HTML is opened in a browser
- **THEN** a persistent contents sidebar links to every heading, indented by level, and the visible section is highlighted

#### Scenario: Sidebar hidden when printing
- **WHEN** the deliverable is printed
- **THEN** the contents sidebar and its script are not shown

### Requirement: Consecutive list items form one list
The Markdown-to-HTML renderer SHALL group consecutive list items of the same kind into a single ordered or unordered list with one item per entry, and SHALL preserve nested list items under their parent.

#### Scenario: Ordered list keeps its sequence
- **WHEN** five consecutive `1.`–`5.` items are rendered to HTML
- **THEN** they render as one ordered list numbered 1 through 5, not five separate lists each restarting at 1

#### Scenario: Nested items stay nested
- **WHEN** a sub-bullet follows a parent bullet
- **THEN** the sub-bullet renders inside the parent item rather than as a top-level paragraph

### Requirement: Heading numbers match across formats
Subsection numbering that appears in the document SHALL be consistent in Markdown, the HTML anchors and contents links, the PDF outline, and the PDF body, so a reader sees the same number for a section in every format.

#### Scenario: A subsection shows one number everywhere
- **WHEN** a run is exported to markdown, HTML, and PDF
- **THEN** the same subsection carries the same number in each, and HTML contents links resolve to it

### Requirement: PDF cover mirrors the title-page fields
The PDF cover block SHALL render the same project, version, date, status, and sponsor/related-area values as the markdown and HTML title page, using labels that actually match the fields the document emits.

#### Scenario: Cover reflects real fields
- **WHEN** the document title page sets project, version, and status
- **THEN** the PDF cover shows those exact values rather than defaults, and its contents outline links to the numbered headings

### Requirement: HTML body fills its reading column
The HTML deliverable SHALL let the document body use the full width of its reading column instead of
a fixed measure cap, so that body text, list markers, numbered items and tables end at the same
right edge as one another.

#### Scenario: Wide viewport
- **WHEN** the deliverable is opened in a desktop window wider than 1200 px
- **THEN** the body spans the reading column beside the contents sidebar, and no table or paragraph is
  clipped to a narrower fixed width while empty space remains to its right

#### Scenario: Lists align with the text they belong to
- **WHEN** a bulleted or numbered list is rendered beside paragraphs and tables
- **THEN** its content shares the same right edge as those paragraphs and tables, with the marker
  indent applied inside the measure rather than by narrowing the content

### Requirement: Wide tables stay readable at any viewport
A table SHALL span the available width of the body and SHALL remain readable when the viewport is
narrower than the table needs, without the page itself growing a horizontal scrollbar.

#### Scenario: Many-column table on a narrow viewport
- **WHEN** a table with eight or more columns is rendered in a viewport narrower than the table needs
- **THEN** the table scrolls inside its own wrapper while the rest of the page stays put

#### Scenario: Phone-width viewport
- **WHEN** the deliverable is opened in a viewport around 400 px wide
- **THEN** the contents sidebar is collapsed, the body uses the full viewport width minus its padding,
  and no content is cut off at the right edge

### Requirement: Printed and PDF output keeps its own measure
Widening the HTML reading column SHALL NOT change the page geometry of the PDF deliverable or the
print layout of the HTML file.

#### Scenario: Print layout unaffected
- **WHEN** the widened deliverable is printed or typeset to PDF
- **THEN** the page keeps its existing A4 measure and margins, and the page-count and table-fit checks
  of the previous run still hold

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

### Requirement: Swimlane lanes are attributed from the stored record, strongest evidence first

The swimlane summary SHALL attribute each step's actor from the strongest information the run already holds, in
measured order of trust: the step's own wording, then the verified link to its authorising register row, then a
matched leading phrase — and SHALL NOT print a label-derived phrase as an actor when it names no known role or
system. A step the record cannot attribute SHALL stay in the named `Unattributed` lane and be counted.

#### Scenario: A linked row names the doer

- **WHEN** a diagram node is verified-linked to a ledger row that names a role or integration system
- **THEN** the lane for that step reads that role or system, footnoted as derived from the register

#### Scenario: The label regex would invent a doer

- **WHEN** a node label like "Duplicate check result" matches the phrase-before-verb pattern but the phrase is not
  a known role or system
- **THEN** no actor is printed for it, and the step is counted in the `Unattributed` lane instead

#### Scenario: Nothing in the record attributes the step

- **WHEN** a step has no verified link naming an actor and no role in its label
- **THEN** the table shows the `Unattributed` lane and the footnote counts it, stating each such step needs a lane
  owner before delivery

### Requirement: The status model is read from the record, and the channel says how far it goes

The status-model subsection SHALL present the state set and transitions the ledger records, citing the rows it
read, and SHALL call it canonical only when those rows came through a human channel; otherwise it SHALL state
that the recorded model awaits human confirmation. When no ledger row records a lifecycle, it SHALL state the
gap and mark the diagram-derived set as proposed. Flow-edge adjacency SHALL NOT be rendered as the status model.

#### Scenario: The record holds the model, the interview was simulated

- **WHEN** ledger rows state lifecycle states and allowed transitions but were captured through a non-human channel
- **THEN** the section prints that recorded table citing its rows and states plainly that it awaits stakeholder
  confirmation — instead of printing diagram adjacency under a "Canonical" heading

#### Scenario: The figure disagrees with the recorded model

- **WHEN** the run's figure implies states the recorded model does not name, or never reaches recorded states
- **THEN** the section prints the difference as a finding, not as a second status table

#### Scenario: No recorded states

- **WHEN** the ledger holds no rows defining lifecycle states
- **THEN** the section names the gap and labels the diagram-derived set as a proposal for the stakeholder to accept
  or replace

#### Scenario: Flow steps are not statuses

- **WHEN** the only structure available is flow-edge adjacency
- **THEN** adjacency is not rendered as the status model

### Requirement: The fallback lane typesets reader text like the primary lanes

The ReportLab fallback SHALL typeset reader-visible text the way the Typst and HTML lanes do:
underscore emphasis (`_…_`) SHALL render as italics on word boundaries, register identifiers and
`snake_case` tokens SHALL stay literal, and a fenced Mermaid block SHALL be dropped from the document
body — the figure travels as its rendered diagram — while a fenced block of any other language SHALL
still render as readable text.

#### Scenario: Underscore emphasis never reaches the reader as underscores

- **WHEN** a spec sentence carries `_TBD: no external systems …_` and the PDF is produced by the
  ReportLab fallback
- **THEN** the reader text shows the emphasized phrase without literal underscores, and the audit's
  markdown-leak scan stays empty for it

#### Scenario: Register identifiers stay literal

- **WHEN** body text or a table cell names `FR_001` or a `snake_case` field beside an emphasized
  phrase
- **THEN** the identifier renders unchanged — only whole-word underscore pairs convert

#### Scenario: Mermaid source is dropped, other fences still render

- **WHEN** the spec carries a `_Mermaid source — …_` disclosure with a fenced `mermaid` block and a
  fenced `json` block, and the fallback renders the document
- **THEN** the PDF text contains no Mermaid source lines, the json block's content stays readable,
  and the diagram itself travels as its rendered figure

### Requirement: The ReportLab fallback reflows table rows taller than the page frame

When the ReportLab fallback renders a table, any row whose laid-out height exceeds the
usable page frame SHALL split into consecutive rows that each fit the frame, carrying
the leading identifier cell on every piece so the row stays readable across the split.
Rows that already fit SHALL render unchanged. The reflow SHALL be language-neutral.

#### Scenario: An over-frame row splits instead of failing the PDF

- **WHEN** the fallback renders a spec whose table carries a row taller than the page
  frame (a narrow column holding a 400+ character cell)
- **THEN** the PDF renders with `ok=True`, the row's full cell text appears in the
  extracted text across consecutive pieces, and no `LayoutError` reaches the
  deliverable gate

#### Scenario: The id column travels with every piece

- **WHEN** a tall row splits into several pieces
- **THEN** each piece shows the row's leading identifier (e.g., `KPI-010`) in the first
  column, mirroring the Typst lane's reflow semantics

#### Scenario: Tables that fit are untouched

- **WHEN** every row of a table fits the frame
- **THEN** the table renders exactly as before the change (no reflow, no column-width
  regression)

### Requirement: Renderer selection by diagram kind

The system SHALL render each diagram through an ordered chain of renderers selected by diagram kind. The default chain for
Mermaid diagrams SHALL contain only the local `mmdc` renderer. When a remote renderer is configured, the chain SHALL try the
remote renderer first and `mmdc` second.

#### Scenario: Default configuration uses mmdc only

- **WHEN** no remote renderer is configured
- **THEN** every Mermaid diagram is rendered by `mmdc`
- **AND** the resulting SVG is byte-identical to the output produced before this change

#### Scenario: Remote configured, remote result accepted

- **WHEN** a remote renderer is configured and returns an SVG that passes the acceptance checks
- **THEN** that SVG is used
- **AND** `mmdc` is not invoked for that diagram

### Requirement: Fall-through on rejected or missing output

The system SHALL treat a renderer result that fails the acceptance checks the same as a renderer that returned nothing, and
SHALL try the next renderer in the chain. A renderer that is unreachable, times out or raises an error SHALL NOT cause the run
to fail while another renderer in the chain can still produce an accepted SVG.

#### Scenario: Remote returns an invalid SVG

- **WHEN** the remote renderer returns an SVG containing `<foreignObject>` labels
- **THEN** that SVG is rejected
- **AND** `mmdc` renders the diagram
- **AND** the rejection and its reason are recorded

#### Scenario: Remote is unreachable

- **WHEN** the remote renderer times out or is unreachable
- **THEN** `mmdc` renders the diagram
- **AND** the run does not fail

#### Scenario: Every renderer fails

- **WHEN** no renderer in the chain produces an accepted SVG
- **THEN** the diagram follows the same failure path as a diagram that produced no SVG before this change

### Requirement: Producer-independent figure normalisation

The system SHALL apply the same root-geometry normalisation and per-diagram element-id prefixing to every accepted SVG,
regardless of which renderer produced it, before the SVG is embedded in a deliverable.

#### Scenario: Remote SVG with default element ids

- **WHEN** an accepted SVG from a renderer that cannot set a root id contains generic ids such as `node1`
- **THEN** its element ids are prefixed with a per-diagram slug
- **AND** two such diagrams inlined in one document do not share any id

#### Scenario: Normalisation of an already-normalised SVG

- **WHEN** the normalisation step is applied to an `mmdc` SVG that already satisfies it
- **THEN** the SVG is unchanged

### Requirement: Graphviz neato -n swimlane renderer for process kind
The renderer chain SHALL register a `GraphvizRenderer` for kind `"process"` that computes own-grid swimlane coordinates (`Inter-Regular.ttf`), invokes `neato -n2 -Tsvg` via an argument list (no shell) with `stdin`, timeout, and output size cap, strips XML declarations/DOCTYPE/comments/`<title>` tags, injects `bands_friendly` lane headers and hairline dividers, namespaces ids per kind, and records the pinned Graphviz version in provenance.

#### Scenario: Process SVG normalised with kind-namespaced ids and determinism
- **WHEN** `render_process_svg` renders the same `ProcessDiagram` twice with the same slug on one machine
- **THEN** both outputs are byte-identical SVGs free of XML declarations, DOCTYPE, and `<title>`, with `-graph`, `-n-`, `-e-`, and `-l-` ids

### Requirement: C4 diagrams routed via mmdc with calibrated config and C4-only landscape fallback
`C4Diagram` IR SHALL emit calibrated `%%{init: {"c4": ...}}%%` Mermaid code routed through the existing `mmdc` lane, and Typst PDF figure preparation MAY rotate ONLY C4 diagrams onto landscape figure pages (`#page(flipped: true)`) when portrait scaling drops effective text below `7.0 pt` and landscape scaling improves legibility.

#### Scenario: Landscape page allowed for wide C4, disallowed for vertical process
- **WHEN** a wide C4 SVG and a vertical `process` SVG are prepared for Typst
- **THEN** `DiagramFigure.landscape` may be `True` for the C4 figure when landscape improves scale above `7.0 pt`, and MUST stay `False` for the `process` figure

### Requirement: Spanish HTML and Typst PDF localization
In Spanish sessions, HTML and Typst PDF rendering SHALL set `lang="es"` / `lang: "es"`, localize cover metadata, table of contents, page footers, diagram captions, continuation lines, and disclosure summaries, splice diagrams inline under the localized section 7 heading, and emit Spanish diagram IR fallback labels.

#### Scenario: Spanish HTML deliverable sets lang es and localizes cover, TOC, captions, and footer
- **WHEN** `build_html` renders a deliverable for a Spanish session
- **THEN** the root and diagram iframe HTML tags declare `lang="es"`, the cover, `Contenido` sidebar, iframe toolbar controls, figure captions, source disclosures, and footer render in Spanish, and `deliverable.html` passes `audit_html`

#### Scenario: Spanish Typst PDF sets lang es and localizes cover, outline, footers, captions, and continuations
- **WHEN** Typst renders a PDF for a Spanish session with multi-page banded diagrams
- **THEN** the Typst source sets `lang: "es"` and renders Spanish cover labels without duplicating `Versión`/`Fecha`/`Estado`, a `Contenido` outline, `página X de Y` footers, `Figura N — ... — página X de Y` captions, and `De página` / `Continúa en página` continuation lines

#### Scenario: Localized section 7 heading splices process diagram inline in HTML and PDF
- **WHEN** a Spanish FSD uses the localized `7. Flujo de Proceso de Extremo a Extremo y Diagrama de Proceso` heading
- **THEN** both HTML and Typst PDF splice the rendered diagram inline under section 7 rather than appending an extra diagrams section at the end of the document

#### Scenario: Spanish diagram IR fallbacks emit Spanish node, lane, and swimlane labels
- **WHEN** `process_ir`, `c4_ir`, or `graphviz_swimlane` emits default node/lane labels or swimlane truncation rows in a Spanish session
- **THEN** fallback labels (`Inicio`, `Fin`, `¿Decisión?`, `Paralelo`, `Sistema`, `Servicio`, `Módulo`, `(decisión)`) and the swimlane truncation disclosure row emit in Spanish and are recognized by Typst table handling

### Requirement: ReportLab fallback PDF registers bundled Inter font and localizes output
The ReportLab fallback PDF renderer SHALL register the vendored `Inter` TrueType font family when present to support Spanish diacritics and Unicode symbols, strip the title block consistently with Typst/HTML, and localize cover metadata, part captions, and fallback notices when `language="es"`.

#### Scenario: ReportLab fallback embeds Inter TTF for Spanish accents and Unicode symbols
- **WHEN** the ReportLab fallback renders a Spanish specification containing accented characters (`á`, `é`, `í`, `ó`, `ú`, `ü`, `ñ`, `¿`, `¡`) and Unicode symbols (`→`, `—`) with vendored `Inter` fonts available
- **THEN** the generated PDF embeds `Inter` fonts and renders those glyphs without missing-glyph boxes or encoding errors

#### Scenario: ReportLab fallback localizes cover metadata, part captions, and fallback notice
- **WHEN** the ReportLab fallback renders a Spanish session with banded or undrawn figures
- **THEN** cover metadata, `parte X de Y` captions, and the Spanish undrawn fallback notice render in Spanish without duplicating the title block

### Requirement: Swimlane edge labels never overlap each other
The swimlane label placer SHALL place every edge label at a candidate spot disjoint from every already-placed label box, every node box, and every other edge's route segments whenever such a spot exists on the label's route; when none exists it SHALL ship its least-scoring candidate and report the relaxation instead of passing it off as clean.

#### Scenario: A dense region ships no label-on-label overlap
- **WHEN** several labels compete for nearby spots on routes that cross a dense region (the live es leg's `process_diagram_1` centre is the regression case)
- **THEN** every placed label box is disjoint from every other placed label box, from all node boxes, and from all other edges' route segments

#### Scenario: Relaxation is reported, not hidden
- **WHEN** no collision-free candidate exists on a label's route within the diagram bounds
- **THEN** the placer ships its least-scoring candidate and the render result reports the relaxation, so audits see the overlap instead of trusting the diagram

#### Scenario: Long labels wrap into available gaps
- **WHEN** a long label's single-line candidate collides but a two- or three-line wrapping fits a clear gap beside its route
- **THEN** the placer considers that wrapping and places the label inside the gap rather than shipping the colliding single-line box

### Requirement: Swimlane edges route around node boxes with clear labels
Rendered swimlane diagrams SHALL keep every edge segment outside the interior of any node box it does not attach to, keep self-loop edges visible, and place each edge label on the routing grid clear of node boxes and other labels instead of leaving placement to Graphviz's default splines.

#### Scenario: Skip and back edges stay outside every node
- **WHEN** forward, skip, and back edges between node boxes are routed
- **THEN** every route is axis-aligned and no segment of any route passes through the interior of any box

#### Scenario: A self-loop stays visible
- **WHEN** a single edge whose source and destination are the same node is routed
- **THEN** the route carries at least four distinct points (a visible loop, not a collapsed stub)

#### Scenario: A rendered multi-screen flow has no line through any node
- **WHEN** a multi-screen process IR with skip and back edges is rendered to SVG and geometrically verified
- **THEN** the verification report is ok (no edge line crosses a node interior) and the verified edge count equals the IR's edge count
