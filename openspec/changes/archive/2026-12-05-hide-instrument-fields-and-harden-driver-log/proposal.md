# hide-instrument-fields-and-harden-driver-log

## Why

Queue item 4.1, booked across two archived changes (`fix-deliverable-table-integrity` 4.1,
origin `fix-live-leg-instrument-defects` 4.8b / goldfish #31 F31-6/F31-7):

- `CriticVerdict.degraded` is an INSTRUMENT marker (set only at the deterministic-fallback site,
  reset on parsed model verdicts) — but it still sat in the JSON schema embedded in the critic's
  system prompt, *advertising* the key and inviting a rung to forge its own degraded verdict.
- The leg's durability record (config sha, deadline, provider) was `print()`-only
  (`scripts/e2e_lmstudio.py:169`, corrected by #34 F34-10): a crash before shell redirection, or
  a launch that forgot `> leg.log`, loses the artifact later forensics had to reconstruct.

Also closed by measurement (4.2, E5 "measure before changing prompts"): the clean leg
`ba-20261204-210952-2b9ac6` lints with **zero** table/header markup findings
(`table_without_header` / `register_id_header_row` / `malformed_markdown_table` /
`placeholder_table_row` = 0 of 22 findings), so no writer-prompt header guard is needed —
the prompt is left untouched, deliberately.

## What changes

- `CriticVerdict.model_json_schema()` strips `degraded` from the schema we show the model;
  the field remains a normal Python attribute and the post-parse reset stays as backstop.
- The e2e driver opens a per-run log file (`scratch_e2e/e2e_driver_<stamp>.log`) at `main()`
  start and mirrors every `log()` line into it, independent of shell redirection; an unopenable
  log file never sinks the leg.

## Impact

- Affected spec: `deliverable-qa` (two MODIFIED, new scenarios).
- Affected code: `src/ba_agent/schemas.py`, `scripts/e2e_lmstudio.py`;
  `tests/test_instrument_durability.py` (4).
- Model lane behaviour: only the *invited surface* shrinks; parsed verdicts are unaffected
  (extra keys were already ignored).
