# machine-review-loop-and-swimlane-attribution

## Why

The 2026-12-02 final oracle leg (`ba-20261202-151233-5693eb`, docs/baseline/11-floors-and-provenance.md §7) shipped
a 125-page specification whose §7.3 swimlane table contains 15 `Unattributed` steps and an actor literally named
"Duplicate" — while the same store holds **22 verified diagram-node→ledger-row links** naming the actor for those
steps. The builder (`spec._swimlane_rows`) ignores the links its own `_step_link_verdicts` verifies at render time;
its fallback regex turns "Duplicate check result" into actor "Duplicate". The review loop also stopped with 4
unresolved blockers and shipped FIX-001..004 (KPI owner/cadence, derivable from sibling rows) only because the
final gate happened to catch two of them: the review budget (3 rounds) is sized to protect *human* attention, but
it equally caps *machine-resolvable* remediation, and review rounds query no corpus at all (`knowledge_review_*`
counters do not exist). Both are the same defect class the repo has named before — a field consumers read with a
producer that never writes it (CR-33 class).

## What Changes

- **§7.3 lane attribution from stored information:** the swimlane builder derives each step's actor from the
  verified node→row link's ledger row (role wording), then a role named in the node label, then a regex fallback
  only when the captured phrase **is a known role**; `Unattributed` survives only when the record genuinely says
  nothing. The footer distinguishes named vs derived counts.
- **§7.4 honesty:** the "Canonical Status Model" stops dumping flow-edge adjacency as statuses; when the register
  holds no state model, the section ships an explicit gap plus the diagram-implied **proposed** state set, labelled
  proposed, never canonical.
- **Human loops finish before machine loops:** every stakeholder-facing question/approval budget stays where it is
  and completes first; the machine-only remediation loop runs after them, before final delivery.
- **Machine remediation loop:** review and the post-review remediation pass split their budgets by whose attention
  they protect — human-question budgets unchanged, plus `review.machine_rounds` (default 12) and a **no-progress
  stop** (exits when a round applies zero fixes). Findings are triaged machine-resolvable vs human-resolvable;
  only the first class loops; the second stays listed for the sponsor.
- **All-information rule for machine lanes:** review rounds, the remediation pass and the final gate receive the
  full register, the verified link verdicts, and pinned-corpus retrieval (`answer_context(kind="review")`) with new
  `knowledge_review_{queries,chars,empty,refused}` counters. The stakeholder/witness lane stays retrieval-free
  (knowledge-retrieval prohibition untouched).
- **Interview hand-off message:** when the question phase ends, the session records a stakeholder-facing note that
  drafting is starting and nothing is needed from them until the document is ready; the existing readiness
  notification is unchanged.
- **Provenance invariants hold:** machine remediation fills only fields the register/links/corpus already evidence;
  derivations are render-time or engine-channel-stamped; no `said`/`confirmed`/`human` label is ever written by a
  machine path (A1 rules, c96d793).

## Impact

- Affected specs: `deliverable-rendering` (§7.3/§7.4), `deliverable-qa` (loop ordering, machine budgets, triage),
  `interview-elicitation` (hand-off message), `knowledge-retrieval` (machine-lane retrieval + counters).
- Affected code: `src/ba_agent/spec.py` (swimlane builder, canonical-status renderer), `src/ba_agent/workflow.py`
  (review/remediation loop ordering + triage), `src/ba_agent/config.py` (+ `review.machine_rounds`),
  `src/ba_agent/roles/review.py` (context), possibly `roles/writing.py`.
- Evidence: re-render diff of `ba-20261202-151233-5693eb` (zero lane cost) for §7.3/§7.4; one `--resume` leg for
  the machine loop (owner-approved). Baseline docs `11-*` updated before/after.
