# knowledge-retrieval Specification

## Purpose
Give the product a reference memory it can be held to: the requirements-engineering corpus that guides the
interviewer and the writer is versioned inside the repository, embedded on local CPU, indexed before an interview is
allowed to start, and measured by a reproducible retrieval audit. This capability owns what the corpus is, how it is
kept current, what may block an interview, how good the search over it has to be, and which prompts are handed a retrieved
block.
Retrieval reaches the prompts that ask and write — the plan, the next question, the section writer — and the two that look
for missing coverage and check the draft, the gap analyst and the critic. It deliberately does **not** reach the stakeholder
witness or the pass that turns an answer into ledger rows: the reference corpus is kept out of those lanes so no retrieved
wording can be recorded as a stakeholder statement (design D4 option B,
`docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md`, measured in
`docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.13c). The corpus also ships a machine-readable
reference-category checklist, listed in the manifest and deliberately not indexed: it measures category coverage rather
than supplying text to retrieve.

## Requirements

### Requirement: The pinned reference corpus ships with the product

The reference corpus that guides the interview and the writer — the 12 requirements-engineering PDFs and the
cleaned text of the 10 reference web pages — SHALL be stored inside this project with a committed manifest
recording, for each source, its origin, its content hash and its chunk count. Indexing a source that the manifest
does not list, or shipping a listed source whose bytes no longer match its hash, SHALL be reported rather than
silently indexed.

#### Scenario: A fresh state directory ends up with the pinned corpus indexed

- **WHEN** a run starts against a state database that holds no knowledge documents
- **THEN** the pinned corpus is indexed and embedded, and the store reports the manifest's document and chunk
  counts rather than zero

#### Scenario: A source whose bytes changed is caught

- **WHEN** a corpus file's content hash differs from the manifest entry for it
- **THEN** the audit reports that file as drifted instead of indexing it under its stale identity

#### Scenario: Bulk indexing does not swallow the machine

- **WHEN** the corpus index step scans its directory
- **THEN** it indexes only allowed document types from the manifest, and never the whole filesystem

### Requirement: An interview does not start without its corpus

The workflow SHALL refuse to open the interview phase while the pinned corpus is absent from the index, and the
refusal SHALL state what to run. Disabling the precondition SHALL require an explicit configuration value, not an
absent flag.

#### Scenario: Intake is refused with a reason

- **WHEN** an interview is requested and the index holds no pinned-corpus document, or holds a number of corpus
  chunks that disagrees with the manifest's promise at the configured chunk size
- **THEN** no question is asked, and the response names the missing corpus and the command that builds it

#### Scenario: The escape hatch is visible

- **WHEN** an operator sets the corpus precondition off in configuration
- **THEN** the run proceeds and the session record shows that the corpus precondition was disabled

#### Scenario: A corpus indexed without vectors is a degrade, not a refusal

- **WHEN** the pinned corpus is indexed and no embedding producer is available (the optional `local-embed` extra is
  not installed, or the chosen provider serves no embeddings endpoint)
- **THEN** the interview proceeds over the lexical leg, and the knowledge status names why the vector leg is off

### Requirement: A web page contributes more than one chunk

Cleaned web text SHALL keep its block structure — paragraphs, list items and headings as separable boundaries —
and SHALL be chunked like any other document. A document whose cleaned text greatly exceeds the configured chunk
size SHALL NOT be stored as a single chunk.

#### Scenario: A long article yields many chunks

- **WHEN** a 20,000-character requirements-interview article is cleaned and chunked at the configured size
- **THEN** the index holds a corresponding number of chunks for it, each carrying its section heading

#### Scenario: Boilerplate-only extraction is rejected

- **WHEN** extraction of a page yields one chunk while the cleaned text is many times the chunk size
- **THEN** the index step fails that document and reports it instead of recording a single truncated chunk

### Requirement: Documents are embedded without occupying a model slot

Embedding SHALL be computable locally on CPU for the pinned corpus, without loading a model into the chat
provider's slot, and each stored chunk SHALL carry its vector when an embedding provider is configured. With no
provider available the system SHALL report that the vector leg is off rather than presenting a BM25-only index as
a complete one.

#### Scenario: The pinned corpus is embedded on CPU

- **WHEN** the corpus index step runs with the local ONNX provider configured
- **THEN** every stored chunk carries a vector of the provider's dimension, and no chat-model slot was requested

#### Scenario: A missing embedding dependency is loud

- **WHEN** the configured provider is `local_onnx` and its dependency is not installed
- **THEN** indexing reports the missing dependency and the BM25-only state, and the corpus audit for that run is
  skipped with that reason rather than passing

### Requirement: Fused retrieval keeps both legs and gates each leg

Retrieval SHALL combine lexical and vector candidates with a weighting that cannot rank the fused list below the
better single leg on the labelled query set, and SHALL gate each leg by its own score scale rather than one global
threshold.

#### Scenario: A threshold that cannot bind is not used

- **WHEN** fusion produces scores whose maximum is far below the configured global minimum
- **THEN** ranking still applies a per-leg cut (a cosine floor for the vector leg, term overlap for the lexical leg)
  instead of admitting every candidate
- **AND** the lexical cut is not "score above zero": on a small index BM25 scores a genuine four-term match as a
  negative number, so a positive-score gate drops the leg it is meant to protect

#### Scenario: Fusion is not worse than its best input

- **WHEN** the labelled query set is run against BM25, the dense leg and the fused ranking
- **THEN** the fused mean reciprocal rank is at least the best single leg's

### Requirement: Retrieval quality over the pinned corpus is measured

A maintained audit SHALL report, for each retrieval configuration, recall and mean reciprocal rank over a labelled
query set drawn from the pinned corpus, together with the corpus shape (document count, chunk count, chunk-length
distribution). The test gate SHALL assert the measured ordering, not a remembered number.

#### Scenario: The audit reproduces the measurement

- **WHEN** the audit script runs against the pinned corpus
- **THEN** it prints per-configuration recall and mean reciprocal rank, and the quality test fails if the fused
  ranking does not at least match the best single leg on the recorded measurement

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

### Requirement: Machine review lanes hold the full collected record including the corpus

The machine remediation rounds and the final-gate story pass SHALL be handed the full register, the verified
diagram-node links with their verdicts, and retrieved reference blocks from the pinned corpus, with the retrieval
counted under the review lane's own counters. This obligation reaches only machine channels; the stakeholder answer
lane stays retrieval-free.

#### Scenario: The remediation lane's retrieval is visible

- **WHEN** a remediation round or final-gate story pass runs with a non-empty knowledge index
- **THEN** the run records that pass's retrieval queries and block size under the review lane's own counters

#### Scenario: The critique block keeps its own lane

- **WHEN** a review critique round runs
- **THEN** its corpus block stays counted under the critic lane's counters and no call carries two corpus blocks

#### Scenario: Machine lanes see what the run collected

- **WHEN** remediation evaluates a finding about a register field or a diagram lane
- **THEN** the pass is given the sibling rows, the verified link verdicts and corpus blocks for that finding rather
  than the finding alone

### Requirement: The corpus manifest resolves on every supported OS

The corpus manifest records each source and each checklist entry by a project-relative path. Those paths
SHALL be platform-neutral (forward-slash relative), and the corpus gate, the manifest checker and the
tests that resolve them SHALL read the manifest identically on every supported OS. A manifest that still
carries Windows separators SHALL resolve to the same files instead of being reported as missing sources.

#### Scenario: A non-authoring OS indexes the full corpus

- **WHEN** the corpus gate runs on a checkout produced by an OS other than the one that generated the
  manifest
- **THEN** every listed source resolves and is indexed, and no source is reported missing for its path
  shape

#### Scenario: A legacy backslash manifest still reads

- **WHEN** the manifest lists sources or checklists with Windows backslash separators
- **THEN** the gate and the checker resolve them to the same files the forward-slash form names, and
  report no false missing-source or drift findings

#### Scenario: Regeneration changes path shape, not content

- **WHEN** the manifest is regenerated
- **THEN** every source's bytes, content hash, chunk count and the manifest totals are unchanged, and the
  difference from the previous manifest is the path representation only

#### Scenario: The builder writes one path shape

- **WHEN** the manifest builder runs on any supported OS
- **THEN** every source and checklist path entry it writes uses forward slashes

### Requirement: The corpus manifest pins one content hash per source across checkouts

The manifest's per-source and per-checklist content hashes SHALL be computed over the file's canonical
bytes — CRLF folded to LF for text sources, raw bytes for binary sources — so the recorded hash does
not depend on which OS's checkout conventions produced the working file.

#### Scenario: A CRLF worktree and an LF checkout agree

- **WHEN** the checker runs on a working copy whose text sources carry CRLF line endings (a
  `core.autocrlf` checkout) and on a fresh checkout of the same commit whose text sources are LF
- **THEN** both runs hash every text source to the manifest's recorded value and report no drift, and
  binary sources hash identically on both lanes because their checkouts are byte-stable

#### Scenario: Regeneration is hash-idempotent on any lane

- **WHEN** the builder re-runs on a worktree whose text sources carry different line endings than the
  last build
- **THEN** it writes the same content hashes the manifest already carries, so a no-op regeneration
  stays a no-op on every lane
