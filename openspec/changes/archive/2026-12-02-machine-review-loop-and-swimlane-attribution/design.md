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

Actor precedence per step — **as measured by `scripts/swimlane_probe.py` (task 1.0, 2026-12-02), which rewrites
v2's assumed link-first order after it demoted correctly-named rows** ("Claims Desk Officer triages claim in
portal" became "Claims system"): (1) a known role **or integration-register system** (the register names from
`_integration_items`/`_integration_name`, rendered in §2.3/§11 — an earlier draft mis-cited §6.3, which is
Dependencies) written in the step's own node label, origin
`label`; (2) **verified node→row link at either endpoint, source node first**: the linked row's
title/body/owner/acceptance evidences a known name (exact substring, or every >3-letter word of the name present),
origins `linked_row`/`linked_row_target`; (3) the `_MMD_ACTOR_RE` capture kept only when its words are a subset of a
known name — a one-word capture must be a word of a role name — canonicalised to that name, origin `lane_word`;
(4) `Unattributed`. On the frozen store this measures **`Unattributed` 15 → 3, `Duplicate` 2 → 0, invented-capture
actors 10 → 1 suppressed** (`Pre-storage virus` — the antivirus system genuinely is not in the register; the 3
residue rows are the virus-scan trio). Row-name sources: `_stakeholder_roles`/`_story_roles` plus
`_integration_systems` names — no new vocabulary, no new writer. (Diagram records carry no role_map — re-confirmed
by the probe's key census — so that tier is gone.) Footer: keeps the 25-row truncation disclosure, **stacks** (not
replaces) the verified/dropped-link sentence, and gains actor sources: `_named by the step's own wording: n · from
the linked register row: m · from the lane word: p · unattributed: k (each unattributed step needs a lane owner
before delivery)_`. `swimlane_actor_sources` gains `linked_row`/`linked_row_target`/`lane_word` keys (additive), and
the dead `swimlane_actor_sources["inferred"]` read at `roles/final_pass.py:48-53` is corrected in the same commit,
as is the stale docstring at `spec.py:1085` ("link data does not exist"). CPU stays 3-5 ms.

Why this order: a name written in the step's own wording is direct evidence of who acts; the verified link is the
model's claim about which row *authorises* the step, so a role inside that row's prose is weaker — strong enough to
fill a blank lane (18 of 28 rows), not strong enough to overwrite a named one. The probe measured both orders.

### D2 — §7.4 consumes the recorded model, and the channel says how far it can go

