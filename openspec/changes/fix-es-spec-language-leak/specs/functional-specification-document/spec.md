# Spec Delta

## MODIFIED Requirements

### Requirement: Spanish Functional Specification assembly and static sections
In Spanish sessions, FSD assembly and static-section generators SHALL emit localized section/subsection headings, cover fields, status labels, summary, tables, acceptance prose, notation rows, open questions, fixed chrome, and cell fallbacks, while parsing Spanish stories, acceptance criteria, register and glossary headers. Spanish sessions ship one canonical section-2 set (model-drafted English headings normalized onto the Spanish i18n keys) and receive guidance naming headings in Spanish.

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

#### Scenario: An assembled Spanish FSD carries no fixed English chrome
- **WHEN** a Spanish session assembles its functional specification
- **THEN** no inventoried fixed English subsection heading, assembler chrome literal, or table-cell fallback appears in the markdown, and the English assembly output remains byte-identical to its pre-fix behaviour

#### Scenario: Section 2 ships a single canonical set
- **WHEN** a Spanish session's model-drafted scope headings arrive in English
- **THEN** they normalize onto the Spanish i18n keys and merge into the ledger-driven set: one heading set ships, no English/Spanish duplication, and the model's bullets survive under the Spanish headings

#### Scenario: Spanish drafting guidance names Spanish headings
- **WHEN** drafting guidance is presented for a Spanish session
- **THEN** the heading names it instructs the model to write come from the Spanish i18n entries, and the English guidance text remains unchanged