# Proposal: fix-reportlab-tall-row-reflow

## Why

The live es leg `leg_es_confirm_20261215` (launched tree `cb70bdc`) FAILed on a single
problem: no PDF shipped — `pdf_qa` reported "no PDF engine produced a file (Typst or
ReportLab required)". Root cause (reproduced offline 3/3; evidence in `evidence/`): the
leg worktree lacks the gitignored vendored Typst binary, so `find_typst()` returns None
and the ReportLab fallback runs; that lane builds every table with
`Table(data, repeatRows=1)` (`reportlab_pdf.py:256`) and has no tall-row handling — the
spec's §10 KPI register carries a model-drafted 448-char cell in a narrow column,
producing a 53-row x 8-col fragment whose tallest row measures 756.0 pt against the
693.8 pt page frame -> ReportLab `LayoutError`, caught and reported as "no PDF".
The Typst lane already carries the hardening (`_reflow_tall_rows`, `typst.py:463`,
change harden-table-pagination 2.1); the fallback never got it. Any spec with a row
taller than the frame kills the fallback PDF — a latent defect the morning leg (shorter
cells) did not trigger.

## What Changes

- Port the tall-row reflow to the ReportLab fallback: rows taller than the page frame
  split into consecutive pieces that each fit, with the leading id column repeating on
  every piece (the Typst lane's semantics), measured with ReportLab's own
  `Paragraph.wrap` instead of Typst's line estimates.
- Task 1 is an offline over-frame-row test in `tests/test_reportlab_fallback.py`
  (RED first); implementation follows after the es bundle (`fix-es-spec-coverage-gaps`
  tasks 2.x) — owner sequencing decision 2026-12-15.
- No change to the Typst lane, the engine-selection chain, or es/en behavior.

## Capabilities

- **Modified capabilities:** `deliverable-rendering` — new requirement: the ReportLab
  fallback reflows table rows taller than the page frame.

## Impact

- Affected code: `src/ba_agent/artifacts/reportlab_pdf.py`,
  `tests/test_reportlab_fallback.py`.
- Affected runs: any PDF render without a discoverable Typst binary (user machines
  without the vendored binary; leg worktrees — though owner rule 2026-12-15 routes
  legs to Typst via `BA_TYPST_BIN` + the new preflight engine gate,
  `add-preflight-pdf-engine-gate`).
- Risk: LOW for the primary lane (untouched); MEDIUM overall (renderer behavior —
  offline-coverable). Class: MEDIUM (§13).