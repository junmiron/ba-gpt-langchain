# Design

**Status — revised 2026-12-18** after the EGM design review (8 Major + ~14 Nit consolidated, 0 Blocker); the revision changed contract surface. See the **Revision history** section at the end.

## Context

See `proposal.md` — Why, for motivation. This is the design record for R4 (`add-idea-refiner-dialogue`), the change that wires the idea refiner into the workflow.

**Source of record.** The published design is `.scratch/changes/_pending/idea-refiner_design_source_2026-12-12.md` (restored verbatim; the load-bearing sections are inlined below — §4 Flow, §6 Triage and dialogue, §8 Handoff, §9 Interface and config). The owner's G0 decisions D1–D5 are inlined verbatim in `.scratch/changes/_pending/idea-refiner_R0_notes.md`. Those `.scratch` files are gitignored working copies, so **the authoritative text is the inlined excerpts in this document, not the pointers.** Predecessor records: `openspec/changes/archive/2026-12-16-add-idea-brief-ir/design.md` (R2, IdeaBrief IR) and `openspec/changes/archive/2026-12-18-add-idea-refiner-critics/design.md` (R3, critics engine). There is no EGM `design_draft.md` for this change — it went straight to OpenSpec from the published design.

**Glossary (first-use terms).** A **leg** is one live E2E test run driven by the simulated stakeholder, launched from a pinned worktree with its own leg-local config copy. The **ledger** is the session's register of typed rows (FACT-/CONSTRAINT-/RISK-/ASSUMPTION-/OPEN-/DECISION-/FR-/NFR-/KPI- ids) that the interview consumes as context; `mint_id` (`schemas.py:1888`) is its single id owner. **G0** is the owner's go/no-go decision gate that set D1–D5. **RS2** is the later refiner-variants/thresholds spike (design source §11). An **IR** is an intermediate representation (here the `IdeaBrief`). A brief is **faint** when `readiness()` says it is not yet ready to skip. **Booking** a row is stamping it with an id and appending it to the ledger. The **banned-word lint** is the check that prompts avoid banned words per language. `--strict` is the `openspec validate` strictness flag. "Autonomous mode" is the owner's instruction to proceed and record decisions for later ratification instead of waiting for answers.

**Current state (grounded in the tree at `05e977b`).**
- R2 shipped the IdeaBrief IR (`src/ba_agent/idea_brief.py`): `IdeaBrief`, `Claim` (`confirmed`/`inferred`/`unknown` + `source_turns`), `Objection`, `Alternative`, `FieldName`, `Lens`, the deterministic `readiness()` (`idea_brief.py:210`), `lint_idea_brief`, `map_brief_to_rows` (`idea_brief.py:285`, via `FIELD_TO_KIND` at :275), and the wire converters.
- R3 shipped the critics engine (`src/ba_agent/idea_refiner_critics.py`): `run_critics(brief, gateway, *, lenses=DEFAULT_LENSES, surface_top_n=…, regeneration_retry_cap=…, similarity_threshold=DEDUP_SIMILARITY_THRESHOLD) -> RefinerCriticsResult` (`:371`), which partitions accepted objections into `surfaced`/`remainder` and is **inert until a caller wires it**. It brought `prompts/refiner_critics.md.j2`, `RefinerCriticsContext`, and `PROMPT_CONTRACTS["refiner_critics"]`.
- Workflow engine (`src/ba_agent/workflow.py`): the `Phase` enum, `ALLOWED_TRANSITIONS`, `AWAITING_USER_PHASES` and `AwaitKind` live in `schemas.py:461-515`; `advance()` dispatches through a phase→handler map (`workflow.py:269-280`); `_step_plan` (INTAKE) ends with `self._goto(state, Phase.INTERVIEW)` (`:977`); `_step_interview` (`:995`) shows the ask-question pattern; `_goto` consults `ALLOWED_TRANSITIONS` on every move (`:235-249`); `_human_model` + `_simulate_stakeholder_answer` (`:618-636`) are what drive the E2E simulated stakeholder.
- `SessionState.seed` (`schemas.py:1854-1868`) is a **read-only `@property`** — the brief-or-transcript digest that the roles read; it is the handoff's starting context, not a writable target. `mint_id` (`schemas.py:1888`) is the single owner of ledger ids; `map_brief_to_rows` returns id-less drafts that booking stamps.
- Config (`src/ba_agent/config.py`): `AppConfig` wires each section with `Field(default_factory=…)` (`:394-412`); `_ENV_MAP` (`:466`) is the environment-override hook, applied via `setattr` **after** `model_validate` (`:554-573`) — pydantic does not re-validate an env override, so an env-overridable field needs a validating *caster* in `_ENV_MAP`, not just a field validator.
- Prompt contracts (`src/ba_agent/prompt_context.py`): `_LanguageContract` (`:34`), the `PROMPT_CONTRACTS` name→contract dict (`:277-299`), and the `undeclared_variables` drift guard (`:328-333`). `"triage": TriageContext` already exists — that is the **per-answer interview triage**, which D2 leaves untouched.

