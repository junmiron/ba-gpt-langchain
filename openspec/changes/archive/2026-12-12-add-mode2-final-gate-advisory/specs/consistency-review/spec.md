# Spec Delta

## ADDED Requirements

### Requirement: The final gate reports assembled-byte changes within one lineage

When the `final_gate` boundary writes a version row, the system SHALL compute a change-impact advisory report comparing the gate's assembled bytes against the assembled bytes of the latest prior `stored` row — the baseline the recorder dedupes against. The comparison SHALL stay within the assembled lineage: it SHALL NOT diff against, or fall back to, shipped-family rows.

#### Scenario: Content changed since the last recorded assembled state

- **WHEN** the gate's assembled bytes differ from the latest prior `stored` row
- **THEN** the advisory lists the changed sections, computed from the assembled bytes of both rows

#### Scenario: Assembled is never compared to shipped

- **WHEN** an advisory is computed
- **THEN** both sides come from the assembled lineage; the advisory never compares the assembled document against shipped (post-transform) bytes

### Requirement: The final-gate advisory is persisted with the gate row and is additive

The advisory SHALL be stored in the append-only `consistency_reports` table in the same save transaction as the gate row, under report mode `final_gate`, referencing the gate row's `seq`. Adding this report SHALL NOT bump the schema version and SHALL NOT add an event type: the additive consistency summary rides the gate row's `version` event.

#### Scenario: Report and gate row commit together

- **WHEN** a gate row is recorded with an advisory
- **THEN** the report row and the gate row are written in one transaction, so neither exists without the other

#### Scenario: The advisory is observable on the version event

- **WHEN** a gate row carrying an advisory is recorded
- **THEN** its `version` event carries the additive consistency summary (report id, changed count, status) without introducing a new event type

### Requirement: A deduped or baseline-less final gate is never silent

When the gate's assembled bytes are sha-identical to the latest `stored` row — so no version row is written — or when no prior `stored` row exists to compare against, the system SHALL still surface a signal to the owner: a no-change notice, or a no-baseline notice. Both SHALL ride the registered `log` event with a payload discriminator; no new event type is introduced.

#### Scenario: A byte-identical gate emits a no-change notice

- **WHEN** the gate's assembled bytes are sha-identical to the latest `stored` row and no row is written
- **THEN** a no-change advisory notice is emitted (never silence)

#### Scenario: The first gate round emits a no-baseline notice

- **WHEN** the gate records and no prior `stored` row exists for the session
- **THEN** a no-baseline advisory notice is emitted and no report is stored

### Requirement: The final-gate advisory never blocks and is off by default

The advisory SHALL never gate, park, or block the final gate: the session SHALL proceed through hold-check, remediation, and approval regardless of what the advisory finds. With the Mode 2 flag off, the engine SHALL behave exactly as today (no advisory computed, no report stored). The Mode 2 lane SHALL add no session-state fields, no await kinds, and no event types.

#### Scenario: The flag off preserves current behavior

- **WHEN** the Mode 2 flag is off and the final gate records
- **THEN** the gate proceeds exactly as before and no advisory is computed or stored

#### Scenario: An advisory never blocks approval

- **WHEN** the gate produces an advisory with findings
- **THEN** the session still proceeds to remediation and approval; nothing waits on the owner because of the advisory
