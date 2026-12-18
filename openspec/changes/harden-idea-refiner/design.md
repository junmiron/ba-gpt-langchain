# Design

## Context

See proposal.md - Why. Current state, grounded in the R4 tree (`10b62d6`) and the read-only checks run against the Run-2 evidence:

- `src/ba_agent/workflow.py`: the mode gate `_refiner_engages` (:1021-1026) treats `auto` and `always` identically; `_step_refine` (:1051-1114) never calls `readiness()`. The readiness offer the promoted spec promises ("A ready brief can skip to the interview") was never implemented: R4 `tasks.md` 3.2 deferred its loop-level verification to group 4, which never closed it. The only skip is the stakeholder's own dialogue skip signal (`_refiner_skipped` :1028-1035).
- `src/ba_agent/idea_brief.py`: `bound_text` (:41-56) silently truncates at `CLAIM_TEXT_MAX = 400`; 7 call sites (`idea_refiner.py`:164/:170/:171/:269, `workflow.py`:1173/:1182/:1193). Run 2 clipped claims c2/c14/c15 and the hypothesis mid-sentence with no mark and no metric.
- `src/ba_agent/idea_refiner.py`: `hypothesis_baseline` (:229) and `changed_materially` (:236) exist and are unit-tested but are never called - the gate always re-proposes, looser than the accepted Decision 6 trigger.
- `workflow.py` `_record_refiner_answer` (:1155-1199): the hypothesis branch (:1171+) only replaces the summary string and stamps `hypothesis_confirmed_turn`; no extraction runs and no claim carries the gate turn as source. Run-2 evidence: correction hypothesis, `hypothesis_confirmed_turn=4`, zero claims with `source_turns:[4]`, inferred c4/c12/c13 untouched.
- `workflow.py` `_refine_handoff` (:1116-1153): the `has_similar` dedupe guard (:1136) can drop OPEN- drafts in principle; never exercised with an OPEN- candidate (Run-2 readiness was complete, 0 rows dropped). Minting only appends, so existing-row immutability holds by construction but is unpinned.
- Specs: `idea-refiner-dialogue` (6 requirements) and `idea-brief-ir` (7 requirements) were promoted at the R4 archive (`5a734e9`). The `idea-brief-ir` strict wire schema requires every property required and `additionalProperties: false` - new typed fields must ride that contract without breaking pre-change loads.

Constraints in force: owner D1-D5 binding (inferred claims never mint; existing triage untouched; critics sequential); prompts and personas frozen (Q1 ratified: no `question.md.j2` edit; D2); no `config.yaml` edit; refiner default off; section 13: both E2E run budgets are consumed - no third run.

## Goals / Non-Goals

**Goals:**

- Pin the ratified guarantees with tests: default-off never enters REFINE (Q3); mode-off ledger identity (Q4); dedupe-guard guarantees (Q4).
- Make clipping visible: a typed mark outside the bounded text plus a clip count; the full text stays in the transcript via source turns (Q5).
- Make the hypothesis guard hold in code: confirming or correcting at the gate changes no claim's status; a correction is extracted with the gate turn stamped as source; the accepted `changed_materially` predicate drives re-proposal.
- Implement the owner's mode tuning: auto + ready brief shows a non-blocking notice with a refine-anyway control; always runs the dialogue even for a ready brief.
- Record the discovered drift (objection-surfacing loop) for a separate owner ruling instead of silently specifying it away.

**Non-Goals:**

- Fixing the objection-surfacing loop (separate change, owner ruling).
- Raising the 400-char cap; bounded re-extraction into atomic claims (deferred to the RS2 clip rate - Q5).
- Prompt or persona edits; `config.yaml` edits; the default-mode flip (later phase).
- The web refinement panel (R4 Decision 10 follow-up); the section-14 Q3 brief-in-final-spec item (later change).
- Any live E2E run (section 13 budgets consumed).

## Decisions

