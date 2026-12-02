## ADDED Requirements

### Requirement: Retrieval reaches the prompts that supply facts and find gaps

The knowledge service SHALL supply a bounded reference block to the prompts that look for missing coverage and check the
draft — the gap analysis and the critic — and SHALL NOT supply one to the stakeholder witness or to the prompt that
converts a stakeholder answer into ledger rows.

#### Scenario: The two coverage-side prompts carry a block

- **WHEN** a live session renders the gap analysis or the critic prompt with a non-empty knowledge index
- **THEN** each rendered prompt contains a reference block built from retrieved chunks
- **AND** the block is at most the number of characters that prompt's configuration allows

#### Scenario: The stakeholder lane is kept out of the retrieval boundary

- **WHEN** a question is put to the stakeholder witness while the knowledge index is non-empty
- **THEN** the rendered witness prompt carries no reference block, and no size is configured for one
- **AND** the answer is generated from the persona and the session's own question/answer history

#### Scenario: Ledger extraction stays free of retrieved text

- **WHEN** a stakeholder answer is converted into ledger rows
- **THEN** that prompt carries no retrieved reference block

#### Scenario: The asking side keeps what it already had

- **WHEN** an interview plan, next question or document section is generated
- **THEN** its prompt still carries the reference block the product already supplied

### Requirement: The pinned corpus ships a machine-readable reference-category checklist

The pinned corpus SHALL include a structured checklist of the reference categories the corpus itself defines,
generated from the corpus sources rather than hand-maintained, recorded in the corpus manifest as a checklist (not as
an indexed document), and reported by the corpus precondition when it is absent or shorter than the categories the
sources contain.

#### Scenario: The checklist is part of the pinned install

- **WHEN** the pinned corpus is installed for a project
- **THEN** the checklist file is present and named under the manifest's checklist key
- **AND** a run can read the category names without parsing PDF text
- **AND** the checklist is not indexed as a retrievable document

#### Scenario: The checklist disagrees with its sources

- **WHEN** the checklist names fewer categories than the corpus sources define
- **THEN** the generator refuses to write it and reports the count it found

#### Scenario: The promised checklist is not on disk

- **WHEN** the corpus manifest lists a checklist whose file has been renamed, deleted or hand-edited
- **THEN** the corpus precondition refuses to plan the interview rather than measuring coverage against a stand-in
- **AND** the reason names the missing file and the command that regenerates it
- **AND** the corpus manifest checker exits non-zero over the same condition
