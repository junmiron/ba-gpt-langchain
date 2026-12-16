# Design

## Context

See proposal.md — Why (RS1: vague/faint ideas stall the interview; owner G1 verdict PROCEED). Current state and constraints that shape this design:

- **The IR already exists.** `add-idea-brief-ir` (archived; branch `add-idea-brief-ir` @ `8c2958c`, **not merged to main**) shipped `src/ba_agent/idea_brief.py`: typed `IdeaBrief`/`Claim`/`Objection`/`Alternative` records over the closed `FieldName`/`Status`/`Lens` literals, strict (`extra="forbid"`) wire schemas + converters, the readiness gate, the cross-record lint (`duplicate_claim_id`, `dangling_objection_citation`), and the ledger mapping. The `Objection` record (lens, claim_ids, objection, counter_argument, question_for_user, severity) and the lint that stops a critic inventing a target are already in place. This change branches off that branch and **consumes** the IR; it does not modify it.
- **Model calls.** `ModelGateway.structured(schema, *, system_prompt, user_prompt, role, ...)` (models.py) validates the reply against a pydantic schema and returns a `StructuredResult` carrying `latency_ms`, `method`, `attempts`, `degraded`; per-call token usage is tracked on the gateway. The R0 probe confirmed the telemetry fields (prompt_chars, completion_chars, tokens_in/out, latency_ms, method, attempts).
- **Prompts are templates.** `prompts/*.md.j2` (Jinja2) rendered via `prompts.py`; `prompt_context.py` maps a template name to an optional contract. Adding a **new** template is the D2-blessed pattern; existing prompts and `prompts/personas/` (the oracle instrument) stay untouched.
- **Owner constraints.** D3: critics run **sequentially** — `strata.max_concurrency` stays 1. D4: `config.yaml` untouched (leg-local configs / env overrides only). R8 / design §14.5: the refiner ships **off**; no default flips here. Ground rules: synthetic eval ideas only; the provenance hard rule.
- **Source of record.** `.scratch/changes/_pending/idea-refiner_design_source_2026-12-12.md` (the published design, restored verbatim; §7 Critics, §10 Security, §12–§14) + `.scratch/changes/_pending/idea-refiner_R0_notes.md` + the archived `add-idea-brief-ir/design.md`. The `offer-ideation` lifecycle action was **skipped**: a published design and the R0 notes already exist, so an EGM brainstorm/draft would only re-derive them.

## Goals / Non-Goals

**Goals:**
- A standalone critics engine (`idea_refiner_critics.py`) that challenges an `IdeaBrief` through business lenses and returns typed `Objection`s, fully offline-testable against a stubbed gateway.
- A deterministic banned-word lint (en + es) and a deterministic merge/rank, plus per-lens telemetry for RS2 measurement.
- Default behaviour unchanged: the engine stays unused by the product workflow until R4 wires it.

**Non-Goals:**
- No `Phase.REFINE`, no workflow/transition/handler change, no web panel, no handoff, no question policy, no triage (all R4).
- No `RefinerConfig` fields (R4 adds the section it reads); no `config.yaml` change (D4).
- No flipping the refiner on (off until RS2 + pilots); no editing existing prompts or `prompts/personas/`.
- No live model needed for the deterministic parts (lint, merge/rank, telemetry plumbing).

## Decisions

**1. Module and surface.** New `src/ba_agent/idea_refiner_critics.py` with its own test module, mirroring the `idea_brief.py` / `prototype_ir.py` precedent (a focused module + tests + golden fixtures). *Alternative considered:* folding critics into `idea_brief.py` — rejected: the IR change shipped the data contract, not refiner behaviour (archived design Decision 1); critics are behaviour and get their own module and capability.

**2. Lens prompts: one parameterised template.** `prompts/refiner_critics.md.j2` (a new file) carries the shared critic rules — stress-test first, critique before merits, no agreement by default, no echoing the user's framing, plain direct language, no flattery — and takes `lens`, `lens_focus`, `language`, and the brief (claims + hypothesis) as variables. The per-lens "question it presses" (design §7 table) lives in a code-side dict keyed by `Lens`. *Alternatives considered:* (a) one template per lens — rejected: six near-identical files differing by one focus line; (b) module-internal strings — rejected: it breaks the "prompts editable without touching code" convention (`prompts.py`). The template is original wording (design §15: the skill's reviewer personas were never read). Existing prompts and personas are untouched.

