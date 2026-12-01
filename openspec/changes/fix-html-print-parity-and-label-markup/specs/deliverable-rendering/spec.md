# deliverable-rendering — delta spec

## Purpose

This capability owns how the Functional Specification Document becomes an HTML and PDF deliverable. The requirements
below add the print surface of the HTML lane: the figure plan every lane must render from, the files a banded bundle
keeps, one printed block per band bounded on both axes at a declared size, and the rule that a diagram's own line-break
markup never reaches reader text. It does not own what the audit may claim about a rendered deliverable, which is
`deliverable-qa`, and it does not restate the existing print-measure requirement.

## ADDED Requirements

### Requirement: Every lane renders the same figure plan
The export step SHALL prepare the diagrams once and pass that plan — band files, drawn fit, captions, mode, figure
index — to the HTML builder, the PDF dispatcher and both PDF renderers, so no lane re-derives banding for a deliverable
that already has a plan. A renderer called as a library without a plan MAY compute its own, and the one-plan guarantee
SHALL be scoped to the export path rather than claimed for every caller.

#### Scenario: One plan drives both lanes
- **WHEN** a session with one tall diagram and one short diagram is exported
- **THEN** the plan's band files are the images the HTML print route emits and the images the Typst source embeds, with
  the same captions in the same order

#### Scenario: A library caller without a plan still renders
- **WHEN** a renderer is called directly, as the offline scripts and existing tests do
- **THEN** it prepares its own diagrams and renders, exactly as today

### Requirement: A banded bundle keeps its parent SVG
The figure files SHALL have one writer, and a banded figure SHALL still ship its parent `process_diagram_<n>.svg`
alongside its bands, with every figure file this run produced registered in the artifact manifest.

#### Scenario: Banded figure keeps the bundle it has today
- **WHEN** a banded figure is exported
- **THEN** the deliverable folder holds the parent SVG and one file per band, no `*_band_*` file from an earlier run,
  and the manifest lists each of them

#### Scenario: Single-mode figure is unchanged
- **WHEN** a figure short enough for one page is exported
- **THEN** the bundle holds the parent SVG with its corrected viewBox and no band file

### Requirement: A banding failure never costs the HTML deliverable
Preparing the figure plan happens before the HTML is written, so a failure in banding SHALL be recorded in
`metadata.json` and the export SHALL continue with no plan rather than losing the HTML artifact.

#### Scenario: Malformed diagram still ships HTML
- **WHEN** diagram preparation raises on a malformed SVG
- **THEN** `deliverable.html` is still written, `metadata.json` records the failure, and the PDF lanes fall back to
  preparing the diagrams themselves

### Requirement: HTML print emits one block per band
For each band in the plan the HTML SHALL emit one printed block — the band image, the plan's caption for that page, and
figure-local continuation wording — instead of a single image of the parent SVG. The continuation wording SHALL NOT cite
absolute document pages, because the HTML lane has no page counter and its pagination differs from the PDF lane's.

#### Scenario: Tall figure prints as its bands
- **WHEN** a figure whose plan has three bands is printed from the HTML deliverable
- **THEN** three print blocks appear, each naming one band file, each captioned `Figure <i> — <title> — page <k> of 3`,
  and no print image points at the parent SVG

#### Scenario: No phantom page citation in HTML
- **WHEN** a banded figure is printed from the HTML deliverable
- **THEN** its continuation line reads `part <k> of <n>` and cites no page number

#### Scenario: Renderer-suppressed diagram is exempt
- **WHEN** a diagram's SVG cannot be executed and the HTML ships the suppressed-output figure
- **THEN** it keeps its single image and own caption, and the band rules do not apply to it

### Requirement: Printed figures are bounded on both axes at a declared size
The print stylesheet SHALL bound a printed figure by width as well as height and declare the printed page box, and each
print image SHALL carry the width the plan fitted it to, so the HTML lane prints the same figure size the PDF lane drew.

#### Scenario: Tall diagram is not a thumbnail
- **WHEN** the measured live case (a 967 x 2951 px flowchart, previously a 146 x 452.7 pt printed drawing) is printed
  from the fixed HTML route
- **THEN** its bands print one per sheet, each at the width the plan declared, and no printed figure is smaller than its
  plan fit

#### Scenario: Wide diagram stays inside the column
- **WHEN** the measured live case (a sequence diagram previously printed 481.3 pt wide, cut 0.8 pt past the printed
  column) is printed from the fixed HTML route
- **THEN** its printed width is at most the declared page box's content width and its right-edge labels are intact

### Requirement: Print media hides screen furniture and breaks between bands
The HTML print stylesheet SHALL hide the interaction hint and the diagram-source disclosure, and SHALL break the page
after every band block except a figure's last one.

#### Scenario: Printed page carries no screen instructions
- **WHEN** the deliverable is printed
- **THEN** no pan or zoom hint appears in a figure caption and no diagram-source disclosure control is printed

#### Scenario: Last band does not force a blank sheet
- **WHEN** the final band of a figure ends a printed sheet
- **THEN** no empty sheet follows it, which the print lane proves by finding no sheet without text and without ink

### Requirement: Diagram label markup never reaches reader text
A node label or transition label that the diagrammer wrapped for rendering SHALL be unwrapped where it is read out of
the diagram into prose, so no reader-facing surface — swimlane table, process-flow narrative, status model rows or the
excluded-flags paragraph — shows a line-break tag. Sanitising table cells is a second line of defence, not the only
one.

#### Scenario: Wrapped label prints as words
- **WHEN** a diagram label wrapped as `corporate<br/>SSO` reaches the swimlane table, the status table or the
  excluded-flags sentence
- **THEN** the deliverable shows `corporate SSO`, in Markdown, Typst and HTML alike

#### Scenario: Source keeps its markup
- **WHEN** the deliverable shows the diagram's Mermaid source
- **THEN** that source keeps its `<br/>` segments, because they are the code that produces the stacked label
