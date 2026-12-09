# Spec Delta

## ADDED Requirements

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
