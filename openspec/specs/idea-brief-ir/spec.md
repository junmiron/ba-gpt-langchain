# idea-brief-ir Specification

## Purpose

The IdeaBrief IR is the idea refiner's data contract: a typed, provenance-carrying record of what the stakeholder confirmed, what the model inferred, and what stayed unknown about an idea — plus the deterministic readiness gate, lint rules, and ledger-mapping behavior that keep unconfirmed material out of the requirements register.

## Requirements

### Requirement: Typed idea brief records
The system SHALL represent an idea brief as typed records: claims, objections, alternatives, and the user-confirmed hypothesis, carrying the session language. Each claim carries an id, a field from a closed set, text, a status of confirmed, inferred, or unknown, who proposed it (user or model), and the dialogue turns grounding it. An objection cites claim ids and carries a severity; an alternative carries the turns in which the user rejected it.

#### Scenario: Confirmed claim without grounding turns is rejected
- **WHEN** a brief is constructed with a claim whose status is confirmed but whose grounding turns are empty
- **THEN** construction fails with a validation error naming the rule

#### Scenario: Oversized text or malformed claim id is rejected
- **WHEN** a claim carries text beyond the length cap or an id outside the claim-id pattern
- **THEN** construction fails

#### Scenario: Alternative without user turns is rejected
- **WHEN** an alternative carries no grounding turns
- **THEN** construction fails, because only the user can reject an option

### Requirement: Strict wire schema and deterministic conversion
The system SHALL export a JSON Schema for the brief usable with strict structured decoding — every property required, no additional properties — and SHALL convert between wire and internal records deterministically, preserving ids, statuses, proposers, and source turns.

#### Scenario: Exported schema meets strict decoding
- **WHEN** the exported JSON Schema is inspected
- **THEN** additionalProperties is false and every property is listed as required

#### Scenario: Wire round-trip preserves records
- **WHEN** a wire brief is converted to internal records and back
- **THEN** every claim id, status, proposer, and source turn survives identically

### Requirement: Deterministic readiness gate
The system SHALL compute readiness without any model call: a brief is ready when every required field — problem, actors, desired_outcome, scope_in — and at least one of success_measures or constraints carries a confirmed claim. Inferred claims SHALL NOT count toward readiness.

#### Scenario: Ready brief
- **WHEN** every required field and at least one of success_measures or constraints carries a confirmed claim
- **THEN** readiness reports ready with an empty missing list

#### Scenario: Inferred claims do not make a field ready
- **WHEN** a required field's only claim is inferred
- **THEN** readiness reports that field as missing

#### Scenario: Compound measure-or-constraint entry
- **WHEN** neither success_measures nor constraints carries a confirmed claim
- **THEN** readiness reports one missing entry naming both fields

### Requirement: Brief lint closes cross-record rules
The system SHALL lint a brief deterministically: claim ids are unique within the brief, and every objection cites only claim ids that exist in that brief, so a critic cannot invent a target.

#### Scenario: Dangling objection citation
- **WHEN** an objection cites a claim id absent from the brief
- **THEN** lint reports a blocking error naming the objection and the dangling id

#### Scenario: Duplicate claim ids
- **WHEN** two claims share an id
- **THEN** lint reports a uniqueness error

### Requirement: Ledger mapping mints rows only from confirmed claims
The system SHALL map a brief to ledger-row drafts deterministically: only confirmed claims mint rows (problem, actors, current_process to fact; constraints to constraint; risks to risk; assumptions to assumption); unknown required fields mint open-question rows; inferred claims never mint rows; no draft carries a ledger id.

#### Scenario: Fact fields mint fact drafts
- **WHEN** a confirmed claim's field is problem, actors, or current_process
- **THEN** mapping produces a fact-row draft for it

#### Scenario: Constraint, risk, and assumption fields mint their kinds
- **WHEN** a confirmed claim's field is constraints, risks, or assumptions
- **THEN** mapping produces constraint, risk, or assumption-row drafts respectively

