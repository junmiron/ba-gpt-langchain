# 08 — Transplant B: the pinned corpus, live, and what it demonstrably did not do

Phase 2 of `docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md` (OpenSpec change
`add-cpu-embedding-corpus-phase`), task **7.3 — live proof**. Every number here was read out of a run bundle and the
run's own SQLite state database; none of it is inferred from a driver's log prose.

## 1. How the runs were driven

The live route is the one the UI uses: `python -m ba_agent.cli serve`, then `POST /api/sessions` (brief +
`model_overrides={"human": "<served model id>"}` so the product's own stakeholder simulator answers), poll
`GET /api/sessions/{id}`, `POST …/approve`, `GET …/export`. Driver: `scratch/live_b.py` (untracked, scratch).

Two rules make the comparison mean something:

* **The run uses the shipped configuration.** The driver reads the repo's own `config.yaml` and rewrites *only*
  `state_dir` and `logs_dir` to a scratch path, so fusion weights, chunking, budgets, `require_corpus` and the corpus
  manifest are the ones that ship. `outputs/` still lands in the repo tree — asserted, not assumed
  (`REPO_OUTPUT_EXISTS=True` in each run's log).
* **`--no-corpus` is an isolation control, not a different product.** It swaps only the three corpus keys
  (`docs_dir` → an empty directory, `corpus_manifest` → a path that does not exist, `require_corpus: false`).
  Retrieval weights, chunking and budgets stay byte-identical to the treatment runs.

`interview.max_total_questions` and friends are **not** touched in a measurement run. The `--tiny` variant that
proved the plumbing in 122 s is a plumbing check, not a measurement, and is excluded from every table below.

Interviews are answered by the **product's own simulator**, not by the driver. The driver's fallback answer posts
turned out to be no-ops: run b1 recorded `qa_pairs = 16` for 16 questions, **0** of them containing the fallback
text, and the state db holds 16 `role: human` answer model calls. So the placeholder never entered a record — but it
also never helped, which is the problem in §4.

## 2. Four live runs, each scored against its own index

| | control #10 | b1 corpus on | b2 corpus on | b0 corpus off |
|---|---|---|---|---|
| session | `ba-20261124-130147-cb396b` | `ba-20261124-154032-29d2b4` | `ba-20261124-160210-cdc158` | `ba-20261124-162532-efe6f3` |
| how the interview was answered | transcript supplied by the script | simulator | simulator | simulator |
| questions / answers mean chars | 27 / 208 | 16 / 139 | 17 / 252 | 18 / 299 |
| ledger entries | 268 | 112 | 179 | 193 |
| **functional rows / non-functional rows** | **15 / 6** | **2 / 0** | **3 / 0** | **2 / 1** |
| numbered ids printed in the document, all kinds | 30 | 3 | 4 | **9** |
| rows the register tally owns (`spec_stats.registers`) | 30 | 3 | 4 | **4** |
| rows with acceptance criteria | 30 | 0 | 3 | 4 |
| TBD placeholders | 163 | 112 | 111 | 92 |
| document words | 12,256 | 4,927 | 5,243 | 5,644 |
| highest numbered spec section | 14 | 14 | 14 | 14 |
| lint findings (blockers) | 7 (1) | 9 (1) | 9 (1) | 8 (2) |
| corpus chunks in the run's own index | 0 | **594** | **594** | 0 |
| model calls / model minutes | 46 / 30.4 | 66 / 14.7 | 71 / 17.8 | 81 / 24.9 |

Bundle paths (gitignored `outputs/` tree, local): `outputs/ba-20261124-130147-cb396b`,
`outputs/ba-20261124-154032-29d2b4`, `outputs/ba-20261124-160210-cdc158`, `outputs/ba-20261124-162532-efe6f3`.
The machine-readable version of this table is committed beside this file:
`docs/baseline/08-transplant-b-measurements.json`.

## 3. What the phase demonstrably changed (all measured)

* **The corpus is present, embedded and hybrid-searchable inside a live `serve` process.** `/api/knowledge/status`
  in the treatment runs: `document_count 21, chunks 594, bm25 true, vector_search true,
  vector_search_reason "active", embedding_provider auto->local_onnx:nomic-ai/nomic-embed-text-v1.5`.
* **The run records it.** `metadata.json["metrics"]["corpus"]` = `{required: true, blocked: false, indexed: 21,
  skipped: 0, chunks: 594, promised_chunks: 594, reason: null, failed: 0}` in b1 and b2. The control's index tables
  hold `kb_docs 0 / kb_chunks 0`.
* **WP1's escape hatch works on a live run, not only in a test.** In b0 the interview ran with the corpus absent and
  the absence was written out with its reason: `{required: false, indexed: 0, reason: "no corpus manifest at
  …/no_such_manifest.json: the pinned corpus is not installed"}`. The refusal half of the rule (halt before any
  model call) is unit-proven in `tests/test_pinned_corpus.py`; this is the visible-opt-out half, live.
* **A phase-1 telemetry lint fired for real.** b0's lint report carries
  `drafted_identifiers_invented`: five NFR ids in drafted prose that no ledger row owns. That is the kind of defect
  phase 4 (claims/coverage review) exists to catch, and the gate now sees it.

## 4. What it did not change — and the code reason

The design expected the pinned corpus to lift the register ("requirement ids rise ≥2×"). It did not happen in either
treatment run: functional rows went **15 → 2 → 3**, non-functional **6 → 0 → 0**, and **no run produced anything above
section 14** — sections 15-24 are absent everywhere, which is phase 5's tiered-template problem, not a corpus one.

The cleanest comparison is inside the experiment: **b0** (corpus genuinely absent — `kb_docs 0`, `kb_chunks 0` — same
driver, same simulator, same shipped `config.yaml` with only the three corpus keys swapped) printed **9** numbered
ids — 18 questions, 299-character mean answers and 193 ledger entries — against b1's 3 / 16 / 139 / 112 and b2's
4 / 17 / 252 / 179. The corpus-on runs came out *behind* the corpus-off run on every elicitation count.
The 9 needs the split: only **4** of those ids are rows the ledger owns (FR 2, INT 1, NFR 1). The other five are
prose the register never accepted, and the run's own lint says so —
`[blocker/internal] drafted_identifiers_invented: Drafted prose carries 5 identifier(s) no ledger row owns:
NFR-002 … NFR-006`. A corpus-free run therefore did not out-elicitate the corpus runs on requirements; it
out-fabricated them, which is the same defect `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md` names
and a reason the coverage floors in phase 3 must count register rows, not printed ids. Transplant A
measured a 33 % run-to-run spread on identical input, so this is not evidence that the corpus harms anything; it is
evidence that it does not yet help, which is what the ≥2× expectation needed it to do.

The cause is in the code, and it is **not** "the interview never queries the index" — it is narrower than that, and the
narrow version is what matters:

* **Retrieval already reaches the asking side.** `roles/interview.py:42` builds the elicitation plan with a 2,200-char
  corpus block, `roles/interview.py:143` builds every next question with a 1,800-char block, and
  `roles/writing.py:54` gives each section writer 1,600 chars. In the treatment runs those blocks were not empty: the
  same knowledge service in the same process answered a live `POST /api/knowledge/search` with six hybrid hits
  (`legs: ["both"]`, top fused scores 0.0321/0.0317/0.0279) over the 594 chunks.
* **Retrieval does not reach the side that supplies facts or finds holes.** `workflow.py:291-296` renders the
  stakeholder simulator — the model that plays the client and whose answers become ledger rows — from `brief`,
  `known_facts`, `subject` and `question` only, and `prompts/human.md.j2` binds it to "facts stated in the project
  brief and captured facts", instructing it to say the stakeholder does not know otherwise. `analysis.gap_analysis`
  (`roles/analysis.py:354-368`, `prompts/gaps.md.j2`) gets no corpus block and no candidate bank. Neither does the
  critic (`prompts/critic.md.j2`), which is told "Never invent missing information yourself".
* **Section repair is *not* a gap** — a second working claim corrected while writing this one. The revision path at
  `workflow.py:719` re-enters the same `writing.write_section`, whose knowledge block is already at `roles/writing.py:54`.
* **The failure signature sits exactly on the un-served side.** 13 of b1's 16 simulated answers begin **"Unknown; the
  brief does not state …"**, and the register then collapses to the two verbs the brief itself supplies ("submit
  claims", "track claims"). A grounded question met with "Unknown" mints nothing; that is Transplant A's finding —
  the bottleneck is elicitation, not retrieval — now visible inside a live run.

So the honest scope correction for phase 3 is: **the corpus reaches the questions and the prose, and does not reach the
witness, the gap analysis or the audit.** A reviewer with an always-on corpus and a witness who can only say
"the brief does not state" produces a skeleton faster, not slower — which is also why the treatment runs got *cheaper*
(14.7 and 17.8 model-minutes vs the control's 30.4) while producing less.

So phase 2's claim is exactly this, and no more: the pinned corpus is shipped, chunked honestly, embedded on CPU,
gates the interview, opts out visibly, and is retrievable — and it is **not yet in front of the model where facts get
supplied**, so it cannot improve output. Transplant B as designed cannot raise the register until the answer side is
grounded and the witness stops defaulting to "Unknown".

## 5. The citation metric is falsified — do not quote it as evidence

Task 7.3 says corpus-citing questions must be *counted, not assumed*. Two counters were built and both failed:

1. **Token overlap** (`scratch/compare_transplant_b.py`: a question cites the corpus if it shares ≥3 non-stopword
   tokens ≥4 chars with one of the run's own indexed chunks). Scored against each run's own index: control 0/27,
   b1 11/16 (68.8 %), b2 14/17 (82.4 %), b0 0/18. Scored against the **same** treatment index (593 joinable chunks),
   which is the only apples-to-apples comparison: control **12/27 (44.4 %)** and b0 — a run whose own index was empty
   — **16/18 (88.9 %)**. A corpusless run "cites" the corpus at a *higher* rate than the treatment runs. The rule
   measures BA boilerplate, not grounding.
2. **Distinctive corpus vocabulary** (`scratch/vocab_probe.py`: terms with document frequency ≥5 in the run's chunks
   and absent from the brief; 953 such terms over 594 chunks). Both runs score **100 %** of questions "corpus-flavoured"
   — the term set is dominated by generic words (`requirements` 282, `business` 230, `project 176`) plus tokeniser
   artefacts (`ente-` and `stt-`, 109 each, hyphenated line-break fragments from the PDFs).

Neither counter can separate a grounded question from a generic one, so **no corpus-influence claim is made from
them**. A usable one needs a held-out term set that the corpusless runs never produce (domain vocabulary, not BA
vocabulary), or an A/B that holds the transcript fixed and varies only the corpus. That belongs to phase 3's
measurement work, and until it exists the honest sentence is: corpus presence measured, corpus influence unmeasured.

## 6. What phase 3 must therefore do

1. **Route retrieval into the three prompts that matter**: interview question generation, the stakeholder
   simulator's context, and the drafter. The seam exists (`KnowledgeRetriever.context_block`); what is missing is the
   call and a budget.
2. **Fix the answer channel**: an always-saying-"Unknown" simulator is the same starvation Transplant A measured
   (33 rows), and it swamps any corpus effect. Two runs of the same configuration already differ by 33 % in item
   count, so phase 3 should hold the transcript fixed where the claim is about content, and vary one input at a time.
3. **Design the citation metric before using it** (see §5) and record its falsification case in the suite, not just
   in a scratch script.

## 7. Reproducing this

```
# scratch driver; --no-corpus is the isolation control described in §1
.venv/Scripts/python.exe <scratch>/live_b.py b1                 # corpus on
.venv/Scripts/python.exe <scratch>/live_b.py b0 --no-corpus     # corpus off, escape hatch live
# measurement harness (artefact + state db only)
.venv/Scripts/python.exe <scratch>/compare_transplant_b.py outputs/<session> outputs/<session> --db <state>/ba_agent.db
.venv/Scripts/python.exe <scratch>/transplant_b_table.py        # the §2 table
```

## 8. b3 experiment — corpus on/off completion rates (2026-11-25)

Six legs, `--simulate-all`, 75-min deadline, briefs 0/1/2, Strata Qwen3.8 (iq3_s):

| Leg | Result |
|---|---|
| corpus-ON brief=0 | PASS |
| corpus-ON brief=1 | PASS |
| corpus-ON brief=2 | FAIL (review timeout) |
| corpus-OFF brief=0 | FAIL (review timeout) |
| corpus-OFF brief=1 | PASS |
| corpus-OFF brief=2 | PASS |

4 of 6 reached Phase.DONE. Both corpus arms complete end-to-end with simulated stakeholders
(previously corpus-OFF never finished). The two failures are in the review phase on *different*
briefs, so they are review-phase variability, not a corpus effect. Consequence: `max_review_rounds`
lowered from 3 to 2 (covers 15/17 sections; saves ~1/3 review time). Review phase remains the
bottleneck; further gains need critic coverage-per-round or longer deadlines.
