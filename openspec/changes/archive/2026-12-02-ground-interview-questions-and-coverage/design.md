# Design — ground the interview's questions, its witness, and its coverage targets

## Context

Phase 2 (`openspec/changes/archive/2026-11-24-add-cpu-embedding-corpus-phase`) installed the pinned corpus, the CPU
embedding path and the start-up corpus precondition, and then measured four live `serve` runs (`docs/baseline/08-transplant-b-live-corpus-runs.md`):
the corpus did not lift coverage. Reading the code after that result — not before it — found why. Retrieval already
reaches three prompts: `roles/interview.py:42` (plan), `roles/interview.py:143` (next question), `roles/writing.py:54`
(section writer, and therefore also the revision path at `workflow.py:719`). It does not reach the three that decide
what is missing or supply facts: `HumanContext` / `prompts/human.md.j2` (witness, `workflow.py:291`), `GapContext` /
`prompts/gaps.md.j2` (`roles/analysis.py:354`), and the critic (`prompts/critic.md.j2`). `TriageContext` /
`prompts/triage.md.j2` deliberately has no block and keeps none.

Coverage is separately capped by two mechanisms that retrieval cannot fix: closure on budget
(`roles/interview.py:201`, `roles/interview.py:239`, `workflow.py:578`) and a single floor on one kind
(`spec.py:2763` `too_few_requirements`, fed by `review.min_functional_requirements: 5`).

## Decisions

*[Superseded in part 2026-11-28 by `9b6615b`, design D4 option B: retrieval joins the **gap analyst and the critic** only.
The witness was taken out of the lane on the evidence in `docs/baseline/08-transplant-b-live-corpus-runs.md` §3 — the
thin-answer problem is fixed by the persona plus the recent question/answer pairs, not by showing the simulator retrieved
conventions — and the `knowledge_block_chars_witness` knob was deleted. Decisions 1-2 are kept as written because they are
the reasoning that led there.]*

**1. Retrieval joins the witness, the gap analysis and the critic — and only those three.** `HumanContext`,
`GapContext` and `CriticContext` (`prompt_context.py:149`) each gain `knowledge_context: str = ""`, the same optional
field
`QuestionContext` and `SectionContext` already carry (`prompt_context.py:51-130`), rendered by the same
`KnowledgeService.context_block` the interview uses. Sizes: witness 1,200 chars, gap 1,600, critic 1,200. Rejected:
one shared size for all prompts — the witness's whole transcript is short (answers averaged 139–299 chars in the four
Transplant B arms) and a 2,200-char block would dominate it. Revert path: set the three configured sizes to 0 and the
templates' blocks render empty.

**2. The witness receives conventions, not facts, and its answer shape changes.** *(Superseded 2026-11-28: it receives no
conventions at all; the three answer shapes and the no-invention rule live on in the base persona, which is what the
re-cut spec promotes.)* `prompts/human.md.j2` currently
binds the witness to "facts stated in the project brief and captured facts" and tells it to say unknown otherwise —
the exact source of the 13-of-16 "Unknown; the brief does not state" answers. The block is labelled
`Reference conventions (standard practice, NOT statements by this stakeholder)`, and the witness is instructed to
answer in one of three shapes: accept the convention, reject it with a reason, or **not decided** plus the trade-off.
Rejection and not-decided answers are still answers: they enter the ledger as decisions/open items through the existing
triage path, never as facts. Rejected: letting the witness adopt conventions as facts, which would raise the register
count by manufacturing rows the stakeholder never gave — the failure `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md`
already names in the current product's drafted prose.

**3. Triage keeps no retrieved text, and gains an `origin` field instead.** `TriageContext` stays free of retrieved
text (WP2: triage is 34 % of logged model time; a retrieved block on 26 calls costs more than it buys, and retrieved
text in the extractor is how rows get invented). A convention-derived row is instead recognised where it is created:
the triage item schema gains `origin: Literal["said","confirmed","standard"] = "said"` and
`LedgerItem.provenance` — declared at `schemas.py:731`, read at `spec.py:1237`, `spec.py:1239`, `spec.py:3174` and
censused at `spec.py:3237`, **never assigned anywhere in `src/`** — is finally written from it. Rejected: a
post-hoc string-similarity pass matching ledger rows against corpus chunks, which would be unfalsifiable padding.

