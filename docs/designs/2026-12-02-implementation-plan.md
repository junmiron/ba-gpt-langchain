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

**Status — Track A executed on 2026-12-02, the owner's go in the same message as the E3-E5 rulings.**

| step | outcome | commit |
|---|---|---|
| A1 | 2.3 ticked with its three assertions and its `FakeGateway` scope limit named | `a680335` |
| A2 | both waves ran: five lenses + `egm-resolve` + the stage-8 re-audit on 6.4 (`scratch/goldfish/21-*`), three lenses + `egm-resolve` on 5.2 (`scratch/goldfish/22-*`) | — |
| 5.2 | ruled **R2 + R5** and ticked, with the limitation named in the box; verify clause amended with a dated bracket | `7a260f5` |
| 2.5 | **closed offline at zero lane cost** — the outstanding sweep half is `corpus_audit.py`, not a model leg (`docs/baseline/07-*` §4b) | `b6eff59` |
| A3 | prerequisite edits **(a)-(k)** applied as delta edits, plus dated supersession lines on the change's own record, plus the two-column producer print | `e6ac27a` |
| archive | **archived** as `2026-12-02-ground-interview-questions-and-coverage`: 8 requirements promoted (1 `functional-specification-document`, 5 new capability `interview-elicitation`, 2 `knowledge-retrieval`), with the promoted `knowledge-retrieval` Purpose rewritten in the same commit and the five citations repointed | `c8d709f` |
| A3b | **filed** as `openspec/changes/instrument-provenance-and-rebase-coverage-floors/` | this commit |
| A4 | withdrawn as a gate; kept as an option — see the owner's objection handled above | — |

The two rulings that changed the work: **E5** — `prompts/personas/human_oracle.md.j2` is an instrument for end-to-end and
demo legs and **does not change**; the elicitation requirement was re-cut around it. **E3/E4** — *"use the runs we already
have"*: replaying the offline instruments over all 35 stores replaced the November denominator (121/10/1 → 215/100/2-of-20,
`docs/baseline/10-*` §5.14) and closed task 2.5 without a single new leg.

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

**A3. Apply the ruling and archive** *(no model lane; ~90 min, repriced after the stage-8 re-audit — the prerequisite
set went from six edits to (a)-(k) across three capabilities, plus the record-supersession lines and the producer print)*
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

**A3-pre — the promote blockers, and they must be settled before the archive, not after.** The stage-8 re-audit of the
decision brief (`scratch/goldfish/21-stage8-zoom_out-v2.md`) found that the first cut of this paragraph aimed at the wrong
delta. The corrected prerequisite set is in
`scratch/goldfish/21-task-6.4-promote-decision-v3-amendments.md`, and every item below was re-verified in source:

- **(g) the requirement that actually fails** is the **first** requirement of this change's **`knowledge-retrieval` delta**
  (`specs/knowledge-retrieval/spec.md:3-13`): "…supply a bounded reference block to … **the stakeholder witness**, the gap
  analysis and the critic", with scenario "The three answer-side prompts carry a block" (`:9-13`). The tree has no
  `kind="witness"` call site anywhere in `src/`, `config.py:310-311` ships only `_gaps`/`_critic`, and `config.yaml:152-157`
  records that `knowledge_block_chars_witness` "had nothing left to size and was **deleted**". Drop the witness from the
  recipient list and scenario 1; keep scenarios 2 and 3. `interview-elicitation` keeps the witness-lane half (the persona's
  factuality duty and the prohibition). The promoted main spec is **not** part of this: it never mentions the witness, and
  its Purpose (`:7`) disclaims ownership of "which prompts consume it".
- **(h) one word, not a re-cut**, on the provenance requirement: "originates from a **retrieved** reference standard" →
  "…from **a reference standard the extractor labelled as such**" (`specs/interview-elicitation/spec.md:85-98`). Keep the
  propose-and-confirm transition — `workflow.py:943-979` puts rows already written `standard` to the stakeholder and
  `:440-447` restamps them to `confirmed` on acceptance (upgrade-only); §5.13 measures 7 such restamps. It is the only
  stakeholder-judged provenance event the product has, so the earlier plan to re-cut the trigger to "the extractor
  classifies its own draft's origin" is withdrawn.
- **(i) supersession lines on the change's own record**, or the archive will file the deleted witness design as shipped:
  `tasks.md` 2.1 (`:57-70`) and 2.2 (`:71-83`), the `witness 9 queries / 6,916 chars` metrics line
  (`openspec/changes/archive/2026-12-02-ground-interview-questions-and-coverage/tasks.md:414`), and
  `design.md` Decisions 1-2 (`:20-37`) all describe the block `9b6615b` (2026-11-28) removed. One dated line each, same
  commit as (c); annotate, do not rewrite.
- **(j) the candidate bank is checklist-driven, not retrieval-driven**: reword `specs/interview-elicitation/spec.md:51-55`
  to "the pinned reference-category checklist and, when the corpus is indexed, its question sets" — `config.py:304-307` keeps
  `corpus/nfr_categories.yaml` out of the index by design ("a measuring stick, not content to retrieve"), and the corpus-off
  leg reached 7/19 categories with 0 chunks. Say next to it that the **category axis is largely treatment-independent**,
  which is what §5.11's opposite-direction pair has been saying.
- **(k) name the single load-bearing session once, in P1**: `ba-20261201-170611-f4d40c` is the 1-of-10 floor-clearing
  session, the pair's corpus-on row and `c1`'s only finished leg — three claims, one session, and §5.13 records it as "not
  an arm leg".
