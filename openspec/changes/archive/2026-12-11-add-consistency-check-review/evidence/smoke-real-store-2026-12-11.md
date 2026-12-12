# Real-store smoke: post-edit consistency report (2026-12-11)

Purpose: the offline suite cannot tell whether the report is USEFUL. Flag on
against a copy of a real session store, edit one ledger item, read the report
through `ba consistency show`. Verdict bar: noisy or empty would be visible in
minutes; clean makes it citable evidence.

## Setup

- Source: `.scratch/reports/e2e/leg_confirm_20261209/` — session
  `ba-20261209-121438-526c30` "Broker Claims Portal" (2026-12-09 live run,
  phase=done, 390,121 B shipped `functional_specification.md`).
- Copied store + outputs to scratch (`smoke-consistency/`), config.yaml with
  absolute state/outputs/logs paths, `consistency_check.enabled: true` and
  `mode3_post_edit: true`. The main store has no version rows at all (the
  versioning table postdates its sessions), so the leg store is the only real
  DONE session available — the baseline had to be created by a pass-1 rebuild
  before the edit's report could be read, which is exactly the shipped-vs-shipped
  contract in production shape.

## Run (12:02 UTC, real server path: `Services.create` + FakeGateway)

1. Pass-1 rebuild (no edit) recorded the baseline: version row seq=1
   `deliver/shipped`, sha `4845345482dbdc059e538c76c3f7869a319b29c2573ba0ac1a7505db14d75d6e`,
   390,121 B. (Differs from the leg-era file `54cb9718…` only by the volatile
   cover date — normalized by design, D9.)
2. `SessionManager.edit_ledger(SID, FR-001, {"body": <original + owner
   correction>})` then `manager.schedule(SID, "advance")` — the exact `app.py`
   edit path.
3. Rebuild recorded seq=2 `post_edit/rebuilt`, sha
   `b5bf93d325ac9d384e741ec792c022350cd06f1ba7083e23206dbe5ec48ab437`, 390,994 B.
4. Report `a48deda0fa7038477beb9c4cecbf2f19f82aba2713dbc7b159df4076e8f32f16`
   landed in the same save transaction as the rebuilt row.

## Result — CLEAN, precisely scoped

- Headline: `changed_count=2`, `status=complete`, `degraded=false`.
- Sections: `functional_requirements` modified (the edit itself) + `kpis`
  modified (deterministic ripple: KPI trace backfill lost its unique mapping —
  KPI-016/017 trace cells became "TBD — see evidence: ambiguous — FR-001/FR-…").
  Both traceable to the single FR-001 edit.
- Findings: 49 = 2 `section_changed` + 1 `ledger_field_conflict` (FR-001,
  warning — the D10 edit-disclosure of the owner's own post-sign-off field
  change) + 46 `duplicate_agreement` (info — carry-over near-duplicate rows
  inherent to the leg-era data, e.g. NFR-008 "Monthly availability of 99.5%" vs
  NFR-036 "Availability of 99.8% monthly"; NOT edit noise).
- CLI: `ba consistency show ba-20261209-121438-526c30` → table row
  `a48deda0fa7038477b post_edit 2 1 2 49 complete 2026-12-11T12:02:29+00:00`;
  per-report-id JSON read works (exit 0). Raw output: `smoke-cli-output.txt`.

## Verdict

Not empty, not noisy: the report cleanly separates the edit's impact (2 sections,
1 warning) from data-inherent duplicates (46 info). Citable under the README
baseline-claims rule (README.md:296-299 — claims measured against evidence, not
asserted).

Raw artifacts (driver, readout, diff detail) lived in
`<hermes scratch>/smoke-consistency/` at run time; the store copy is
scratch-resident (24h prune) — this note plus the CLI output are the durable
record.