1. **Clip-mark mechanism (option A - owner-preferred).** `bound_text` evolves into a clip helper that returns the bounded text plus a mark (`text_clipped: bool`, `original_len: int | None`); invariant: `clipped` implies `original_len > cap`. `Claim` gains `text_clipped: bool = False` and `original_len: int | None = None`; `IdeaBrief` gains `hypothesis_clipped` and `hypothesis_original_len`. Wire models carry the same fields; the exported JSON Schema stays strict (every property required, `additionalProperties: false`) via a backward-compatible load shim: pre-change state/brief dicts missing the keys load with `text_clipped=False`, `original_len=None` before strict validation. The mark lives OUTSIDE the 400-char text (owner Q5) - an in-text marker was rejected: it would pollute the body and break the verbatim-body checks Run 2 relied on. Title clipping: counted in `clipped_count`, no typed field (deliberate; extendable if the owner wants uniform marks). `clipped_count` is derived at persist time (claims + hypothesis + title) and written beside the brief (`idea_brief.json` + rendered document) - one source of truth, no new session state.
2. **Clipped claims to the verify list (option B - proposed, ratification-gated).** A clipped confirmed claim would not mint a confirmed ledger row; it joins the verify subjects instead. Rationale: Run 2's FACT-009 was a mid-sentence fact - a clipped "confirmed" claim is a weak ledger citizen. Trade-off: the confirmed-status effect is lost for clipped claims; option B composes with A (marks still apply, the routing is the change). If chosen, the `idea-brief-ir` delta gains the routing obligation and `map_brief_to_rows`/handoff change. Until the owner rules, the delta commits to A only.
3. **Gate-correction routing (binding owner guard).** The guard's third sentence is directive: a correction goes through the normal extraction path with the gate turn stamped as its claims' source. Today this fails (summary-string replacement only). Fix: the hypothesis branch of `_record_refiner_answer` calls the extraction path (triage-style model call with the gate turn as source turn) and merges the extracted claims; confirming mutates nothing. Addressed inferred claims: the extraction grounds the addressed content with a confirmed claim carrying the gate turn; the old inferred claim is not mutated (inferred never mints; the new confirmed claim does). Simpler alternative (pin current behavior, waive the routing): recorded and not taken - the owner's guard wording is binding; the extra model call per correction is rare and bounded.
4. **Re-proposal predicate wiring.** Capture `hypothesis_baseline` at triage and after each proposal; the gate re-proposes only when `changed_materially` says so (R4 Decision 6, accepted). Wiring honors the accepted decision and avoids one model call per unchanged dialogue.
5. **Mode tuning - notice shape and re-entry (flagged, owner-directed).** Under `auto` + ready + notice-not-yet-shown: emit the notice (i18n en/es via the workflow-text mechanism), stamp a durable marker (`IdeaBrief.readiness_notice_turn`), run the handoff (the brief still travels: persist + dedupe-guarded mint + verify/agenda seeds), proceed to interview. The durable marker keeps a resumed session from re-notifying and lets refine-anyway re-entry skip the notice and go straight to the dialogue. `always` + ready: suppress the notice, dialogue over gap fields (today's behavior). `auto` + gap: dialogue (today's behavior). Refine-anyway capture: a stakeholder regex while `phase=INTERVIEW` with a pending notice marker re-enters REFINE; additive `ALLOWED_TRANSITIONS` edge INTERVIEW->REFINE. RS2 must measure the >=90% skip rate under `auto` (the shipping mode); `always` is for engagement testing only. Alternatives considered: a blocking skip question (rejected - the owner's tuning explicitly says non-blocking); a notice without the control (rejected - the owner named the control).
6. **Regression-test strategy (Q3/Q4).** Q3: a test loads the shipped `config.yaml`, asserts the refiner default mode is `"off"`, runs intake, and asserts the session never enters REFINE with zero refiner gateway calls. Q4: extend `test_mode_off_end_to_end_keeps_the_pre_refiner_graph` into a ledger-identity regression - a scripted baseline ledger compared row by row, not just "no human rows". Guard guarantees: the OPEN- exemption needs a small code change in `_refine_handoff` plus a test; immutability is a test only (holds by construction today).
7. **Discovered drift (recorded, not fixed here).** (i) The objection-surfacing loop: the spec's "Top objections are surfaced for response" and R4 Decision 7 promise presenting surfaced objections in REFINE for user response, with each response updating the brief. The code runs critics after the gate and objections travel only as interview agenda seeds; interview answers do not update the brief (refiner answers bypass triage). R4 `tasks.md` 3.4's verification claimed "tests assert the top objections are surfaced" - satisfied only at module level. (ii) `tasks.md` 3.2's "a ready brief offers to skip" verification item was checked by deferral to group 4, which never closed it - the behavior never existed; the mode-tuning item closes it. (iii) `changed_materially` never called - closed by decision 4. Recommendation: (i) as a separate change - the surfacing loop is a real feature (present objections in REFINE, handle responses, update the brief) that interacts with the decision-3 extraction path. The owner rules on it before RS2/R5.
8. **No frozen-surface edits.** No prompt or persona file edits (Q1 ratified; D2). No `config.yaml` edit - the default stays off. The Q1 fallback (an optional prompt variable) applies only if RS2 measures Verify items treated as given - the prompt surface is HIGH risk class (section 13) and needs owner approval.

## Risks / Trade-offs

- [Extra model call per gate correction] -> bounded and rare; extraction reuses the triage-style call; a failed extraction degrades to today's behavior (summary replacement) with a logged warning, not a crash.
- [Wire schema change breaks pre-change sessions] -> load shim tested against the Run-2 `idea_brief.json` shape (missing mark keys); the Q1 backward-compat test extends to the new fields.
- [New transition edge (INTERVIEW->REFINE) loosens the graph] -> additive and tested; the edge is honored only with a pending notice marker, otherwise dispatch rejects it.
- [Flagged tuning item expands scope] -> ratification-gated; droppable as a whole task group without touching the rest.
- [Notice i18n parity] -> en/es text tests land in the same task group.
- [Promoted-spec drift on the objection loop] -> recorded (decision 7) for an owner ruling; not silently specified away, not fixed out of scope.

## Migration Plan

No data migration. Default off -> existing sessions are unaffected. New IR fields: internal defaults plus the wire load shim; pre-change state and brief files load unchanged (tested). Additive graph edge. Rollback = revert the branch; no persisted state to migrate.

## Open Questions

Ratification gates - the owner rules before apply ("I will ratify before anything lands"). Each names the task boxes it blocks:

1. **Option A vs B (clip routing).** The delta commits to A (typed mark fields); B (clipped claim to the verify list) is proposed next to it. Rules on task 3.1 and the one-line delta revision if B is chosen.
2. **Mode-tuning item.** Include task group 5 plus the MODIFIED readiness requirement as drafted, or adjust. The mode-conditional path is the owner-accepted semantics; the notice shape is the owner's tuning wording.
3. **Objection-loop drift.** Separate change (recommended) or folded into this one.

## Workflow follow-up

See `tasks.md` - RS2 obligations, the R5 stepper label, the objection-loop change, the Q1 fallback, the web panel, and the section-14 Q3 item.

## Revision history

- 2026-12-18: initial draft (proposal only; owner ratification scheduled before apply).