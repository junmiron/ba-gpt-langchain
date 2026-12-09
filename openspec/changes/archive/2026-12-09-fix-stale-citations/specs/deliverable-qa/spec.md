# Spec Delta

## MODIFIED Requirements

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
  the lint-authoritative protections (`source` gates ask/no-ask routing at `askable_text()`
  in `_step_review`, and the lint-blocker cap immunity at `review.py:215`) stay reserved to
  real lint

#### Scenario: The forgery surface is removed, not just patched

- **WHEN** the verdict schema is embedded in the critic's system prompt
- **THEN** that schema offers no `degraded` property at all — the key is not advertised to the
  model — while code paths still set and reset the Python field as before