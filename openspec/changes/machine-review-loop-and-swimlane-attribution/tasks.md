# Tasks — machine-review-loop-and-swimlane-attribution

## 1. Slice 1 — §7.3/§7.4 attribution (pure offline, zero model lane)

- [ ] 1.1 `spec._swimlane_rows` actor precedence per design D1: verified node→row link (role/system named by the
  linked ledger row) → role in node label → regex fallback gated to known roles/systems → `Unattributed`. Footer
  distinguishes named / derived / unattributed counts. The `spec.py:1085` "link data does not exist" docstring is
  rewritten in the same commit (it is false for runs that carry links).
  *Verify: unit tests — link-driven actor wins ("Duplicate check result" step linked to an INT row names the system,
  not "Duplicate"); regex capture that is not a role is suppressed; unattributed residue still counted; existing
  swimlane tests still pass.*
- [ ] 1.2 §7.4 per design D2: no state-model rows → explicit TBD + "Proposed state set (derived from the diagram —
  not yet canonical)" headed list; a state set becomes canonical only via human/transcript-channel rows.
  *Verify: unit test renders the proposed-vs-canonical distinction; the shipped adjacency dump shape is gone.*
- [ ] 1.3 Zero-lane proof: re-render `ba-20261202-151233-5693eb` (reused store, no model calls) and commit the
  before/after §7.3/§7.4 diff to `docs/baseline/11-floors-and-provenance.md` §7 or a new §9 — target
  `Unattributed 15 → ≤4`, invented actors 0.

## 2. Slice 2 — machine remediation loop

- [ ] 2.1 Config: `review.machine_rounds` default 12 (hard cap); no-progress stop is the real exit. `config.yaml`
  comment names the owner ruling of 2026-12-02 (human budgets protect attention; machine loops run to information
  exhaustion).
  *Verify: `test_config_audit` passes (no dead field; value read by the loop).*
- [ ] 2.2 Finding triage: at review time classify each blocker/finding `machine` vs `human` per D4 (machine =
  field evidenced by sibling rows/links/corpus). Machine findings enter the remediation loop; human findings stay
  listed in `open_issues`/§14. The classification rides the review payload so the event log carries it.
  *Verify: unit test — a KPI owner/cadence blocker (FIX-001 class) triages machine; "no privacy regime stated"
  triages human.*
- [ ] 2.3 Remediation loop placement per D3: runs after the final-gate human interaction, before final render;
  applies citation-carrying fixes only; round with zero applied fixes exits; new human-class findings discovered are
  appended to `open_issues`, never asked. `awaiting` is never set by the loop.
  *Verify: spine test — a session with 2 machine + 1 human blocker ends with the 2 machine fields filled, the human
  one listed, remediation rounds recorded in metrics, and no `awaiting=answer` from the loop.*
- [ ] 2.4 Ordering guarantee: existing human loops (interview questions, gap rounds, summary rejections, review
  question budget, final-gate acknowledgement) all complete before the loop starts.
  *Verify: spine test asserts the phase/event order; no question event after the remediation start event.*

## 3. Slice 3 — all-information rule + hand-off message

- [ ] 3.1 Review rounds, remediation pass and final-gate story receive full register + link verdicts +
  `answer_context(kind="review")` (pinned corpus; new counters `knowledge_review_{queries,chars,empty,refused}`).
  Witness/stakeholder retrieval stays absent (`rg 'kind="witness"'` still empty; KR prohibition untouched).
  *Verify: unit test asserts counters >0 after a review round with corpus present; existing retrieval-free tests stay green.*
- [ ] 3.2 Interview hand-off message per D6 at the question-phase → summary transition; completion notification
  unchanged.
  *Verify: spine test sees the note event with the exact contract wording; UI event stream renders it (assert via
  events API payload shape only).*

## 4. Landing

- [ ] 4.1 Offline gates on each commit: `ruff check`, `ruff format --check`, `mypy src`, full offline `pytest -q`,
  `scripts/doc_link_check.py`, `openspec validate --all --strict`.
- [ ] 4.2 Resume-leg verification (`--resume ba-20261202-151233-5693eb`, owner go-ahead recorded 2026-12-02):
  census `knowledge_review_*` > 0, machine-closed vs human-listed blocker counts, §7.3/§7.4 as rendered; append to
  `docs/baseline/11-floors-and-provenance.md`.
- [ ] 4.3 Record the A3b 7.1 human-lane note interaction from this leg's review in the baseline doc (the owner's
  blocker rulings are human-channel attestations posted into the session's chat lane).
