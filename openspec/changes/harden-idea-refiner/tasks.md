# Tasks

Ratification note: this change lands only after owner ratification (design.md Open Questions 1-3). Committed boxes stay unchecked until apply starts; ratification-gated boxes name their blocker.

## 1. Regression tests and guard guarantees (Q3, Q4)

- [x] 1.1 Test that the shipped `config.yaml` keeps the refiner default at `"off"` and a session under it never enters REFINE: load the shipped config, assert the mode default is `"off"`, run intake, assert the session never enters REFINE with zero refiner gateway calls. Verify: the new test passes; `test_mode_off_sends_intake_straight_to_the_interview` stays green. (The scenarios "Claims carry provenance from the first message" and "A required gap opens the dialogue" keep their R4 coverage - no new test.)
- [x] 1.2 Extend `test_mode_off_end_to_end_keeps_the_pre_refiner_graph` into a ledger-identity regression: a scripted baseline ledger compared row by row (id, kind, body, provenance). Verify: the extended test passes and fails if any baseline row is missing, extra, or changed.
- [x] 1.3 Exempt open-question drafts from the `has_similar` dedupe guard in `_refine_handoff`: an OPEN- draft mints even when its body resembles an existing ledger row. Verify: new test - an OPEN- draft resembling an existing row still mints (scenario "An open-question draft is never deduped away").
- [x] 1.4 Test that handoff minting never mutates existing rows: pre-existing rows keep their id, kind, body, and provenance. Verify: new test passes (scenario "Minting never mutates existing rows").

## 2. Clip marks (Q5, option A)

- [x] 2.1 Rework `bound_text` into a clip helper returning the bounded text plus a mark (`text_clipped`, `original_len`); update all 7 call sites; the cap stays 400. Verify: refiner test shards pass; a test asserts clipped text is within the cap and the mark records `original_len > cap`.
- [x] 2.2 Typed fields: `Claim.text_clipped` / `Claim.original_len`, `IdeaBrief.hypothesis_clipped` / `hypothesis_original_len`, and `IdeaBrief.title_clipped` / `title_original_len` (uniform marks - the title's clip site is triage, `idea_refiner.py`:170); invariant clipped implies `original_len > cap`. Verify: unit tests pass (scenarios "A clipped claim carries its mark" / "A clipped hypothesis carries its mark" / "A clipped title carries its mark").
- [x] 2.3 Wire models + converters: the mark fields ride the strict schema (every property required, no additional properties); backward-compatible load shim for pre-change dicts (covers the mark fields, the readiness marker, and the hypothesis baseline). Verify: round-trip test (mark survives identically) and old-brief load test (flag false, no original length) pass.
- [x] 2.4 `clipped_count` metric: derived at persist time from the marks (claims + hypothesis + title), written as a metric line in the rendered document (`idea_brief.md`); `idea_brief.json` stays strictly wire (no counter key). Verify: persist test asserts the count including a clipped title (scenarios "A clipped title carries its mark" / "The clip count is recorded").
- [x] 2.5 The rendered/markdown brief shows clip marks visibly. Verify: render test asserts the mark appears beside clipped text, outside the bounded text.

## 3. Clipped claims to the verify list (Q5 alternative B - ratification-gated)

- [ ] 3.1 [Not selected: OQ1 ruled 2026-12-18 -> option A (typed marks); option B routing out of scope] Route clipped confirmed claims to the verify subjects instead of minting confirmed ledger rows; if B is chosen, revise the `idea-brief-ir` delta with the one-line routing obligation. Verify: handoff test - a clipped claim produces no confirmed row and appears as a verify subject.

## 4. Hypothesis guard (binding trailing decision)

- [x] 4.1 Test that confirming at the gate changes no claim's status and inferred claims stay inferred. Verify: new test passes (scenario "Confirming changes no claim status").
- [x] 4.2 Route gate corrections through the normal extraction path: the correction text is extracted into claims with the gate turn stamped as the source of the extracted confirmed claims; an addressed inferred claim is grounded by that turn (gate turn stamped onto its source turns as the addressing marker; the handoff's verify channel excludes inferred claims whose source turns include the gate turn - gate-grounded content is never re-probed); unaddressed inferred claims stay untouched. The extraction call runs in an async context (`_record_refiner_answer` is synchronous - move the call into `_step_refine`'s async path or restructure the branch). Verify: new tests - the gate turn appears in the extracted confirmed claims' source turns; an unaddressed inferred claim keeps its status; a gate-addressed inferred claim produces no verify subject (scenarios "A gate correction is extracted with its turn as source" / "An addressed inferred claim is grounded by the user's turn").
- [x] 4.3 Wire `changed_materially` as the gate's re-proposal trigger; capture `hypothesis_baseline` at triage and after each proposal (the baseline rides the wire beside the readiness marker, default None; a missing baseline = material change). Degenerate path: no hypothesis draft exists (degraded triage) = treated as a material change - the gate proposes fresh. Verify: new tests - an unchanged dialogue presents the triage draft without a second proposal call; a materially changed dialogue re-proposes; a missing draft proposes fresh (all three scenarios of the re-proposal requirement).

## 5. Mode tuning: auto ready-brief notice (flagged - ratification-gated)

- [ ] 5.1 [OQ2 ruled 2026-12-18 -> include as drafted] Emit the non-blocking readiness notice under auto + ready (i18n en/es via the workflow-text mechanism); stamp `readiness_notice_turn` (rides `IdeaBriefWire`, default None, load-shim discipline); proceed to interview with the handoff (brief travels: persist + mint + verify/agenda seeds); no blocking question; the notice path runs no gate and no critics. Verify: new test - notice shown, phase INTERVIEW, zero blocking questions, brief travels, no gate/critic calls (scenarios "The notice path skips the gate and the critics" + "The notice never waits for an answer"); en/es parity test for the notice text (the Risks section promises it).
- [ ] 5.2 [OQ2 ruled -> include as drafted] Refine-anyway capture (trigger phrases: en "refine anyway" / "let me refine", es "refinar de todos modos" / "quiero refinar" - text and regex land as a reviewed pair; design D5) plus the additive INTERVIEW->REFINE transition edge - caller-enforced: `_goto` applies illegal edges anyway (workflow.py:263-281), so the caller honors the edge only with a pending notice marker; re-entry goes to the dialogue without re-notice, runs the gate only if the hypothesis is unconfirmed, runs the critics only if they never ran, and reconciles second-pass verify/agenda seeds against the first pass's (no double-seeding). Verify: new test - invoking the control re-enters REFINE keeping confirmed ground (scenario "Invoking refine-anyway re-enters the refiner"); second-pass seed reconciliation test (no duplicate verify/agenda subjects); caller-enforcement test (the edge without a pending marker does not re-enter).
- [ ] 5.3 [OQ2 ruled -> include as drafted] Always mode: suppress the notice, dialogue runs even for a ready brief. Verify: new test - always + ready produces no notice and the dialogue runs (scenario "Always mode shows no notice").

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