**Binding owner decisions (these win wherever the design source or its §13 suggestion conflicts).**
- **D1:** provenance = option (a). The brief IR owns confirmed/inferred/unknown. **Only confirmed claims mint ledger rows. Inferred claims NEVER become ledger rows — they appear only as "verify" questions for the interviewer. Unknown required fields become OPEN- rows.** Confirmed claims map to repo provenance via `proposed_by` on `Claim` (`said` = user's own words; `confirmed` = model-proposed then user-approved). `source_channel` is stamped in code.
- **D2:** add `Phase.REFINE` (optional, between INTAKE and INTERVIEW) plus `prompts/refiner_triage.md.j2`; "Leave the existing triage untouched."
- **D3:** critics run sequentially (R3 already implements this; R4 calls the engine as-is and does not parallelise).
- **D4:** "Do not touch config.yaml. Use leg-local configs and env overrides." → `RefinerConfig` is a code-side config model with defaults; the repository `config.yaml` is **not** edited; the refiner stays off by default and evaluation legs enable it through a leg-local config copy.
- **D5:** RS1-scoped (the headroom spike). Commit the decision rule + ideas + hidden ground truth before any run; deterministic matching; identical turn caps; and confirm the refiner cannot leak hidden ground truth into `state.plan.known_facts` during evaluation (leak check = 0). D5.4 is the known_facts leak invariant Decision 8 relies on.
- The refiner ships **off by default** (design §13, §14 Q5).

### Inlined design-source excerpts (authoritative text)

**§4 Flow (adapted from the design source — the D3 override and the labelled bypass target are the only intentional deviations).**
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
"The refiner is an optional phase before the interview. Skipping at any point keeps what was already confirmed." (Notes: the design source draws the critics as "parallel"; owner **D3 overrides — they are sequential**, already implemented in R3. The right-edge "ready enough" bypass skips the refiner and goes straight to the interview — the brief still travels with the session via `_step_plan` seeding.)

**§6 Triage and dialogue.**
- "**Triage.** One model call extracts claims from the first message into the IdeaBrief (all `confirmed` with turn 1, or `inferred`/`unknown` where the user said nothing). `readiness()` then decides: ready means skip to the interview, and the brief still travels with the session. The user sees 'Your idea already covers the basics' with an option to refine anyway."
- "**Choosing the next question.** Code picks the target field by fixed priority: problem, actors, current_process, desired_outcome, scope_in, success_measures, constraints, scope_out. The model only phrases one open question for that field, in the session language, given the brief so far."
- "**Limits.** Maximum questions (default 8). 'Skip' and 'good enough, continue' always available. Resumed sessions do not restart the refiner."

**§8 Handoff to the interviewer.**
- "The brief is stored as `idea_brief.json` (source) and `idea_brief.md` (rendered) next to the session outputs, and the interviewer receives a structured block: **Given (do not re-ask):** confirmed claims. **Verify:** inferred claims and assumptions, phrased as questions. **Agenda seeds:** unknown required fields and unresolved objections, highest severity first. **Decisions already made:** user-rejected alternatives with reasons."
- Mapping — the design source marks this "**Suggested** … (confirm in R0 against the real categories and who mints ids)"; it is reproduced here as published, then narrowed by owner D1 and the R2 ruling. Published suggestion: "constraints to CONSTRAINT-, assumptions and inferred claims to ASSUMPTION- (flagged unverified), risks to RISK-, unknowns to OPEN-, rejected alternatives to DECISION-, confirmed problem/actors/current process to FACT-. Requirements (FR-, NFR-, KPI-) are not minted by the refiner; success measures and desired outcomes become interview seeds." **Owner D1 + R2 override:** inferred claims never mint (they appear only as Verify questions); unknown required fields mint OPEN- rows; `Alternative`s travel as handoff text only — **no DECISION- rows are minted by the refiner in R4** (R2 archive `2026-12-16-add-idea-brief-ir/design.md`: "no rows from alternatives in this change").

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
- Hand the confirmed brief to the interviewer so the interview starts from confirmed ground and does not re-ask settled points.
- Keep the refiner off by default so a mode-off session produces the same phase graph traversal and ledger rows as pre-R4; evaluation legs enable it through leg-local config.

**Non-Goals:**
- The web refinement panel (design §9) — **deferred**, see Decision 10. The engine-driven E2E leg does not need it.
- Replacing the interview or generating requirements (FR-/NFR-/KPI-) — the interviewer still mints those (design §2: requirement rows are the interviewer's, not the refiner's).
- RS2 threshold evaluation, the "give me examples" help (design §6 / §11 variant C), or flipping the default mode to `auto` — later phases.
- Changing the `idea-brief-ir` or `idea-refiner-critics` requirements, the existing per-answer triage prompt (`prompts/triage.md.j2`), or `config.yaml` itself.

## Decisions

### 1. `Phase.REFINE` placement, transitions, and handler
Add `Phase.REFINE` to the enum (`schemas.py:461`), extend `ALLOWED_TRANSITIONS` with `INTAKE → {…, REFINE}` and `REFINE → {INTERVIEW}`, and add `Phase.REFINE` to `AWAITING_USER_PHASES` (the dialogue awaits an answer, `AwaitKind.ANSWER`; note `AWAITING_USER_PHASES` is documentation of the contract — the authoritative runtime signal is `SessionState.awaiting`, `schemas.py:478-481`). Register `Phase.REFINE: self._step_refine` in the `advance()` handler map (`workflow.py:269-280`). The mode gate sits at the end of `_step_plan`: instead of unconditionally `self._goto(state, Phase.INTERVIEW)` (`:977`), it goes to `REFINE` when the refiner mode is on **and the session is not in transcript mode**, and `INTERVIEW` otherwise, so the default path is untouched. `_step_refine` runs triage, then the readiness gate, then (when refining) the dialogue → hypothesis gate → critics → objection loop → confirmation → handoff, and finally `_goto(INTERVIEW)`.

**Transcript mode.** A transcript-mode session bypasses REFINE even when the mode is on: the refiner triages a fresh first-message idea, while a transcript is already-elicited material with no IdeaBrief to refine, and `_step_plan`'s transcript branch returns at `workflow.py:975` before the `:977` gate. Such a session keeps today's `_step_plan` seeding (no handoff occurs). This is a stated decision, not an oversight.

*Alternatives considered:* (a) a wrapper step around `_step_plan` — rejected, it would double the INTAKE entry points; (b) running triage inside `_step_plan` — rejected, it entangles planning with refinement and muddies the "leave the existing triage untouched" boundary. *Risk:* the INTAKE→REFINE edge only fires when the mode is on and the session is not a transcript, so the default graph traversal is unchanged (the new edge is additive).

### 2. Refiner mode semantics (`off` / `auto` / `always`)
The design source lists `mode: off | auto | always` without defining `auto` vs `always`. **Decision (agent-under-delegation, dated 2026-12-18, overturnable):** `off` = the refiner never runs (default); `auto` = triage/readiness decides (a ready brief offers to skip, a faint one refines); `always` = the refiner engages even for a ready brief — the readiness skip-offer is suppressed and the refiner runs its flow (the dialogue asks about any field with no confirmed claim; if there is none, it proceeds straight to the hypothesis gate), while a user-driven skip is still honored. This matches §6 ("ready means skip… option to refine anyway") for `auto` and gives `always` a distinct meaning for evaluation. *Flag:* recorded in Open Questions OQ-2 for owner ratification; the E2E leg will use `always` (or `auto` with faint ideas) so the refiner definitely runs.

### 3. A dedicated orchestration module, not inline in `workflow.py`
The refiner flow (triage, question policy, gate, objection loop, handoff) lives in a new module `src/ba_agent/idea_refiner.py`, mirroring how R3 isolated `idea_refiner_critics.py`. `workflow.py` gains only the thin `_step_refine` handler that drives the module's state machine and the mode-gated transition. *Rationale:* keeps the workflow engine readable and the refiner testable in isolation (the module is orchestration over the IR + gateway + critics). The one piece of durable state this feature introduces is the in-progress brief (Decision 8a / Decision 11), which lives on `SessionState`, not in the module. *Alternative:* inline in `workflow.py` — rejected, the refiner has its own turn loop and would clutter the engine (for scale, `_step_interview` is 61 lines, `workflow.py:995-1055`, in a ~2,957-line file).

### 4. Two new prompt templates and their contracts
Add `prompts/refiner_triage.md.j2` (triage: extract claims + a draft hypothesis from the first message) and `prompts/refiner_dialogue.md.j2` (phrase one open question for a code-chosen field; also used to (re)propose the hypothesis when the brief changes materially). Both follow the `refiner_critics.md.j2` pattern (role + rules, `{% if language == 'es' %}` branch, `---USER---` + data) and get contracts `RefinerTriageContext` / `RefinerDialogueContext` extending `_LanguageContract`, registered in `PROMPT_CONTRACTS`. The existing `prompts/triage.md.j2` and `TriageContext` are **not** touched (D2). The new-template drift guard (`undeclared_variables`) and the Spanish `FORMAT_BRANCHING` allowlist (`tests/test_spanish_support.py`) are extended for both.
*Alternative:* one multi-purpose template — rejected, triage and question-phrasing have different jobs and contracts; splitting keeps each template drift-clean under `openspec validate --strict`.

### 5. Question policy: code chooses the field, the model phrases it
The refiner picks the next field by the §6 fixed priority — problem, actors, current_process, desired_outcome, scope_in, success_measures, constraints, scope_out — restricted to fields that are **gaps**, where a field is a gap when the brief holds **no confirmed claim for it** (this is decoupled from `readiness()`, which only gates the skip decision; the readiness gap set is the four `REQUIRED_FIELDS` plus the compound `success_measures|constraints`, `idea_brief.py:206-223`, so a `readiness()`-restricted reading would make `current_process` and `scope_out` unreachable). Each field — including `success_measures` and `constraints`, which the priority lists separately — gets at most one open question. The model phrases exactly one open question for that field in the session language. The loop is bounded by `max_questions` (default 8) and a skip that is always available. **Skip** (and the equivalent "good enough, continue") ends the question loop early and proceeds to the hypothesis gate (Decision 6); it does not jump to the interview. This makes the dialogue testable (the target field is deterministic) and stops the model drifting into its own agenda. The priority order and the "which field is a gap" logic are code-owned; the brief text is data and cannot change them (design §10: the brief is data under `---USER---` and cannot alter the code-owned policy).

### 6. Hypothesis gate and hypothesis source
Triage extracts a draft hypothesis with the claims. When the dialogue ends (or is skipped) and the brief **changed materially**, `refiner_dialogue.md.j2` (re)proposes the 2–3 sentence hypothesis. "Changed materially" is a code predicate, not a judgement: **any claim's `status` changed since triage, or an objection was resolved, since the last hypothesis proposal.** The gate presents it; the user confirms or corrects; the confirming turn is stamped on `IdeaBrief.hypothesis_confirmed_turn` (the field already exists in the IR). Critics run only after confirmation (R3's contract left this to R4). *Flag:* OQ-3 records the regeneration trigger for ratification.

