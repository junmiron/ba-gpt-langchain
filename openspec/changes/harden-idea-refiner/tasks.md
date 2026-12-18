# Tasks

Ratification note: this change lands only after owner ratification (design.md Open Questions 1-3). Committed boxes stay unchecked until apply starts; ratification-gated boxes name their blocker.

## 1. Regression tests and guard guarantees (Q3, Q4)

- [ ] 1.1 Test that the shipped `config.yaml` keeps the refiner default at `"off"` and a session under it never enters REFINE: load the shipped config, assert the mode default is `"off"`, run intake, assert the session never enters REFINE with zero refiner gateway calls. Verify: the new test passes; `test_mode_off_sends_intake_straight_to_the_interview` stays green. (The scenarios "Claims carry provenance from the first message" and "A required gap opens the dialogue" keep their R4 coverage - no new test.)
- [ ] 1.2 Extend `test_mode_off_end_to_end_keeps_the_pre_refiner_graph` into a ledger-identity regression: a scripted baseline ledger compared row by row (id, kind, body, provenance). Verify: the extended test passes and fails if any baseline row is missing, extra, or changed.
- [ ] 1.3 Exempt open-question drafts from the `has_similar` dedupe guard in `_refine_handoff`: an OPEN- draft mints even when its body resembles an existing ledger row. Verify: new test - an OPEN- draft resembling an existing row still mints (scenario "An open-question draft is never deduped away").
- [ ] 1.4 Test that handoff minting never mutates existing rows: pre-existing rows keep their id, kind, body, and provenance. Verify: new test passes (scenario "Minting never mutates existing rows").

## 2. Clip marks (Q5, option A)

- [ ] 2.1 Rework `bound_text` into a clip helper returning the bounded text plus a mark (`text_clipped`, `original_len`); update all 7 call sites; the cap stays 400. Verify: refiner test shards pass; a test asserts clipped text is within the cap and the mark records `original_len > cap`.
- [ ] 2.2 Typed fields: `Claim.text_clipped` / `Claim.original_len` plus `IdeaBrief.hypothesis_clipped` / `hypothesis_original_len`; invariant clipped implies `original_len > cap`. Verify: unit tests pass (scenarios "A clipped claim carries its mark" / "A clipped hypothesis carries its mark").
- [ ] 2.3 Wire models + converters: the mark fields ride the strict schema (every property required, no additional properties); backward-compatible load shim for pre-change dicts. Verify: round-trip test (mark survives identically) and old-brief load test (flag false, no original length) pass.
- [ ] 2.4 `clipped_count` metric: derived at persist time (claims + hypothesis + title), written beside the brief in `idea_brief.json` and the rendered document. Verify: persist test asserts the count including a clipped title (scenario "The clip count is recorded").
- [ ] 2.5 The rendered/markdown brief shows clip marks visibly. Verify: render test asserts the mark appears beside clipped text, outside the bounded text.

## 3. Clipped claims to the verify list (Q5 alternative B - ratification-gated)

- [ ] 3.1 [Blocked: owner ruling on design.md Open Question 1 - A vs B vs A+B] Route clipped confirmed claims to the verify subjects instead of minting confirmed ledger rows; if B is chosen, revise the `idea-brief-ir` delta with the one-line routing obligation. Verify: handoff test - a clipped claim produces no confirmed row and appears as a verify subject.

## 4. Hypothesis guard (binding trailing decision)

- [ ] 4.1 Test that confirming at the gate changes no claim's status and inferred claims stay inferred. Verify: new test passes (scenario "Confirming changes no claim status").
- [ ] 4.2 Route gate corrections through the normal extraction path: the correction text is extracted into claims with the gate turn stamped as their source; an addressed inferred claim is grounded by that turn; unaddressed inferred claims stay untouched. Verify: new tests - the gate turn appears in the extracted claims' source turns; an unaddressed inferred claim keeps its status (scenarios "A gate correction is extracted with its turn as source" / "An addressed inferred claim is grounded by the user's turn").
- [ ] 4.3 Wire `changed_materially` as the gate's re-proposal trigger; capture `hypothesis_baseline` at triage and after each proposal. Verify: new tests - an unchanged dialogue presents the triage draft without a second proposal call; a materially changed dialogue re-proposes (both scenarios of the re-proposal requirement).

## 5. Mode tuning: auto ready-brief notice (flagged - ratification-gated)

- [ ] 5.1 [Blocked: owner ruling on design.md Open Question 2 - include/adjust the tuning] Emit the non-blocking readiness notice under auto + ready (i18n en/es); stamp `readiness_notice_turn`; proceed to interview with the handoff (brief travels: persist + mint + verify/agenda seeds); no blocking question. Verify: new test - notice shown, phase INTERVIEW, zero blocking questions, brief travels (scenario "The notice never waits for an answer").
- [ ] 5.2 [Blocked: same as 5.1] Refine-anyway capture plus the additive INTERVIEW->REFINE transition edge; re-entry goes to the dialogue without re-notice. Verify: new test - invoking the control re-enters REFINE keeping confirmed ground (scenario "Invoking refine-anyway re-enters the refiner").
- [ ] 5.3 [Blocked: same as 5.1] Always mode: suppress the notice, dialogue runs even for a ready brief. Verify: new test - always + ready produces no notice and the dialogue runs (scenario "Always mode shows no notice").

## 6. Integration gates

- [ ] 6.1 Statics: ruff, `ruff format --check`, `mypy src`. Verify: clean exit codes.
- [ ] 6.2 Full offline suite once (refiner shards first). Verify: exit code 0; counts recorded in the sign-off report.
- [ ] 6.3 `openspec validate --all --strict` plus `python scripts/check_workspace.py`. Verify: both green.

## Workflow follow-up

- RS2 obligations (owner): measure that Verify items are asked as questions on the interviewer's actual questions (Q1 condition - the fallback optional prompt variable only if they are treated as given; prompt surface is HIGH risk class, owner approval per section 13); measure the >=90% skip rate under `auto` (the shipping mode); `always` is for engagement testing only; the clip rate informs the bounded re-extraction decision (Q5); RS2 idea hygiene - avoid the E2E BRIEFS pool (BRIEFS[0] already ran live) or mark it seen; RS1's six ideas are seen.
- R5/pilot checklist (owner Q2): a minimal REFINE stepper label with en/es parity - a hard precondition for any real-person pilot.
- Objection-surfacing loop drift (design.md decision 7): a separate change after the owner rules.
- Web refinement panel (R4 Decision 10): follow-up change on top of this state machine.
- Section-14 Q3: the brief-in-final-spec item - a later change.
- Archive after EGM review + owner sign-off; no live E2E run is scheduled (section 13 budgets consumed).