> Implemented (2026-11-25, task 5.1). "`origin` field" turned out to be three. The census this exists to satisfy counts
> `spec._CLAIM_KINDS` — constraint, assumption, decision, risk — and requirements are not among them, so the single
> field this decision names would have written provenance onto rows the census never reads and left task 5.2 failing
> for a reason invisible from the code. `origin` therefore sits on `RequirementDraft`, `RiskDraft` **and**
> `ConstraintDraft`. Assumptions and decisions still arrive as bare `list[str]`, so those two claim kinds cannot carry
> an origin at all and census as `said`; typing them is a wider change than this one, and the limit is stated in the
> schema rather than hidden. A prompt consequence worth recording: the three claim kinds are now extracted with an
> extra key, and `_coerce_origin` has to map the prose small models write into that key onto the three buckets.

**4. Evidence for closure is the ledger delta attributable to the subject.** `workflow.py:547-590` closes a subject
whenever no follow-up is queued. The check becomes: compare `len(state.ledger)` before and after the answer's triage,
and require the new rows to name the question (`LedgerItem.source_q`, `schemas.py:726`, already required by the
`ungrounded_claims` lint at `spec.py:3174-3175` (`provenance == "said" and not source_q`)). No new rows → the subject stays `pending` with
`notes = "open gap: N answers, no ledger row"` and the next gap round re-queues it. Rejected: a new
`SubjectStatus` value — `SubjectState.closed` (`schemas.py:706-708`) treats only `done`/`skipped`/`covered` as closed,
so a new value would silently re-open loops everywhere `closed` is read. The loop is bounded by
`interview.max_total_questions: 40`, not by the per-subject budget. Gap rounds are separately budgeted today by
`interview.max_gap_rounds: 2` and `interview.max_gap_questions_per_round: 3`; those are the knobs task 2.3 raises.

> Implemented (2026-11-25, task 4.1). "Nothing new landed" is measured as an unchanged **ledger footprint** — row count
> plus total acceptance criteria — rather than `len(state.ledger)` alone. `merge_triage` folds a restatement into the
> row it repeats (`LedgerItem.absorb`), which adds a criterion and no row, so a rows-only rule would have called a
> genuine refinement an empty answer and pressed the stakeholder again for something they had just improved. The
> budget-exhausted case closes the subject but keeps the marker, which the plan left unspecified; without it the loop
> re-asks a subject past its per-subject cap.

**5. Coverage floors are configured numbers; enforcement is a separate knob.** New `coverage:` section:
`min_functional: 25`, `min_non_functional: 12`, `min_metrics: 5`, `min_nfr_categories: 8`,
`enforce_targets: false`. Chosen over hard-coding the design's numbers so a small real project is not failed by the
tool, and over "always blocking" because the phase-1 blocker `too_few_requirements` already fires at 5 and a jump to
a blocking 25 in one step would make ordinary runs unusable. With `enforce_targets: false` a shortfall is a
`severity="warning", audience="user"` finding; with it on the same finding is a `blocker`, which `workflow.py:792-893`
either asks of the stakeholder or lists in the deliverable as unresolved. Revert path: raise every floor to 0.

> Implemented (2026-11-25, tasks 3.1-3.3). Two things the plan did not anticipate. **(a)** `deterministic_gaps` has to
> return the coverage lines *first*: the clarify phase keeps only `interview.max_gap_questions_per_round` gaps per
> round, and appended-at-the-end shortfalls were the first thing truncated — the floors existed and were still never
> asked. **(b)** `nfr_category_census` excludes `open_question` rows from the text it measures. Writing the shortfall
> into the open-questions register ("availability, performance, scalability are untouched") made the next round's
> census read those very categories as touched: a recorded gap had manufactured coverage.

**6. The category checklist is generated, and the generator refuses a short answer.** `scripts/nfr_categories.py`
extracts the numbered categories from the pinned NFR catalogue PDF text already in `corpus/pdf/` and writes
`corpus/nfr_categories.yaml`. It refuses to write when it finds fewer than the sources' own count. `corpus/manifest.json`
gains a `checklists` key that `KnowledgeService.corpus_block_reason()` (phase 2) reports when absent — deliberately
**not** an indexed document, so the 21 sources / 594 chunks measured in `docs/baseline/07-corpus-indexed-measurement.md`
stay the retrieval baseline (21 sources, 594 chunks, all 21 indexed).

