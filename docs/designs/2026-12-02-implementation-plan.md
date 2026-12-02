# Implementation plan — 2026-12-02, for approval

Scope: the queued work on `ground-interview-questions-and-coverage`, the four changes the three explore
sessions proposed, and the housekeeping needed to leave the tree clean. Nothing below is started until you say
which lines to run. Model-lane time is marked, because this machine has one served model at
`127.0.0.1:47831/v1` with `max_concurrency: 1` and everything else serialises behind it.

## Where things stand

| item | state |
|---|---|
| Label-markup fix (`fix-diagram-label-markup-in-reader-text`) + the diagram pair | applied, archived 2026-12-02, `deliverable-qa` promoted (6 requirements) |
| The oracle corpus on/off pair | two finished legs at one footing, preserved and scored (`904d283`, `905813b`) |
| Task 2.3's behavioural test | written, 3 tests passing in 21 s (`tests/test_gap_round_allowance.py`); full suite running; not yet committed or ticked |
| Explore briefs | three written to `docs/designs/2026-12-02-explore-*.md`, corrected (the `diagram_split.py` and `server/app.py` path errors) |
| EGM on the 6.4 decision | wave 1 running: `design_critic`, `structural`, `zoom_out` over `scratch/goldfish/21-task-6.4-promote-decision.md` |
| EGM on the 5.2 ruling | target written (`scratch/goldfish/20-task-5.2-provenance-ruling.md`), not yet dispatched |
| Scheduled explore jobs | all three fired and their output is committed-pending as the three briefs |

## Track A — close `ground-interview-questions-and-coverage`

Order matters: A1 lands first, A2 needs the EGM verdicts, A3 is the consequence.

**A1. Commit and tick 2.3** *(no model lane; minutes)*
Commit `tests/test_gap_round_allowance.py` once the full suite confirms green, and tick 2.3 with a dated note
naming the three assertions: a subject that spent its first-pass allowance is still asked about in a gap round; a
5-question round buys strictly more distinct asks than a 3-question round on the same fixture; the
`max_total_questions` ceiling still stops the loop and the asks it refuses land in the open-questions ledger.
The note will say the tests run against `FakeGateway`, so the round allowance is asserted on both branches — the
model's own list (`roles/analysis.py:586`) and the deterministic fallback — rather than on a live analyst.

**A2. EGM on the two open rulings** *(no model lane for the product; uses the lane for the reviewers; ~40-70 min wall)*
- **5.2 (the provenance census).** Wave: `zoom_out`, `comprehension`, `design_critic` over the ruling brief, then
  `egm-resolve` to classify each disposition. The evidence is measured: 15 of 314 non-`said` on the corpus-on leg,
  21 of 345 on the corpus-off leg, with two `confirm`-kind questions per leg and the restamp producer at
  `workflow.py:936-960` / `schemas.py:1181`. The wrinkle the ruling has to face: every non-`said` row carries
  `source_channel="simulated"`, so the confirming stakeholder was a model.
