# Proposal

## Why

Run 2 of the idea-refiner leg passed (2026-12-18); the owner ratified Q1-Q5 plus the trailing decisions. Read-only checks confirmed: pre-change sessions load with an empty brief (Q1); the has_similar handoff guard dropped 0 rows in Run 2, but no test pins its guarantees; clipped claims are stored silently - Run 2 clipped three claims and the hypothesis near the cap with no mark (Q5); the hypothesis-gate guard holds for claim-status invariance, but a gate correction is not extracted and its turn is not stamped as a claim source. The change carries the owner-enumerated hardening - default-never-REFINE and mode-off ledger-identical regression tests, guard guarantees, a visible clip mark (typed fields preferred; verify-list routing as the simpler alternative), hypothesis-guard tests plus correction routing - and, flagged for ratification, the owner's mode tuning: the ready-brief non-blocking skip notice the promoted spec already promises but the code never implements.

## What Changes

- **Q3 regression**: a test that the shipped default config (`refiner.mode: "off"`) never enters REFINE.
- **Q4 regression + guard guarantees**: extend the existing mode-off end-to-end test into a ledger-identity regression; the handoff dedupe guard exempts open-question drafts (never drops an OPEN- row) and never mutates an existing ledger row's id, kind, body, or provenance - pinned by tests.
- **Q5 clip marks (option A, owner-preferred)**: `bound_text` reworked into a clip helper whose mark lives outside the bounded text; typed `Claim` fields `text_clipped` + `original_len` and the same mark on the hypothesis; wire schema + converters round-trip the mark; pre-change briefs still load; the session records a `clipped_count` metric. The 400-char cap stays.
- **Q5 alternative (option B, ratification-gated)**: a clipped claim does not mint a confirmed ledger row and goes to the verify list instead - proposed next to option A; the delta commits to A until the owner rules.
- **Hypothesis guard (binding trailing decision)**: tests pin that confirming or correcting at the gate changes no claim's status; a gate correction goes through the normal extraction path with that turn stamped as the source of the extracted claims; the accepted `changed_materially` code predicate becomes the gate's re-proposal trigger (defined and unit-tested today, but never called).
- **Mode tuning (flagged, owner-directed)**: under `auto`, a ready brief shows a non-blocking notice with a refine-anyway control and the session proceeds to the interview (the brief still travels via handoff); under `always`, the dialogue runs even for a ready brief. This implements what the promoted spec's "readiness decides the path" already promises; today `auto` and `always` behave identically and readiness is never consulted.
- **Recorded, not fixed**: the objection-surfacing loop the spec's "Top objections are surfaced for response" promises is absent from the code - objections travel only as interview agenda seeds. Recommended as a separate change; the owner rules on it.
- No prompt or persona file edits, no `config.yaml` edit, refiner default stays off, no E2E run is scheduled.

## Capabilities

### New Capabilities

None - both capabilities already exist under `openspec/specs/`.

### Modified Capabilities

- `idea-refiner-dialogue`: the readiness-path requirement becomes mode-conditional (auto: non-blocking notice + proceed; always: dialogue); the optional-phase requirement's skip trigger is re-pointed to the triggers that exist (dialogue skip, auto notice); ADDED requirements for the notice shape, the gate-correction extraction guard, material-change re-proposal, and the dedupe-guard guarantee.
- `idea-brief-ir`: ADDED requirement for the clip mark (typed fields, wire round-trip, clip count, backward-compatible load).

## Impact

- Code: `src/ba_agent/idea_brief.py` (clip helper, Claim/IdeaBrief fields, wire models, converters), `src/ba_agent/idea_refiner.py` (call sites, hypothesis baseline), `src/ba_agent/workflow.py` (readiness path, gate-correction routing, handoff dedupe exemption), `src/ba_agent/schemas.py` (additive transition edge if the refine-anyway control lands), workflow text i18n (notice, en/es).
- Tests: `tests/test_idea_refiner_workflow.py`, `tests/test_idea_refiner_flow.py`, a config-default regression test.
- Data: persisted brief artifacts gain clip marks and a rendered-document clip count; pre-change state and brief files load unchanged. No migration, no config change, default off - existing sessions are unaffected.