> Implemented (2026-11-25, tasks 4.3-4.4). The design's estimate of the stick was wrong and low: the catalogue prints
> **19** numbered categories, and the list ends in Legal & Regulatory (p30), not Data Management (15th). Measured by
> `scripts/nfr_categories.py --print`; recorded in `tasks.md` 4.3. `min_nfr_categories: 8` therefore means "8 of 19",
> not "8 of 11" — a floor the plan never sized against a known denominator. The checklist lives in the manifest's
> `checklists` key and in `knowledge.nfr_checklist`, is hash-checked by `corpus_manifest.py check`, and the gate now
> halts a run whose manifest promises a checklist the disk does not hold.

> Implemented (2026-11-25, task 4.5). The gap round's candidate pool exposed a flaw in machinery phase 1 built for a
> different problem. `question_is_duplicate` compares **wording**, and a checklist-derived question differs from its
> siblings by exactly one noun: ten untouched categories produced **one** candidate, because "What has to hold for
> Availability in this system…" and "What has to hold for Backup in this system…" are ~93 % identical characters. The
> guard is right about a model re-wording a free-form question and wrong about template-shaped ones, so
> `question_is_duplicate` gained a `distinct_subjects=` exemption — two texts that each name one checklist entry and
> name *different* entries are not the same ask — and both the candidate pool and `workflow._already_asked` pass the
> generated checklist in. The live-run Q1/Q2 re-wording pair from the guard's own docstring stays caught; that
> assertion is in the new test file because the risk of this change is silently weakening the anti-repetition guard.

**7. The citation metric was built, falsified three times, and is demoted to a diagnostic.**
Phase 2's token-overlap rule scored 88.9 % for a run that never queried an index
(`docs/baseline/08-transplant-b-live-corpus-runs.md` §5), so it was replaced by corpus-exclusive vocabulary:
`scripts/elicitation_measure.py` takes corpus chunks minus every term in the other corpus-free arms' transcripts and
documents, minus every arm's questions and brief, and reports the share of an arm's answers carrying **at least three
distinct** exclusive terms. The required falsification then failed on its own instrument, twice: with run prose as the
only reference, the corpus-free control scored **55.6 %** (its index was empty); adding a BA reference — the AutoGen
`sample_session` baseline, `--reference`, 2,534 terms — drove all four arms to **0 %** while the eligible set still led
with ordinary English (`abilities`, `accordance`). A metric that cannot separate corpus-on from corpus-off runs cannot
gate anything, so grounding is gated instead by telemetry the product records about itself: `metrics["knowledge"]`
counts the blocks actually rendered per prompt kind with their character totals (task 2.1), which is 0 for the witness,
gap and critic prompts today because none of them carries a block. The citation column is still printed — a phase-3 arm
that cannot beat 0 % has demonstrably imported no corpus vocabulary — but no acceptance clause depends on it.

**8. Outcome is measured on the four-arm table, at two runs per arm.** The primary read stays what phase 2 used —
register ids by kind, categories covered, floors met, rows with acceptance, provenance split — each arm scored against
**its own** state database, because run-to-run variance was measured at 33 % and one run cannot support a behavioural
claim. `scripts/elicitation_measure.py` (task 1.1) is the successor of the phase-2 scratch driver and must reproduce
that arm's published numbers before any new number is trusted. "Register ids" here means rows the ledger owns
(`spec_stats.registers`), not ids printed in prose: the corpus-off arm printed 9 and owned 4.

## Measurement plan

Arms, live `serve` runs through the driver in `scratch/live_b.py`, ≥2 per arm:
`c0` = phase-2 code with the corpus on (already measured as b1/b2), `c1` = this change with the corpus on and
`enforce_targets: false`, `c2` = this change with the corpus on and `enforce_targets: true`, `c3` = this change with
the corpus off (`--no-corpus`, the isolation control). Recorded to
`docs/baseline/09-elicitation-and-coverage.md` plus `docs/baseline/09-elicitation-and-coverage.json`.
The change is not claimed effective unless `c1` beats `c0` on owned register rows by more than the run-to-run spread,
and the `c3` arm's exclusive-term score is 0.

## Out of scope for this change

The tiered section template and per-section word budgets (WP7, change 5); the claims/coverage reviewer's own
findings and repair loop (WP5, change 4); replacing the keyword witness with a persona holding per-topic answer banks
(WP8, change 5); the unexplained 0.017 MRR gap between `rank()` and the audit's fusion; and the deferred index wipe
in task 1.4 of the archived phase-2 change.