- **Dedup against the promoted `spec-traceability`**: `openspec/specs/spec-traceability/spec.md:60-78` and `:90-99` already
  own the three-class claim vocabulary and the claims census in run metadata. The delta states only the new transition; its
  "The census reports the split" scenario goes, and the wording reconciles against `ORIGIN_FIELD_DESCRIPTION`
  (`schemas.py:539-543`).
- **Producer split as an artifact, not prose**: extend `scripts/row_provenance.py` with a producer column and regenerate
  `docs/baseline/10-row-provenance.txt` over the two December stores (the committed copy is the November pass, no producer
  column). The split underwrites the 5.2 tick, so it gets printed in the same commit.
- **E5 (owner, blocks the wording of one requirement)**: the elicitation clause "SHALL … state that the stakeholder has not
  decided" is forbidden by the persona both December legs ran on (`prompts/personas/human_oracle.md.j2:14`: "Never say 'we
  have not decided'…"), while the base persona permits it (`prompts/human.md.j2:16`). Author recommends dropping the clause
  and keeping the no-invention duty; the alternative is scoping the scenario to the base persona and labelling `oracle` an
  instrument.

**A3b. File the follow-on change** *(no model lane; ~30 min)* — **filed 2026-12-02 as
`openspec/changes/instrument-provenance-and-rebase-coverage-floors/`** (proposal + tasks + three delta capabilities; validates
strict). Its work packages: the honest home for what the measurement leaves open:
question budget against coverage floors, floor re-basing (P5), the citation ambition dropped from the elicitation clause,
task 6.5's `--simulate-all` brief-index rotation — whose first work package is **making those legs survive** (the
2026-11-25 rotation legs `b3_on_{0,1,2}` / `b3_off_{0,1,2}` exist only as logs because the chain script wipes each leg's
state directory, and all six stopped at `summary`: census the store with `scripts/arm_census.py` before the wipe, then run
n=3 per arm), and the provenance instrument: a
provenance × `source_channel` split in `claim_provenance` (`src/ba_agent/spec.py:5369`), persisted triage `origin`, and a
decision on the vestigial `knowledge_chars` field (`schemas.py:1179` declares it, **nothing in `src/` assigns it**, which
makes `tests/test_claim_provenance.py:318`/`:349` tautologies and `:350`'s `knowledge_witness_queries` lookup read a key no
production code writes — retire it with `tests/test_config_audit.py::test_no_config_field_is_dead` as the precedent, and pin
the prohibition with the assertions that can actually fail: `tests/test_elicitation_prompts.py:114` and the absent
`kind="witness"` call site). Also: route the asking side's block through `answer_context(kind="interview")` —
`roles/interview.py:46` calls `context_block` directly and records nothing, so the delta's "the asking side keeps what it
already had" scenario is currently untelemetered.

**A4 — withdrawn as a gate, kept as an option** *(model lane, ~4-7 lane-hours per pair; **0 lane-hours for this promote**)*.
The owner's objection, 2026-12-02: "you keep waiting on runs — use the runs we already have, these points are from November
and we did a lot of runs since." Checked against disk, that objection is correct and it changes this item. Every session
store on the machine — **35 stores, 215 sessions** — was replayed offline through `scripts/floor_reachability.py` (no model
call, minutes), and the artifact is committed as `docs/baseline/10-floor-reachability-all.json`; the reading is
`docs/baseline/10-coverage-floors-and-grounded-questions.md` §5.14. Consequences:

- **The reachability number the decision was resting on is replaced.** `1 of 10 substantive` (six stores, chosen in
  November) becomes **2 distinct clearing sessions of 20 substantive sessions recorded since the floors shipped** — one of
  which (`ba-20261130-203440-1f8f3c`, the 30 Nov deliverable-lane oracle leg: 123 FR / 99 NFR / 117 KPI / 9 of 19 cats on a
  971-character brief) was never in this change's evidence at all. So `enforce_targets: true` would have blocked **9 of the
  11 finished legs**, not every run: P1's "reachable but not yet a gate" reading is on firther ground, not weaker ground.
- **The floor set, not the boolean, is the finding.** Over those 20 sessions the binding floor is `nfr_categories`: three
  legs with registers of 80-115 ids miss **only** categories (7/19), while two legs with 1-2 FR rows clear categories at
  14-16/19. That is a mis-specified floor set, and it is now measured on 20 sessions rather than 10 — so **P5 (re-base the
  floors) moves to the front of the follow-on change (A3b)** instead of trailing it.
- **6.5's rotation does not need to be re-run to be understood.** The rotation already ran on 2026-11-25 — six legs,
  briefs 0/1/2 × corpus on/off (`scratch_e2e/b3_on_{0,1,2}.log`, `b3_off_{0,1,2}.log`; sessions `-2f1af3`, `-aa88bc`,
  `-667b7c`, `-a1fcf5`, `-b80351`, `-c21662`) — and the chain script wipes each leg's state dir, so only the logs survive
  and all six stopped at `summary`. That is the actual reason those legs cannot fill a 6.2 cell, and it is a harness
  defect, not a missing measurement. A3b's first work package is therefore **"make the rotation's legs survive"** (stop
  wiping; census the store before it goes, with `scripts/arm_census.py`), and only then n=3 per arm — at which point the
  existing b3 logs set the ceiling on what a repeat buys.
- **E4 is closed at zero cost.** Task 2.5's outstanding half was a `scripts/corpus_audit.py` chunk-size sweep, not a model
  leg: three sizes over one reused state directory, exit 0 each, every cell reproducing the 2026-11-24 table to three
  decimals. Ticked; reading in `docs/baseline/07-corpus-indexed-measurement.md` §4b.

New legs are now spent only where an existing store cannot answer the question, which for this change means one thing:
a leg with a **human**-sourced answer (5.2's residue, A3b's instrument).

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
