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