### 7. Objection loop presents the surfaced objections; the remainder stays
After confirmation, `_step_refine` calls R3's `run_critics` and presents `RefinerCriticsResult.surfaced` for the user to respond to; each response updates the brief. **The objection loop is one round:** surfaced objections are shown once, the user's responses update claims, and critics are **not** re-run (re-running would need a separate budget and is out of R4 scope). Objection responses do **not** count against `max_questions` (that cap bounds the *question* loop, not objection handling). Objections the user does not resolve **remain as unresolved `Objection` records and become interview agenda seeds via the handoff** (the IR stores `Objection` records, `idea_brief.py:55-61, 70-77` — there is no separate "open questions" field). `remainder` is not discarded — it feeds the agenda seeds. This is the "presentation of the remainder is left to R4" contract R3's design recorded.

### 8. Handoff: a structured block plus a single ledger-seeding source
On confirmation the refiner (a) persists `idea_brief.json` + `idea_brief.md` beside the session outputs, (b) builds the interviewer block — Given (confirmed claims) / Verify (inferred + assumptions) / Agenda seeds (unknown required fields + unresolved objections, highest severity first) — and reaches the interview **through writable `SessionState` channels, without editing any existing prompt file** (`question.md.j2` is untouched; `interview-elicitation` requirements are unchanged), and (c) mints ledger rows from the confirmed brief with R2's `map_brief_to_rows`.

