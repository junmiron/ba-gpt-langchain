# Design

## Context

See `proposal.md` — Why, for motivation. This is the design record for R4 (`add-idea-refiner-dialogue`), the change that wires the idea refiner into the workflow.

**Source of record.** The published design is `.scratch/changes/_pending/idea-refiner_design_source_2026-12-12.md` (restored verbatim; the load-bearing sections are inlined below — §4 Flow, §6 Triage and dialogue, §8 Handoff, §9 Interface and config). The owner's G0 decisions D1–D5 are inlined verbatim in `.scratch/changes/_pending/idea-refiner_R0_notes.md`. Those `.scratch` files are gitignored working copies, so **the authoritative text is the inlined excerpts in this document, not the pointers.** Predecessor records: `openspec/changes/archive/2026-12-16-add-idea-brief-ir/design.md` (R2, IdeaBrief IR) and `openspec/changes/archive/2026-12-18-add-idea-refiner-critics/design.md` (R3, critics engine). There is no EGM `design_draft.md` for this change — it went straight to OpenSpec from the published design.

**Current state (grounded in the tree at `05e977b`).**
- R2 shipped the IdeaBrief IR (`src/ba_agent/idea_brief.py`): `IdeaBrief`, `Claim` (`confirmed`/`inferred`/`unknown` + `source_turns`), `Objection`, `Alternative`, `FieldName`, `Lens`, the deterministic `readiness()` (`idea_brief.py:210`), `lint_idea_brief`, `map_brief_to_rows` (`idea_brief.py:285`, via `FIELD_TO_KIND` at :275), and the wire converters.
- R3 shipped the critics engine (`src/ba_agent/idea_refiner_critics.py`): `run_critics(brief, gateway, *, lenses=DEFAULT_LENSES, surface_top_n=…, regeneration_retry_cap=…) -> RefinerCriticsResult` (`:371`), which partitions accepted objections into `surfaced`/`remainder` and is **inert until a caller wires it**. It brought `prompts/refiner_critics.md.j2`, `RefinerCriticsContext`, and `PROMPT_CONTRACTS["refiner_critics"]`.
- Workflow engine (`src/ba_agent/workflow.py`): the `Phase` enum, `ALLOWED_TRANSITIONS`, `AWAITING_USER_PHASES` and `AwaitKind` live in `schemas.py:461-515`; `advance()` dispatches through a phase→handler map (`workflow.py:269-280`); `_step_plan` (INTAKE) ends with `self._goto(state, Phase.INTERVIEW)` (`:977`); `_step_interview` (`:995`) shows the ask-question pattern; `_goto` consults `ALLOWED_TRANSITIONS` on every move (`:235-249`); `_human_model` + `_simulate_stakeholder_answer` (`:618-636`) are what drive the E2E simulated stakeholder.
- `SessionState.seed` (`schemas.py:1854-1868`) is the brief-or-transcript digest that the roles read — the handoff target. `mint_id` (`schemas.py:1888`) is the single owner of ledger ids; `map_brief_to_rows` returns id-less drafts that booking stamps.
- Config (`src/ba_agent/config.py`): `AppConfig` wires each section with `Field(default_factory=…)` (`:394-412`); `_ENV_MAP` (`:466`) is the environment-override hook.
- Prompt contracts (`src/ba_agent/prompt_context.py`): `_LanguageContract` (`:34`), the `PROMPT_CONTRACTS` name→contract dict (`:277-299`), and the `undeclared_variables` drift guard (`:328-333`). `"triage": TriageContext` already exists — that is the **per-answer interview triage**, which D2 leaves untouched.

**Binding owner decisions (these win wherever the design source or its §13 suggestion conflicts).**
- **D2:** add `Phase.REFINE` (optional, between INTAKE and INTERVIEW) plus `prompts/refiner_triage.md.j2`; "Leave the existing triage untouched."
- **D3:** critics run sequentially (R3 already implements this; R4 calls the engine as-is and does not parallelise).
- **D4:** "Do not touch config.yaml. Use leg-local configs and env overrides." → `RefinerConfig` is a code-side config model with defaults; the repository `config.yaml` is **not** edited; the refiner stays off by default and evaluation legs enable it through a leg-local config copy.
- The refiner ships **off by default** (design §13, §14 Q5).

