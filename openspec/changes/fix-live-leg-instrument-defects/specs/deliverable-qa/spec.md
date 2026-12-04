# deliverable-qa delta

## ADDED Requirements

### Requirement: A leg records the config it actually loaded

Every live-leg run SHALL log, in its own durable log, the config file that actually loaded
(path + sha256[:16] of its bytes), the `deadline_minutes` in force, and the provider — so the
analysis never depends on remembered launch flags. An explicitly-set `BA_CONFIG` that
resolves to no file SHALL fail loudly (with the `cygpath -w` hint for POSIX-shell callers)
rather than fall through to defaults; a missing *default* config file stays tolerated.

#### Scenario: MSYS path handed to native python

- **WHEN** `BA_CONFIG` is set to a POSIX path such as `/d/Code/.../config.yaml` that does not
  resolve as a Windows path
- **THEN** `load_config` raises `FileNotFoundError` naming `BA_CONFIG` and the `cygpath` fix,
  and no leg starts on silently-selected defaults

#### Scenario: Launch record survives the leg

- **WHEN** an e2e leg starts
- **THEN** its log contains `config source: <path> sha256=<16-hex>; deadline_minutes=<n>;
  provider=<p>` before the first model call

### Requirement: Degradation flags belong to the instrument, not the model

`CriticVerdict.degraded` SHALL mean only "no rung produced a parsed verdict" and SHALL be set
only at the deterministic-fallback site; a model-authored `degraded=true` in structured output
SHALL be reset so it cannot book the "every critic rung failed" gate item over a critic that
answered.

#### Scenario: A self-declared degraded critic

- **WHEN** the critic's structured verdict parses and carries `degraded=true`
- **THEN** the returned verdict has `degraded` False, its model-sourced issues survive, no
  fallback warning is emitted, and the final gate books no critic-failure marker

### Requirement: Per-provider request timeouts are env-overridable

A strata-profile request timeout SHALL be settable from the environment
(`STRATA_REQUEST_TIMEOUT_S`), at parity with the lmstudio `BA_REQUEST_TIMEOUT_S` knob, so a
lane's per-chunk read timeout can be raised for measurement without editing YAML.

#### Scenario: Raising the strata read timeout

- **WHEN** `STRATA_REQUEST_TIMEOUT_S=300` is set and config loads
- **THEN** the strata profile's `request_timeout_s` is 300.0