- **6.4 (promote / split / spend / stay open).** Wave 1 ran (`zoom_out`, `structural`, `design_critic`); it beat my
  recommendation on three points, recorded in `scratch/goldfish/21-resolution-log.md` and folded into the decision brief
  **v2** (`scratch/goldfish/21-task-6.4-promote-decision-v2.md`): the elicitation delta's citation clause is narrowed
  (0 of 37 live gap asks carry the catalogue stem), the coverage requirement's **title** is renamed from "The register
  *meets* coverage floors" to "The register *is checked against* coverage floors" (its body was always check-and-warn),
  and **P5** — re-basing the floors themselves — joins the option set. P1 (promote, keep `coverage.enforce_targets:
  false`, archive with named waivers on 6.2's unfilled cells) still stands; P2 (split) is rejected because the coverage
  requirement is a check-and-report contract that every measured leg satisfied.
Outcome either way: `tasks.md` gains dated Status notes, and 2.5 gets ticked with the test that already exists
(`tests/test_pinned_corpus.py::test_retrieval_on_a_closed_store_is_counted_as_a_refusal`).

**A3. Apply the ruling and archive** *(no model lane; ~45 min)*
Dated annotations on 2.5, 5.2, 6.2 (which cells of the 3x2 matrix stay empty, in the strong form — `c2` never reached
`done` at any footing or cap — and what that leaves unproven), 6.4 and 6.5 (explicit deferral). 6.4's gate text says
"archive only if 6.2/6.3 were run": **6.3 is already ticked** (`docs/baseline/09-elicitation-and-coverage.md` + `.json`,
committed 2026-11-24, verdict written as a negative result), so that gate turns on 6.2 alone. The 6.2 note must also carry
the qualification `style` caught: of 6.2's six cells, **two** have a finished leg and `c1`'s is **borrowed** —
`ba-20261201-170611-f4d40c` is, in §5.13's words, "not an arm leg … it is the deliverable-lane oracle run of
`docs/baseline/17-*` … recorded here as evidence rather than re-run". Then the delta edits the
review produced (the (b) clause narrowing and the (a) title rename), then
`openspec archive ground-interview-questions-and-coverage -y` if the verdict is promote. The eight delta requirements
count out as `interview-elicitation` 5 (new capability, with its own `## Purpose`), `knowledge-retrieval` 2,
`functional-specification-document` 1 — v1 of the decision brief had the last two the wrong way round. Two archive-time repairs ride in the same commit: rewrite
`openspec/specs/knowledge-retrieval/spec.md`'s **Purpose**, which today ends by naming this change as "the open gap it
does not yet reach" (`:8-11`) — `openspec archive` ignores a delta Purpose once the capability has one — and sequence
against `add-reviewer-confirmation-session`, the other open change editing
`functional-specification-document`. Gates afterwards: `openspec validate --all --strict`,
`scripts/doc_link_check.py`, the full suite.

**A3-pre — a promote blocker found after the review wave, and it must be settled before the archive, not after.** Two of
the five `interview-elicitation` delta requirements assert a witness lane that design D4B removes by construction: the
scenario "the rendered witness prompt **carries a labelled reference-conventions block**"
(`specs/interview-elicitation/spec.md:68-83`) and the trigger "**WHEN** the witness confirms a retrieved reference
convention" (`:85-98`). The tree renders the stakeholder prompt with no such block (`workflow.py:529-545`) and
`tests/test_elicitation_prompts.py:114` asserts `knowledge_context` is not a field of the `human` prompt contract;
`tests/test_claim_provenance.py:334-352` asserts the lane gets nothing even with a corpus indexed. So the delta text needs
a fourth amendment — promote the prohibition instead of the mechanism, and re-cut the provenance requirement's trigger to
the extractor's own origin classification. Full argument in `scratch/goldfish/21-task-6.4-promote-decision-v2.md`
recommendation (f).

**A3b. File the follow-on change** *(no model lane; ~30 min)* — the honest home for what the measurement leaves open:
question budget against coverage floors, floor re-basing (P5), the citation ambition dropped from the elicitation clause,
task 6.5's `--simulate-all` brief-index rotation (n=3 per arm) as its first work package, and the provenance instrument: a
provenance × `source_channel` split in `claim_provenance` (`src/ba_agent/spec.py:5369`), persisted triage `origin`, and a
decision on the vestigial `knowledge_chars` field (`schemas.py:1176-1179` describes a writer that no longer exists;
`tests/test_claim_provenance.py:318` and `:349` pin the value at 0 by design).

**A4** *(model lane, ~4-7 lane-hours per pair, not 3.5 h)*: the `c2` enforce-on twin pair, a second leg per arm, or 6.5's
rotation. Only if the review rejects P1's "waive 6.2" move; the dec-1 pair is already leg 1 of 6.5's plan.

## Track B — the four captured explorations, in the order the briefs argued for

**B1. `fix-remote-diagram-renderer-lane`** *(small, no model lane; ~1-2 h)*
`diagram.validator_url` currently lets an unnormalised remote SVG **win** (`roles/diagram.py:51` runs
`render_svg(code, cfg.validator_url)` first and only falls back to `mmdc` if it returns nothing), and the remote
path skips root normalisation and cannot pass the CR-01 `htmlLabels:false` flags — so enabling Kroki today breaks
the PDF lane by construction, since `qa.py` hard-fails `<foreignObject>` labels. The change: make the endpoint a
validator (verdict used, local SVG kept) or a normalising renderer, and report renderer provenance. Deltas:
`deliverable-rendering`, `deliverable-qa`.

**B2. The two diagram spikes, before any BPMN/C4 change** *(~1 h, needs Docker up, no model lane)*
Spike 1: POST `tests/fixtures/diagrams/tall_flowchart.mmd` to a local Kroki + `kroki-mermaid`, check for
`<foreignObject>`, whether Kroki's `options` map can set `htmlLabels:false`, and whether root normalisation fixes
its geometry. Spike 2: one C4-PlantUML and one small BPMN definition through `element_boxes`, the `qa.py`
`<text>`/`<use>` checks and a Typst render, confirming the labels survive into the PDF text layer. Both write a
short evidence file under `docs/baseline/`; neither touches product code.

**B3. `add-deliverable-version-history`** *(no model lane; ~half a day, mostly the spike)*
Store migration v4 `document_versions(session_id, version, review_rounds, sha256, markdown, created_at)` recorded
at the review/deliver boundaries (not blindly at all four `state.spec_markdown =` sites),
`approved_document_sha256` stamped at approval into `metadata.json`, and a section-level diff over two recorded
versions. New capability `deliverable-versioning`; touches `functional-specification-document`,
`spec-traceability`, `deliverable-qa`. Preceded by an offline determinism spike over all 29 stored sessions
(assemble twice, byte-compare, `date.today()` aside) — that one probe also produces the demo for B4.

**B4. `add-post-update-consistency-review`** *(depends on B3; ~1 day + one offline adjudication spike)*
Impact-closure re-check instead of a whole-spec sweep, a two-statement conflict finding shape (`value`,
`coverage`, `staleness`, `placement`), a changed-section list from recorded versions, and the post-sign-off reopen
lane (`server/app.py:558-562`, the one update path that bypasses the final gate) wired through a lite gate.
Advisory by default, following the `coverage.enforce_targets` precedent. New capability `consistency-review`.

**B5. `add-bpmn-c4-diagram-kinds`** *(large; blocked on B1+B2 and on your answers; not this week)*
Four capabilities, not three — the brief found the missed one: `spec-traceability`, because
`_step_link_verdicts` and the derived process-step rows are per-Mermaid-grammar. The `DiagramDraft.diagram_type`
literal (`schemas.py:1006`), both prompt templates, `validate_mermaid`'s repair ladder and the `.mmd` bundle
contract all say "Mermaid".

## Decisions I need from you

1. **Track A2's 5.2 ruling** — accept the Goldfish verdict, or pre-rule: does a `confirmed` label obtained from a
   simulated stakeholder discharge a task about what "the stakeholder confirmed"?
2. **Track A3** — promote-and-archive (P1) or split-the-floors-out (P2)? I will not archive without your word.
3. **Track B ordering** — B1 alone, B1+B2, or B1+B2+B3 (versioning first is the sequence both sibling briefs
   argued for independently).
4. **Two facts only you know:** whether an always-on Docker stack is acceptable as the diagram e2e prerequisite on
   this box, and whether BPMN/C4 are meant to *supplement* or *replace* the current flowchart/sequence trio.
5. **B4's semantics fork** (also asked by B3): does confirming an update after sign-off re-seal the document
   (`approved_document_sha256` moves) or amend it in place?

## What is not in this plan

No live legs beyond A4 if you ask for it; no HTML print-parity work (withdrawn 2026-12-01 by the lane ruling); no
migration of the 84 stored `deliverable.html` bundles from before the label fix (the fix is forward-only, and that
population predates the wrapper that caused it).