**Handoff carrier (resolve decision, dated 2026-12-18, overturnable).** The four block sections map to channels as follows:
- **Given (confirmed claims):** minted to FACT/CONSTRAINT/RISK/ASSUMPTION ledger rows by `map_brief_to_rows` (D1: only confirmed claims mint); these ride `known_facts_lines` (`context.py:101-109`), so the interviewer treats them as settled ground and does not re-ask them.
- **Verify (inferred claims + assumptions):** seeded into the interview's **subject channel** as verification probes (phrased as questions). They deliberately do **not** ride `known_facts` — D1 forbids minting inferred rows, D5.4 forbids leaking text into `state.plan.known_facts`, and `question.md.j2` renders that channel as "Already known about the project," which would present inferred text as known fact.
- **Agenda seeds (unknown required fields + unresolved objections):** seeded into the **subject channel**; unknown required fields also mint OPEN- ledger rows via `map_brief_to_rows` (readiness gaps) for the record.
- **Decisions already made (rejected alternatives):** **dropped for R4.** Nothing populates `brief.alternatives` — triage extracts claims + hypothesis only, and `Alternative` requires user `source_turns` (`idea_brief.py:64-67`) — so the section would always be empty. A later change can add alternative-extraction to triage and restore it.

*Why not edit `question.md.j2`:* the owner ruled the interview-elicitation requirements approved as-is and existing prompt files are not to be touched; the interview prompt surface is HIGH-risk-class under the repo's E2E policy. If the owner later wants the full block rendered verbatim in the question prompt, that is an owner ruling to relax the no-existing-prompt-edits rule (recorded as a ratification item). `SessionState.seed` is a read-only `@property` (`schemas.py:1854-1868`), so it is not a carrier.

