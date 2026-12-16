# Design

## Context

Motivation: see proposal.md — Why (RS1 measurements; owner G1 verdict PROCEED, 2026-12-16).

Source of record (published-design handoff):
- Design doc `2026-12-12-design-idea-refiner.md` — durable copy at `.scratch/changes/add-idea-brief-ir/design_source_2026-12-12.md` (original: Hermes attachment of 2026-12-12). §5 = the IR sketch this change implements; §8 = handoff and the ledger-mapping sketch; §13 = rollout (this is change 1 of 3); §14 = open questions, answered below at propose time.
- R0 repo ground-truth notes: `.scratch/changes/_pending/idea-refiner_R0_notes.md` (workstream-level; carries the owner's G0 decisions D1–D5 verbatim, 2026-12-16, and the ground rules).
- G1 evidence: RS1 aggregate `.scratch/reports/test/rs1_aggregate.json`; results log in the spike's `DECISION_RULE.md` §10 @ `ef479d8` (branch `spike-idea-refiner-rs1`).

Repo grounding (file:line verified read-only on `main` @ `47b305f`, 2026-12-16):
- `Phase` enum — `src/ba_agent/schemas.py:461-475`: 12 values; no `REFINE`. `ALLOWED_TRANSITIONS` — `:493-508`: INTAKE→{INTERVIEW, CLARIFY, SUMMARY}. Phase work belongs to `add-idea-refiner-dialogue` (R4, owner D2), not this change.
- Ledger registers — `LedgerKind` `:543`; `ID_PREFIX_BY_KIND` `:549-559` (fact→FACT, risk→RISK, assumption→ASSUMPTION, decision→DECISION, constraint→CONSTRAINT, open_question→OPEN): the §8 mapping targets exist exactly. Requirement categories (FR/NFR/INT/DAT/KPI) mint via `new_requirement_id` `:1914-1924`.
- `SessionState.mint_id(kind)` `:1888-1904` — "the single owner of every ledger id", per-kind counters, ids never renumbered; `functional-specification-document` requires contiguous per-kind numbering.
- `LedgerItem` `:1555-1650` — `source_channel` `:1572-1578` ("stamped in code … not asked of a model"; `SourceChannel = human|simulated|transcript|brief|engine` `:546`); `provenance` `:1587` default `said`; `RequirementOrigin = said|confirmed|standard` `:732`, docstring `:1583-1586`.
- D1 semantics verification (owner duty: "verify the semantics against the real RequirementOrigin docs in R2") — DONE 2026-12-16: `schemas.py:1583-1586` ("said = stakeholder stated it; confirmed = agent proposed and stakeholder agreed") and `prompts/triage.md.j2:16-19` match the owner's reading (`said` = user's own words; `confirmed` = model-proposed then user-approved).
- IR precedent: `src/ba_agent/prototype_ir.py` + `tests/test_prototype_ir.py` + `tests/golden/prototype_irs.py` + capability `prototype-ir` (change `add-prototype-ir`, archived 2026-12-14) — module shape, wire + strict-schema pattern, golden-fixture pattern.
- Config: `config.yaml` untouched (owner D4); `RefinerConfig` fields ship only with the change that reads them (R0 ground rules; design §9) — none in this change. Lane facts: repo strata `:47831` DOWN; owner-directed lane `:8080` serves `Qwen4-35B-A3B` (R0 probe); the discrepancy is reported in the R5 REPORT.md (D4).

## Goals / Non-Goals

**Goals:**
- Ship the IdeaBrief data contract as a standalone, fully offline-testable module: typed records + wire schema + strict export, deterministic readiness, cross-record lint, owner-D1 ledger mapping, golden briefs.
- Encode the D1 provenance rules as deterministic code — schema validators at construction, mapping at mint time — so no unconfirmed material can reach the register.
- Keep register invariants intact: the mapping mints no ids; contiguous numbering stays with `SessionState.mint_id`.
- Leave the module unused until `add-idea-refiner-dialogue` (R4) wires the handoff: default behaviour unchanged.

