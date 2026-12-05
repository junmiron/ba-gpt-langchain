# deliverable-qa delta — hide-instrument-fields-and-harden-driver-log

## MODIFIED Requirements

### Requirement: A leg records the config it actually loaded

Every live-leg run SHALL log its actually-loaded config (path + sha256[:16]), the resolved
provider and CLI override, and the `deadline_minutes` in force. ANY named config file —
`BA_CONFIG` or an explicit `load_config(path)` argument — that does not exist, is not a
readable UTF-8 file, or is not valid YAML SHALL fail loudly naming the file (POSIX-shell
callers get the `cygpath -w` hint); only the implicit *default* file may be absent.

#### Scenario: MSYS path handed to native python

- **WHEN** `BA_CONFIG` is set to a POSIX path such as `/d/Code/.../config.yaml` that does not
  resolve as a Windows path
- **THEN** `load_config` raises `FileNotFoundError` naming `BA_CONFIG` and the `cygpath` fix,
  and no leg starts on silently-selected defaults

#### Scenario: A probe's typo'd explicit path

- **WHEN** a script calls `load_config("configs/typo.yaml")` and that file does not exist
- **THEN** the call raises naming the file, and no measurement is taken against defaults

#### Scenario: Directory or malformed config

- **WHEN** the named config is a directory, not UTF-8, or not valid YAML
- **THEN** the raise names the file and says which of those it is, not a bare OS/YAML error

#### Scenario: Launch record survives the leg

- **WHEN** an e2e leg starts
- **THEN** its log contains `config source: <path> sha256=<16-hex>; deadline_minutes=<n>;
  provider=<p>` before the first model call

#### Scenario: The durability record does not depend on redirection

- **WHEN** the e2e driver starts
- **THEN** it opens a per-run driver log file in the scratch root and mirrors every durability
  line into it, so a crash before any shell `>` redirection, or a launch that forgot one, still
  leaves the record; an unopenable log file never fails the leg

### Requirement: Instrument-owned fields on model verdicts

Fields that describe the INSTRUMENT, not the content, SHALL be owned by code and never taken
from model output: `CriticVerdict.degraded` is set only at the deterministic-fallback site
(a model-authored `degraded=true` SHALL be reset), and every parsed critic issue's `source`
SHALL be re-stamped server-side — an out-of-vocabulary value SHALL be coerced, never
rejected.

#### Scenario: A self-declared degraded critic

- **WHEN** the critic's structured verdict parses and carries `degraded=true`
- **THEN** the returned verdict has `degraded` False, its issues survive, no fallback warning
  is emitted, and the final gate books no critic-failure marker

#### Scenario: A model relabels its own finding as lint

- **WHEN** a parsed critic issue carries `source="lint"` (or any out-of-vocabulary value such
  as `"ai"`, which used to fail validation of the whole verdict)
- **THEN** the returned issue's `source` is `critic`, its description survives unchanged, and
  the lint-authoritative protections (`source` gates ask/no-ask routing at `workflow.py:1363`
  and the lint-blocker cap immunity at `review.py:215`) stay reserved to real lint

#### Scenario: The forgery surface is removed, not just patched

- **WHEN** the verdict schema is embedded in the critic's system prompt
- **THEN** that schema offers no `degraded` property at all — the key is not advertised to the
  model — while code paths still set and reset the Python field as before
