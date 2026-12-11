<!-- Copied 2026-12-11 from .scratch/reports/test/spike_determinism.md into the
archive as durable evidence: .scratch is gitignored and pruned after 24h idle.
The spike result is cited by tasks.md:3-4 and design.md D9. The spike scripts
(spike_determinism.py, spike_diff.py) were deleted with
.scratch/changes/consistency-review/ per the lifecycle rule. -->

# Spike: no-op rebuild determinism (day-zero check)

Date: 2026-12-11. Trigger: design v3.2 owner review — validate the diff premise
"export transforms re-mint register ids stably" before any detector work.

## Method

Reused the offline test harness (fake gateway, mini corpus). For each session:
run to FINAL → approve → deliver once (sealed `deliver`/`shipped` row) → faithful
no-op reopen (durable LEDGER reopen marker + `phase=DELIVER, status=RUNNING,
awaiting=NONE, spec_markdown=""`, mirroring `runtime._apply_ledger_edit`) →
`_step_deliver` again. Compare the shipped `functional_specification.md` sha256
across the two passes (recorded on the version rows).

Scripts (scratch): `.scratch/changes/consistency-review/spike_determinism.py`
(verdict) and `spike_diff.py` (root-cause diff).

## Result: DETERMINISTIC

Three sessions, all byte-identical across the no-op rebuild:

| session | initial sha | rebuild sha | identical |
|---|---|---|---|
| ba-20261211-012243-0b13fe | f320f107ecd823f1 | f320f107ecd823f1 | yes |
| ba-20261211-012251-aaf710 | f320f107ecd823f1 | f320f107ecd823f1 | yes |
| ba-20261211-012301-c9480f | f320f107ecd823f1 | f320f107ecd823f1 | yes |

`f320f107…` = `f320f107ecd823f11adc27d6a2a29f346cb6cdb82cfd3d18c07d8c44df7d76f8`
(11,698 bytes).

## Findings

1. **Id re-own is idempotent.** `own_table_ids` (`spec.py:2784`) mints register
   ids into `state.id_seq` once (observed `{'FACT': 2, 'ASSUMPTION': 1, 'FR': 1,
   'RISK': 1, 'DECISION': 1, 'OPEN': 5, 'US': 1}`); pass-2 assembly re-owns
   nothing, so shipped bytes are stable. The re-mint premise holds.
2. **Title-page status line is phase-sensitive.** `document_status`
   (`spec.py:296-310`) renders `Approved — drafting` at DELIVER vs `Approved
   draft` at DONE. A faithful reopen resets phase to DELIVER, so it is stable
   across a no-op rebuild — but an initial unfaithful run (phase left at DONE)
   produced a different sha (`8a9c873e…`), confirming the sensitivity. Recorded
   as a second cover-page volatile field (alongside the cover date) to normalize
   in the diff.

## Conclusion

Mode 3's shipped-vs-shipped diff premise holds: a no-op rebuild ships
byte-identical output, so a change set over it is empty. The diff must still
normalize cover-page metadata (cover date + status line) so a legitimate
date/phase-only churn does not read as a content change.