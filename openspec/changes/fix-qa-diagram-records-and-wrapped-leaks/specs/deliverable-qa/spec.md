# deliverable-qa delta — fix-qa-diagram-records-and-wrapped-leaks

## ADDED Requirements

### Requirement: Band audit records name the physical PDF page

Every `diagram_cuts` and `diagram_pages` entry SHALL carry the physical PDF page that displays
that band (resolved from the band caption in the page text), beside the existing figure-local
band number. A band whose caption line cannot be resolved reports `pdf_page: 0` rather than a
guessed page.

#### Scenario: The clean leg's Figure 1

- **WHEN** `pdf_qa.json` of ba-20261204-210952-2b9ac6 records the Figure-1 bands with
  figure-local `page: 1` and `page: 2`
- **THEN** the same entries carry `pdf_page: 41` and `pdf_page: 42` (the pages whose text reads
  `Continue on Page 42` / `From Page 41`)

### Requirement: The leak scan sees wrapped pipe rows

The markdown-leak scan SHALL detect a pipe-delimited row (two or more cells) even when the
extracted text layer wraps it inside a longer line, so a raw-markup row absorbed into flowing
PDF text is reported. Prose carrying isolated pipes stays legal.

#### Scenario: Leg 13's wrapped rows

- **WHEN** the shipped leg-13 PDF text layer carries `| NFR-040 | Role-permission tests …`
  wrapped mid-line (44 `|` characters, `markdown_leaks: []` at the time)
- **THEN** the same text through the current scan yields a non-empty `markdown_leaks` list
