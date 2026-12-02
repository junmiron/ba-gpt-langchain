# Design — machine-review-loop-and-swimlane-attribution

## Context

Measured basis (all from the 2026-12-02 final leg, docs/baseline/11-floors-and-provenance.md §7,
scratch_e2e/final_oracle_review_20261202/):

- §7.3 shipped: 28 derived steps, 25 printed, 15 `Unattributed`, actor `"Duplicate"` (regex artifact); same store
  holds diagram links (`diagrams[0]["links"]`, 22 entries, e.g. `submit→FR-001`) that `_step_link_verdicts`
  (`spec.py:1151`) already verifies at render time but `_swimlane_rows` (`spec.py:1107`) never consults.
  Freeze probe (2026-12-02, `scratch_e2e/final_oracle_review_20261202/freeze_check.py`): all 22 verdict
  **verified**, 0 unverified, and `unlinked=0` — every one of the 28 derived steps touches a verified-link node,
  so D1 can attempt link attribution for the full table; the §7.3 fix ceiling is set by whether the linked rows
  *name a role/system*, not by missing links.
- Review budget exhausted at 3 rounds → 4 blockers shipped unresolved; 2 of the 4 KPI-row fixes the final gate did
  apply were pure register-internal derivations (FIX-001..004) — machine-resolvable work that the human-shaped cap
  starved.
- Retrieval counters for the leg: interview 3q/5779c (new A4), gaps 2q, critic 4q, **review 0 — the lane does not
  query at all**.
- Owner ruling (2026-12-02): human-facing loops all complete first; machine-only loops may then run to information
  exhaustion under a high anti-infinite-loop cap; machine lanes get ALL collected information including RAG.

## Decisions

### D1 — Lane actor precedence (spec.py)

`_swimlane_rows` actor per edge source-node: (1) **verified node→row link** (`_step_link_verdicts` results,
keyed by node id): the linked ledger row names a known role (or a §6.3 system) → that actor, origin `link`;
(2) role name present in the node label (today's rule 1), origin `label`; (3) the `_MMD_ACTOR_RE` fallback **only
when its capture is a known role or §6.3 system** — this deletes the "Duplicate" class by construction;
(4) `Unattributed`. Footer becomes: `_named by the diagram: n · derived from the register: m · unattributed: k
(each unattributed step needs a lane owner before delivery)_`. The 25-row cap and its disclosure stay.

Why links first: links are the model's own claim about which row authorises the step, already gate-verified at
render; using them adds no new inference surface. Row-actor extraction reuses `_stakeholder_roles`/`_story_roles`
plus §6.3 systems names from the integration register — no new vocabulary, no new writer.

### D2 — §7.4 stops lying

If the ledger has no state-model rows (no lifecycle `fact`/`constraint` naming states — current detector:
none of `state/entered from/exit` vocabulary in claim rows), the renderer emits: (a) an explicit
`TBD: no canonical status model captured — answerable by interview` line, and (b) the diagram-implied state set
(target nodes minus decision nodes) **headed "Proposed state set (derived from the diagram — not yet canonical)"**.
A model becomes canonical only through rows a human stood behind (human/transcript channel, A1 rules).

### D3 — Loop ordering: every human loop closes before any machine loop

New phase order: intake → interview → clarify → summary/approval (human gates, budgets unchanged) → draft →
review (human-question budget unchanged) → final gate (human) → **MACHINE REMEDIATION (new)** → final render +
deliver + the existing readiness notification. Remediation never sets `awaiting` and never asks; new
human-class findings it discovers are appended to `open_issues` for the sponsor, not asked. The interview end
emits one stakeholder-facing LOG/SESSION note (D6) so the UI shows what is happening and that no input is needed.

### D4 — Budget split + triage

`config` `review:` gains `machine_rounds: 12` (default) — hard cap only; the real stop is **no-progress**: a round
that applies zero edits ends the loop (measured: FIX rows cost ~1 structured call; typical exit 2-4 rounds).
Findings triage at review time into `machine` vs `human`: machine = a field the register/links/corpus already
evidences (owner/cadence from sibling rows, link-derived actor, TBD-fill with cited register evidence); human =
undecided position (scope, legal regime, authority) — exactly today's blocker kinds that quote a missing decision.
Machine findings route into the remediation loop; human findings stay in `open_issues`/§14 listed for sign-off.

### D5 — All-information rule for machine lanes

Review rounds, the remediation pass and the final-gate story pass receive: full register rows (not title-only
where budget allows — same truncation ladder as today), the link verdicts, and `answer_context(kind="review")`
from the pinned corpus (new counters `knowledge_review_{queries,chars,empty,refused}`; `arm_census`/`elicitation_
measure` read them via the generic `knowledge_*` counter path already fixed in 8372980). The stakeholder/witness
lane stays retrieval-free — the promoted knowledge-retrieval prohibition is about answer channels (KR spec), and
D5 touches only machine channels.

### D6 — Hand-off message

At the interview/clarify → summary transition the engine emits a stakeholder-facing note (event type `log`,
payload `{message}`; UI renders like a BA message): "That's all our questions for now. I'm now building the
functional specification — drafting, cross-checking and fixing everything the record already supports. Nothing is
needed from you until it's ready; I'll notify you when it is." No behaviour change to the completion notification.

### D7 — Provenance invariants (guard rails from A1)

Remediation may only write: row fields it can cite evidence for (sibling row / verified link / corpus hit, with the
citation kept in the fix payload as today), and never `provenance=said/confirmed` and never `source_channel=human`.
Engine-channel stays the stamp for machine writes; render-time derivations (lane actors) never write to the ledger
at all. Lint `swimlane_link_coverage` stays the census that proves links were used.

## Risks / costs

- Wall-clock: remediation bounded by no-progress stop; worst case 12 rounds × ~4 min model time — the owner
  accepts this for machine value; typical exit 2-4 rounds.
- Over-attribution risk in D1: a role mentioned in the linked row may not be the step's doer; mitigated by the
  footer counting derived lanes and `swimlane_link_coverage` staying honest about link verification, and by the
  link itself being row-authorship (FR-077 names the claims desk as the actor by contract).
- Stale-docstring debt: `spec.py:1085` ("link data does not exist") must be rewritten in the same commit.

## Verification plan

1. **Zero-lane proof (Slice 1):** offline re-render of `ba-20261202-151233-5693eb` with the patched renderer;
   diff the §7.3/§7.4 output — target: `Unattributed` 15 → ≤4 (the freeze probe's `unlinked=0` says the ceiling is
  row-wording coverage, not link coverage), no invented actors, §7.4 labelled proposed.
2. **Resume leg (Slice 2, owner go):** `scripts/e2e_lmstudio.py --resume ba-20261202-151233-5693eb` so the machine
   loop runs on the real 4 blockers with the real corpus; census records `knowledge_review_*` > 0 and machine-closed
   vs human-listed blocker counts in `docs/baseline/11-*`.