**Double-minting resolution (decision, agent-under-delegation, dated 2026-12-18, overturnable):** `_step_plan` already seeds ledger rows from the brief (`known_facts`→fact, `assumptions`→assumption, `source_channel="brief"`, `workflow.py:895-917`). To keep a single seeding source, the gate is keyed on **handoff happened**, not on the raw mode: `_step_plan`'s brief-seeding is gated off **only for a session whose refiner reached confirmation and handed off** (a handoff marker — `idea_brief.json` present / a `SessionState` flag set by the handoff); every other exit (readiness skip-to-interview, dialogue skip that never confirms, transcript bypass, mode off) leaves `_step_plan` seeding exactly as today. This closes the data-loss path where a mode-on session that never confirms seeded from neither source. Mode is app-wide config (`RefinerConfig` in `AppConfig`); the seeding gate is per-session (it keys on that session's handoff marker). *Rationale:* avoids duplicate FACT/ASSUMPTION rows from two extractions of the same brief, while never dropping rows on a non-confirmation exit. *Alternative considered:* let both seed and dedupe by body similarity — rejected, fuzzy dedupe is brittle and hides the duplication. *Flag:* OQ-4 for ratification; the E2E leg's ledger census is the check that no duplicate rows appear **and that no expected rows are missing** on the skip/transcript exit paths.

