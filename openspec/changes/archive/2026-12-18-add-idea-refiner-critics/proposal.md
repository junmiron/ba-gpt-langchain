# Proposal

## Why

RS1 measured the current direct interview on synthetic ideas: clear ideas reach ~96% ledger completeness, but vague (~73%) and faint (~39%) ideas average ~56% — below the 80% headroom threshold — so the owner's G1 verdict was PROCEED. A faint idea stalls the interview because the stakeholder cannot answer detailed questions about something they have not thought through. The refiner challenges the idea brief with fresh-context business-lens critics before the interview, surfacing real objections and gaps so the interview can focus on the functional spec. This is change 2 of 3 in the refiner workstream (after `add-idea-brief-ir`): it lands the critics engine while the refiner stays off and unused by the product workflow until `add-idea-refiner-dialogue` (R4) wires it.

## What Changes

- New module `idea_refiner_critics.py` — the critics engine. Each business lens (need, value, scope, constraints, adoption; ideal_outcome optional) is a separate gateway structured call that sees **only the idea brief, never the dialogue** (the "Goldfish" principle). Each lens produces up to 3 typed `Objection`s — citing claim ids that already exist in the brief — each carrying a counter-argument and a question for the user.
- Deterministic banned-word lint: critic output containing flattery words (brilliant, great, smart, perfect, excellent, spot-on, seamless, robust, effortlessly, obviously) is rejected and regenerated. The table is per-language; the Spanish list ships here because Spanish support has landed.
- Merge/rank step (code first, model only if needed): deduplicate objections by overlapping claim ids and similarity, rank by severity then lens diversity, keep the top 2–3; the rest stay in the brief as open questions.
- Critics run **sequentially** (owner D3: `strata.max_concurrency` stays 1), recording per-lens latency and token usage — tokens are derived from before/after `gateway.usage` delta snapshots, since the gateway books aggregate tokens only and `structured()` returns no per-call token fields.
- New capability `idea-refiner-critics`. It consumes the `idea-brief-ir` IR (Objection/Claim records, the cross-record lint) and does not modify it.
- No `Phase.REFINE`, no workflow/transition/handler changes, no web panel, no handoff, no question policy (those are `add-idea-refiner-dialogue`). Default behaviour is unchanged — the module is unused by the product workflow until R4 wires it.

## Capabilities

### New Capabilities
- `idea-refiner-critics`: the idea refiner's critics — business-lens prompts that challenge an idea brief through separate brief-only model calls, the deterministic banned-word lint that filters critic output per language, and the code-first merge/rank step that surfaces the top objections while the rest remain open questions.

### Modified Capabilities
- None. `idea-brief-ir` already ships the full IR (the `Objection` record, the cross-record lint that stops a critic inventing a target); the critics consume those records without changing the contract.

## Impact

- New code: `src/ba_agent/idea_refiner_critics.py` plus its test module; golden/lint fixtures follow the `idea-brief-ir` precedent.
- New prompts: one parameterised lens template `prompts/refiner_critics.md.j2` (decided in design.md Decision 2) plus its mandatory `prompt_context.py` contract entry and a `prompts/README.md` table row. **Existing prompts (`triage.md.j2`, `turn.md.j2`, …) and `prompts/personas/` (the oracle instrument) are not touched** — only new refiner prompt surfaces are added, per owner D2's pattern.
- Consumes `src/ba_agent/idea_brief.py` (Objection, Claim, Lens, readiness) and `ModelGateway.structured` (json_schema rung; latency on the result, tokens via `gateway.usage` delta snapshots — the R0 probe confirmed the aggregate usage fields).
- Config: the lens set is a parameter defaulted to the design's five lenses; whether a `RefinerConfig.lenses` field ships here or with R4 is decided in design.md under the "each field ships with the change that reads it" ground rule. `config.yaml` is untouched (owner D4).
- Eval: synthetic ideas only; the engine is fully offline-testable against a stubbed gateway (no live model needed for the deterministic parts).