## ADDED Requirements

### Requirement: Spanish Functional Specification assembly and static sections
In Spanish sessions, FSD assembly and static section generators SHALL emit localized section titles, cover fields, status labels, requirements summary, tables, acceptance prose, notation rows, and open questions, while parsing Spanish user stories, use-case acceptance criteria, register table headers, and glossary headers.

#### Scenario: Spanish FSD renders localized headings, cover fields, status, and summary
- **WHEN** a Spanish session builds its requirements summary and assembles its functional specification
- **THEN** all 15 section headings, title-page metadata labels (`Versión`, `Fecha`, `Estado`, `Autor`, `Patrocinador`, `Área relacionada`), status strings, and summary headings render in neutral formal Spanish

#### Scenario: Spanish user stories and use cases parse role and acceptance criteria
- **WHEN** a Spanish session captures user stories phrased as `Como <rol>, quiero <objetivo>, para <beneficio>` and use cases with `Criterios de aceptación:`
- **THEN** story-by-role grouping assigns stories to their matching Spanish persona tables instead of `Sin asignar` and use-case validation accepts the Spanish acceptance block without appending English boilerplate

#### Scenario: Spanish register tables receive ledger-owned IDs and localized headers
- **WHEN** Spanish section drafts contain tables headed `| Requisito | Objetivo |` or `| ID | Requisito | Prioridad |` with Spanish MoSCoW or severity labels
- **THEN** table ID ownership mints/aligns ledger IDs cleanly and static registers emit localized column headers and priority/category/severity display labels

#### Scenario: Spanish glossary skips localized header row and injects Spanish notation
- **WHEN** a Spanish glossary table uses `| Término | Definición |`
- **THEN** the header row is not counted or emitted as a glossary term and the notation subsection uses Spanish `Notación` and RFC-2119 Spanish definitions

### Requirement: Bilingual deterministic linting, title-block stripping, and consistency normalization
The deterministic spec linter, title-block stripper, and consistency diff engine SHALL recognize both English and Spanish headings, table headers, placeholder tokens, and cover fields so Spanish FSDs pass linting without false-positive English defects and diff cleanly across rebuilds.

#### Scenario: Spanish FSD passes lint_spec without English-heading false positives
- **WHEN** `lint_spec` validates a complete Spanish FSD with Spanish §2, §4, §5, §6, §8, §10, §11, and §13 subsections and Spanish KPI/NFR tables
- **THEN** section lookup, subsection checks, KPI trace checks, NFR topic matching, and coverage census succeed without flagging missing English headings or columns

#### Scenario: Spanish placeholder cells and missing KPI trace are flagged by lint_spec
- **WHEN** a Spanish FSD table cell contains Spanish placeholders (`Por definir`, `Pendiente`, `Ninguno`) or a Spanish KPI table lacks trace IDs in `Traza a`, while normal Spanish prose may contain domain words like `pago pendiente`
- **THEN** `lint_spec` flags the table placeholder/trace defects with Spanish stakeholder `question` text (without false-positive `TBD` prose blockers on `pago pendiente`, keeping internal diagnostic `message` canonical English)

#### Scenario: strip_title_block strips Spanish cover heading and objective quote
- **WHEN** `strip_title_block` processes a Spanish FSD beginning with `## Documento de Especificación Funcional` and `> **Objetivo.**`
- **THEN** the title table and objective block are stripped cleanly so HTML and PDF renderers do not duplicate the cover

#### Scenario: consistency_review splits Spanish sections and masks Spanish cover date and status
- **WHEN** consistency comparison splits two Spanish FSD revisions whose cover `**Fecha**` or `**Estado**` changed across days
- **THEN** each Spanish `##` heading maps to its canonical section ID and cover-only date/status changes are masked rather than reported as body changes
