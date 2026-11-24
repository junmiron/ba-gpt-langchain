# Ground the interview's questions, its witness, and its coverage targets

## Why

Phase 2 shipped the pinned reference corpus and proved it does not yet lift coverage. Transplant B measured four
live `serve` runs against their own state databases: numbered register identifiers came to **30** in the transcript
control (run #10), **3** and **4** in the two corpus-on runs, and **9** in the corpus-off control — of which only **4**
were rows a ledger actually owns, the other five being prose the run's own lint rejected as
`drafted_identifiers_invented` (NFR-002…NFR-006). Coverage floors therefore count register rows, not printed ids.
13 of 16 simulated
stakeholder answers in the corpus-on run began "Unknown; the brief does not state"
(`docs/baseline/08-transplant-b-live-corpus-runs.md` §4). The cause is now read out of the code rather than guessed:
retrieval reaches the **asking** side (`roles/interview.py:42` plan, `roles/interview.py:143` next question,
`roles/writing.py:54` section writer) and not the side that **supplies facts or finds holes** — the stakeholder
simulator (`workflow.py:291-296` + `prompts/human.md.j2`, bound to "facts stated in the project brief and captured
facts"), `analysis.gap_analysis` (`roles/analysis.py:354-368` + `prompts/gaps.md.j2`, no corpus block and no
candidate bank) and the critic (`prompts/critic.md.j2`, "Never invent missing information yourself").

Two further mechanisms cap coverage independently of retrieval. A subject is closed on the **question budget**, not
on evidence: `roles/interview.py:200-201` returns `covered=True` when the budget is exhausted, `roles/interview.py:230-239`
treats a failed coverage probe as covered, and `workflow.py:576-580` sets `subject.status = "done"` whenever no
follow-up is queued — whether or not the answer produced a single ledger row. And coverage is only floored on one
kind: `config.yaml` sets `review.min_functional_requirements: 5`, `lint_spec` (`spec.py:2726`) raises `too_few_requirements` at `spec.py:2763`
for functional rows alone, and `spec.py:3224-3242` counts the register without ever comparing it to a target — while
the approved design's quality goal (`TFM_BA_GPT/examples/sample_session`: 66 FR rows, 453 register rows) needs
dozens.

## What Changes

- **Retrieval reaches the answering and gap-finding prompts.** `prompts/human.md.j2`, `prompts/gaps.md.j2` and
  `prompts/critic.md.j2` each receive a bounded `knowledge_context` block; the ledger-extraction prompt stays without
  one (design WP2: triage is 34 % of logged model time and must not mint rows from retrieved text).
- **The witness answers about conventions, not invented facts.** Its block is labelled as reference practice; it may
  confirm, reject or defer a convention, and where the brief is silent it must say the stakeholder has not decided
  and name the trade-off, which the interview turns into an open item rather than a fact.
- **A machine-readable coverage checklist extracted from the corpus**: `corpus/nfr_categories.yaml`, built by
  `scripts/nfr_categories.py` from the pinned NFR catalogue PDFs, listed in `corpus/manifest.json` so the corpus gate
  already installed in phase 2 refuses a project whose checklist is missing.
- **Coverage floors per register kind**, advisory by default and blocking when a guided run asks for it:
  `coverage.min_functional: 25`, `coverage.min_non_functional: 12`, `coverage.min_metrics: 5`,
  `coverage.min_nfr_categories: 8`, and a KPI row must state baseline, target, owner and cadence. A new lint names
  exactly which floors and which categories fell short; `enforce_coverage_targets: false` keeps it a warning.
- **Unmet categories become questions, sourced from the corpus.** `gap_analysis` gains a candidate bank: the
  catalogue categories and the corpus question sets, filtered against `interview.previous_questions(state)` so a
  standard already settled is not asked twice.
- **Subjects close on evidence.** Closure requires that the answer produced ledger rows for that subject; otherwise the
  subject is recorded as a gap, the shortfall queues a required question, and the coverage probe's failure path stops
  claiming coverage. Gap rounds get a larger per-subject budget while the absolute ceiling (`max_total_questions`)
  stays.
- **Corpus-sourced standards say so.** `LedgerItem.provenance` (declared at `schemas.py:731`, read by `spec.py:1237`,
  `spec.py:1239` and `spec.py:3174`, never assigned anywhere in `src/`) is finally written: a standard the stakeholder
  confirmed enters as `confirmed` or `standard`, and the census in `claim_provenance` shows the split.
- **A citation metric that can fail.** A corpus-exclusive term set (terms that appear in the corpus and in no
  corpus-free answer) replaces the token-overlap rule that scored 88.9 % for a run which never queried an index.
  Its falsification case is a required test.

## Capabilities

- `interview-elicitation` (**new**): evidence-based subject closure, gap-round budget, corpus-sourced candidate
  questions, the witness's convention-not-fact contract, and provenance for corpus-sourced rows.
- `knowledge-retrieval` (added): retrieval reaching the witness / gap analysis / critic, and the pinned corpus
  gaining its machine-readable category checklist.
- `functional-specification-document` (added): coverage floors per register kind and the finding that names the
  shortfall.

No requirement is MODIFIED: nothing in this change alters a behaviour the four promoted main specs already require.

## Impact

Code: `prompts/human.md.j2`, `prompts/gaps.md.j2`, `prompts/critic.md.j2`, `src/ba_agent/roles/interview.py`,
`src/ba_agent/roles/analysis.py`, `src/ba_agent/workflow.py`, `src/ba_agent/spec.py`, `src/ba_agent/config.py`,
`src/ba_agent/knowledge.py`, `src/ba_agent/schemas.py`, `src/ba_agent/roles/README.md`, `config.yaml`.
New: `scripts/nfr_categories.py`, `corpus/nfr_categories.yaml`, `scripts/elicitation_measure.py`,
`tests/test_elicitation_coverage.py`.
Measured baseline carried forward: `docs/baseline/07-corpus-indexed-measurement.md`,
`docs/baseline/08-transplant-b-live-corpus-runs.md` and `docs/baseline/08-transplant-b-measurements.json`; the new
record is `docs/baseline/09-elicitation-and-coverage-measurement.md`.
Cost: three more retrieved blocks per pass, sized 1,200–1,600 chars each against a writer prompt measured at
26,792–27,369 chars per call (`docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md` §5); the number of
witness calls per run is measured, not assumed (16–27 in the four Transplant B arms).
Behaviour risk: closing subjects on evidence asks more questions per run, so the absolute ceiling
(`max_total_questions: 40`) becomes the binding limit and is re-measured in this change rather than tuned blind.
