# Proposal

## Why

When an idea is faint, the interview stalls: the user cannot answer detailed specification questions about something they have not thought through, so the register fills with gaps or inventions. The idea refiner (design source §1) is an optional brainstorm-before-the-interview step that turns a faint idea into a short, confirmed, typed IdeaBrief — challenged by fresh-context critics and handed to the interviewer — so the interview starts from confirmed ground. R2 shipped the IdeaBrief IR and R3 the critics engine, which is inert until something calls it. R4 wires the refiner into the workflow: the dialogue phase, the handoff to the interviewer, and the config that keeps it off by default.

## What Changes

- Add an optional `Phase.REFINE` between intake and interview (transitions plus step handler). The refiner runs only when `refiner.mode` is on; the default is off, so existing behaviour is unchanged.
- Add triage: one model call extracts claims from the first message into the IdeaBrief, and a deterministic readiness check decides skip-to-interview versus dialogue.
- Add the dialogue question policy: code chooses the target field by a fixed priority and the model phrases one open question in the session language; a question cap and an always-available skip bound the loop.
- Add the hypothesis gate (the user confirms the 2–3 sentence hypothesis before critics run), the objection loop (surface the top objections, the user responds, the brief updates), and brief confirmation.
- Call the R3 critics engine from the refiner phase and hand the confirmed brief to the interviewer as a Given / Verify / Agenda-seeds block (Decisions-already-made is dropped for R4 — nothing populates `brief.alternatives`), persisted as `idea_brief.json` and `idea_brief.md`.
- Add `RefinerConfig` (mode, max_questions, lenses); config fields are added only by the change that reads them.
- Leave the existing per-answer triage prompt and the interview's elicitation requirements untouched.

## Capabilities

### New Capabilities
- `idea-refiner-dialogue`: the optional refiner dialogue phase — triage, readiness-gated question policy, hypothesis gate, objection loop, brief confirmation, handoff to the interviewer, the `Phase.REFINE` lifecycle, and `RefinerConfig` (default off).

### Modified Capabilities
- None. `idea-brief-ir` and `idea-refiner-critics` are consumed unchanged; `interview-elicitation`'s requirements do not change because the handoff reaches the interviewer through writable `SessionState` channels without editing any existing prompt file (`prompts/question.md.j2` is untouched).

## Impact

- Engine: `schemas.py` (a `Phase.REFINE` value, its transitions, the awaiting-user set, the `refine` `QuestionPurpose`, and a writable `SessionState` field for the in-progress brief), `workflow.py` (the refiner step handler and the handoff), `config.py` (a `RefinerConfig` section).
- New refiner orchestration module (triage, question policy, gate, objection loop, handoff) plus `prompt_context.py` contracts and two new prompt templates, `refiner_triage.md.j2` and `refiner_dialogue.md.j2`.
- Reuses `idea_brief.py` (IdeaBrief, readiness, ledger mapping — R2) and `idea_refiner_critics.py` (`run_critics` — R3) unchanged.
- Config: a `refiner` section is added to the config model with defaults; `config.yaml` itself is not edited (owner decision D4), so the refiner stays off by default and evaluation legs enable it through leg-local config.
- Tests: new refiner-dialogue tests; the Spanish format-branching allowlist is extended for the two new templates.
- Deferred: the web refinement panel (design source §9) is not in this change — the engine-driven end-to-end leg does not need it; it is recorded as a follow-up.