# Design

## Context

The full EGM design (`scratch/goldfish/design_draft.md`, built from
`concepts_brief.md` over the evidence audit in `hypothesis_evidence_v2.md`)
is the source of record for this design; it is condensed here with decisions
kept intact. See `proposal.md` — Why — for motivation.

Current-state constraints grounding the approach:

- Review closes without asking reviewer-identified gaps: `too_many_tbd` is an
  aggregate lint *warning* (`spec.py`), warnings never become blockers, and
  the critic output is capped at 8 issues — a TBD is never converted into a
  question at all (run `ba-20261126-191505-26f6bf`: 21 of 40 interview
  questions used, zero ceiling refusals).
- The open-question register is write-only: rows are appended
  (`_record_unasked_blockers`) and rendered once; no reader re-asks them.
- Every review-purposed answer currently triggers a full
  `phase = DRAFT` re-entry (`workflow.py` answer routing) — the shape of the
  recorded 1,562 s / 236-row review incident if 25 rows were asked today.
- `QuestionState` already supports one-at-a-time delivery via the question
  queue (`_queue_question` / `_drain_queue`), an IDF duplicate guard, and an
  interview ceiling check.
- Session state round-trips as JSON validated with unknown fields ignored, so
  *adding* optional fields is two-way tolerant, while adding `Phase` enum
  members or `Literal` members is a one-way door for sessions saved with them.

## Goals / Non-Goals

**Goals:**

- A confirmation sub-mode of the REVIEW phase with bounded budgets, seeded
  from the register, one-at-a-time delivery, and a single remediation pass.
- Zero destructive migration: all persisted additions are optional fields with
  defaults; no enum-member changes anywhere.
- Measurability before behavior: canonical gap counters and a review
  close-cause stamp land before (and independent of) the loop being enabled.
- Termination by construction: four independent stops, each recorded.

**Non-Goals:**

- Design-doc Non-Goals carry over verbatim: no persona edits, no TBD
  elimination-at-source, no per-cell atomization queue, no raw-TBD scoring, no
  new phase enum member, no parallel persistence, no cross-arm cost claims
  from resumed sessions.

## Decisions

1. **Sub-mode of REVIEW, not `Phase.CONFIRMATION`.** A new phase value makes
   sessions saved mid-loop unloadable by the previous release (enum validation
   on load). Alternatives considered: new phase (cleaner state machine —
   rejected for rollback safety); the sub-mode gets equal observability via
   the close-cause stamp.
2. **New optional `QuestionState.budget_class` instead of extending
   `QuestionPurpose`.** `purpose` routes *which code answers* a question (the
   loop reuses the review answer path); `budget_class` says *whose budget pays*.
   Same-axis reuse (`purpose="confirmation"`) was rejected: identical one-way
   door plus axis conflation.
3. **Register rows are the question source; TBD cells stay as evidence.**
   Run B's 152 product-regex TBD cells collapse to 25 register rows (~6:1
   aggregation already paid for), and 28/40 open-question items token-overlap
   TBD rows. A from-scratch per-cell atomizer was rejected (cost, dedup
   hazards, no fill capability underneath). `LedgerItem` gains optional
   `status` (`open|asked|answered`) and `target`; legacy targetless rows are
   asked without tracking, with closure judged on the canonical TBD delta.
4. **Deferred regeneration.** Answers accumulate during the drain; one bounded
   fix pass regenerates only touched sections, then one re-lint. Chosen over
   today's per-answer full DRAFT cycle, which multiplies model spend ~rows×
   and caused the recorded timeout incident.
5. **One behavior switch; budgets are parameters.** `review.confirmation_session`
   + `confirmation_max_questions` / `confirmation_max_draft_cycles` /
   `confirmation_deadline_minutes`. `tbd_only_final_round` (dead: default off,
   zero test coverage) is retired to a warn-and-map alias (`min_score`
   precedent); its substring filter is deleted. Flag-stacking rejected (owner
   decision: one switch).
