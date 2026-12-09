# Proposal

## Why

`scripts/qa/pagination_flow_acceptance.py` and `scripts/qa/pagination_rerender_determinism.py` read fixtures from the `scratch/goldfish/` trees (flow_acceptance `:39` `ADV = Path("scratch/goldfish/28_adversarial")`; rerender_determinism `:16`/`:20` read `scratch/goldfish/28_backup_control/frozen/` and the `rearm4/` PDF). Those trees were quarantined under the alignment change on 2026-12-07 (ledger) and the quarantine was deleted at gate G4 on 2026-12-09 — the fixtures are gone; both scripts can no longer run. The ledger row for `a580d75` recorded the follow-up ("the pagination QA scripts that read scratch/ are a follow-up"); the owner ruled 2026-12-09: "item 4 retire".

The third probe, `pagination_confirm_numbers.py`, stays: it reads `scratch_e2e/final_oracle_review_20261202/outputs/ba-20261202-151233-5693eb/` (verified present; `scratch_e2e/` is gitignored at `.gitignore:44` and was held at root through the quarantine).

## What Changes

1. Delete `scripts/qa/pagination_flow_acceptance.py` and `scripts/qa/pagination_rerender_determinism.py` (tracked files; the owner's commit records the deletion — the working tree just loses them). Nothing else references them: the repo-wide sweep 2026-12-09 (excluding archive/.scratch/.git) found only `scripts/EGM.md`, `docs/baseline/11-table-pagination.md` (historical citations `:88`/`:214`/`:226`) and the scripts themselves; neither imports the other, `tests/` never references them, and no `__pycache__` entry exists for either.
2. Refresh `scripts/EGM.md` (contract refresh — the directory's public structure changes): Overview `:9-11` "three committed pagination evidence probes" → one; `:13-14` "the `qa/` probes" → the `qa/` probe; Interface intro `:20-21` likewise; section `:90-98` title to singular, the two retired bullets removed, and `:92-94`'s description adjusted to what the remaining probe reads (frozen leg-root artifacts under gitignored `scratch_e2e/`); Side Effects `:113` plural → singular. The contract describes current state; the retirement record lives in the allowlist (below) and this change.
3. Add two `docs/.link-check-allow` lines — the established retirement pattern (cf. `scripts/fill_probe.py` and `tests/test_confirmation_session.py`, lines 5-6): each retired path with a comment naming the owner decision (retired 2026-12-09; fixtures were in the quarantined-then-deleted `scratch/goldfish/` trees) and the historical citation in `docs/baseline/11-table-pagination.md`.
4. `docs/baseline/11-table-pagination.md` is NOT edited — it is the historical evidence record; the allowlist comments carry the retirement note, exactly as the `fill_probe.py` citations there are handled.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- None — no requirement changes. `skip_specs: true` is declared in `.openspec.yaml` (the scripts are non-shipped tooling per `scripts/EGM.md`; no spec-level behavior changes).

## Impact

- Affected code: two non-shipped QA scripts deleted; `scripts/EGM.md` refreshed; two allowlist lines added. No `src/` change; no test references them.
- Verification: the remaining probe still runs (`.venv/Scripts/python scripts/qa/pagination_confirm_numbers.py` from the repo root → exit 0, read-only); `doc_link_check.py` exit 0 with the new allowlist lines (the baseline-11 citations resolve via the allowlist — the evidence-document gate `test_evidence_documents_cite_paths_that_exist` runs inside pytest too); `check_workspace --strict` and `openspec validate --all` exit 0; full offline suite once before close.
- Risk: LOW (§13 — harness/tooling plumbing, no product surface). After retirement the baseline-11 evidence citations stay readable but non-runnable; that is the established pattern for retired tooling (`fill_probe.py` precedent, allowlist lines 5-6).
- Ledger: a `docs/e2e_pending.md` row follows the commit per §13 (LOW).