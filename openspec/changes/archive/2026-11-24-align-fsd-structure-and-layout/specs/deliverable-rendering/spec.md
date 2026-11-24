# Spec Delta

## ADDED Requirements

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