Measured basis, correcting this change's first pass (which claimed DECISION-109/114/120 define the lifecycle —
re-read disproves it: 109 is a maintenance-calendar decision, 120 is not in the ledger): the frozen store **does**
record its state model in the ledger — **FACT-453** ("The claim lifecycle has exactly 9 states: Submitted, Intake
Validated, Triage Assigned, Claims Desk Handoff, Under Review, Exception Held, Decision Recorded, Broker Notified,
and Closed"), **FACT-454** ("Only 11 transitions are allowed: Submitted -> Intake Validated; …"), codified by
**FR-074/FR-075/FR-076** — fact/requirement rows, all on the `simulated` channel because the whole leg was a
simulated interview. §7.4 printed none of it and dumped 18 rows of flow-edge adjacency under "Canonical Status
Model". Implementation, in order:

1. **Recorded-model detector**: ledger rows whose text states lifecycle states (`states: a, b, and c`) or
   transitions (`A -> B; C -> D`), on any kind; parsed into a state list plus transition pairs, merged across
   rows, citing the row ids it used. Neither `status_model_rows` nor `_canonical_status_block` consults the
   ledger today — this is the new part.
2. **Channel decides the heading**: all citing rows human/transcript → "Canonical Status Model" (today's heading);
   otherwise → "Status Model (recorded — awaiting human confirmation)" with a note naming the rows and their
   channel. On the frozen leg the honest output is the 9-state/11-transition table, cited, disclosed as awaiting
   confirmation — the information exists, so the section must stop pretending it does not.
3. **The diagram set becomes a comparison, never a second table**: when a recorded model exists, the figure's
   implied states get one finding line — recorded states the figure never reaches, figure states the record does
   not name (the 18-vs-9 mismatch made visible instead of silently preferred).
4. **Nothing recorded**: the diagram-derived set keeps today's table and flags note but heads "Status Model
   (proposed — derived from the diagram, not yet canonical)" and carries an explicit gap line ("no ledger row
   states the lifecycle — accept or replace this set"). A real `stateDiagram`'s transitions are never demoted:
   that shape is how a human-delivered model arrives.

### D3 — One machine-only remediation loop, inside the FINAL handler

Phase chain unchanged: `interview → clarify → summary → approval → draft → review → diagram → final`. Inside FINAL
the shipped order is hold check → reassemble → gate refresh → **publish** → DELIVER (inside `_apply_final_approval`) — the
published document is rendered there, not later. Remediation therefore runs **after the hold check and before
`_publish_spec`**, repeating `apply fixes → reassemble → refresh the gate lint → republish`, so its work reaches the
shipped file. It never sets `awaiting` and never asks; human-class findings it discovers route through
`_append_open_question` (`workflow.py`, symbol-cited — ledger `open_question`, engine channel; §14 lists only user-kind items
carrying `question_for_user`, and raw `open_issues` is cleared/overwritten each cycle at `_step_review`'s cycle reset).
The `_step_budget` guard (`workflow.py` `_step_budget`) needs no machine-round term — measured at implementation:
it bounds `advance()`'s per-call step loop, and remediation lives inside one approval-driven step, bounded in
that step by `machine_rounds` plus the no-progress rule (the `test_step_cap_stall` machine-rounds case shows a
novel-fill spin ending at the cap with the run still DONE, never "running with nothing scheduled"). The
end-of-questioning note (D6) precedes the whole machine section so the UI shows that no input is needed. Two
v1 invariants stated as built (review 24): the machine half runs **once per session** (post-delivery ledger edits
do not re-arm it), and findings the post-loop lint discovers are listed for sign-off, never re-held — a machine
fill can introduce a fresh defect but cannot re-block the sponsor's approval; each round emits a
`machine_remediation_round` session event rendered by the web client, so 12 heavy calls inside one step are visible,
not silent.

### D4 — Budget split, honest exhaustion, bounded write surface

`review.machine_rounds = 12` (default; **not UI-settable** in v1 — config-only, so SETTABLE/BOUNDS/app.js parity are
untouched). The real stop is **no-progress**: a round counts progress only when it applies a fix whose value differs
from the current value (deduped per `(item_id, field)` per run); a full round without one ends the loop. The v1
remediation writable surface is exactly `WRITABLE_FIELDS = {baseline, owner, cadence}` (`roles/final_pass.py` `WRITABLE_FIELDS`,
the same guard the final gate applies in `_apply_final_approval`); structural blockers, section-narrative gaps and
boundary questions are human-class by definition and leave through the `_append_open_question` route. Triage is a
new `resolvable: "machine" | "human" | ""` field on review issues — `Issue.kind` and its coercion
(`schemas.py` `Issue._lenient_kind`) stay untouched, and default `""` behaves as human today — plus one added prompt line in
`prompts/critic.md.j2` (no extra model call). Machine-class = a `WRITABLE_FIELDS` fill the register already
evidences (owner/cadence from sibling rows). When the loop ends with findings still open, §14 gains an engine-channel
line naming the cause (`Machine remediation ended without closing every finding (cause: <stop>)`) and
`metadata.json.final_gate.machine_remediation.stop` carries it — never "the human stopped answering". A
`(item_id, field)` pair the gate already saw — proposed **or** sponsor-skipped — is settled for the run. Counter ownership:
`state.review_rounds` keeps owning the review loop exactly as today (user asks and internal fixes share it);
`machine_rounds` caps **only** the remediation loop's own round counter inside `state.machine_remediation` — one
counter per loop, no lane silently spends another's budget.

### D5 — Remediation and final-gate passes hold the full record

The remediation rounds and the final-gate story pass receive: the ledger lines (id, category, title and the three
writable fields per row — the surface fills operate on), the interview pairs, the story register, the lint findings,
the swimlane **tallies** from D1's single derivation (link sources + actor sources on the stats line, not the
per-node verdict map), and one `answer_context(kind="review")` block over the pinned corpus (query composed from
the open findings plus the ledger heads, sized by `knowledge_block_chars_review`) — new counters
`knowledge_review_{queries,chars,empty,refused}` via the generic per-kind machinery (census-readable already).
Per-finding corpus blocks are a v2 idea, not what v1 ships (review 24, design-critic F5). `kind="review"` is scoped to **exactly these passes**:
the existing critique block keeps `kind="critic"` (its 4q/4772c stays comparable across legs), and no call ever
carries two corpus blocks. The stakeholder/witness lane stays retrieval-free — the promoted knowledge-retrieval
prohibition is about answer channels (KR spec), and D5 widens machine channels only.

### D6 — Hand-off message

When the interview question phase closes — budget exhausted or coverage reached — the engine emits one
stakeholder-facing note on the channel the UI actually renders for stakeholder copy. Pinned at implementation
(2026-12-02): `EventType.SESSION` with `{event: "interview_handoff", message}` — `session` is already in the app.js
`STREAM_EVENT_TYPES` allow-list and the session handler gained a rendering branch; `EventType.LOG` was rejected as
free-form debug. Emitted at every interview exit (question budget, no subjects left, late budget exhaustion,
transcript-mode). The owner places this message at interview end, and the
honest remainder (summary confirmation, approval, any review-gate question may still come) is carried by the wording
itself, not by delaying the note. Shipped wording (2026-12-02, owner's intent polished): "The interview rounds are
finished. Any remaining clarification gaps are asked now, and the summary and scope still get your confirmation;
after that the review and fix passes run on their own, filling in everything the record already evidences, and
anything only you can decide will be listed for sign-off in the final document." The completion notification is
unchanged.

### D7 — Provenance invariants (guard rails from A1)

Remediation writes only **empty** `WRITABLE_FIELDS` values it can cite (sibling row / verified link / corpus hit;
the citation rides the fix payload into `machine_remediation.applied`). It never overwrites a non-empty field: a
clash is collected as a `conflicts` entry and listed for sign-off (§14) — changing a stated value is a human
decision (review 24, design-critic F2). No fill creates a ledger row, so no row restamp is involved; the listings
it does create carry `source_channel="engine"`. It never writes `source_channel=human` content, never sets a claim
`said/confirmed`, and restamps only `standard → confirmed` (`ClaimOrigin.is_restamp_allowed`).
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

1. **Zero-lane proof (Slice 1) — simulation done (task 1.0, `scripts/swimlane_probe.py`):** the precedence above
   was measured on the frozen store before coding; the acceptance target for §7.3 is **`Unattributed` 15 → ≤3 on
   this store**, reserved-word actors (`Duplicate`) → 0, invented captures suppressed (the only suppression is the
   honest `Pre-storage virus`), every actor sourced from node label / verified link / gated lane word. The
   renderer re-render diff (store read-only) must match the probe's table. §7.4 shows the 9-state/11-transition
   recorded model cited to FACT-453/FACT-454 under the awaiting-confirmation heading, with the figure-vs-record
   disagreement as one finding line.
2. **Re-arm copy for the loop (Slice 2):** the engine refuses `resume` on `done` (`runtime.py` `resume`,
   `ALLOWED_TRANSITIONS[DONE]=∅`), so take a **backup copy** of the frozen store (sqlite backup API, chain-hygiene
   rule), rewind the copy's state to FINAL/awaiting=APPROVAL, and run the remediation loop on the copy with the
   real corpus. The frozen store's four gate blockers were already resolved by the original leg, so the plain
   re-arm measures the *clean* path only (`clean_first_pass`, baseline §11) — the crafted spin (review 24) blanks
   two evidenced owner/cadence pairs on the copy and re-arms, so the loop wakes on the thin-row warnings. Record:
   rounds spent, machine-class vs human-class findings, what the re-lint closed, `knowledge_review_* > 0`, and that
   `awaiting` was never set. The original store is never opened for write. Census lines land in `docs/baseline/11-*`.
3. Counter test: a remediation round on the pinned corpus increments `knowledge_review_queries` and leaves
   `knowledge_witness_queries` at 0; the critique block stays `kind="critic"`.
4. Ordering test: questioning-closed ⇒ hand-off note in the event log **before** any remediation event; remediation
   never produces a `question` event; interview budgets unchanged.
