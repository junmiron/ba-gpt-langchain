# Spec Delta

## ADDED Requirements

### Requirement: Source-kind discriminator preserves spec canonical hashes
The system SHALL record a `source_kind` discriminator (`"spec"` or `"idea_brief"`, defaulting to `"spec"`) on `Prototype` and `PrototypeWire`, preserve it across wire round-trips, and omit `"source_kind"` from `canonical_prototype_json` when `"spec"` so pre-existing specification IR digests stay unchanged.

#### Scenario: Existing spec prototypes retain identical canonical JSON and SHA-256 digests
- **WHEN** a `Prototype` with default `source_kind="spec"` is serialized via `canonical_prototype_json` and hashed via `prototype_ir_sha256`
- **THEN** `"source_kind"` is omitted from the canonical JSON string and the digest matches the pre-change `"spec"` digest

#### Scenario: Idea-brief prototypes preserve source_kind through wire round-trips and distinct hashes
- **WHEN** a `Prototype` with `source_kind="idea_brief"` is converted via `prototype_to_wire` and back via `wire_to_prototype`
- **THEN** `source_kind` remains `"idea_brief"`, canonical JSON includes `"source_kind":"idea_brief"`, and its SHA-256 differs from an otherwise identical `"spec"` prototype

### Requirement: Brief claim IDs are validated and audited without spec-prefix warnings
When `source_kind` is `"idea_brief"`, lint and coverage auditing SHALL accept brief claim IDs matching `^c[0-9]{1,3}$` without `non_standard_req_ref` warnings, validate `row_classifications` entries against known IDs, exclude `scope_out` IDs from known IDs, reject unknown IDs as dangling references, and leave `"spec"` prefix rules unchanged.

#### Scenario: Valid brief claim IDs pass lint and compute coverage cleanly
- **WHEN** `lint_screen_plan`, `lint_prototype`, or `compute_prototype_coverage` evaluates an `"idea_brief"` plan or prototype referencing known claims such as `c1` and `c2`
- **THEN** no `non_standard_req_ref` warning is emitted, referenced claims count as `shown` or `noted`, unreferenced UI claims count as `gap`, `non-ui` classifications carry their reasons, and `supporting_refs` and `prose_context_ids` are empty

#### Scenario: Unknown or excluded brief claim IDs are rejected in lint and flagged in coverage
- **WHEN** an `"idea_brief"` plan or prototype references an unknown ID (such as `c99` or `FR-001`) or a `scope_out` ID inside `req_refs` or `row_classifications`
- **THEN** `lint_screen_plan` and `lint_prototype` report a blocking `dangling_req_ref` error and `compute_prototype_coverage` lists the ID in `dangling_refs`

### Requirement: Unconfirmed brief claims require visible note or badge disclosure
When `lint_prototype` evaluates an `"idea_brief"` prototype with `unconfirmed_ids`, any screen referencing an unconfirmed claim ID SHALL include at least one `note` or `badge` element citing that claim ID, or lint SHALL emit a blocking `unconfirmed_claim_missing_disclosure` error for that screen.

#### Scenario: Unconfirmed claim without note or badge fails lint
- **WHEN** an `"idea_brief"` screen references an ID in `unconfirmed_ids` on a `button`, `table`, or `screen.req_refs` without any `note` or `badge` element on that screen citing that ID
- **THEN** `lint_prototype` emits a blocking `unconfirmed_claim_missing_disclosure` error naming the screen and claim ID

#### Scenario: Unconfirmed claim with note or badge passes lint
- **WHEN** an `"idea_brief"` screen referencing an ID in `unconfirmed_ids` includes a `note` or `badge` element citing that ID
- **THEN** `lint_prototype` emits no `unconfirmed_claim_missing_disclosure` error for that claim