### 9. `RefinerConfig` — code-side, default off, env-overridable
Add `class RefinerConfig(BaseModel)` to `config.py` with `mode: Literal["off","auto","always"] = "off"`, `max_questions: int = 8`, `lenses: list[str] = ["need","value","scope","constraints","adoption"]` (validated against the IR `Lens` set), wired into `AppConfig` as `refiner: RefinerConfig = Field(default_factory=RefinerConfig)` ("fields added only by the change that reads them", §9). `config.yaml` is **not** edited (D4): the section is absent from the file, so `AppConfig` uses the defaults (mode off). An `_ENV_MAP` entry (e.g. `BA_REFINER_MODE`) gives legs an env override; because `_ENV_MAP` overrides apply via `setattr` after `model_validate` (`config.py:554-573`) and pydantic does not re-validate, the `BA_REFINER_MODE` caster must itself validate the value against `{off, auto, always}` (the loader already catches caster errors and logs "ignoring …", `config.py:558-571`) — a field validator alone would not cover the env path. The E2E leg uses a leg-local config copy + env override, never the repo config. Mode is app-wide; whether the refiner actually runs for a given session is decided per-session by mode + transcript + readiness (Decision 1).

### 10. The web refinement panel is deferred (scope decision)
Design §13.3 lists "web panel" in the dialogue change, and §9 describes a refinement panel (current question, hypothesis gate, document panel, readiness indicator, always-visible Skip). **Decision (agent-under-delegation, dated 2026-12-18, overturnable): defer it to a follow-up change.** Rationale: (1) the owner's R4 framing (and this change's proposal) scope R4 to the workflow/engine wiring; (2) the E2E "real leg" drives the workflow engine through the simulated stakeholder and never touches the web UI; (3) a refinement panel is substantial front-end work — an estimate, not a measurement, is that it would roughly double or more this change's diff and risk the autonomous cycle. *Price of the deferral (recorded, per the authoring rule):* a follow-up change would add the panel and would have to relax nothing in this spec (the spec is engine-side); the deferred feature depends only on the refiner state machine this change exposes. **Also recorded:** with the panel deferred, a mode-on session renders in the current web UI without a REFINE label — `web/app.js:9-20` hard-codes a 10-entry `PHASES` list with no REFINE and degrades to the raw phase id for unknown phases (R0 notes `:253-255` named "web PHASES/stepper + contract tests" a phase-insertion touch point). This is acceptable for an engine-driven leg; a minimal label change is a follow-up. *Flag:* OQ-1 for owner ratification.