**3. Objection production through a strict wire schema.** Each lens call uses `gateway.structured` with a strict wire schema for the lens output — a list of `ObjectionWire` (reusing the IR's wire types) capped at three. Producers validate that every cited `claim_id` exists in the brief before the Objection is accepted; the IR's `dangling_objection_citation` lint is the backstop, and production-time rejection keeps a bad citation out of the brief in the first place. *Alternative considered:* free-text objections parsed afterwards — rejected: the strict schema plus IR validation is this repo's provenance hard rule.

**4. Banned-word lint is deterministic and per-language.** A code-owned table rejects an Objection whose text contains a flattery word and re-runs that lens to regenerate it, capped at a small retry count so a persistently-flagged lens cannot loop (a still-flagged Objection is surfaced with a warning rather than dropped silently). The English list ships from design §7 (brilliant, great, smart, perfect, excellent, spot-on, seamless, robust, effortlessly, obviously). The Spanish list is **proposed in this change** — design §7 and §12 risk 8 deferred it to "when Spanish support lands," and Spanish has landed — and it is flagged for the BA review that §14.6 requires before any flip. A model-judged flattery check was rejected: the lint must be deterministic and cheap.

**5. Merge/rank is code-first.** Deduplicate Objections by overlapping `claim_ids` plus wording similarity (a deterministic token-overlap threshold), rank by severity (blocking > major > minor) then lens diversity so the surfaced set spans lenses, surface the top N (a parameter, default 3), and leave the remainder in the brief as open questions. A model-driven merge was rejected as the default (design §7: "code first, model only if needed"); it stays available behind a flag.

**6. Sequential execution and telemetry (owner D3).** Lens calls are issued one at a time — the engine never parallelises — and each records `lens`, `latency_ms`, `tokens_in/out`, `method`, `attempts`, `degraded`. *Note:* the design source floated parallelism (§4 flow, §12 risk 5 "run in parallel if the server allows"), but **D3 binds: `strata.max_concurrency` stays 1 and critics are sequential in R3**, with any concurrency change deferred until after RS2. This keeps the owner's concurrency ceiling and gives RS2 the per-lens latency/token numbers it needs.

**7. Config ships with R4, not here.** The engine takes the lens set as a parameter defaulted to the five design lenses (need, value, scope, constraints, adoption; ideal_outcome only when requested). `RefinerConfig` (mode, max_questions, lenses — design §9) is added by R4, the change that reads config to orchestrate the refiner, following the "fields added only by the change that reads them" rule and avoiding dead config in a module that stays unused until R4. *Alternative considered:* R3 adds `RefinerConfig.lenses` — rejected as premature (the engine is parameterised; nothing reads the field until R4).

**8. The apparatus is code-owned (design §10).** Which lenses run, the lens prompts, the banned list, and the merge/rank policy are code; brief text (claims) is data and cannot redirect them. Objection targets are checked against the brief's claims, so a critic cannot fabricate one. The brief may carry customer-confidential information, so the engine keeps the session's handling: local model only, no external service.

## Risks / Trade-offs

- [Five sequential lens calls with reasoning tokens are slow on the local model] → D3 mandates sequential; telemetry reports per-lens latency and the lens count can be trimmed if RS2 shows the budget is blown (design §12 risk 5). Trade-off accepted: sequential is simpler and owner-mandated.
- [Critics sound confident but are generic] → lenses must cite claim ids (enforced at production + by the IR lint), and RS2 criterion 5 measures objection relevance against hidden ground truth; lenses that don't earn their cost get trimmed.
- [The banned-word lint false-positives on a legitimate objection] → regeneration is capped; a persistently-flagged Objection is surfaced with a warning rather than dropped silently.
- [The Spanish banned list is proposed here, not owner-provided] → flagged for the §14.6 BA review before any flip; the refiner ships off, so there is no production exposure until then.
- [Wording-similarity dedup is a heuristic] → deterministic token-overlap threshold, tunable and pinned by tests; the model merge stays behind a flag.
- [Critics share the author's model (the simulated-user caveat)] → stated plainly; RS1/R2 already carry this limitation and RS2 measures relevance rather than assuming it.

## Migration Plan

None — an additive module plus one new prompt template; the engine is unused by the workflow until R4. Rollback = revert the branch (no data, config, or workflow state to unwind).

## Open Questions

- The exact Spanish banned-word list (proposed here; BA review before the flip per §14.6).
- The dedup wording-similarity threshold and the exact surface count (2 vs 3) — tuned and pinned in tests; both are parameters, not spec changes.