# Instrument the provenance census, and re-base the coverage floors on measurement

## Why

`ground-interview-questions-and-coverage` was archived on 2026-12-02 with four things deliberately left open rather than
wished away (its task 6.4 dated note names each one):

1. **The provenance census cannot answer who labelled a row.** Over the December corpus pair, 36 of 659 claim-kind rows
   carry something other than `said`, and every one of them was labelled by the model classifying its **own** draft —
   word-matched by `_coerce_origin` (`src/ba_agent/schemas.py:546-555`) from prose containing
   `standard|convention|policy|regulator|industry|best practice`. The corpus-**off** leg minted **more** `standard` rows
   than the corpus-on leg (17 against 11) on a store of 0 chunks against 594. `claim_provenance`
   (`src/ba_agent/spec.py:5356`) reports the label and nothing about its channel, so a run record cannot distinguish a
   label a person stood behind from a label the model inferred from its own phrasing. Printed evidence:
   `docs/baseline/10-row-provenance-dec-pair.txt`.
2. **One lever moves two metrics.** `_claim_is_grounded` treats any non-`said` provenance as grounded and `lint_spec`'s
   ungrounded-claim finding reads the same rule, so both December legs report `claims_grounded == claims_total`
   (314/314 and 345/345): the self-label silences the check that would question it.
3. **The floors are configuration that was never re-based on reachability.** Replayed over every session store on the
   machine — 35 stores, 215 sessions, 100 substantive, 20 since the floors shipped, **2 distinct sessions clearing all
   four** (`docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.14, artifact
   `docs/baseline/10-floor-reachability-all.json`) — the binding floor is `nfr_categories`: legs with 80-115 numbered ids
   miss it at 7/19 while 1-2-row registers clear it at 14-16/19. Turning `coverage.enforce_targets` on would have blocked
   9 of the 11 finished legs and would still not be measuring coverage.
4. **A measurement-leg gap that is a harness defect, not a missing run.** The 2026-11-25 brief-rotation legs
   (briefs 0/1/2 × corpus on/off) exist only as logs because the chain script wipes each leg's state directory, and all
   six stopped at `summary`. The rotation cannot be censused from runs already paid for until legs survive.

## What Changes

- `claim_provenance` reports provenance **crossed with `source_channel`**, and a claim counts as grounded only when its
  origin is a stakeholder statement or a label with a channel behind it — so the grounded metric and the lint stop
  agreeing by construction.
- The `origin` the triage pass assigns is **persisted as an event**, so the classification is auditable without re-running
  a leg (0 of 513 events in the corpus-on store mention it today).
- The coverage floors are **re-based against measured reachability** and the values recorded with the measurement that
  justified them, rather than carried forward from a phase-2 guess.
- Retrieval for the **asking side** is counted like the gap and critic lanes (today `roles/interview.py:46` calls
  `context_block` directly and records nothing), and the vestigial `knowledge_chars` field is retired or wired — its two
  test pins are tautologies, since nothing in `src/` assigns the field.
- **No requirement is added for the stakeholder witness to receive retrieved conventions.** It is forbidden to, by design
  D4 option B, and that prohibition is already promoted in `knowledge-retrieval`.

## Impact

- Affected capabilities: `spec-traceability` (census and grounding rule), `functional-specification-document` (floors as
  configuration with a measurement obligation), `interview-elicitation` (ask-side telemetry).
- Affected code: `src/ba_agent/spec.py` (`claim_provenance`, `_claim_is_grounded`, `CoverageFloors`),
  `src/ba_agent/workflow.py` (event emission at triage), `src/ba_agent/roles/interview.py`,
  `src/ba_agent/config.py` + `config.yaml` (floor values), `src/ba_agent/schemas.py` (`knowledge_chars`).
- Depends on no live-model lane for everything except the one human-sourced leg, which is listed with its cost stated.
- Grounded in archived evidence: `openspec/changes/archive/2026-12-02-ground-interview-questions-and-coverage/tasks.md`
  tasks 5.2 and 6.4, and `docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.13, §5.13c, §5.14.
