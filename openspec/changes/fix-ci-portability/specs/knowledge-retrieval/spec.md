# Spec Delta

## ADDED Requirements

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
