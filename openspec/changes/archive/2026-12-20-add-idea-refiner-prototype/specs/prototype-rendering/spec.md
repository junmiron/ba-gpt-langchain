# Spec Delta

## ADDED Requirements

### Requirement: Concept prototypes render distinct exploratory banners and brief-claim labels
When rendering a `Prototype` with `source_kind="idea_brief"`, the renderer SHALL overlay `CONCEPT_UI_STRINGS` (`"en"` or draft `"es"`) to display exploratory concept banners, brief-claim panel labels, concept-appropriate error text, and brief-claim coverage summaries, while keeping `"spec"` HTML and `boot_json` byte-identical to prior rendering.

#### Scenario: English and Spanish concept prototypes display exploratory concept chrome
- **WHEN** `render_prototype` renders an `"idea_brief"` prototype with `lang="en"` or `lang="es"`
- **THEN** the banner starts with `"CONCEPT PROTOTYPE (FROM IDEA BRIEF) — EXPLORATORY, NOT FINAL REQUIREMENTS"` (or the Spanish equivalent) followed by the prototype title, the reference panel labels brief claims instead of spec rows, `#proto-coverage-note` references brief claims and `concept_prototype_coverage.json`, and error-state copy refers to the requirements interview rather than specification acceptance rules

#### Scenario: Spec prototypes remain byte-identical after concept-mode changes
- **WHEN** `render_prototype` renders an existing `source_kind="spec"` prototype
- **THEN** the emitted HTML bytes and SHA-256 digest match the pre-change output exactly, with no `concept_*` keys or `"source_kind"` key injected into `boot_json`