### 11. Dialogue loop mechanics and turn ids
The refiner awaits user input through the engine's existing awaiting **signal** — `state.awaiting = AwaitKind.ANSWER` is the authoritative runtime gate (`schemas.py:478-481`; `AWAITING_USER_PHASES` is documentation only) — so the E2E simulated stakeholder (`_human_model` / `_simulate_stakeholder_answer`, which key on `state.awaiting is AwaitKind.ANSWER`, phase-agnostic, `workflow.py:314`) answers refiner questions. Concretely, the answer side needs three specified pieces the interview machinery does not give for free:
- **Question carrier:** refiner questions are `QuestionState`s emitted through the existing question mechanism (`state.questions` → `current_question`, `schemas.py:1837`), following `_step_interview`'s ask pattern; without a `current_question` the simulator returns `False` and the leg parks in `WAITING_USER` (`workflow.py:624-627`, `:331-335`).
- **Question purpose:** extend `QuestionPurpose` (currently the closed `Literal["agenda","gap","review"]`, `schemas.py:563`) with a `refine` value, and give `_record_answer` a `refine` branch that stays in REFINE, updates claims with `status="confirmed"` and the answering turn id (the IR's `source_turns`; a confirmed claim always carries its source turn), and does **not** run the per-answer interview triage.
- **Triage interaction:** running the existing per-answer triage on refiner answers would mint REFINE-phase ledger rows that Decision 8's `_step_plan`-only gate does not cover, reopening the double-minting/census problem. D2's "leave existing triage untouched" does not settle *running* it on new inputs; this decision is to **bypass** per-answer triage for refiner answers (the handoff is the single seeding source).

Resumed sessions do not restart the refiner: the in-progress brief persists on `SessionState` (Decision 8a) and `_step_refine` resumes from it (triage runs once, when the brief is absent).

## Risks / Trade-offs

- **[Shared-model blind spot]** The simulated stakeholder, the triage/dialogue model, and the critics all run on the same local model, so an E2E result is optimistic. → Mitigation: state the limitation in the run report (design §11 caveat: shared-model results are optimistic); the leg's named question is about wiring/behaviour, not about measuring refiner value.
- **[Agenda planned pre-refinement]** Decision 1's tail gate means `make_plan` always runs on the raw seed before the refiner refines anything (`workflow.py:886`; `roles/interview.py:56-115`); the handoff enriches question context only. → Accepted trade-off (the conservative choice): the agenda is planned pre-refinement and enriched, not re-planned; moving the gate would reorder INTAKE. Recorded so the cost is not implicit.
- **[Double-minting the ledger]** Two extractions of the same brief could duplicate rows. → Mitigation: Decision 8's single-seeding-source gate (keyed on handoff, not mode); verified by the leg's ledger census (duplicates **and** missing rows on exit paths).
- **[Coupling `_step_plan` to the refiner]** Gating `_step_plan`'s seeding and transition on the handoff marker adds a branch to INTAKE. → Mitigation: the branch is additive and default-off; a regression test asserts a mode-off session produces the same phase graph traversal and ledger rows as pre-R4.
- **[Local-model latency]** Triage + per-question dialogue calls + (sequential) critics add model round-trips. → Mitigation: question cap (8), skip always available, sequential critics per D3; the leg's deadline cap bounds the run.
- **[Prompt injection / brief-as-data]** Brief and answer text must not change the question policy, lens set, or handoff shape. → Mitigation: policy is code-owned (Decision 5); templates treat the brief as data under `---USER---` (design §10); the R3 critics already enforce citation/dedup lint.
- **[Scope creep back into the web panel]** §13.3 names it, so it may be re-litigated. → Mitigation: Decision 10 records the deferral with its price and an overturn path.

## Migration Plan

Additive and default-off: no data migration, no rollback switch beyond `refiner.mode`. With the mode off (the shipped default) a session produces the same phase graph traversal and ledger rows as pre-R4 (the new INTAKE→REFINE edge is additive and never fires). Rollback = set the mode off (or revert the branch); for a mode-off session no stored state depends on the new phase (mode-on sessions persist `phase="refine"` and an in-progress `idea_brief`, which the PLAN precedent at `schemas.py:505-507` covers for enum additions).

**RS1 status (recorded, not deferred silently).** The design source marks RS1 the mandatory headroom gate before anything is built (design source §11 / §13 R8). RS1 ran and **passed** (G1 PROCEED, 2026-12-16); the headroom requirement is satisfied, which is why R2/R3 shipped and R4 is proposed.

## Open Questions and §14 dispositions

The owner delegated these decisions ("autonomous mode"). Each bullet below is an **agent decision under delegation**, dated 2026-12-18, and overturnable — not an owner ruling. Where the design source states a default, the decision adopts it; where the source is silent (OQ-2/OQ-3/OQ-4) or contrary (OQ-1 overrides §13.3's rollout list), that is flagged so the owner's ratification is not biased. The §14 questions the source raises (Q1–Q6) are all dispositioned here — Q1/Q2/Q5 are decided elsewhere in this document and are cross-referenced.

- **OQ-1 (web panel).** §13.3 lists the web panel in this change. **Decision: deferred** to a follow-up (Decision 10) — this **overrides** the source's stated rollout. Overturn path: a follow-up change adds the panel on top of the refiner state machine; nothing in this spec assumes its absence beyond the UI layer.
- **OQ-2 (mode semantics).** §9 lists `off|auto|always` without defining `auto` vs `always` — the source states **no** default. **Decision (novel agent choice):** `auto` = triage/readiness decides; `always` = force refinement (Decision 2). Overturn path: rename or re-point the semantics in `RefinerConfig` validation.
- **OQ-3 (hypothesis regeneration trigger).** The source states **no** default. **Decision (novel agent choice):** re-propose when the brief changed materially after triage (Decision 6). Deferrable tuning; does not change the spec.
- **OQ-4 (handoff ledger seeding).** **Decision:** the refiner handoff is the single ledger-seeding source when a handoff happens; `_step_plan` seeding is gated on the handoff marker, not the raw mode (Decision 8). Overturn path: revert to dual seeding + dedupe if the census shows the gate is unnecessary.
- **§14 Q1 (phase name/placement).** Decided by owner D2: `Phase.REFINE`, optional, between INTAKE and INTERVIEW (Binding decisions; Decision 1).
- **§14 Q2 (max questions).** Default 8 — adopted (Decision 5; `RefinerConfig.max_questions = 8`, §9).
- **§14 Q3 (brief in the final spec).** Default "yes, confirmed claims only, in a short Background part." **Not built in R4** — R4 hands confirmed claims to the interviewer; rendering them into the final spec document is a final-spec concern for a later change. Recorded, not deferred silently.
- **§14 Q4 (examples help / variant C).** Default "decided by RS2." **Not built in R4** (RS2 is a later gate).
- **§14 Q5 (mode default off).** Default off — adopted (Binding decisions; Decision 9; `RefinerConfig.mode = "off"`).
- **§14 Q6 (who reviews banned-word/lens prompts).** Default "a BA reviewer before the flip." Applies before any default flip (a later phase), not in R4. ("BA reviewer" = a reviewer in the repository's review lane; a BA-GPT domain reviewer.)

## Workflow follow-up

- See Decision 10 / OQ-1 (web panel) and Decision 2 / OQ-2 (mode flip); `tasks.md` carries the follow-up tasks.

## Revision history

- **2026-12-18 — EGM design-review resolution (pre-implementation).** Revised after the consolidated design review (8 Major + ~14 Nit, 0 Blocker; shape held — Decision 4 keep, all others extend, zero deletions). Contract-surface changes driven by the review: a writable `SessionState` brief field (Decision 8a); `refine` `QuestionPurpose` + the `state.awaiting` runtime gate + per-answer-triage bypass (Decision 11); the handoff carrier via writable `SessionState` channels with no prompt-file edit — Given → ledger, Verify/Agenda → subject-channel probes, "Decisions already made" dropped for R4 (Decision 8); the handoff-keyed seeding gate (OQ-4); the question gap decoupled from `readiness()` (Decision 5); D1 inlined + the §8 mapping annotated (Major 1). Evidence: the reviewer reports + `intermediate_zoom_out_report.md` in `.scratch/changes/add-idea-refiner-dialogue/` (gitignored working copies).