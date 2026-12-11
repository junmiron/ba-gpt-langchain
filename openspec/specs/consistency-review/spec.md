# consistency-review Specification

## Purpose

This capability makes post-sign-off edits to a delivered specification reviewable: when an edit reopens
deliverables, the engine reports what changed and flags conflicts without blocking the rebuild, and the owner
can read that report. It owns the change-impact diff, the persisted report, the no-change signal, and the
read surface — on top of the `document-versioning` record, which it does not modify.

## Requirements

### Requirement: A post-update rebuild is reported from shipped bytes within one lineage

The system SHALL compute a change-impact report when a post-sign-off edit reopens deliverables and a
`post_edit`/`rebuilt` pass ships new bytes. The comparison SHALL be between the shipped bytes just written and
the shipped bytes of the last prior rebuilt row (or, when no rebuilt row exists, the last prior delivered row)
— never between assembled (pre-transform) and shipped (post-transform) bytes.

#### Scenario: An edit that changes content reports the changed sections

- **WHEN** a post-sign-off ledger edit reopens deliverables and the rebuild ships bytes that differ from the
  prior rebuilt/delivered row
- **THEN** a report lists the changed sections, computed from the shipped bytes of both rows

#### Scenario: A byte-identical rebuild reports no content change

- **WHEN** the rebuild ships bytes sha-identical to the prior row
- **THEN** the report records an empty change set rather than a spurious whole-document diff

#### Scenario: Assembled is never compared to shipped

- **WHEN** a report is computed
- **THEN** both sides come from the same byte lineage (shipped-vs-shipped for post-update); a report never
  compares the assembled document against shipped bytes

### Requirement: The report is persisted with the rebuilt row and is additive

The report SHALL be stored in an append-only `consistency_reports` record in the same save transaction as the
rebuilt deliver row, referencing the target version's `seq` and carrying the full report as JSON. Adding this
record SHALL NOT bump the schema version: an older build SHALL open the database and ignore the table (reports
are derived data and losing them is harmless).

#### Scenario: Report and deliver row commit together

- **WHEN** a rebuilt deliver row is recorded with a report
- **THEN** the report row and the deliver row are written in one transaction, so neither exists without the other

#### Scenario: Old builds open the database

- **WHEN** a database containing report rows is opened by a build that predates the table
- **THEN** the build opens it normally and never reads the table (the schema-version stamp is unchanged)

#### Scenario: The report is observable on the version event

- **WHEN** a rebuilt deliver row carrying a report is recorded
- **THEN** the `version` event for that row carries an additive consistency summary (report id, changed count,
  status) without introducing a new event type

### Requirement: A deduped rebuild is never silent

When a rebuild's shipped bytes are sha-identical to the latest row of the same kind and no new version row is
written, the system SHALL still surface a signal to the owner: a no-change notice, or a "report already
recorded" notice (with the report id) when a report already exists for that row.

#### Scenario: A byte-identical rebuild with no prior report

- **WHEN** a rebuild is deduped and no report exists for the dedupe-target row
- **THEN** a no-change notice is emitted (never silence)

#### Scenario: A rebuild after an interrupted pass does not claim false "no change"

- **WHEN** a rebuild is deduped and a report already exists for the dedupe-target row (e.g. after a crash
  committed the row and report but not the DONE transition)
- **THEN** a "report already recorded" notice is emitted with the report id

### Requirement: The owner can read a report

The system SHALL expose a read-only way for the owner to read a stored report: a CLI verb that prints the
report, and a read-only server endpoint that returns it.

#### Scenario: Reading a report via the CLI

- **WHEN** the owner runs the consistency-show CLI verb for a session and report id
- **THEN** the report (changed sections and findings) is printed read-only

#### Scenario: Reading a report via the API

- **WHEN** the report endpoint is called with a report id
- **THEN** the report and its findings are returned read-only

### Requirement: The diff is deterministic and cover-page-volatile fields are normalized

The changed-sections diff SHALL be deterministic (no model calls). Cover-page volatile fields — the cover date
and the document-status line — SHALL be normalized so a diff confined to them is marked cover-page-only and
excluded from the headline changed count, not reported as a content change.

#### Scenario: A cross-day rebuild does not read as a content change

- **WHEN** a rebuild differs only in the cover date (and/or status line) with identical body content
- **THEN** the affected section is marked cover-page-only and excluded from the headline changed count

### Requirement: The report is advisory and off by default

The report SHALL never gate, park, or block the rebuild: the session SHALL still complete delivery regardless of
what the report finds. With the feature disabled, the engine SHALL behave exactly as today (no report computed,
no report stored). The capability SHALL add no session-state fields, no await kinds, and no event types.

#### Scenario: The flag off preserves current behavior

- **WHEN** the consistency feature flag is off and an edit reopens deliverables
- **THEN** the rebuild proceeds exactly as before and no report is computed or stored

#### Scenario: A report never blocks delivery

- **WHEN** a rebuild produces a report with findings
- **THEN** the session still completes to DONE; nothing waits on the owner

### Requirement: Deterministic findings are limited to what has a producer

The report MAY carry deterministic findings of kind section-changed, ledger-field-conflict, and
duplicate-agreement only; other finding kinds SHALL be reserved (not emitted) until a producer exists, and the
report SHALL tolerate unknown kinds on load.

#### Scenario: A post-update report lists deterministic findings

- **WHEN** a rebuild follows an edit
- **THEN** the report's findings are deterministic (section changes, the edited ledger row's field change, and
  near-duplicate carry-over), with no model-generated contradictions