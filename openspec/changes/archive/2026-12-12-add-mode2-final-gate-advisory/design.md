# Design

## Context

See proposal.md — Why for motivation; the delta spec (`specs/consistency-review/spec.md`) carries
the requirements. Current state that shapes the approach:

- The Mode 3 hook (`workflow.py:2173-2184`) is the shape to mirror: `record()` returns None
  (deduped) -> signal; a written row -> the report row rides the same `save_state_and_version`
  call; the flag gate is `enabled AND mode3_post_edit` (`_consistency_report_enabled`,
  `:2216-2223`).
- The FINAL step reassembles (`workflow.py:1913`), records the `final_gate`/`stored` row
  (`:1917-1918`), then hold-checks (`:1921`), remediates (`:1939`; the remediation boundary records
  its own `stored` row at `:2109`), approves, and publishes (`:2608` records `publish`/`stored`).
  The reject path records nothing (`:1915-1916`). A held gate still records its row — the advisory
  rides that record too (intended: the owner at a held gate sees what changed).
- Baseline availability — the owner's gate for this change — is verified: `stored` rows exist at
  the final_gate/remediation/publish boundaries, and `record()` dedupes `stored` against `stored`
  (`versioning.py:46-49`; the promoted spec's dedup requirement), so the latest prior `stored` row
  is exactly the dedupe baseline and "deduped => no change vs baseline" is exact (slice 1's D3
  rule, carried over).
- `select_baseline_row` (`consistency.py:224-245`) falls back to the shipped family (deliver /
  post_edit rows) when the requested kind has no row — a cross-lineage fallback this lane must not
  take.
- Config convention (`config.py:255-263`): the consistency section grows one mode flag per change,
  and `config_audit.py` fails on a knob nothing reads yet.
- No EGM design draft exists for this change (the design rule's `.scratch/changes/<change>/`
  condition does not hold; the re-seal draft under `.scratch/changes/re-seal/` belongs to a
  different change).

## Goals / Non-Goals

**Goals:**

- An assembled-vs-assembled advisory at the final gate, persisted with the gate row, never silent,
  off by default — reusing slice 1's machinery with zero new mechanisms (no DDL, no event types,
  no session-state fields, no await kinds).

**Non-Goals:**

- Mode 1 (in-interview), Mode 4 (deep-review), Model B (staged proposal with re-seal) — separate
  changes, per the consistency slice's phased order.
- No semantic/contradiction findings: reserved kinds stay reserved (the measurement-spike
  falsifying rule governs any future semantic layer).
- No change to Mode 3's behaviour, hook, or flag gate; no web-UI work (the `log` case renders any
  event carrying `payload.message`).
- No advisory at the remediation or publish boundaries — the gate is the owner's approval moment
  (see Open Questions).

## Decisions

**D1 — Hook at the `final_gate` recording boundary, mirroring the Mode 3 hook shape.**
At `workflow.py:1917-1918`: `gate_row is None` (deduped) -> no-change signal; a written row -> the
advisory report row rides the same `save_state_and_version(state, gate_row, report_row=...)` call.
Alternatives: a separate post-gate computation step (rejected: an extra transaction, no atomicity
with the row); hooking the remediation/publish boundaries too (rejected: scope — the gate is where
the owner decides; see Open Questions).

**D2 — Baseline: latest prior `stored` row only; no shipped-family fallback.**
`select_baseline_row`'s fallback returns deliver/post_edit rows (shipped lineage); diffing those
against assembled bytes is the spurious whole-document change the slice's lineage rule refuses.
Mode 2 selects the latest prior `stored` row directly; when none exists (the first gate round) the
no-baseline notice fires and no report is stored — not a degraded report (a first assembly has
nothing to advise; the signal covers it). Alternative: call `select_baseline_row(kind="stored")`
as-is (rejected: the cross-lineage fallback).

**D3 — Persist the advisory with the gate row under mode `final_gate`.**
Competing hints in the tree: `schemas.py:1585` says `report_id` "stays `None` for unsaved evidence
(Mode 2)" — slice-1 foresight of an unsaved Mode 2; but `store.py:128`'s DDL comment lists
`final_gate` among the table's mode values and `schemas.py:1558`'s `source_mode` Literal already
includes `"final_gate"` — foresight of persisted gate findings. Decision: persist. Rationale: the
read surface (CLI verb, API endpoint) already exists and a persisted advisory stays readable after
the event stream scrolls; gate rounds can span days; the same-transaction `report_row` pattern
exists; the version-event summary rides for free. The stale docstring line is corrected in this
change (tasks). Overridable: the revert path is signal-only (drop `report_row` from the gate save),
with the delta's persistence requirements restated.

**D4 — Config flag `consistency_check.mode2_final_gate`, default False; gate = `enabled` AND the
flag.** Mirrors `_consistency_report_enabled`. The hook reads the flag in this change, so the
config audit's knob rule holds. Alternative: ride on `enabled` alone (rejected: violates the
one-mode-per-change convention and cannot disable Mode 2 while keeping Mode 3).

**D5 — Signals ride the registered `log` event with new payload discriminators** (slice 1's D5/D8
pattern, `_emit_dedupe_signal` `:2265-2302`): distinct tokens for the two gate notices (exact
tokens pinned in tasks) so the timeline keeps provenance. Alternative: reuse Mode 3's tokens
(rejected: ambiguous provenance in the timeline). No client change: the `log` case renders any
event carrying `payload.message`.

**D6 — Findings: generalize the Mode 3 report builder to mode `final_gate`; the deterministic
producers run where their gate-time input exists** (the section diff and cover-page normalization
always; the ledger-field-conflict and duplicate-agreement producers where edited-row /
near-duplicate context exists). Reserved kinds stay reserved. The canonical report identity
(mode included) keeps recomputation an insert-or-ignore no-op; `target_seq` is the seq the save
allocates, computed under the session lock (Mode 3's `next_version_seq` pattern, `:2249`).

## Risks / Trade-offs

- [One advisory row per gate round grows the report table] -> Bounded by final-gate rounds;
  append-only derived data whose loss is harmless (slice 1's D4 rationale).
- [Cover-date volatility across gate rounds spanning days reads as a content change] -> The
  existing cover-page normalization marks cover-page-only diffs and excludes them from the
  headline count.
- [A future edit to the baseline selector reintroduces a cross-lineage fallback] -> The stored-only
  selection is unit-tested against the shipped-family fallback case.
- [Held gates record a row and an advisory] -> Intended (the owner at a held gate benefits); the
  advisory never blocks.
- [The persist decision (D3) contradicts a slice-1 docstring line] -> The line is corrected in the
  same change; the decision records the competing hint and the revert path.

## Migration Plan

The flag ships off: deployment changes no behaviour until the owner turns it on. Rollback = flag
off (byte-identical legacy path). No schema migration, no state migration.

## Open Questions

- Should the remediation and publish boundaries (each records a `stored` row) also carry an
  advisory? This change hooks the gate only; extending would be a later spec addition, not a
  change to this one's approach or tasks.
