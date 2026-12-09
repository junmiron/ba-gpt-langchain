# Tasks

## 1. Design-doc citation fixes

- [x] 1.1 `docs/designs/2026-11-30-post-leg-defect-fixes.md`: replace both
      `_step_review` anchors `workflow.py:1244` (`:139` and `:208`) with
      `workflow.py:1354`. Verify: read-back of both lines;
      `grep -n "workflow.py:1244"` on the doc returns nothing;
      `sed -n '1354p' src/ba_agent/workflow.py` shows `async def _step_review`.
      (evidence 2026-12-09: grep → no hits (rc 1); :139/:208 cite 1354 on
      read-back; sed shows `async def _step_review`.)
- [x] 1.2 `docs/designs/2026-12-02-explore-post-update-consistency-review.md`
      `:94`: date-note the stale `workflow.py:685-744` anchor (e.g. "as of
      2026-12-02 — the range has since moved"). Verify: read-back;
      `ls tests/test_human_lane.py` shows the file exists (the "shipped and
      tested" claim anchors on it).
      (evidence 2026-12-09: note in place — "as of 2026-12-02 — the range has
      since moved"; ls → tests/test_human_lane.py exists.)
- [x] 1.3 `docs/designs/2026-12-01-print-parity-and-label-markup.md` `:339`:
      date-anchor "now carries six requirements" to its 2026-12-02 resolution.
      Recorded assumption: date-anchor chosen over updating the figure to 24 —
      the 3+3 enumeration remains true as history. Verify: read-back;
      `grep -c "^### Requirement:" openspec/specs/deliverable-qa/spec.md`
      returns 24.
      (evidence 2026-12-09: "then carried six requirements (as of the
      2026-12-02 resolution)" on read-back; grep -c → 24.)
- [x] 1.4 `docs/designs/2026-11-28-deliverables-latency-and-agents-redesign.md`
      `:99`: date-note the `prompts/probe.md.j2` citation (removed in
      `9b6615b`; `prompts/turn.md.j2` replaced the probe+triage ladder, per
      that commit's message). Verify: read-back; `git cat-file -t 9b6615b`
      returns `commit`; `ls prompts/turn.md.j2` exists.
      (evidence 2026-12-09: bracket note on read-back; git cat-file -t
      9b6615b → commit; ls → prompts/turn.md.j2 exists.)

No test tasks for group 1: the edits are citation text in docs only — no
behavior changes. The delta-spec scenarios' behavior is covered by the
existing offline suite (stated per the tasks rule: each scenario maps to a
test task, or a task states why it has none).

## 2. Verification

- [x] 2.1 Read-back every edited region word-for-word (5 edits across 4 docs)
      and diff-audit: `git diff --stat` shows exactly the 4 doc files.
      (evidence 2026-12-09: `git diff` read-back — post-leg :139/:208 cite
      `workflow.py:1354`; explore-post-update :94 carries the 2026-12-02
      date-note; print-parity :339 reads "then carried six requirements (as
      of the 2026-12-02 resolution)"; 11-28 :99 carries the `9b6615b`
      bracket note. `git diff --stat`: 4 files changed, 5 insertions(+),
      5 deletions(-) — exactly the 4 docs, nothing else.)
- [x] 2.2 Gates, each exit 0: `uv run --frozen python scripts/doc_link_check.py`;
      `openspec validate --all` (9 items: 7 specs + this change +
      config/lifecycle); `uv run --frozen python scripts/check_workspace.py
      --strict`; offline suite `uv run --frozen pytest -q` with `BA_CONFIG`
      unset (counts recorded in the tick evidence). §13: class LOW (docs /
      openspec artifacts) — no E2E leg proposed.
      (evidence 2026-12-09: all gates rc=0 — ruff check "All checks passed!";
      ruff format --check 171 files already formatted; mypy src 41 files 0
      issues; doc_link_check 50 docs / 0 broken; openspec validate --all 9
      passed / 0 failed; check_workspace --strict 0 errors / 0 warnings
      (AGENTS.md 17,967 chars); pytest -q 966 passed / 1 deselected / 1
      warning in 220.64 s, BA_CONFIG unset.)

## Workflow follow-up

- Sync the delta into `openspec/specs/deliverable-qa/spec.md` at archive time
  via the `openspec-archive-change` workflow — never a direct spec edit
  (§1 rule 4). Verify the merged scenario "A model relabels its own finding as
  lint" cites `askable_text()` in `_step_review`, that `workflow.py:1363`
  appears nowhere in the spec, and that post-sync `openspec validate --all`
  passes.
- Append the §13 ledger entry to `docs/e2e_pending.md` after the owner's
  commit (date, SHA, one-line description, class LOW, offline coverage).
- The owner commits; archive on the owner's request via the archive workflow.