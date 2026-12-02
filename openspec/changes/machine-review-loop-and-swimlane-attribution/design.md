# Design — machine-review-loop-and-swimlane-attribution

## Context

v1 of this file was audited by three Goldfish lenses (raw reports and dispositions:
`scratch/goldfish/23-design_critic.md`, `23-structural.md`, `23-implementation_readiness.md`,
`23-resolution-log.md`); the text below is the amended v2 — v1 is frozen in git at 74a2654.

Measured basis (all from the 2026-12-02 final leg, docs/baseline/11-floors-and-provenance.md §7,
scratch_e2e/final_oracle_review_20261202/):

- §7.3 shipped: 28 derived steps, 25 printed, 15 `Unattributed`, actor `"Duplicate"` (regex artifact); same store
  holds diagram links (`diagrams[0]["links"]`, 36 entries, e.g. `submit→FR-001`) that `_step_link_verdicts`
  (`spec.py:1151`) already verifies at render but `_swimlane_rows` (`spec.py:1107`) never consults. Freeze probe
  (2026-12-02, `freeze_check.py`): the 22 verdicts that reference register rows are all **verified**, 0 unverified,
  and `unlinked=0` — every one of the 28 derived steps touches a verified-link node, so the §7.3 fix ceiling is set
  by whether the linked rows *name a role/system*, not by missing links.
- Review budget exhausted at 3 cycles → 4 blockers shipped unresolved; the final gate's FIX-001..004 were **all 4
  applied** (`proposed=4 applied=4`), pure register-internal `owner`/`cadence` fills on KPI-070/071 — the exact
  class of machine-resolvable work the human-shaped cap starves.
- Retrieval counters for the leg: interview 3q/5779c (new in change 11), gaps 2q, **critic 4q/4772c — the review
  critique already retrieves (`roles/review.py:257`, `kind="critic"`)**; what retrieves nothing is the remediation
  and final-gate passes, and the `kind="review"` value does not exist.
- Owner ruling (2026-12-02): human-facing loops all complete first; machine-only loops may then run to information
  exhaustion under a high anti-infinite-loop cap; machine lanes get ALL collected information including RAG.

## Decisions

### D1 — Actor attribution from verified links, derived once (spec.py)

Today the edge/row derivation is duplicated (`_swimlane_rows` 1118-1144, `_step_link_verdicts` 1165-1186, plus the
link emitter), each with its own dedup `seen` set, and `_step_link_verdicts` returns only counts + `dropped` — the
verified node→row pairs are computed and thrown away. Refactor to **one shared derivation** returning the row set
plus a deterministic verified `node → row` map (collision rule: first verified link for a node in emitted order);
`swimlane_link_coverage` (1253-1272) counts from that same pass, and a third copy is not allowed.

Actor precedence per step: (1) **verified node→row link**: the linked ledger row names a known role (or a §6.3
system — integration-register names) → that actor, origin `linked_row`; (2) role name present in the node label
(today's rule 1), origin `label`; (3) the `_MMD_ACTOR_RE` fallback **only when its capture is a known role or §6.3
system** — this deletes the "Duplicate" class by construction, origin `lane_word`; (4) `Unattributed`. Row-actor
extraction reuses `_stakeholder_roles`/`_story_roles` — no new vocabulary, no new writer. Footer: keeps the 25-row
truncation disclosure, **stacks** (not replaces) the verified/dropped-link sentence, and gains actor sources:
`_named by the diagram: n · from the linked register row: m · from the lane word: p · unattributed: k (each
unattributed step needs a lane owner before delivery)_`. `swimlane_actor_sources` gains `linked_row`/`lane_word`
keys (additive), and the dead `swimlane_actor_sources["inferred"]` read at `roles/final_pass.py:48-53` is corrected
in the same commit, as is the stale docstring at `spec.py:1085` ("link data does not exist"). CPU stays 3-5 ms.

Why links first: links are the model's own claim about which row authorises the step, already gate-verified at
render; using them adds no new inference surface.

### D2 — §7.4 separates canonical from proposed, concretely

The proposed set stays `status_model_rows`' output (`spec.py:1310-1348`, flags note intact; entry-only source nodes
keep joining it as today at 1346). The canonical detector is **new** — neither `_canonical_status_block` (1351-1383)
nor `status_model_rows` consults the ledger today: decision/note rows whose text matches a state-machine phrase
(`state machine`, `lifecycle`, `states:`, `→`). When it matches (DECISION-109/114/120 do), the table prints under
§7.4 with a **Canonical** heading citing its row ids; the diagram-implied set keeps the "Proposed state set — not
yet canonical" heading plus a "not human-confirmed" note. A model becomes canonical only through rows a human stood
behind (human/transcript channel, A1 rules). If a diagram is a real `stateDiagram`, its state set is human-delivered
and is never downgraded to proposed.

### D3 — One machine-only remediation loop, inside the FINAL handler

Phase chain unchanged: `interview → clarify → summary → approval → draft → review → diagram → final`. Inside FINAL
the shipped order is hold check → reassemble → gate refresh → **publish** → DELIVER (`workflow.py:1774-1805`) — the
published document is rendered there, not later. Remediation therefore runs **after the hold check and before
`_publish_spec`**, repeating `apply fixes → reassemble → refresh the gate lint → republish`, so its work reaches the
shipped file. It never sets `awaiting` and never asks; human-class findings it discovers route through
`_append_open_question` (`workflow.py:1463` — ledger `open_question`, engine channel; §14 lists only user-kind items
carrying `question_for_user`, and raw `open_issues` is cleared/overwritten each cycle at `workflow.py:1259,1311`).
The `_step_budget` guard (`workflow.py:1911-1942`) gains a machine-round term or the loop hits the documented
"running with nothing scheduled" stall. The end-of-questioning note (D6) precedes the whole machine section so the
UI shows that no input is needed.

