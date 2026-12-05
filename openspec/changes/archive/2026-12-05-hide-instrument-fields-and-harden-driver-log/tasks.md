# tasks — hide-instrument-fields-and-harden-driver-log

- [x] 1.1 `schemas.py`: `CriticVerdict.model_json_schema` strips `degraded` from properties /
      `$defs` / `required` — the prompt-embedded schema (models.py:502/688) no longer offers the
      instrument key to the model; the field stays a plain Python attribute and the post-parse
      reset (`fix-live-leg-instrument-defects`) remains the backstop.
- [x] 1.2 `scripts/e2e_lmstudio.py`: per-run driver log `scratch_e2e/e2e_driver_<stamp>.log`
      opened at `main()` start; every `log()` line mirrored there; unopenable file is swallowed
      (a log file never sinks the leg).
- [x] 1.3 `tests/test_instrument_durability.py` (4): schema hides `degraded` but keeps
      status/issues/summary; Python-side set/validate unchanged; driver lines land in the file;
      unopenable log path does not crash. Lanes: 7 passed (with harness-CLI) + 26 passed
      (review-termination + model gateway).
- [x] 1.4 Queue 4.2 CLOSED BY MEASUREMENT (no prompt change, E5): `lint_spec` on the clean leg's
      stored spec = 22 findings, ZERO in the table/header family
      (`table_without_header`, `register_id_header_row`, `malformed_markdown_table`,
      `placeholder_table_row`) — the deterministic renderers already eliminated the header rows
      the prompt guard would have enforced.
- [x] 1.6 #38-F4 folded in: the leg census line now also prints `row_boundary_splits=<n>`
      (report-only census, still never gates PASS).
- [x] 1.7 #39-F1/F2 (LOW) folded in post-gate as the reviewer's own one-liners: driver-log
      filename gains a `_<pid>` suffix (same-second concurrent legs cannot collide) and
      `scratch_e2e/` is created if missing (fresh clones no longer silently no-op the tee).
- [ ] 1.5 Full suite + statics, commit; goldfish gate before archival.
