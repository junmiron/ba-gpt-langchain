# Tasks

## 1. Config and phase schema

- [ ] 1.1 Add `RefinerConfig` (`mode: str = "off"`, `max_questions: int = 8`, `lenses` validated against the IR `Lens` set) to `config.py` and wire it into `AppConfig` as `refiner: RefinerConfig = Field(default_factory=RefinerConfig)`; add a `BA_REFINER_MODE` entry to `_ENV_MAP`. Verify: a config unit test asserts the defaults (mode `off`, cap 8, lenses = the IR default set) and that `git diff --stat config.yaml` is empty (D4 — the repo config is untouched).
- [ ] 1.2 Add `Phase.REFINE` to the enum, extend `ALLOWED_TRANSITIONS` with `INTAKE → REFINE` and `REFINE → INTERVIEW`, and add `Phase.REFINE` to `AWAITING_USER_PHASES`. Verify: a schema test asserts the new edges exist and the default `INTAKE → INTERVIEW` edge still validates.

## 2. Prompts and contracts

- [ ] 2.1 Add `prompts/refiner_triage.md.j2` (extract claims + draft hypothesis from the first message) and `prompts/refiner_dialogue.md.j2` (phrase one open question for a code-chosen field; (re)propose the hypothesis), following the `refiner_critics.md.j2` shape (role + rules, `{% if language == 'es' %}` branch, `---USER---` + data); add their rows to `prompts/README.md`. Verify: both templates render for `en` and `es`, and `undeclared_variables` (prompt_context drift guard) returns an empty set for each.
- [ ] 2.2 Add `RefinerTriageContext` and `RefinerDialogueContext` (extending `_LanguageContract`) to `prompt_context.py`, register both in `PROMPT_CONTRACTS`, and extend the Spanish `FORMAT_BRANCHING` allowlist in `tests/test_spanish_support.py`. Verify: the parity/contract tests pass (every shipped template has a contract; no undeclared variables) and `prompts/triage.md.j2` / `TriageContext` are unchanged.

## 3. Refiner orchestration module (`idea_refiner.py`)

- [ ] 3.1 Implement triage: one model call extracts claims from the first message (each `confirmed` with its source turn, `inferred`, or `unknown`) plus a draft hypothesis, via `refiner_triage`. Verify: a test asserts provenance tagging on extracted claims (spec R2 "Claims carry provenance") and that the existing per-answer triage is untouched.
- [ ] 3.2 Implement the readiness gate and question policy: code picks the next field by the §6 priority restricted to `readiness()` gaps; the model phrases exactly one open question via `refiner_dialogue`; the loop is bounded by `max_questions` and an always-available skip. Verify: tests assert the target field is code-chosen (R3 "chosen by code, not the model"), the cap ends the dialogue (R3 "question cap"), and skip keeps confirmed claims (R3 "Skip is always available" + R1 "Skipping keeps confirmed ground"); a ready brief offers to skip while still travelling (R2 "A ready brief can skip").
- [ ] 3.3 Implement the hypothesis gate: present the 2–3 sentence hypothesis, accept confirm/correct, stamp `hypothesis_confirmed_turn`; critics run only after confirmation. Verify: tests assert the gate precedes the critics (R4 "gate precedes the critics") and a correction is applied before the critics (R4 "A correction is applied").
- [ ] 3.4 Implement the objection loop: call R3's `run_critics` (default lenses, sequential per D3), surface `RefinerCriticsResult.surfaced` for the user to respond to, update the brief on each response, and keep unresolved objections + `remainder` as open questions. Verify: tests assert the top objections are surfaced (R5 "Top objections are surfaced") and unresolved objections remain as open questions (R5 "Unresolved objections remain").
- [ ] 3.5 Implement the handoff: persist `idea_brief.json` + `idea_brief.md` beside the session outputs; build the interviewer block (Given / Verify / Agenda seeds / Decisions); mint ledger rows via `map_brief_to_rows`. Verify: tests assert the handoff block shape (R6 "The interviewer receives the handoff block") and that the brief is persisted beside the session (R6 "The brief is persisted").

## 4. Workflow wiring

- [ ] 4.1 Add the `_step_refine` handler to `workflow.py`, register `Phase.REFINE` in the `advance()` map, and gate the INTAKE transition on the refiner mode (mode off → `INTERVIEW` exactly as today; mode on → `REFINE`). Verify: a workflow test asserts the mode-off phase graph is identical to pre-R4 and mode-on enters `REFINE` (R1 "Refiner disabled by default" + the mode-on counterpart).
- [ ] 4.2 Reach the interview through the existing `SessionState` context (no `interview-elicitation` change) and gate `_step_plan`'s brief-seeding when the refiner mode is on so the handoff is the single ledger-seeding source (design Decision 8). Verify: a test asserts no duplicate FACT/ASSUMPTION rows when the mode is on, and that mode-off seeding is unchanged.
- [ ] 4.3 Implement resume semantics: a session that already passed through `REFINE` does not restart the refiner. Verify: a test asserts a resumed session skips the refiner (R1 "A resumed session does not restart").

## 5. Integration and regression

- [ ] 5.1 Run the full offline suite and the statics. Verify: `pytest -q` passes, `ruff check src tests scripts` + `ruff format --check src tests scripts` + `mypy src` are clean.
- [ ] 5.2 Confirm the default-off regression end to end. Verify: an offline probe or integration test shows a mode-off session produces the same phases and ledger rows as the pre-R4 graph.

## Workflow follow-up

- Archive the change after the EGM design review is resolved and implementation sign-off (Tier 2 green after the last edit) is reported to the owner.
- The web refinement panel (design §9, Decision 10 / OQ-1) is a follow-up change on top of this refiner state machine.
- RS2 variant evaluation and the default-mode flip are later phases (design §11, §13).
- The live E2E leg that exercises the wired refiner (`refiner.mode` enabled via leg-local config) runs after this change archives, per the owner's instruction.