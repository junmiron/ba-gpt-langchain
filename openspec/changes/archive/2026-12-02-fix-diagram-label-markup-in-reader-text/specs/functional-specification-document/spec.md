# functional-specification-document — delta spec

## Purpose

The document echoes diagram content into prose: the swimlane table, the process-flow narrative and the status model are
all built from the diagram the diagrammer produced. Diagram labels carry line-break markup because the diagram renderer
stacks on it. This capability keeps that markup inside the diagram — a reader of the document, on screen or on paper,
never sees it, and the diagram itself is unchanged by the keeping.

Interaction note: this delta does not modify the promoted requirement "Process diagram appears inside the document"; it
constrains only the prose echo of a label, and leaves the figure, its source file and its rendered form exactly as that
requirement describes them.

## ADDED Requirements

### Requirement: Diagram labels reach prose as text
The generator SHALL strip diagram line-break markup at the point a label is read out of the diagram code into prose, so
that no reader-visible paragraph or table cell of the document contains that markup.

#### Scenario: a swimlane row
- **WHEN** a diagrammed step's label was wrapped into segments and that step appears in the swimlane table
- **THEN** the cell holds the segments joined with single spaces and no line-break markup

#### Scenario: a status-model row
- **WHEN** a status value or its note comes from a wrapped diagram label
- **THEN** the row holds those segments as text, with pipe characters and whitespace still escaped as before

#### Scenario: a sentence built outside the cell sanitizer
- **WHEN** the status model names the flags kept out of the set in a sentence assembled without the table cell sanitizer
- **THEN** that sentence carries no line-break markup either, because the stripping happens before the sentence is built

#### Scenario: hand-written breaks in model-authored diagram code
- **WHEN** a diagram label uses `<br>` or `<br />` rather than the form the generator emits
- **THEN** prose still carries no line-break markup, and the diagram source is left exactly as written

### Requirement: The diagram and its shown source keep their markup
The generator SHALL leave the diagram source file, the rendered figure and any diagram source shown to the reader
byte-for-byte as they are today, line-break markup included: the fix belongs to the prose, not to the diagram.

#### Scenario: committed diagram fixtures
- **WHEN** a run renders the committed diagram fixtures
- **THEN** the produced diagram source and figure files are byte-identical to the checked-in fixtures, every markup included

#### Scenario: the fenced diagram source in the deliverable
- **WHEN** the document shows a diagram's source inside a fenced block
- **THEN** the markup survives at the counts pinned by the fixtures (16, 35 and 0 for the three committed fixtures), and
  those occurrences are not reported as a defect
