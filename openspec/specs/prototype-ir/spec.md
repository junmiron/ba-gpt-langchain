# prototype-ir Specification

## Purpose

Defines the typed Prototype intermediate representation (IR), strict list-with-id wire schemas, deterministic lint and budget gates, requirement coverage auditing over `FR-`/`US-`/`KPI-` rows, canonical JSON hashing, and deterministic conversion to `ProcessDiagram` for screen-flow overviews.

## Requirements

### Requirement: Typed Prototype IR and strict list-with-id wire schema
The system SHALL define validated Pydantic v2 Prototype IR models with a closed set of archetypes, named slots, element types, per-type props models, and a closed 7-action vocabulary, alongside list-with-id wire schemas exportable as strict JSON Schemas without dynamic dictionary keys.

#### Scenario: Wire schema converts to internal map representation cleanly
- **WHEN** a valid `PrototypeWire` or `Stage2ScreenOutput` list-with-id payload is converted via `wire_to_prototype` or `wire_to_screen`
- **THEN** the converter returns internal `Prototype` or `Screen` models keyed by validated `id` strings, rejects duplicate screen/slot/element IDs, bounds `states` to 1–4 unique values with `uniqueItems`, and drops any later duplicate event handler on an element with a logged warning

#### Scenario: Strict JSON Schema export satisfies OpenAI strict mode rules
- **WHEN** `strict_json_schema` exports `ScreenPlanWire` or `Stage2ScreenOutput`
- **THEN** every object node declares `additionalProperties: false` and lists all object properties as `required`, and the local server accepts it with `strict: true`

#### Scenario: Per-type props models reject mismatched element properties
- **WHEN** an element carries unknown keys or wrong field types for its `type`
- **THEN** schema validation or deterministic lint rejects the element with a typed error naming the element id and property path

### Requirement: Deterministic lint enforces structure, safety, navigation, and budgets
The system SHALL deterministically lint both `ScreenPlan` and `Prototype` IRs for unique IDs, valid archetype slots, DAG nesting depth, action targets, screen reachability, return paths, empty/error state coverage, forbidden HTML/JS/URL strings, synthetic-data hygiene, and screen/element/byte/flow-width budgets.

#### Scenario: Active content and external URL strings are rejected in lint
- **WHEN** any title, element prop, dataset cell, note, or waiver contains HTML tags, `javascript:`, `http://`, `https://`, or inline `on*=` attributes
- **THEN** `lint_prototype` returns a blocking error naming the offending field

#### Scenario: Unreachable screens and dead-end screens without return paths fail lint
- **WHEN** a screen cannot be reached from `start_screen` or a non-start screen has no outgoing `goto` action
- **THEN** `lint_prototype` reports a navigation error

#### Scenario: Screen with no elements placed in any slot fails lint
- **WHEN** a screen leaves every slot empty (zero placed element IDs)
- **THEN** `lint_prototype` reports a blocking `empty_screen_slots` error without silently dropping the screen or auto-injecting elements

#### Scenario: Table or form screens require empty or error state unless waived
- **WHEN** a screen contains a `table` or `form` element without `"empty"` or `"error"` in `states` and without `state_waiver`
- **THEN** `lint_prototype` reports a blocking error, whereas supplying a non-empty `state_waiver` clears that error

#### Scenario: Width, node, element, row, column, and screen budgets are enforced in lint
- **WHEN** a prototype exceeds `max_screens` (12), 40 elements per screen, depth 4, 8 table columns, 10 dataset rows, byte caps, or 24-node / 737 pt screen-flow width
- **THEN** `lint_prototype` reports explicit budget errors before rendering

#### Scenario: Text caps and session script hygiene are enforced in lint without silent truncation
- **WHEN** a label exceeds 120 chars, body/note text exceeds 400 chars, or a flow edge label exceeds 40 chars, OR a human-visible string contains characters outside the session language's expected scripts (such as CJK characters inside `en`/`es`)
- **THEN** `ScreenWire` preserves the full input without silent truncation and `lint_screen_plan` / `lint_prototype` report blocking `text_too_long` or `unexpected_script_character` errors naming the offending path

#### Scenario: Non-synthetic data patterns trigger warnings
- **WHEN** a mock dataset or prop includes an email outside `example.*` or a digit run of 9 or more digits or sensitive tokens
- **THEN** `lint_prototype` emits a privacy warning without mutating the IR

### Requirement: Requirement coverage audits FR, US, and KPI rows over set membership
The system SHALL compute deterministic requirement coverage across `FR-`, `US-`, and `KPI-` rows as `shown`, `noted`, `non-ui`, or `gap`, validate `INT-`, `NFR-`, and `DAT-` references, treat `UC-` rows as non-coverage planner context, and flag dangling `req_refs`.

#### Scenario: Coverage distinguishes shown, noted, non-ui, forced_noted US- rows, and gap rows
- **WHEN** `compute_prototype_coverage` evaluates spec rows against a `Prototype`
- **THEN** rows referenced by non-note elements count as `shown` (set membership only, not simulated/demonstrated behaviour), rows referenced only by `note` elements count as `noted`, true `non-ui` rows carry their reason in `non_ui_audit`, any `US-` row originally marked `non-ui` is forcibly reclassified to `noted` with `forced_noted=True` and its original reason preserved in `non_ui_audit` (never remaining `non-ui`), and uncovered UI/noted rows count as `gap`

#### Scenario: Dangling references and UC context rows are handled accurately
- **WHEN** an element references an unknown id `FR-999` while `UC-001` exists only as planner context
- **THEN** `FR-999` is reported in `dangling_refs` and `UC-001` is not counted as an uncovered gap

### Requirement: Screen flow converts deterministically to ProcessDiagram and hashes canonically
The system SHALL convert a `ScreenPlan` or `Prototype` into a valid `ProcessDiagram` via `plan_to_flow_ir` with synthetic start and terminal end nodes obeying the 24-node and 737 pt width budgets, and SHALL hash prototypes deterministically using canonical JSON.

#### Scenario: plan_to_flow_ir yields a lint-clean ProcessDiagram under width budget
- **WHEN** `plan_to_flow_ir` converts a `Prototype` or `ScreenPlan`
- **THEN** the emitted `ProcessDiagram` uses regex-valid `flow_start`/`flow_end` IDs, passes `lint_process_diagram`, and enforces the 24-node and 737 pt budgets with ledger entries when collapsed

#### Scenario: Canonical JSON and SHA-256 hash remain identical across equivalent wire orderings
- **WHEN** two equivalent `Prototype` instances have canonical JSON computed via `canonical_prototype_json`
- **THEN** `prototype_ir_sha256` produces identical digests across repeated runs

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
