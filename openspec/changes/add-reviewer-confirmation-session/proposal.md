# Proposal

## Why

Finished sessions ship documents drowning in TBD placeholders (135 in a recent
run against an anchor of 5) while the open-question register that records those
gaps is write-only — nothing ever re-asks them, and reviewer-found gaps never
reach the customer once the interview question budget is spent. The approved
EGM design (`scratch/goldfish/design_draft.md`, brief `concepts_brief.md`,
evidence `hypothesis_evidence_v2.md`) fixes the re-asking half of this: after
normal review closes, a bounded **confirmation session** asks the unresolved
TBD/open-question items to the customer one at a time — the behavior the
autogen baseline achieved via its `NEEDS_INFO` re-ask loop.

## What Changes

- New review-phase **confirmation session**: seeds questions from unanswered
  open-question register rows, asks them one at a time through the existing
  question queue, accumulates answers, then runs one bounded fix pass
  (regenerate only touched sections) before review closes.
- New single behavior switch `review.confirmation_session` with three budget
  parameters (`confirmation_max_questions`, `confirmation_max_draft_cycles`,
  `confirmation_deadline_minutes`); shipped default and budget values are set
  only after the Phase-0/4/5 measurements, per pre-registered decision rules.
- Confirmation questions are exempt from the interview ceiling and draw on
  their own budget, marked by a new optional `budget_class` field on question
  state (no enum-member changes; rollback-safe).
- Open-question register rows gain a lifecycle (`open` → `asked` → `answered`)
  and a best-effort fill target; answered rows stop rendering in the Open
  Questions and Gaps section.
- `review.tbd_only_final_round` is retired: kept as a deprecated alias that
  maps onto `confirmation_session` with a logged warning; its substring TBD
  filter is deleted. **BREAKING** for configs relying on the old flag's
  TBD-subset semantics (behavior becomes the full confirmation loop).
- Canonical gap counters and review close-cause stamp exported in run
  metadata (`questions_interview` / `questions_confirmation` split; total
  `questions` unchanged).
- New offline instruments under `scripts/`: canonical gap counters, ceiling
  post-mortem over stored sessions, TBD/open-question overlap census, and a
  resumed-session fill probe; `e2e_lmstudio.py` gains `--persona-file`.
- Out of scope (per design Non-Goals): persona changes to
  `prompts/human.md.j2`, elimination-at-source TBD ids, per-cell atomization,
  raw-TBD-count scoring, any new `Phase` enum member.

## Capabilities

### New Capabilities

- `confirmation-session`: post-review elicitation of unresolved TBD and
  open-question items — seeding, one-at-a-time asking, its own budgets,
  ceiling exemption, stop rules, traced closure, and telemetry.

### Modified Capabilities

- `functional-specification-document`: Open Questions and Gaps section gains
  register lifecycle requirements — answered rows are excluded from the
  section, and residual items keep identifiers that trace to the Q/A that
  closed or failed to close them. (Existing "Open questions are uniquely
  numbered" requirement is unchanged; lifecycle filtering is an added
  requirement.)

### Interaction note (conflict surfaced, not silently resolved)

The in-flight change `ground-interview-questions-and-coverage` owns a pending
`interview-elicitation` requirement that an "absolute per-session ceiling on
questions asked remains enforced." This change exempts
`budget_class="confirmation"` questions from that ceiling while giving them a
stricter own-cap. If that change archives with the ceiling worded absolutely,
its wording must gain the confirmation-class carve-out at archive time.

## Impact

- Code: `src/ba_agent/workflow.py` (entry check, seeding, drain branch,
  deferred fix pass, stop rules, telemetry, retire `tbd_only_final_round`),
  `schemas.py` (optional fields: `QuestionState.budget_class`,
  `LedgerItem.status/target`, `ConfirmationState`), `config.py` + root
  `config.yaml` (switch + budgets + alias; `config_drift()` pairing),
  `spec.py` (section-14 filtering), `export.py` (counter split, close cause),
  `server/app.py` (pass-through field only).
- Tests: new `test_confirmation_session.py`,
  `test_confirmation_state_compat.py`, `test_confirmation_migration.py`,
  `test_confirmation_off_regression.py`; `tests/conftest.py` budget fixture.
- Tooling: `scripts/gap_counters.py`, `scripts/ceiling_postmortem.py`,
  `scripts/tbd_openquestion_overlap.py`, `scripts/fill_probe.py` (new);
  `scripts/e2e_lmstudio.py` (extend).
- Data: stored session JSON gains optional fields only — old sessions load on
  new code unchanged; new sessions load on old code under existing tolerance;
  no migration of past sessions.
- Benchmark follow-on (separate live phase, gated by this change's offline
  gates): arms A–D + no-ceiling instrument D2, report at
  `docs/baseline/11-confirmation-loop-benchmark.md`.
