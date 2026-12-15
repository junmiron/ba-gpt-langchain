# localization Specification

## Purpose

Lets stakeholders and analysts run the web interface, interviews, prompt pipelines, and deliverable exports in English (`en`) or neutral formal Spanish (`es`) while keeping identifiers, schemas, and English behavior stable.

## Requirements

### Requirement: Supported languages and immutable per-session language persistence
The system SHALL support English (`en`) and neutral formal Spanish (`es`) as session languages, defaulting to `en` when omitted. Each session SHALL lock its language at creation, persist it inside its serialized session state without incrementing the SQLite schema version, and expose it in session list and detail API responses.

#### Scenario: New session defaults to English when language is omitted
- **WHEN** a session is created via the API or session store without specifying a language
- **THEN** the persisted session language is `en` and the session cannot be mutated to another language later

#### Scenario: New Spanish session persists language without schema migration
- **WHEN** a session is created with language `es`
- **THEN** the session stores `es` inside its serialized state JSON while the SQLite schema version remains unchanged

#### Scenario: Unsupported API language returns validation error
- **WHEN** a client calls `POST /api/sessions` with an unsupported language code such as `fr`
- **THEN** the API rejects the request with HTTP `422` validation error

#### Scenario: Legacy stored session without language deserializes as English
- **WHEN** a stored session record created before language support is loaded from SQLite
- **THEN** its deserialized session language defaults to `en` without migration errors

#### Scenario: Session language is exposed in session list and detail responses
- **WHEN** the client requests the session list or a single session detail payload
- **THEN** each session summary includes its `language` field (`en` or `es`)

### Requirement: Independent Web UI language toggle and new-session default
The Web UI SHALL provide a global `EN`/`ES` language switcher persisted in browser storage without altering existing sessions. Creating a new interview SHALL default its session language to the active UI language while allowing an explicit override, and existing UI settings-parity and approval-control contracts SHALL remain satisfied.

#### Scenario: Switching UI language to Spanish updates chrome and html lang
- **WHEN** the user switches the Web UI language control to `ES`
- **THEN** the document `lang` attribute becomes `es`, navigation/composer/modal/status labels render in Spanish, and reloading the page preserves the `ES` preference

#### Scenario: New interview modal defaults to active UI language and allows override
- **WHEN** the user opens the new-interview modal while the Web UI is set to `ES`
- **THEN** the session language selector defaults to `es` and allows choosing `en` before submission

#### Scenario: Switching UI language does not mutate an existing session's language
- **WHEN** the user switches the Web UI between `EN` and `ES` while viewing an existing `es` or `en` session
- **THEN** the UI chrome changes language while the session's persisted language and its generated deliverables remain unchanged

#### Scenario: Settings parity and approval UI contracts remain intact
- **WHEN** the Web UI contract and settings parity checks inspect the frontend sources
- **THEN** the settings label map remains in exact 1:1 parity with server-settable settings and the English approval contract text remains present

### Requirement: Canonical technical identifiers and deliverable filenames
A Spanish session SHALL preserve canonical ASCII register identifiers (`FR-`, `NFR-`, `UC-`, `US-`, `KPI-`, `INT-`, `FACT-`, `RISK-`, `CONSTRAINT-`, `ASSUMPTION-`, `DECISION-`, `OPEN-`), canonical internal enum tokens, and canonical deliverable filenames while localizing user-facing labels and prose.

#### Scenario: Spanish session retains canonical register IDs and enum values
- **WHEN** requirements, use cases, risks, and KPIs are captured in a Spanish session
- **THEN** their stored identifiers use canonical ASCII prefixes (`FR-001`, `NFR-001`, `UC-001`, `KPI-001`) and internal enums store canonical values (`must`, `functional`, `High`)

#### Scenario: Spanish session exports canonical deliverable filenames
- **WHEN** a Spanish session writes its deliverable bundle to disk
- **THEN** the output directory contains `functional_specification.md`, `functional_specification.pdf`, `deliverable.html`, `requirements_summary.md`, `interview.jsonl`, and `process_diagram_1.*`

### Requirement: Active prompt templates receive session language without modifying frozen assets
Prompts rendered for a Spanish session SHALL receive a system-level instruction to emit neutral formal Spanish while keeping English prompt rendering, contract parity, the pinned reference corpus, and frozen persona templates unchanged.

#### Scenario: Spanish session injects Spanish directive into rendered prompt contracts
- **WHEN** any of the 20 active prompt templates is rendered with `language="es"`
- **THEN** the rendered system prompt instructs the model to write user-facing output in neutral formal Spanish while keeping JSON keys and enum tokens in English, and `test_prompt_contracts` passes with zero unused fields

#### Scenario: English session leaves English prompt output unchanged
- **WHEN** a prompt template is rendered with default `language="en"` or without specifying `language`
- **THEN** the rendered prompt preserves existing English instructions and contract compatibility

#### Scenario: Pinned corpus and frozen persona prompts remain unmodified
- **WHEN** Spanish support is added to the repository
- **THEN** no file under `corpus/`, `prompts/personas/`, or `prompts/human.md.j2` is modified

### Requirement: Unicode-safe normalization and Spanish token coercion
Text normalization, deduplication, and token coercion SHALL preserve Unicode letters including Spanish diacritics (`á`, `é`, `í`, `ó`, `ú`, `ü`, `ñ`), recognize Spanish priority, severity, category, and origin tokens, and support Spanish chat tool aliases and fallback messages.

#### Scenario: Accented Spanish terms survive normalization and near-duplicate detection
- **WHEN** Spanish requirements or questions containing diacritics such as `gestión`, `información`, and `autenticación` are normalized and compared
- **THEN** accented letters are preserved rather than stripped into split tokens, and Spanish stopwords are excluded from overlap scoring

