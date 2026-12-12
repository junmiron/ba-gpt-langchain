# Measurement spike status: NOT RUN (falsifying rule untested)

Recorded 2026-12-11, recovered from session history after the scratch deletion.

## The rule

The explore doc (`docs/designs/2026-12-02-explore-post-update-consistency-review.md`)
proposed a falsifying spike, and owner feedback on the design draft (2026-12-10,
session `local-14ccd1c0…`, message 57717) required scheduling it:

> "Measure first. The explore doc proposed a falsifying spike that the draft never
> schedules. Run an offline pass over saved sessions, with an LLM judge as ground
> truth, and count how many real contradictions exist and how many the detectors
> catch."

Falsifying rule: if the deterministic detectors catch about 0 of the judge's real
contradictions, the semantic-conflict layer gets cut.

## Status: never executed

The design-phase record (message 58016, verbatim):

> "**Still needed per your feedback (not executed here):** measurement spike (real
> contradictions vs detectors), name as "change-impact report"/trim schema, …"

No later message in that session — or in the implementation session — ran it, and
the archived `design.md`/`tasks.md` cite only the day-zero determinism spike
(`day-zero-determinism-spike.md`), never a measurement spike. The archive had no
spike result to record because there was no result.

## Consequence for the shipped slice

- Slice 1 ships the deterministic detectors only: `section_changed`,
  `ledger_field_conflict`, `duplicate_agreement`.
- `semantic_contradiction` is a reserved kind with NO producer — the
  semantic-conflict layer was **deferred pending measurement, not cut by it**.
  The falsifying rule is untested. Any future model choice for a semantic layer
  must run the spike first (offline pass over saved sessions, LLM judge as ground
  truth, detectors-vs-judge count) before the layer ships.

## What DID run: the model bake-off (recovered)

The bake-off (message 58016) graded two candidates on the same Mode 3 revision
slice (findings F1-F3 applied to the Mode 3 section):

| Candidate | Model (family) | Output | Result |
|---|---|---|---|
| A | `nous / upstage/solar-mini4:free` | `reviews/bakeoff_solar_mini.md` (42 lines) | pass, exit 0 |
| B | `opencode-go / muse-ember-1.1-free` | `reviews/bakeoff_muse_ember.md` (28 lines) | pass, exit 0 (2nd try; 1st 180s timeout) |

Checklist (anchors kept, nothing invented, holes F1-F3 noticed, code-reality,
decision/rollback): both candidates passed all checks. Both converged on **Model A**
(non-blocking report, no engine/state-machine change) and rejected the v1 parking
gate. Muse was tighter on F2 ("edit while DELIVER/RUNNING, not `was_finished` =>
no 2nd advance needed"); Solar was more explicit about Model B's fail-closed
durable-record rule.

Different-family re-review: `basalt / Qwen4-35B-A3B` — verdict **REVISE**, findings
F1-F10 with code evidence, recommends Model A
(`reviews/mode3_rereview_qwen4_basalt.md`, 93 lines). Strongest-model one-step
(`opencode-go / deepseek-pro`) for the Mode 3 re-review: attempted twice, 300s
timeout each, 0-byte output — not completed.

Owner follow-up (message 58067) caught the shared mistake all three outputs made:
the diff compared **different byte lineages** (assembled pre-transform 290,863 B
vs shipped post-transform 272,218 B for the same content) — this became **D2**
(shipped-vs-shipped only, never across the transform). It also directed: record
the edit-while-parked wedge (the `was_finished` read-before-lock at `app.py:583`)
as a separate change with a test, not a guard in this slice — now owner
next-step #2.

## Provenance

Original files under `.scratch/changes/consistency-review/` (gitignored) were
deleted with the change per the lifecycle rule; `.scratch` was never committed
(`git log --all` on the path is empty). This note is recovered from session
`local-14ccd1c07664d9f474f65b4bf690f70657f9cdee9ea1520c7e910a97348c5440`
("Implement spec versioning and git design", 2026-12-10), messages 57717, 58016,
58067. Kept as evidence for future model choices — the README baseline-claims
rule applies: claims measured, not asserted.