**Non-Goals:**
- No `Phase.REFINE`, no workflow/transition/handler changes (R4, D2).
- No prompts: `prompts/refiner_triage.md.j2` is R4; the existing `triage.md.j2` stays untouched (D2); lens prompts are R3.
- No config fields (`mode`, `max_questions`, `lenses` ship with the changes that read them — R3/R4).
- No web panel, no handoff wiring, no question policy (R4); no critics, no banned-word lint (R3).
- No DECISION- rows from alternatives under the strict D1 reading (Open Questions #8 — reversible).
- No FR-/NFR-/KPI-/INT-/DAT- minting: the refiner never mints requirements (§8).
- No Spanish-specific golden briefs or prompt localisation yet: `language` is parameterised from day one (ground rule); es prompts and the es banned-word table land with R3/R4.

## Decisions

1. **Module and capability naming** — `src/ba_agent/idea_brief.py`; capability `idea-brief-ir`, mirroring `prototype_ir.py` / `prototype-ir` / `add-prototype-ir`. Alternative considered: `idea_refiner.py` — rejected: this change ships the data contract, not refiner behaviour; critics and dialogue get their own modules and capabilities.
2. **Ship the full IR now** — Claim, Objection, Alternative and IdeaBrief (including `lens`/`severity`/hypothesis fields), even though Objection/Alternative producers land in R3/R4. IR-first keeps the schema stable across the workstream (prototype-ir shipped its wire schemas in change 1). Alternative considered: Claim-only now — rejected: a mid-stream schema change would invalidate golden fixtures and mapping tests.
3. **Construction-time enforcement where §5 says so** — the §5 sketch is pydantic: a `Claim` validator (confirmed ⇒ non-empty `source_turns`), `StringConstraints` (claim-id pattern `^c[0-9]{1,3}$`; text length 1–400), `Alternative.source_turns` min_length 1, `Objection.claim_ids` min_length 1. These fail at construction, not at lint. Brief-level lint carries the cross-record rules (id uniqueness, objection citations) that a single-record validator cannot see.
4. **`proposed_by` on Claim (D1's addition to the §5 sketch)** — `Literal["user", "model"]`, default `user`. It distinguishes the origin of confirmed claims: mapping (confirmed, user) → `said`; (confirmed, model) → `confirmed`. Ground rule (R0): a model suggestion starts as `inferred` and becomes `confirmed` only with a user-approval turn in `source_turns`. Semantics verified against the repo docs (Context, file:line).
5. **Mapping API** — `map_brief_to_rows(brief, *, source_channel="human", mint=None)` returns issuance-ready row drafts (LedgerItem-shaped, `id=""`). `mint` is an optional callable `kind -> id`; the R4 wiring passes `SessionState.mint_id`. Rationale: `mint_id` is the single owner of ids (`schemas.py:1888`) and the contiguity invariant must not be bypassed. Alternative considered: mapping mints its own ids — rejected.
6. **Field→kind table (D1 + §8 targets, R0-verified)** — problem/actors/current_process → fact; constraints → constraint; risks → risk; assumptions (confirmed only) → assumption; unknown required fields → open_question (one per `readiness()` missing entry, including the compound `success_measures|constraints`); desired_outcome/success_measures/scope_in/scope_out → no row (interview seeds, §8); inferred → no row (verify questions per D1 and the §8 handoff "Verify" block).
7. **Alternatives mint no rows (strict D1)** — §8 sketched rejected alternatives → DECISION-, but D1 (owner, later, explicit) says only confirmed claims mint ledger rows, and an alternative is not a claim. Alternatives travel to the interviewer in the §8 handoff "Decisions already made" block (R4) — the information is not lost, only not auto-minted. Reversible: a spec amendment plus a mapping extension can add DECISION- minting if the owner wants it. Flagged in Open Questions #8 and in the approval reply.
8. **Wire schema follows prototype-ir** — flat list-with-ids `IdeaBriefWire` plus converters (`wire_to_brief` / `brief_to_wire`) and a `strict_json_schema()` export. The R0 probe measured the json_schema rung 10/10 with attempts=1 on the owner-directed lane; the strict export keeps that rung available for R3/R4 consumers.
9. **`language` field from day one** — `IdeaBrief.language: str = "en"` per the §5 sketch and the ground rule "language is a parameter from day one". Session threading, es prompts and the es banned-word lint are R3/R4 (§9). Golden briefs: three en fixtures plus a language round-trip test.
10. **Golden fixtures and suite** — `tests/golden/idea_briefs.py` (builders + loader, following `prototype_irs.py`) with three synthetic briefs in clear/vague/faint shapes (§10: synthetic ideas only); `tests/test_idea_brief.py` carries unit and adversarial tests. Determinism is asserted by double conversion and double readiness runs.

## Risks / Trade-offs

- [Schema drift when R3/R4 producers land] → Ship the full IR now (Decision 2); R3/R4 add requirements to this capability rather than rewrite the schema. If a producer forces a field change: spec amendment plus fixture regeneration in that change.
- [The strict D1 reading on alternatives may surprise the owner] → Flagged here and in the reply, reversible (Decision 7); the handoff block carries alternatives regardless.
- [Shared-model optimism downstream] → The RS1 caveat stands (spike DECISION_RULE §8); R2 ships no model-facing behaviour beyond the schema export; the strict probe is verification only.
- [Strict-decode acceptance at larger prompt sizes] → The probe is small (schema acceptance only); D3 keeps concurrency at 1; absolute latency scales with prompt size (R0 probe caveat).
- [Mapping could silently diverge from register dedupe/numbering] → Dedupe stays at booking time (`functional-specification-document`: "Register lines dedupe at booking, not at render"); mapping produces drafts only; R4 feeds the unchanged booking path.
- [Golden fixtures staleness after later changes] → Fixture-regeneration rule recorded in Decision 2 and in the tasks (change-authoring manifest pitfall).

## Migration Plan

Not applicable — additive module with no state, config, or workflow change; default behaviour unchanged (the module is unused until R4). Rollback = revert the commit; nothing to migrate.

## Open Questions

Recorded at propose time (2026-12-16) per the published-design handoff rule: every design §14 question gets a dated, attributed answer here. Owner answers cite the owner; design defaults are flagged overturnable.

1. **Phase name and placement (§14.1)** — Answered. Owner D2 (2026-12-16): `Phase.REFINE`, optional, between INTAKE and INTERVIEW; `prompts/refiner_triage.md.j2`; the existing `triage.md.j2` stays untouched. Implemented in `add-idea-refiner-dialogue` (R4), not in this change. [Owner]
2. **Maximum questions before offering to continue (§14.2)** — Design default stands: 8. The config field ships with R4 (the change that reads it, §9). No owner ruling yet — overturnable. [Design default]
3. **Brief in the final spec (§14.3)** — Design default stands: yes, confirmed claims only, in a short "Background" part. No task builds it in this change; a future change decides. Consistent with D1 (only confirmed material travels). Overturnable. [Design default]
4. **Examples help, variant C (§14.4)** — Decided by RS2: criterion 7 measures anchoring (user-confirmed claims that equal an offered example but contradict the persona's hidden facts); if C anchors more than B without a completeness gain, use B. [RS2, owner-sanctioned]
5. **Mode default (§14.5)** — `off` until RS2 and real-person pilots pass; later `auto`; the flip happens only via a separate commit after the gate (owner ground rule 2026-12-16 + design default). The config field ships with R4. [Owner ground rule + design default]
6. **Reviewer of banned-word and lens prompts (§14.6)** — Design default stands: a BA reviewer before the flip. R3 concern. Overturnable. [Design default]
7. **§8 "assumptions and inferred claims to ASSUMPTION-" vs D1 "inferred claims never become ledger rows"** — Resolved: D1 wins (owner, later, explicit). Only confirmed assumptions mint rows; inferred claims travel as verify questions (the §8 handoff "Verify" block). [Owner D1]
8. **§8 "rejected alternatives to DECISION-" vs D1 "only confirmed claims mint ledger rows"** — Resolved: strict D1 reading — no rows from alternatives in this change; they travel in the handoff "Decisions already made" block (R4). Overturnable via a spec amendment if the owner wants DECISION- minting. [Agent resolution under the D1 delegation — flagged in the reply]
9. **D1 verification duty ("verify the semantics against the real RequirementOrigin docs in R2")** — Done, 2026-12-16: `schemas.py:1583-1586` + `prompts/triage.md.j2:16-19` match the owner's reading (`said` = user's own words; `confirmed` = model-proposed then user-approved). [Verified]