### Inlined design-source excerpts (authoritative text)

**§4 Flow.**
```
user idea
   ▼
[Triage] ── extract IdeaBrief (claims + status) ── readiness check (code)
   │ ready enough ──────────────────────────────────────────────┐
   │ faint                                                      │
   ▼                                                            │
[Dialogue] ask one question about the highest-priority gap      │
   │  user answers → claims updated (confirmed, with turn ids)  │
   │  repeat until gaps closed, cap reached, or user skips      │
   ▼                                                            │
[Hypothesis gate] 2-3 sentences, user confirms or corrects      │
   ▼                                                            │
[Critics] 4-5 lenses, brief only → typed objections             │
   ▼                                                            │
[Objection loop] top 2-3 shown; user responds; brief updated    │
   ▼                                                            │
[Confirm brief] user approves the document                      │
   ▼                                                            ▼
[Handoff] confirmed / assumptions / open questions ──► Interview phase
```
"The refiner is an optional phase before the interview. Skipping at any point keeps what was already confirmed." (Note: the design source draws the critics as "parallel"; owner **D3 overrides — they are sequential**, already implemented in R3.)

**§6 Triage and dialogue.**
- "**Triage.** One model call extracts claims from the first message into the IdeaBrief (all `confirmed` with turn 1, or `inferred`/`unknown` where the user said nothing). `readiness()` then decides: ready means skip to the interview, and the brief still travels with the session. The user sees 'Your idea already covers the basics' with an option to refine anyway."
- "**Choosing the next question.** Code picks the target field by fixed priority: problem, actors, current_process, desired_outcome, scope_in, success_measures, constraints, scope_out. The model only phrases one open question for that field, in the session language, given the brief so far."
- "**Limits.** Maximum questions (default 8). 'Skip' and 'good enough, continue' always available. Resumed sessions do not restart the refiner."

**§8 Handoff to the interviewer.**
- "The brief is stored as `idea_brief.json` (source) and `idea_brief.md` (rendered) next to the session outputs, and the interviewer receives a structured block: **Given (do not re-ask):** confirmed claims. **Verify:** inferred claims and assumptions, phrased as questions. **Agenda seeds:** unknown required fields and unresolved objections, highest severity first. **Decisions already made:** user-rejected alternatives with reasons."
- Mapping (confirmed against R0): "constraints to CONSTRAINT-, assumptions and inferred claims to ASSUMPTION- (flagged unverified), risks to RISK-, unknowns to OPEN-, rejected alternatives to DECISION-, confirmed problem/actors/current process to FACT-. Requirements (FR-, NFR-, KPI-) are not minted by the refiner."

**§9 Interface and config.**
- "A new optional phase before the interview in the workflow. Skipping keeps the current behaviour."
- "Language follows the session. Questions, the brief and the banned-word lint must work per language."
- "Configuration (config-only; fields added only by the change that reads them):"
```yaml
refiner:
  mode: off              # off | auto | always
  max_questions: 8
  lenses: [need, value, scope, constraints, adoption]
```

## Goals / Non-Goals

**Goals:**
- Wire the refiner into the workflow so a live E2E leg can exercise it end to end: triage → readiness gate → dialogue → hypothesis gate → critics → objection loop → brief confirmation → handoff → interview.
- Hand the confirmed brief to the interviewer as a structured block so the interview starts from confirmed ground and does not re-ask settled points.
- Keep the refiner off by default so existing behaviour is byte-for-byte unchanged; evaluation legs enable it through leg-local config.

**Non-Goals:**
- The web refinement panel (design §9) — **deferred**, see Decision 10. The engine-driven E2E leg does not need it.
- Replacing the interview or generating requirements (FR-/NFR-/KPI-) — the interviewer still mints those (design §2).
- RS2 threshold evaluation, the "give me examples" help (design §6 / §11 variant C), or flipping the default mode to `auto` — later phases.
- Changing the `idea-brief-ir` or `idea-refiner-critics` requirements, the existing per-answer triage prompt (`prompts/triage.md.j2`), or `config.yaml` itself.

