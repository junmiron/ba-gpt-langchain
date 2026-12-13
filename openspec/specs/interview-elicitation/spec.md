# interview-elicitation Specification

## Purpose
This capability is how the interview decides what to ask next, when it may stop asking about a subject, and what the
simulated stakeholder is allowed to say. It exists because the register's size — not the renderer — is what separates
the current product from its quality goal, and because phase 2's live runs showed the elicitation loop closing
subjects on its question budget while the witness answered "Unknown; the brief does not state" to nearly every
question.

## Requirements

### Requirement: A subject closes on evidence rather than on the question budget

The interview SHALL close an agenda subject only when its answers produced ledger rows for that subject. When a
subject runs out of question budget without producing any, the session SHALL record it as an open gap rather than as
covered, and the gap SHALL reach the next round of questions.

#### Scenario: Budget exhausted with nothing captured

- **WHEN** a subject's question budget is exhausted and none of its answers added a row to the requirements ledger
- **THEN** the subject is recorded as an open gap, not as `done`
- **AND** the open gap is visible in the run record for that session

#### Scenario: A coverage probe that cannot be parsed stops claiming coverage

- **WHEN** the coverage probe fails to parse or returns an unusable decision
- **THEN** the subject is not marked covered on that basis
- **AND** the degradation is still recorded as a warning event

#### Scenario: An answer that yields rows closes the subject

- **WHEN** an answer to a subject's question adds at least one ledger row attributed to that subject
- **THEN** the subject may be closed as covered

### Requirement: Gap rounds get the budget the gap needs and the ceiling still holds

The interview SHALL allow more questions per subject during gap rounds than during first-pass coverage, while an
absolute per-session ceiling on questions asked remains enforced.

#### Scenario: A gap round asks past the first-pass budget

- **WHEN** a subject has already spent its first-pass budget and a coverage shortfall names it
- **THEN** a further question about that subject is asked
- **AND** the total number of questions asked in the session does not exceed the configured ceiling

#### Scenario: The ceiling is reached

- **WHEN** the session ceiling on questions is reached
- **THEN** no further question is asked, at any budget
- **AND** the unmet categories remain recorded as open gaps

### Requirement: Uncovered reference categories become candidate questions sourced from the corpus

The interview SHALL derive candidate questions for a gap round from the pinned reference-category checklist and, when the
corpus is indexed, from its question sets — minus the questions already asked — and SHALL ask at least one question that
names the uncovered category. The checklist is read as a measuring stick rather than retrieved as content, so the category
axis does not depend on the index being present.

#### Scenario: A category the register never mentions

- **WHEN** a reference category present in the checklist has no corresponding ledger row
- **THEN** a queued question names that category
- **AND** the question is not a duplicate of any question already asked in the session

#### Scenario: A category already settled is not asked again

- **WHEN** the ledger already carries a row for a reference category
- **THEN** that category contributes no further candidate question

### Requirement: The stakeholder witness invents no project fact from reference material

The witness lane SHALL receive no retrieved reference conventions — the corpus is kept out of that lane by construction,
so corpus wording cannot be read back as a stakeholder statement. Its answers SHALL be recorded as rehearsal material,
and its contract SHALL keep the honest exit available: an answer may say the stakeholder has never decided and name the
trade-off.

#### Scenario: The witness lane receives no corpus block

- **WHEN** a question is put to the stakeholder witness while the knowledge index is non-empty
- **THEN** the rendered witness prompt carries no reference block, and no size is configured for one
- **AND** the answer comes from the persona and the session's own question/answer history

#### Scenario: A rehearsal answer cannot read as a commitment

- **WHEN** a simulated witness answer is turned into ledger rows
- **THEN** the answer carries `answer_source` simulated and its rows carry the simulated source channel
- **AND** no row is recorded as a project fact the stakeholder stated when the brief and the captured facts do not support it

#### Scenario: A measurement persona is not the shipped witness contract

- **WHEN** an end-to-end or demo leg runs on a persona tuned to answer completely instead of hedging
- **THEN** that persona is held to no requirement to claim it has not decided — the honest exit above belongs to the
  shipped witness contract
- **AND** the leg's answers and ledger rows stay marked as rehearsal material

### Requirement: A standard the stakeholder confirmed enters the ledger marked as a standard

A ledger row that originates from a reference standard the extraction pass labelled as such, rather than from the
stakeholder's own words, SHALL carry provenance naming that origin. The origin is the system's own classification of its
draft at the moment the row is written: no retrieved text is in front of the pass that assigns it, and the label is not
evidence that a person or a source established the practice.

#### Scenario: The origin is assigned when the row is written

- **WHEN** the pass that turns an answer into claim rows words the practice as standard practice, a convention, a policy
  or an industry norm