### D4 — Budget split, honest exhaustion, bounded write surface

`review.machine_rounds = 12` (default; **not UI-settable** in v1 — config-only, so SETTABLE/BOUNDS/app.js parity are
untouched). The real stop is **no-progress**: a round counts progress only when it applies a fix whose value differs
from the current value (deduped per `(item_id, field)` per run); a full round without one ends the loop. The v1
remediation writable surface is exactly `WRITABLE_FIELDS = {baseline, owner, cadence}` (`roles/final_pass.py:21`,
the same guard the final gate applies at `workflow.py:1767`); structural blockers, section-narrative gaps and
boundary questions are human-class by definition and leave through the `_append_open_question` route. Triage is a
new `resolvable: "machine" | "human" | ""` field on review issues — `Issue.kind` and its coercion
(`schemas.py:805-811`) stay untouched, and default `""` behaves as human today — plus one added prompt line in
`prompts/critic.md.j2` (no extra model call). Machine-class = a `WRITABLE_FIELDS` fill the register already
evidences (owner/cadence from sibling rows). The run log and §14 state the cause: "machine remediation exhausted
(machine_rounds=12, progress stopped at round N)" — never "the human stopped answering".

### D5 — Remediation and final-gate passes hold the full record

The remediation rounds and the final-gate story pass receive: full register rows (not title-only where budget
allows — same truncation ladder as today), the link verdicts from D1's single derivation, and
`answer_context(kind="review")` from the pinned corpus — new counters `knowledge_review_{queries,chars,empty}` via
the generic per-kind machinery (census-readable already). `kind="review"` is scoped to **exactly these passes**:
the existing critique block keeps `kind="critic"` (its 4q/4772c stays comparable across legs), and no call ever
carries two corpus blocks. The stakeholder/witness lane stays retrieval-free — the promoted knowledge-retrieval
prohibition is about answer channels (KR spec), and D5 widens machine channels only.

### D6 — Hand-off message

When the interview question phase closes — budget exhausted or coverage reached — the engine emits one
stakeholder-facing note on the channel the UI actually renders for stakeholder copy: pin the event type + payload
contract against `static/app.js` in the implementation task **before** any test asserts it (`EventType.LOG` is
documented as free-form debug — do not assume it renders). The owner places this message at interview end, and the
honest remainder (summary confirmation, approval, any review-gate question may still come) is carried by the wording
itself, not by delaying the note. Draft (owner's wording, polished): "That's all the questions I have for you now.
Next I'll confirm the summary and scope with you, then I'll draft the functional specification and run the full
review and quality checks — several of them against sources rather than you. That part runs on its own and may take
a while. You'll hear from me as soon as the specification is ready to review." The completion notification is
unchanged.

### D7 — Provenance invariants (guard rails from A1)

Remediation writes only `WRITABLE_FIELDS` values it can cite (sibling row / verified link / corpus hit; the citation
stays in the fix payload as today), stamps `source_channel="engine"`, never writes `source_channel=human` content,
never sets a claim `said/confirmed`, and restamps only `standard → confirmed` (`ClaimOrigin.is_restamp_allowed`).
Render-time derivations (lane actors) never write to the ledger at all. Lint `swimlane_link_coverage` stays the
census that proves links were used.

## Risks / costs

- Wall-clock: remediation bounded by no-progress stop; worst case 12 rounds × ~4 min model time — the owner
  accepts this for machine value; typical exit 2-4 rounds.
- Over-attribution risk in D1: a role mentioned in the linked row may not be the step's doer; mitigated by the
  footer counting derived lanes and `swimlane_link_coverage` staying honest about link verification, and by the
  link itself being row-authorship (FR-077 names the claims desk as the actor by contract).
- Fix oscillation across rounds: value-changes-count progress, per-run `(item_id, field)` dedupe, re-lint before
  publish.
- Stale-docstring debt: `spec.py:1085` ("link data does not exist") and the same stale phrasing in
  `tests/test_units.py:2560-2568` must be rewritten in the same commit.

## Verification plan (offline first; live lane via a re-arm copy only)

1. **Zero-lane proof (Slice 1):** first extend `scripts/swimlane_probe.py` to *simulate D1's precedence offline*
   against the frozen store and report which precedence level answers each of the 28 steps — the acceptance target
   for `Unattributed` is set **from that measurement** (v1's "15 → ≤4" was an ungrounded guess), with hard bars: no
   invented actors, no reserved-word actors, every actor sourced from a verified link, node label or role_map. Then
   re-render the frozen store (original, read-only) and diff §7.3/§7.4: §7.4 shows DECISION-109/114/120-sourced
   canonical rows against the labelled proposed table.
2. **Re-arm copy for the loop (Slice 2):** the engine refuses `resume` on `done` (`runtime.py:450`,
   `ALLOWED_TRANSITIONS[DONE]=∅`), so take a **backup copy** of the frozen store (sqlite backup API, chain-hygiene
   rule), rewind the copy's state to FINAL/awaiting=APPROVAL, and run the remediation loop on the copy against the
   real 4 blockers with the real corpus. Record: rounds spent, machine-class vs human-class findings, what the
   re-lint closed, `knowledge_review_* > 0`, and that `awaiting` was never set. The original store is never opened
   for write. Census lines land in `docs/baseline/11-*`.
3. Counter test: a remediation round on the pinned corpus increments `knowledge_review_queries` and leaves
   `knowledge_witness_queries` at 0; the critique block stays `kind="critic"`.
4. Ordering test: questioning-closed ⇒ hand-off note in the event log **before** any remediation event; remediation
   never produces a `question` event; interview budgets unchanged.