## Decisions

### 1. `Phase.REFINE` placement, transitions, and handler
Add `Phase.REFINE` to the enum (`schemas.py:461`), extend `ALLOWED_TRANSITIONS` with `INTAKE → {…, REFINE}` and `REFINE → {INTERVIEW}`, and add `Phase.REFINE` to `AWAITING_USER_PHASES` (the dialogue awaits an answer, `AwaitKind.ANSWER`). Register `Phase.REFINE: self._step_refine` in the `advance()` handler map (`workflow.py:269-280`). The mode gate sits at the end of `_step_plan`: instead of unconditionally `self._goto(state, Phase.INTERVIEW)` (`:977`), it goes to `REFINE` when the refiner mode is on and `INTERVIEW` otherwise, so the default path is untouched. `_step_refine` runs triage, then the readiness gate, then (when refining) the dialogue → hypothesis gate → critics → objection loop → confirmation → handoff, and finally `_goto(INTERVIEW)`.
*Alternatives considered:* (a) a wrapper step around `_step_plan` — rejected, it would double the INTAKE entry points; (b) running triage inside `_step_plan` — rejected, it entangles planning with refinement and muddies the "leave the existing triage untouched" boundary. *Risk:* the INTAKE→REFINE edge only fires when the mode is on, so the default graph is unchanged (a new edge is additive).

### 2. Refiner mode semantics (`off` / `auto` / `always`)
The design source lists `mode: off | auto | always` without defining `auto` vs `always`. **Decision (agent-under-delegation, dated 2026-12-18, overturnable):** `off` = the refiner never runs (default); `auto` = triage/readiness decides (a ready brief offers to skip, a faint one refines); `always` = the refiner engages even for a ready brief. This matches §6 ("ready means skip… option to refine anyway") for `auto` and gives `always` a distinct meaning for evaluation. *Flag:* recorded in Open Questions OQ-2 for owner ratification; the E2E leg will use `always` (or `auto` with faint ideas) so the refiner definitely runs.

### 3. A dedicated orchestration module, not inline in `workflow.py`
The refiner flow (triage, question policy, gate, objection loop, handoff) lives in a new module `src/ba_agent/idea_refiner.py`, mirroring how R3 isolated `idea_refiner_critics.py`. `workflow.py` gains only the thin `_step_refine` handler that drives the module's state machine and the mode-gated transition. *Rationale:* keeps the workflow engine readable and the refiner testable in isolation (the module is pure orchestration over the IR + gateway + critics). *Alternative:* inline in `workflow.py` — rejected, `_step_interview` is already long and the refiner has its own turn loop.

### 4. Two new prompt templates and their contracts
Add `prompts/refiner_triage.md.j2` (triage: extract claims + a draft hypothesis from the first message) and `prompts/refiner_dialogue.md.j2` (phrase one open question for a code-chosen field; also used to (re)propose the hypothesis when the brief changes materially). Both follow the `refiner_critics.md.j2` pattern (role + rules, `{% if language == 'es' %}` branch, `---USER---` + data) and get contracts `RefinerTriageContext` / `RefinerDialogueContext` extending `_LanguageContract`, registered in `PROMPT_CONTRACTS`. The existing `prompts/triage.md.j2` and `TriageContext` are **not** touched (D2). The new-template drift guard (`undeclared_variables`) and the Spanish `FORMAT_BRANCHING` allowlist (`tests/test_spanish_support.py`) are extended for both.
*Alternative:* one multi-purpose template — rejected, triage and question-phrasing have different jobs and contracts; splitting keeps each `--strict`/drift-clean.

### 5. Question policy: code chooses the field, the model phrases it
The refiner picks the next field by the §6 fixed priority — problem, actors, current_process, desired_outcome, scope_in, success_measures, constraints, scope_out — restricted to fields with a gap (per `readiness()`), and asks the model for exactly one open question for that field in the session language. The loop is bounded by `max_questions` (default 8) and a skip that is always available. This makes the dialogue testable (the target field is deterministic) and stops the model drifting into its own agenda. The priority order and the "which field has a gap" logic are code-owned; the brief text is data and cannot change them (design §10).

