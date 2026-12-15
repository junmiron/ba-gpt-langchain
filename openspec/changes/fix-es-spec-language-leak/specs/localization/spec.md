# Spec Delta

## ADDED Requirements

### Requirement: Spanish deliverables carry no fixed English chrome
The deliverable surfaces of a Spanish session (assembled markdown, rendered PDF and HTML) SHALL contain no fixed English assembler chrome: every heading constant, section-mapping label, table-cell fallback, and status marker renders in the session language. English deliverables remain byte-identical, and localized fallbacks still surface content gaps rather than hiding them.

#### Scenario: Zero English chrome across es deliverable surfaces
- **WHEN** a Spanish session ships its deliverable bundle
- **THEN** the markdown, PDF, and HTML carry no fixed English heading or chrome literal (both legs' inventories census to zero), and the English bundle is unchanged

#### Scenario: Localized fallbacks do not hide capture gaps
- **WHEN** an es row lacks acceptance criteria or role evidence
- **THEN** the localized fallback string still marks the gap (no silent omission), keeping content gaps visible for fix-phase analysis