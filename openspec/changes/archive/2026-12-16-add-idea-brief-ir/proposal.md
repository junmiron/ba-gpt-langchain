# Proposal

## Why

RS1 (2026-12-16) measured direct interviews against synthetic ideas with known ground truth: clear ideas reach 96% completeness, vague 73%, faint 39% — and the owner's G1 verdict was PROCEED (vague+faint 56%, below the 80% bar), with fabricated ledger rows concentrated in vague/faint runs. The idea refiner (design doc 2026-12-12) closes this gap with a pre-interview briefing phase. This change ships its data contract — the typed IdeaBrief IR carrying owner decision D1's provenance rules — so the critics (`add-idea-refiner-critics`) and the dialogue/phase hook (`add-idea-refiner-dialogue`) build on a validated schema instead of ad-hoc dicts.

## What Changes

- Add Pydantic v2 IdeaBrief IR models in `src/ba_agent/idea_brief.py`: `Claim` (id, field, text, status `confirmed`/`inferred`/`unknown`, `proposed_by` `user`/`model` per owner decision D1, `source_turns`), `Objection`, `Alternative`, `IdeaBrief` — plus a list-with-ids wire schema (`IdeaBriefWire`), deterministic wire-to-internal converters, and a `strict_json_schema()` export, following the prototype-IR pattern.
- Add deterministic `readiness(brief)`: REQUIRED = problem, actors, desired_outcome, scope_in, plus the success_measures|constraints compound; `inferred` claims never count toward readiness (design §5).
- Add deterministic validation, split per design Decision 3: construction-time Pydantic enforcement — claim validator (`confirmed` requires non-empty `source_turns`), claim-id pattern and text length caps, `Alternative.source_turns` / `Objection.claim_ids` minimum lengths, closed sets (status, field, lens, severity) — all fail at construction; plus `lint_idea_brief` carrying only the cross-record rules a single-record validator cannot see: claim-id uniqueness within the brief, objections cite only existing claim ids (design §5 "rules enforced in code").
- Add `map_brief_to_rows(brief, ...)`: owner D1 ledger mapping — only `confirmed` claims mint rows (problem/actors/current_process → `FACT-`, constraints → `CONSTRAINT-`, risks → `RISK-`, assumptions → `ASSUMPTION-`); unknown required fields → `OPEN-` rows; `inferred` claims never mint rows (they travel as verify questions in the handoff); provenance per D1 (`proposed_by=user` → `said`, `proposed_by=model` → `confirmed`); `source_channel` stamped in code (`human`, or `simulated` in tests/evals); `FR-`/`NFR-`/`KPI-` rows are never minted; id minting stays with `SessionState.mint_id` at wiring time (`add-idea-refiner-dialogue`).
- Add golden briefs: `tests/golden/idea_briefs.py` (three golden briefs in clear/vague/faint shapes) plus `tests/test_idea_brief.py`.
- No workflow, phase, prompt, or config change: the module is unused until `add-idea-refiner-dialogue` wires the handoff; `refiner.mode` stays off (its config field ships with the dialogue change, design §9).

## Capabilities

### New Capabilities
- `idea-brief-ir`: Typed IdeaBrief IR (claims with provenance status and `proposed_by`), the deterministic readiness gate and lint rules, and the owner-D1 ledger mapping.

### Modified Capabilities
- None. Nothing existing is restated: no requirement of `interview-elicitation` or `functional-specification-document` changes, the session flow is untouched, and register numbering/dedupe behaviour is unchanged because the mapping mints no ids. The handoff that consumes the brief is specified by `add-idea-refiner-dialogue`.

## Impact

- **Code**: new module `src/ba_agent/idea_brief.py` only; no pipeline, workflow, prompt, or `config.yaml` change (default behaviour unchanged — owner D4).
- **Tests**: new suite `tests/test_idea_brief.py` plus golden fixtures `tests/golden/idea_briefs.py`; fully offline and deterministic.
- **Verification**: strict-mode wire-schema probe against `http://127.0.0.1:8080/v1` (`Qwen4-35B-A3B`) via env overrides, `config.yaml` untouched; Tier 2 offline gates (ruff, mypy, full offline pytest, workspace guardrails).
- **Follow-ups**: `add-idea-refiner-critics` (R3) and `add-idea-refiner-dialogue` (R4) consume this IR; RS2 measures the refiner variants against it.