#### Scenario: Spanish priority, severity, category, and origin tokens coerce to canonical enums
- **WHEN** structured extraction produces Spanish tokens such as `debe`, `debería`, `podría`, `no tendrá`, `no funcional`, `integración`, `alta`, `baja`, `estándar`, `confirmado`, `aprobar`, or `cambios`
- **THEN** schema coercion maps them to canonical enum values (`must`, `should`, `could`, `wont`, `non_functional`, `integration`, `High`, `Low`, `standard`, `confirmed`, `approve`, `changes`)

#### Scenario: Spanish chat tool aliases and fallback reply work in Spanish sessions
- **WHEN** the interactive BA chat runs in a Spanish session and invokes category filters or hits the step-cap fallback
- **THEN** Spanish category aliases (`funcional`, `no funcional`, `integración`, `datos`, `reportes`) resolve cleanly and user-facing fallback replies render in Spanish

### Requirement: Spanish deliverables carry no fixed English chrome
The deliverable surfaces of a Spanish session (assembled markdown, rendered PDF and HTML) SHALL contain no fixed English assembler chrome: every heading constant, section-mapping label, table-cell fallback, and status marker renders in the session language. English deliverables remain byte-identical, and localized fallbacks still surface content gaps rather than hiding them.

#### Scenario: Zero English chrome across es deliverable surfaces
- **WHEN** a Spanish session ships its deliverable bundle
- **THEN** the markdown, PDF, and HTML carry no fixed English heading or chrome literal (both legs' inventories census to zero), and the English bundle is unchanged

#### Scenario: Localized fallbacks do not hide capture gaps
- **WHEN** an es row lacks acceptance criteria or role evidence
- **THEN** the localized fallback string still marks the gap (no silent omission), keeping content gaps visible for fix-phase analysis

### Requirement: Permission-matrix no-actions note localizes in Spanish sessions
A Spanish session whose permission matrix records no action SHALL render the no-actions note in neutral formal Spanish; the English note remains byte-identical. The note stays a visible gap marker — it flags that the access model was not captured — never a silent omission.

#### Scenario: es session with no recorded matrix action ships the Spanish note
- **WHEN** an es session's assembled permission matrix finds no capability or permission evidence for any role
- **THEN** the note renders in Spanish (prefixed `_TBD:`) and the gap stays visible

#### Scenario: English note is byte-identical
- **WHEN** an en session reaches the same no-actions branch
- **THEN** the note is byte-identical to the pre-routing English literal

### Requirement: Unstated-rhythm cadence chrome localizes in Spanish sessions
A Spanish session whose §10.2 cadence block has metrics but no stated cadence SHALL render the unstated-cadence group label and the all-uncadenced note in neutral formal Spanish; the English label and note remain byte-identical. Both stay visible gap markers — they state that metrics were captured without a review rhythm — never a silent omission.

#### Scenario: es session with all-uncadenced metrics ships the Spanish label and note
- **WHEN** an es session's reporting register has metrics and none of them states a cadence
- **THEN** the group label and the note render in Spanish (the note prefixed `_TBD:`) and the gap stays visible

#### Scenario: English label and note are byte-identical
- **WHEN** an en session reaches the same all-uncadenced branch
- **THEN** the label and note are byte-identical to the pre-routing English literals

### Requirement: Traceability none-note keeps its emphasis in Spanish sessions
A Spanish session's traceability appendix SHALL render the no-requirements note with the same italic emphasis the English literal carries; the English note remains byte-identical.

#### Scenario: es session with no requirements ships the emphasized Spanish note
- **WHEN** an es session has no captured requirements
- **THEN** the appendix note renders as an emphasized (italic) Spanish gap marker

#### Scenario: English none-note is byte-identical
- **WHEN** an en session has no captured requirements
- **THEN** the note is byte-identical to the pre-change English literal

### Requirement: es documents flag leftover spine headings without dropping them
A Spanish session whose assembled document carries leftover H3 headings — English-looking, or es synonyms standing in for a canonical title — in sections 2, 4, 6, 10 or 11 SHALL produce a lint warning that names them per section, asked in the session language. The document keeps every relocated heading and its content; the finding asks the sponsor to confirm or rename, never lets the linter delete.

#### Scenario: es document with an English leftover heading is flagged
- **WHEN** an es session's document ships a drafted "### Exclusions" heading beside the canonical Spanish §2 spine
- **THEN** a warning finding names the heading and asks the sponsor (in Spanish) to confirm or rename it, and the heading still ships in the document

#### Scenario: canonical es document ships no leftover finding
- **WHEN** an es session's document carries only the canonical spine headings in sections 2, 4, 6, 10 and 11
- **THEN** no leftover-heading finding is raised

### Requirement: Metric trace cells localize in Spanish sessions
A Spanish session's §10.1 KPI table SHALL render the evidence-bearing trace cells — no-significant-words, no-ledger-match and ambiguous-tie — in neutral formal Spanish; the English cells remain byte-identical. The cells stay evidence-bearing TBDs (they name what the ledger does and does not support), never silently resolved; the resolved branch returns a ledger identifier and is language-neutral by construction.

#### Scenario: es session with an unmatched metric ships the Spanish cell
- **WHEN** an es session's KPI register has a metric whose words share fewer than two significant words with every ledger row
- **THEN** the Traces-to cell renders the Spanish evidence-bearing TBD and the gap stays visible

#### Scenario: English trace cells are byte-identical
- **WHEN** an en session reaches any of the three evidence-bearing branches
- **THEN** the cell is byte-identical to the pre-routing English literal