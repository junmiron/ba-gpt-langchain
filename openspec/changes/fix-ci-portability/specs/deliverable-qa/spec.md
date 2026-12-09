# Spec Delta

## ADDED Requirements

### Requirement: A failed verdict names its cause in the warnings

When the PDF audit verdict fails on markdown leaks or on requirement identifiers missing from the
text, the `warnings` list SHALL name the cause — the leak count with its first occurrences, and the
missing identifiers — so a verdict can never fail on one check while `qa_warnings`, metadata and test
output show only warnings from unrelated checks.

#### Scenario: A leak decides the verdict and the warning says so

- **WHEN** a rendered PDF carries unrendered emphasis and the audit fails on `markdown_leaks`
- **THEN** `ok` is false and a warning line names the leak count and its first occurrences

#### Scenario: Missing identifiers are named

- **WHEN** requirement identifiers the PDF text should carry are absent
- **THEN** the warnings name them instead of the verdict failing silently

### Requirement: The fallback's figure-presence signal is the renderer's own

The audit SHALL NOT claim a fallback-rendered PDF is missing its diagrams merely because the pages
hold no image or form XObjects: svglib draws inline vector paths, so object counts carry no signal on
that lane. The presence claim SHALL ride on the renderer's own failure marker instead — a band the
fallback could not draw leaves its named note in the text, and the audit SHALL warn on those notes.

#### Scenario: An undrawn band is named

- **WHEN** the fallback cannot parse a band's SVG and prints its "could not be drawn" note
- **THEN** the audit warns that the figure is missing from the document, naming the marker it found

#### Scenario: A drawn figure is not falsely accused

- **WHEN** svglib draws a figure inline and the pages hold zero image and zero form XObjects
- **THEN** no "embeds no image or vector object" warning is emitted, and the verdict rests on the
  real checks
