# Proposal

## Why

The 2026-12-09 drift run (`.scratch/reports/drift/2026-12-09_DRIFT_REPORT.md`, Run 2 / §5.2) left two owner-decision items open after items 1-3 were applied:

- Follow-up item 4 (report `:348-349`): **optional implementation notes** for the post-leg and orphan-row design docs, per the drift skill's item/status/where pattern. The orphan-row doc (`docs/designs/2026-12-02-pdf-table-orphan-row.md`) is a fix proposal with no status line and no implementation note, although its change shipped (`fix-pdf-table-orphan-rows`, archived 2026-12-03 — archive dir verified). The post-leg doc carries an `## Implementation status (2026-11-30)` section (`:282-288`, added by `bababe4` itself) but never names the record the work landed in: `bababe4` touched no `openspec/changes/` file (verified) and no post-leg-era archive dir exists, so the commit and the section are the record — and the doc should say so.
- Dated-column minors (report `:153-158`, SITEMAP section): delivery-table row 2 ("applied and live-measured") does not say "archived" while row 1 does — the change is in archive as `2026-11-24-add-cpu-embedding-corpus-phase` (dir verified) — and the 11-24 SITEMAP row's "implemented as five OpenSpec changes" overstates today: only three were ever authored (WP5/WP7/WP8 grep over archived proposals: no hits, re-verified 2026-12-09), changes 4-5 are "named in the design" per the delivery table's own rows, and the 11-24 doc's corrected header already says changes 4-5 are still unauthored.

The owner ruled 2026-12-09: "items 1+2 fold into one small docs change (same shape as fix-stale-citations)".

## What Changes

1. `docs/designs/2026-12-02-pdf-table-orphan-row.md` — add a `**Status:**` header field and a short `## Implementation status` note (item/status/where): both fix parts shipped per the v2 Review-25 rulings; where = archived change `openspec/changes/archive/2026-12-03-fix-pdf-table-orphan-rows/`, the `deliverable-qa` delta requirement it filed (ruling F9), and the acceptance re-render; grounded in the archived change's own artifacts at apply time.
2. `docs/designs/2026-11-30-post-leg-defect-fixes.md` — extend the existing `## Implementation status` section with one bullet naming the landing record: the work landed directly as `bababe4` (2026-12-01); no OpenSpec change carries it; the commit and this section are the record. No restructuring.
3. `docs/designs/SITEMAP.md` delivery-table row 2 (current `:32`): "applied and live-measured" → "applied, live-measured and archived as `2026-11-24-add-cpu-embedding-corpus-phase`" — mirrors row 1's pattern.
4. `docs/designs/SITEMAP.md` 11-24 row (current `:24`): "implemented as five OpenSpec changes" → implemented as three authored and archived changes, changes 4-5 named-only and still unauthored. "see the phase map below" stays — the delivery table is that map; the drift run flagged only the count.

No code, no contracts, no specs. Line anchors are current-file anchors verified 2026-12-09 (HEAD `d524206`); apply re-reads each target by content before patching (fix-stale-citations discipline: line numbers drift, content does not).

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- None — no requirement changes. `skip_specs: true` is declared in `.openspec.yaml` (docs-only change).

## Impact

- Affected docs: `docs/designs/SITEMAP.md` (2 cells) + the two design docs above. Nothing else.
- Affected code/contracts/specs: none.
- Risk: LOW (AGENTS.md §13 docs class). Prose/status edits inside design docs; the evidence-document gate (`scripts/doc_link_check.py`, 50 docs) re-runs over the citations the notes add (archive dirs — both verified to exist; `scratch_e2e/rearm2_20261202/` is gitignored scratch the gate skips by design, and the orphan-row doc already cites it at `:3`).
- Ledger: a `docs/e2e_pending.md` row follows the commit per §13 (LOW, docs class), as with `0804284` → `c60fbdd`.