### 6. Hypothesis gate and hypothesis source
Triage extracts a draft hypothesis with the claims. When the dialogue ends (or is skipped) and the brief changed materially, `refiner_dialogue.md.j2` (re)proposes the 2–3 sentence hypothesis. The gate presents it; the user confirms or corrects; the confirming turn is stamped on `IdeaBrief.hypothesis_confirmed_turn` (the field already exists in the IR). Critics run only after confirmation (R6). *Flag:* OQ-3 records the regeneration trigger for ratification.

### 7. Objection loop presents the surfaced objections; the remainder stays
After confirmation, `_step_refine` calls R3's `run_critics` and presents `RefinerCriticsResult.surfaced` (the top-ranked objections) for the user to respond to; each response updates the brief. Objections the user does not resolve remain in the brief as open questions (they become interview agenda seeds via the handoff). `remainder` is not discarded — it feeds the agenda seeds. This is the "presentation of the remainder is left to R4" contract R3's design recorded.

### 8. Handoff: a structured block plus a single ledger-seeding source
On confirmation the refiner (a) persists `idea_brief.json` + `idea_brief.md` beside the session outputs, (b) builds the interviewer block — Given (confirmed claims) / Verify (inferred + assumptions) / Agenda seeds (unknown required fields + unresolved objections, highest severity first) / Decisions (rejected alternatives) — and reaches the interview through the existing `SessionState` context (the seed/known-facts mechanism `_step_interview` already reads), **not** by changing `interview-elicitation`, and (c) mints ledger rows from the brief with R2's `map_brief_to_rows`.
**Double-minting resolution (decision, agent-under-delegation, dated 2026-12-18, overturnable):** `_step_plan` already seeds ledger rows from the brief (`known_facts`→fact, `assumptions`→assumption, `source_channel="brief"`, `workflow.py:~900-939`). To keep a single seeding source, when the refiner mode is on the refiner handoff owns ledger seeding from the confirmed brief and `_step_plan`'s brief-seeding is gated off for that session; when the mode is off, `_step_plan` seeds exactly as today. *Rationale:* avoids duplicate FACT/ASSUMPTION rows from two extractions of the same brief. *Alternative considered:* let both seed and dedupe by body similarity — rejected, fuzzy dedupe is brittle and hides the duplication. *Flag:* OQ-4 for ratification; the E2E leg's ledger census is the check that no duplicate rows appear.

### 9. `RefinerConfig` — code-side, default off, env-overridable
Add `class RefinerConfig(BaseModel)` to `config.py` with `mode: str = "off"`, `max_questions: int = 8`, `lenses: list[str] = ["need","value","scope","constraints","adoption"]` (validated against the IR `Lens` set), wired into `AppConfig` as `refiner: RefinerConfig = Field(default_factory=RefinerConfig)` ("fields added only by the change that reads them", §9). `config.yaml` is **not** edited (D4): the section is absent from the file, so `AppConfig` uses the defaults (mode off). An `_ENV_MAP` entry (e.g. `BA_REFINER_MODE`) gives legs an env override; the E2E leg uses a leg-local config copy + env override, never the repo config.

### 10. The web refinement panel is deferred (scope decision)
Design §13.3 lists "web panel" in the dialogue change, and §9 describes a refinement panel (current question, hypothesis gate, document panel, readiness indicator, always-visible Skip). **Decision (agent-under-delegation, dated 2026-12-18, overturnable): defer it to a follow-up change.** Rationale: (1) the owner's R4 framing (and this change's proposal) scope R4 to the workflow/engine wiring; (2) the E2E "real leg" drives the workflow engine through the simulated stakeholder and never touches the web UI; (3) a refinement panel is substantial front-end work that would more than double this change's diff and risk the autonomous cycle. *Price of the deferral (recorded, per the authoring rule):* a follow-up change would add the panel and would have to relax nothing in this spec (the spec is engine-side); the deferred feature depends only on the refiner state machine this change exposes. *Flag:* OQ-1 for owner ratification.

