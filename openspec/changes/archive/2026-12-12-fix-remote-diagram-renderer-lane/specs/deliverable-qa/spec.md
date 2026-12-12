## ADDED Requirements

### Requirement: Acceptance checks on every renderer output

The system SHALL apply acceptance checks to the SVG returned by each renderer before that SVG can be selected. The checks
SHALL include: the SVG is well-formed XML; its root geometry is resolvable and non-degenerate; it contains no
`<foreignObject>`; its text labels are present as native `<text>` elements; and it contains no external references or
scripts. The acceptance checks SHALL use the same predicate implementations as final-deliverable QA.

#### Scenario: SVG with foreignObject labels

- **WHEN** a renderer returns an SVG whose labels are inside `<foreignObject>`
- **THEN** the SVG fails acceptance
- **AND** the failure reason names the violated check

#### Scenario: SVG with external reference

- **WHEN** a renderer returns an SVG containing a script or a non-fragment external reference
- **THEN** the SVG fails acceptance

#### Scenario: Shared predicates

- **WHEN** a predicate is changed for final-deliverable QA
- **THEN** the same change applies to renderer acceptance without a separate edit

### Requirement: Renderer provenance reporting

The system SHALL record, for each rendered figure, the name and version of the renderer that produced the selected SVG and
every attempt that was rejected or produced no result, with the reason. This record SHALL appear in the QA report and in the
bundle manifest. A renderer version that cannot be determined SHALL be reported as `unknown`.

#### Scenario: Selected renderer recorded

- **WHEN** a figure is rendered by `mmdc`
- **THEN** the QA report and manifest name `mmdc` and its version for that figure

#### Scenario: Rejected attempts recorded

- **WHEN** a remote renderer's SVG is rejected and `mmdc` produces the selected SVG
- **THEN** the record lists the remote attempt as rejected with its reason, and `mmdc` as the selected renderer

#### Scenario: Older bundles without provenance

- **WHEN** a consumer reads a manifest that has no renderer provenance
- **THEN** the manifest is still accepted as valid
