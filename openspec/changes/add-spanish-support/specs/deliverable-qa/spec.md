## ADDED Requirements

### Requirement: Locale-aware PDF and HTML QA verification
The PDF and HTML QA gates SHALL recognize both English and Spanish figure captions, page continuation citations (`From Page`/`Continue on Page` and `De página`/`Continúa en página`), single-figure captions, and ReportLab fallback undrawn notices while preserving English QA behavior unchanged.

#### Scenario: PDF QA verifies Spanish figure captions, continuations, and outline
- **WHEN** `audit_pdf` inspects a Spanish Typst PDF containing banded figures (`Figura N — ... — página X de Y`, `De página`, `Continúa en página`) and localized headings
- **THEN** band page mapping, continuation page verification, and linked outline heading matching pass without false-positive mismatches

#### Scenario: PDF QA detects Spanish ReportLab fallback undrawn notice
- **WHEN** `audit_pdf` inspects a Spanish ReportLab PDF carrying the localized undrawn fallback notice
- **THEN** the QA report counts the undrawn band and sets the fallback check accurately instead of silently skipping it

#### Scenario: English deliverable QA output and regexes remain unchanged
- **WHEN** `audit_pdf` and `audit_html` run on English deliverables
- **THEN** all English caption/continuation assertions, findings, and outputs match prior behavior identically