- **THEN** the row is written with that origin rather than as something the stakeholder said

#### Scenario: A proposed standard accepted by the stakeholder is upgraded, never downgraded

- **WHEN** rows written with `standard` provenance are offered to the stakeholder as accept-or-defer and the stakeholder
  accepts them
- **THEN** those rows are restamped to `confirmed`
- **AND** a row whose provenance is already the stakeholder's own words is never touched by that restamp

### Requirement: The end of questioning is announced to the stakeholder

When the session's interview question phase is complete, the engine SHALL record a stakeholder-facing hand-off note
stating that the questions are done, that summary and scope confirmation may still follow, and that drafting,
cross-checking and record-evidenced quality work will then run without the stakeholder until the document is ready
to review — the existing readiness notification is unchanged.

#### Scenario: Interview ends, drafting path begins

- **WHEN** the last interview question phase closes and the session moves toward drafting
- **THEN** the event stream carries the hand-off note in the stakeholder channel before any machine-only loop runs

#### Scenario: The note asks for nothing

- **WHEN** the hand-off note is recorded
- **THEN** the session does not enter an awaiting state and no question is implied by the note

### Requirement: Every prompt that consumes retrieval is counted

Each prompt lane that is handed a retrieved reference block SHALL record the queries and characters it was given, including
the asking side (plan, next question, section writer), so a measurement wave cannot read a lane's silence as evidence that
the lane does not use the corpus.

#### Scenario: The asking side is visible in the run counters

- **WHEN** an interview plan, next question or document section is generated with a non-empty knowledge index
- **THEN** the run records the retrieval query and the size of the block handed to that prompt
- **AND** the counters for that lane are distinguishable from the gap-analyst and critic lanes

#### Scenario: An unused field does not masquerade as a measurement

- **WHEN** a retrieval marker field exists on a question and nothing in the product assigns it a value
- **THEN** the field is either wired to the lane that could earn it or removed with its tautological tests
- **AND** no run record or test asserts a value that no code path can produce

### Requirement: Spanish interview elicitation, gap prompts, and handoff
In Spanish sessions, deterministic interview agendas, gap and metric-field questions, propose-and-confirm prompts and options, interview handoff notices, summary fallback drafts, and undecided-answer detection SHALL operate in neutral formal Spanish.

#### Scenario: Fallback agenda and deterministic gap questions render in Spanish
- **WHEN** a Spanish session falls back to the standard BA agenda or generates deterministic NFR or metric-field gap questions
- **THEN** the agenda subjects, rationale strings, and generated gap questions are emitted in Spanish

#### Scenario: Propose-and-confirm prompt, options, and handoff card render in Spanish
- **WHEN** a Spanish session offers standard practices for confirmation or finishes its interview question rounds
- **THEN** the confirm prompt and clickable options (`Aceptar`, `Diferir`) and the interview handoff notice are emitted in Spanish, and selecting `Diferir` records `accepted=False` without restamping `confirmed`

#### Scenario: Spanish undecided answer keeps subject open and defers confirmation
- **WHEN** a stakeholder in a Spanish session replies with undecided phrasing such as `no lo hemos decidido`, `no decidido`, or `por definir`
- **THEN** the engine treats the answer as undecided, keeps the subject from closing solely on that turn, and treats a confirmation reply as deferred

### Requirement: Cross-lingual NFR category census and localized display labels
In Spanish sessions, NFR category coverage counting and duplicate-question checks SHALL match Spanish NFR evidence needles alongside English checklist terms without modifying the pinned corpus, and SHALL render uncovered category questions and transcript subject matching using Spanish display labels and accented subject terms.

#### Scenario: Spanish NFR ledger rows register coverage across NFR categories
- **WHEN** a Spanish session captures non-functional requirements mentioning Spanish concepts such as `disponibilidad`, `respaldo`, `recuperación ante desastres`, `latencia`, `seguridad`, `usabilidad`, or `cumplimiento normativo`
- **THEN** the NFR category census credits the corresponding canonical NFR categories toward coverage without requiring English wording in the ledger

#### Scenario: Uncovered NFR category questions use Spanish category display labels
- **WHEN** a Spanish session generates candidate questions for uncovered NFR categories or deduplicates clarify questions against asked history
- **THEN** each queued question uses the Spanish category display label, raw English `corpus/` questions do not leak verbatim into Spanish clarify rounds, and canonical NFR alias deduplication keeps distinct Spanish NFR categories unblocked

#### Scenario: Spanish transcript coverage counts accented Spanish subject terms
- **WHEN** a Spanish transcript is triaged against Spanish agenda subjects containing accented words and Spanish stopwords
- **THEN** transcript subject matching preserves accented terms and excludes Spanish stopwords rather than truncating diacritics