#### Scenario: Inferred claims never mint
- **WHEN** a claim's status is inferred
- **THEN** mapping produces no row for it, whatever its field

#### Scenario: Unknown required fields mint open-question drafts
- **WHEN** a required field carries no confirmed claim
- **THEN** mapping produces an open-question-row draft naming that field
- **AND** when success_measures and constraints are both unconfirmed, exactly one such draft names both fields

#### Scenario: Requirement-shaped fields stay seeds
- **WHEN** a confirmed claim's field is desired_outcome, success_measures, scope_in, or scope_out
- **THEN** mapping produces no row, because those travel as interview seeds

#### Scenario: Drafts carry no ledger id
- **WHEN** mapping produces drafts
- **THEN** none carries a ledger id, because issuance stays with the session register

### Requirement: Row provenance follows the claim proposer
A mapped row draft's provenance SHALL follow the claim's proposer: a user-proposed confirmed claim maps to said; a model-proposed confirmed claim that the user approved maps to confirmed. The third register origin (standard) is never minted by the mapping.

#### Scenario: User-proposed claim maps to said
- **WHEN** a confirmed claim proposed by the user maps to a row
- **THEN** the draft's provenance is said

#### Scenario: Model-proposed approved claim maps to confirmed
- **WHEN** a confirmed claim proposed by the model maps to a row
- **THEN** the draft's provenance is confirmed

### Requirement: Source channel is stamped in code
The mapping SHALL stamp every row draft's source channel in code — human for real sessions, simulated for tests and evaluations — stamped by the call site and never taken from model output.

#### Scenario: Evaluation runs stamp simulated
- **WHEN** the mapping runs for an evaluation session with the call-site stamp
- **THEN** every draft carries source channel simulated, regardless of what the brief text says

#### Scenario: Default stamp is human
- **WHEN** the mapping runs without an explicit call-site stamp
- **THEN** drafts carry source channel human

### Requirement: Clipped text carries a mark outside the text

When free text is clipped to the IR length cap, the record SHALL carry a clip mark outside the bounded text: a typed flag plus the original length on the claim, the same mark on the hypothesis, and the same mark on the title. For user-authored text the full text stays retrievable from the transcript through the source turns; model-authored text is bounded by the mark plus the original length. The session records how many texts were clipped. Truncation is never silent.

#### Scenario: A clipped claim carries its mark
- **WHEN** a claim text exceeds the length cap and is clipped
- **THEN** the claim carries the typed clip flag with the original length, and the stored text is within the cap

#### Scenario: A clipped hypothesis carries its mark
- **WHEN** the hypothesis exceeds the length cap and is clipped
- **THEN** the hypothesis carries the typed clip flag with the original length

#### Scenario: A clipped title carries its mark
- **WHEN** the title exceeds the length cap and is clipped
- **THEN** the title carries the typed clip flag with the original length

#### Scenario: The mark survives a wire round-trip
- **WHEN** a marked record is converted to the wire schema and back
- **THEN** the clip flag and original length survive identically

#### Scenario: The clip count is recorded
- **WHEN** texts were clipped during the session
- **THEN** the number of clipped texts is recorded as a metric in the rendered brief document, derived from the clip marks

#### Scenario: A brief without clip marks still loads
- **WHEN** a brief written before clip marks existed is loaded
- **THEN** it loads with the clip flag false, no original length, and the readiness marker and hypothesis baseline unset

### Requirement: A clipped confirmed claim routes to the verify list

A clipped confirmed claim SHALL NOT mint a confirmed ledger row; it joins the verify subjects instead.

#### Scenario: A clipped confirmed claim produces no confirmed row and appears as a verify subject
- **WHEN** a confirmed claim was clipped to the text cap
- **THEN** no confirmed ledger row is minted for it, and it appears among the verify subjects