### 11. Dialogue loop mechanics and turn ids
The refiner awaits user input through the engine's existing awaiting-user mechanism (`AWAITING_USER_PHASES` + `AwaitKind.ANSWER`), so the E2E simulated stakeholder (`_human_model` / `_simulate_stakeholder_answer`) answers refiner questions exactly as it answers interview questions. Each user answer updates claims with `status="confirmed"` and the answering turn id (the IR's `source_turns`); a confirmed claim always carries its source turn. Resumed sessions do not restart the refiner (spec req 1).

## Risks / Trade-offs

- **[Shared-model blind spot]** The simulated stakeholder, the triage/dialogue model, and the critics all run on the same local model, so an E2E result is optimistic. → Mitigation: state the limitation in the run report (design §11 caveat); the leg's named question is about wiring/behaviour, not about measuring refiner value.
- **[Double-minting the ledger]** Two extractions of the same brief could duplicate rows. → Mitigation: Decision 8's single-seeding-source gate; verified by the leg's ledger census.
- **[Coupling `_step_plan` to the refiner mode]** Gating `_step_plan`'s seeding and transition on the mode adds a branch to INTAKE. → Mitigation: the branch is additive and default-off; a regression test asserts the mode-off path is byte-identical to today.
- **[Local-model latency]** Triage + per-question dialogue calls + (sequential) critics add model round-trips. → Mitigation: question cap (8), skip always available, sequential critics per D3; the leg's deadline cap bounds the run.
- **[Prompt injection / brief-as-data]** Brief and answer text must not change the question policy, lens set, or handoff shape. → Mitigation: policy is code-owned (Decision 5); templates treat the brief as data under `---USER---` (design §10); the R3 critics already enforce citation/dedup lint.
- **[Scope creep back into the web panel]** §13.3 names it, so it may be re-litigated. → Mitigation: Decision 10 records the deferral with its price and an overturn path.

## Migration Plan

Additive and default-off: no data migration, no rollback switch beyond `refiner.mode`. With the mode off (the shipped default) the workflow is exactly the pre-R4 graph. Rollback = set the mode off (or revert the branch); no stored state depends on the new phase.

## Open Questions

Answers to the design source's §14, recorded at propose time. The owner delegated these decisions ("autonomous mode"); each is an **agent decision under delegation** taking the design's stated default, dated 2026-12-18, and overturnable — not an owner ruling.

- **OQ-1 (web panel).** §13.3 lists the web panel in this change. **Decision: deferred** to a follow-up (Decision 10). Overturn path: a follow-up change adds the panel on top of the refiner state machine; nothing in this spec assumes its absence beyond the UI layer.
- **OQ-2 (mode semantics).** §9 lists `off|auto|always` without defining `auto` vs `always`. **Decision:** `auto` = triage/readiness decides; `always` = force refinement (Decision 2). Overturn path: rename or re-point the semantics in `RefinerConfig` validation.
- **OQ-3 (hypothesis regeneration trigger).** When exactly the dialogue-template re-proposes the hypothesis. **Decision:** re-propose when the brief changed materially after triage (Decision 6). Deferrable tuning; does not change the spec.
- **OQ-4 (handoff ledger seeding).** **Decision:** the refiner handoff is the single ledger-seeding source when the mode is on; `_step_plan` seeding is gated (Decision 8). Overturn path: revert to dual seeding + dedupe if the census shows the gate is unnecessary.
- **§14 Q3 (brief in the final spec).** Default "yes, confirmed claims only, in a short Background part." **Not built in R4** — R4 hands confirmed claims to the interviewer; rendering them into the final spec document is a final-spec concern for a later change. Recorded, not deferred silently.
- **§14 Q4 (examples help / variant C).** Default "decided by RS2." **Not built in R4** (RS2 is a later gate).
- **§14 Q6 (who reviews banned-word/lens prompts).** Default "a BA reviewer before the flip." Applies before any default flip (a later phase), not in R4.

## Workflow follow-up

- The web refinement panel (design §9) is a follow-up change; see Decision 10 and OQ-1.
- RS2 variant evaluation and the default-mode flip are later phases (design §11, §13).