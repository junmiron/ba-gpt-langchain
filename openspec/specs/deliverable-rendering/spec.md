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
