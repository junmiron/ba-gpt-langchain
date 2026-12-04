# deliverable-qa delta

## ADDED Requirements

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

### Requirement: A final pass that never ran holds the gate

When `final_pass.enabled` is true and the final-pass call fails to produce a parsed verdict,
the gate SHALL proceed with lint findings and story decisions BUT SHALL book the gate item
"final: pass not run — the gate proceeds with lint findings and story decisions" (deduped),
which holds delivery until resolved or explicitly acknowledged. When the pass is disabled, no
marker is booked — the pass was never promised.

#### Scenario: Dead final-pass lane

- **WHEN** `_step_final` runs with `final_pass.enabled` true and the final-pass gateway call
  returns no parsed verdict
- **THEN** `state.gate_items` contains the final-pass marker exactly once and the phase still
  parks at the gate

#### Scenario: Final pass disabled

- **WHEN** `final_pass.enabled` is false
- **THEN** no final-pass call is attempted and no final-pass marker is booked

### Requirement: Per-provider request timeouts are env-overridable

A strata-profile request timeout SHALL be settable from the environment
(`STRATA_REQUEST_TIMEOUT_S`), at parity with the lmstudio `BA_REQUEST_TIMEOUT_S` knob, so a
lane's per-chunk read timeout can be raised for measurement without editing YAML.

#### Scenario: Raising the strata read timeout

- **WHEN** `STRATA_REQUEST_TIMEOUT_S=300` is set and config loads
- **THEN** the strata profile's `request_timeout_s` is 300.0
