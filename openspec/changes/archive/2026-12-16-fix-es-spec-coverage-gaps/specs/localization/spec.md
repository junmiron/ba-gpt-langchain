# Spec Delta

## ADDED Requirements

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