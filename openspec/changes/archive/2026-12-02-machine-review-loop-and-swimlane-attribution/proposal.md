# machine-review-loop-and-swimlane-attribution

## Why

The 2026-12-02 final oracle leg (`ba-20261202-151233-5693eb`, docs/baseline/11-floors-and-provenance.md §7) shipped
a 125-page specification whose §7.3 swimlane table contains 15 `Unattributed` steps and an actor literally named
"Duplicate" — while the same store holds **36 diagram-node→ledger-row links, all 22 register-referencing ones
verified**, naming the actor for those steps. The builder (`spec._swimlane_rows`) ignores the links its own
`_step_link_verdicts` verifies at render time; its fallback regex turns "Duplicate check result" into actor
"Duplicate". The review loop also exhausted its 3-cycle budget with 4 blockers unresolved (the final gate's
FIX-001..004 — KPI owner/cadence, derivable from sibling rows — were all 4 applied, and they are exactly the
machine-resolvable class): the review budget is sized to protect *human* attention, but it equally caps
*machine-resolvable* remediation, and the remediation/final-gate passes query no corpus at all (the review
*critique* already retrieves as `kind="critic"`, 4q/4,772c — there is no `kind="review"`). Both are the same defect
class the repo has named before — a field consumers read with a producer that never writes it (CR-33 class).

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
  stop** (exits when a round changes no value). Findings are triaged machine-resolvable vs human-resolvable;
  only the first class loops (writable surface = the final gate's `WRITABLE_FIELDS`, citation-carrying); the second
  stays listed for the sponsor.
- **All-information rule for machine lanes:** the remediation rounds and the final-gate story pass receive the
  full register, the verified link verdicts, and pinned-corpus retrieval (`answer_context(kind="review")`) with new
  `knowledge_review_{queries,chars,empty}` counters; the existing critique block keeps `kind="critic"`. The
  stakeholder/witness lane stays retrieval-free (knowledge-retrieval prohibition untouched).
- **Interview hand-off message:** when the question phase ends, the session records a stakeholder-facing note that
  drafting is starting and nothing is needed from them until the document is ready; the existing readiness
  notification is unchanged.
- **Provenance invariants hold:** machine remediation fills only fields the register/links/corpus already evidence;
  derivations are render-time or engine-channel-stamped; no `said`/`confirmed`/`human` label is ever written by a
  machine path (A1 rules, c96d793).

## Impact

- Affected specs: `deliverable-rendering` (§7.3/§7.4), `deliverable-qa` (loop ordering, machine budgets, triage),
  `interview-elicitation` (hand-off message), `knowledge-retrieval` (machine-lane retrieval + counters).
- Affected code: `src/ba_agent/spec.py` (one shared swimlane derivation + actor precedence, canonical/proposed
  §7.4), `src/ba_agent/workflow.py` (remediation inside FINAL before `_publish_spec`, `_append_open_question`
  routing, `_step_budget` term), `src/ba_agent/config.py` (+ `review.machine_rounds`, config-only),
  `src/ba_agent/schemas.py` (+ `resolvable` on review issues), `src/ba_agent/roles/{review,final_pass}.py`
  (context, triage prompt line, dead-counter fix), `prompts/critic.md.j2`, `static/app.js` (hand-off note channel
  contract only, no redesign).
- Evidence: re-render diff of `ba-20261202-151233-5693eb` (zero lane cost) for §7.3/§7.4 plus the precedence
  simulation; a **re-arm copy** of that store for the machine loop (the engine refuses `resume` on `done`).
  Baseline docs `11-*` updated before/after.
