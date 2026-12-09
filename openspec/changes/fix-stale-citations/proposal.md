# Proposal

## Why

The §5 drift runs of 2026-12-09 (archived change
`align-workspace-with-agents-policy`; triage in its design.md) left five
citations stale against the tree: four minor anchor/metric notes in design docs
and one stale line anchor in the `deliverable-qa` spec. AGENTS.md §1 rule 4
forbids direct spec edits, so the spec fix must travel as a delta spec in a
change; the owner directed this change on 2026-12-09 to cover both groups.

## What Changes

- **Four design-doc citation fixes** (each a date-note or an anchor
  correction; no settled decision record is touched):
  - `docs/designs/2026-11-30-post-leg-defect-fixes.md` `:139` and `:208`:
    the `_step_review` anchor `workflow.py:1244` becomes `workflow.py:1354`
    (verified: `:1354` is the `async def _step_review` line. The drift report
    flagged only `:208`; `:139` carries the same stale anchor and is fixed
    together — same defect class, same edit).
  - `docs/designs/2026-12-02-explore-post-update-consistency-review.md` `:94`:
    date-note the `workflow.py:685-744` anchor (the range has since moved; the
    "shipped and tested" claim holds via `tests/test_human_lane.py`, which
    exists).
  - `docs/designs/2026-12-01-print-parity-and-label-markup.md` `:339`:
    date-anchor the "now carries six requirements" claim to its 2026-12-02
    resolution (the spec carries 24 requirements today — verified; the 3+3
    enumeration remains true as history).
  - `docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md` `:99`:
    date-note the `prompts/probe.md.j2` citation (removed in `9b6615b`,
    2026-11-28 — `prompts/turn.md.j2` replaced the probe+triage ladder, per
    that commit's message).
- **One spec delta** (`deliverable-qa`, MODIFIED requirement "Instrument-owned
  fields on model verdicts"): its scenario "A model relabels its own finding as
  lint" cites `workflow.py:1363`, which is now a comment; the file's only
  `source` gate is `askable_text()` at `workflow.py:1425-1429` (verified).
  Fix shape per the drift report's recommendation: cite the function
  (`askable_text()` inside `_step_review`), not the line. The companion anchor
  `review.py:215` is verified exact and stays. No behavior changes.
- Non-goals (still open per the triage): the optional implementation notes
  (report item 4) and the two dated-column minors — not in this change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `deliverable-qa`: the "Instrument-owned fields on model verdicts"
  requirement's scenario text changes only — the stale `workflow.py:1363`
  line anchor becomes a function citation (`askable_text()` inside
  `_step_review`). The protection behavior the scenario names is unchanged;
  this is a citation-drift fix that §1 rule 4 requires to travel as a delta
  spec.

## Impact

- Docs: 4 files under `docs/designs/` (citation text only).
- Specs: `openspec/specs/deliverable-qa/spec.md` — merged from the delta at
  archive time via the `openspec-archive-change` workflow; one requirement's
  scenario text.
- No code, API, config or test changes; no behavior change. Gates after the
  edits: `doc_link_check`, `openspec validate --all`,
  `check_workspace --strict`, offline suite (§13 class LOW — docs/openspec
  artifacts; no E2E leg).