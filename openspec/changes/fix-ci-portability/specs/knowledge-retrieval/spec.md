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