6. **Duplicate-guard class policy.** Within the confirmation class, exact-text
   dedup only; the IDF containment guard applies across classes. Without the
   carve-out, sibling per-section questions silently drop (known guard at the
   queue choke point).
7. **Canonical counters defined with the code that mutates them.** One TBD
   product count (existing product regex over the shipped markdown, snapshotted
   in metadata), word-boundary and lint-snapshot counts as named recomputable
   views; three register views and per-class question views likewise, emitted
   by `gap_counters.py`. Chosen over picking a number ad hoc per report —
   one bundle currently disagrees with itself (103 / 135 / 152).
8. **Resolution = TBD removed ∧ traceable to an answered Q/A.** Unexplained
   TBD removals are reported, never credited — the anti-fabrication rule
   (autogen's own writer suppresses TBD text by style, so text counts lie).
9. **Defaults and budgets are data-gated.** Switch ships `false` as a
   placeholder; the pre-registered rules (persona-parity-collapse ⇒ off;
   ≥80 % traced closure on the fill probe ⇒ on; both ⇒ off with opt-in
   rationale) plus measured marginal resolution set the shipped values in
   Phase 6 of `tasks.md`.

## Risks / Trade-offs

- [Answer→fill may not exist as a capability — the engine regenerates whole
  sections from hints, and targeted cell fill is unproven] → Phase 4 fill
  probe on a resumed copy of run B is a hard gate before any live-arm spend;
  failure pivots to elimination-at-source as a follow-up change.
- [Persona confounder: the simulated witness answers "unknown" by prompt
  instruction, so loop closure rates may stay near zero for reasons unrelated
  to the loop] → benchmark arms separate persona (B) from loop (C/D); the
  default decision rules consume that split.
- [Ceiling-exemption could re-open the runaway-review failure mode] → four
  independent stops with cause stamps; the wall-clock deadline is a backstop
  the review phase never had; NFR bound = `confirmation_deadline_minutes`.
- [Sibling dedup drops real questions] → guard carve-out (Decision 6) plus a
  probe checklist item; seeded-vs-asked counts are telemetry.
- [Ledger widening silently changes section 14 for old sessions] → legacy rows
  default to `status="open"`; render filter only removes `answered`; regression
  test with pre-change golden bundles.
- [Benchmark arms change two systems with different lane topologies] → same
  brief + one pinned persona file per arm across both systems; topology
  declared per row; no ceiling comparisons across systems.
- [Conflict with in-flight `ground-interview-questions-and-coverage` ceiling
  wording] → flagged in `proposal.md`; resolved at that change's archive time
  by adding the confirmation-class carve-out there, not by silently editing it
  here.

## Migration Plan

1. Land Phase 0–3 inert: counters first, then schema fields (all defaults),
   then config + behavior behind `false`. Every intermediate state is
   deployable; the full test suite stays green with the switch off (that IS
   the rollback position).
2. Run offline gates (ceiling post-mortem, overlap census) and the resumed
   fill probe on session copies — no production state touched.
3. Benchmark arms run in scratch roots via `BA_CONFIG` copies (the pinned
   provider-in-state gotcha: never against the live `state/ba_agent.db`).
4. Phase 6 flips the default/budgets per the decision record in one commit
   with the drift-paired `config.yaml`.
5. Rollback after enabling: switch off (behavior returns to today; optional
   fields remain harmlessly, unread by old code under ignore-extra loading).

## Open Questions

- Q4 (persona change in shipped `prompts/human.md.j2`) — deferred by design to
  a separate decision after arm B; cannot alter this change's specs.
- Q3 outcome "material register-vs-cell gap" would need cell enumeration —
  deferred to a follow-up change with its own spec amendment; this change's
  spec stays register-seeded.
- Budget numeric values — resolved in Phase 6 by measurement, deliberately
  not guessed now.
