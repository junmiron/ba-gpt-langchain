## ADDED Requirements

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
