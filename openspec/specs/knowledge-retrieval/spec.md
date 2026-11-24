# knowledge-retrieval Specification

## Purpose
Give the product a reference memory it can be held to: the requirements-engineering corpus that guides the
interviewer and the writer is versioned inside the repository, embedded on local CPU, indexed before an interview is
allowed to start, and measured by a reproducible retrieval audit. This capability owns what the corpus is, how it is
kept current, what may block an interview, and how good the search over it has to be — not which prompts consume it.
Retrieval already reaches the plan, the next question and the section writer; the open gap it does not yet reach — the
stakeholder simulator, `gap_analysis`, section repair and the claims audit — is recorded in
`docs/baseline/08-transplant-b-live-corpus-runs.md` §4 and is the first work package of
`ground-interview-questions-and-coverage`.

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
