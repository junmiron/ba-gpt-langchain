# Grounded writer, layered reviewer, pinned corpus — design draft v2

**Status:** approved 2026-11-24 — Goldfish findings folded in; implemented as OpenSpec changes: WP0+WP3+WP4 in `fix-deterministic-spine-and-telemetry` and WP9+WP1 (corpus gate) in `add-cpu-embedding-corpus-phase` (both archived 2026-11-24); change 3 `ground-interview-questions-and-coverage` authored and archived 2026-12-02; changes 4-5 (`add-claims-and-coverage-review`, `extend-spec-template-tiered`) still unauthored — see the SITEMAP delivery table
**Date:** 2026-11-24
**Author:** jm
**Supersedes:** `archive/2026-11-24-grounded-writer-reviewer-pinned-corpus-v1.md`
**Review inputs:** `docs/baseline/03-writer-reviewer-rag-evidence.md`, `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md`
**Lenses applied:** design critic, structural (returned); zoom-out (in flight, folded in when it lands)

**Changes from v1:** the reference document is no longer indexed (it becomes a code-owned skeleton); ids get
one owner instead of per-section patches; the claims audit is demoted until the deterministic checks are
exhausted; prompt cost is restated from measured writer prompts rather than the gateway's incomplete
counter; elicitation depth and test-harness validity become first-class work packages.

---

## 1. The problem, measured

Live run `outputs/ba-20261124-062828-4ecd92` versus the quality goal
`D:/Code/Ba_gpt/TFM_BA_GPT/examples/sample_session/functional_specification.md`:

| Measure | Goal | Current run |
|---|---|---|
| Requirements (all kinds) | 132 (66 FR + 59 NFR + 7 KPI) | 33 |
| Table rows | 453 | 264 |
| `TBD` markers | 5 | 164 |
| Distinct stakeholder answers | 11, mean 551 chars, 6,068 chars total | 26 turns but **8 unique texts**, mean 200 chars, 5,188 chars total (`scripts/e2e_lmstudio.py:43-113`, keyword-routed fixture) |
| Register ids per stakeholder answer | ≈11 | 1.3 |
| Register ids inside prose sentences | 1 of 509 (0.2 %) | 107 of 359 (29.8 %) |
| Interview-turn anchors (`Qn`) or source URLs in the document | 0 | 0 |

Two findings change how that gap must be read.

- **Where the goal's content actually came from.** Its load-bearing numbers — 99.5 % uptime, ≤5-minute
  notifications, 200 customers/week, $15–18k budget — appear **zero times** in the 115,103 chars of baseline
  corpus text; they came from the transcript and the model. The corpus supplied taxonomy and skeleton (PCI,
  RTO/RPO, audit trail, RTM, section names). Retrieval fixes structure and vocabulary; it does not supply
  facts.
- **The goal document was not produced by machinery.** Contiguous `FR-001…FR-066` is model behaviour — the
  baseline only parses ids (`agents_tools_helpers.py:1029`) and never mints them — and sections 15–24 appear
  nowhere in baseline code or prompts; they were written during checker rounds. Copying the baseline is not a
  strategy; the current code-owned engine is what made these defects diagnosable and fixable at all.

## 2. Root causes (all verified in code)

| # | Cause | Evidence |
|---|---|---|
| C1 | The pipeline never populates or validates the corpus. `index_directory` is called only from `cli.py:98` and `server/app.py:326,476` — **no call in `workflow.py`**. The measured run's index held 1 document (281 bytes); the default local state database `state/ba_agent.db` (gitignored, so this is runtime state, not a committed artifact) holds **5,376 docs / 244,678 chunks of Windows system files**, 0 embedded, and `index_directory` accepts any path (`knowledge.py:447-477`). | `03-*.md` §1, §4 |
| C2 | Retrieval reaches 3 of ~9 call sites, enforced structurally: `prompt_context.py` + `prompts.py:44-52` forbid a role from seeing a field it did not declare. The ledger extractor and the critic declare nothing. | `roles/analysis.py:18` |
| C3 | The critic sees 24 % of the document (12,000 + 6,000 of 75,712 chars), no transcript, no ledger, no corpus. Everything reported sits in the omitted middle. | `roles/review.py:43-55` |
| C4 | **Three id-minting schemes, four id grammars.** One shared counter for requirements (`schemas.py:903-918`); non-requirement rows mint `FACT-{len(ledger)+1}`, `RISK-…`, `CONSTRAINT-…`, `OPEN-…` — unpadded, one number space shared across kinds (`analysis.py:42,80,96,117,129,176`); drafted-only KPI rows mint a third time (`spec.py:1709-1725`). `artifacts/qa.py:136` asserts a `-\\d{3}` grammar that covers kinds never minted (REP/ASM/DEC/Q) and misses kinds that are (unpadded `RISK-7`, FACT, CONSTRAINT, OPEN). | measured set-difference |
| C5 | Ids are minted for rows the model invented and labelled placeholders. A set-difference of printed ids against the ledger returns exactly `KPI-001…KPI-009` in 0 model calls. | `spec.py:1709-1725`, `outputs/ba-20261124-062828-4ecd92/functional_specification.md:611-621` — nine `KPI-…` rows reading "TBD — not captured", followed by the document's own note that no interview answer captured them. (Re-pointed 2026-11-25: the range originally cited, `:872-884`, resolves on no surviving artifact.) |
| C6 | The drafted-verbatim / code-generated boundary is a convention, not a contract: code injects rows inside LLM sections (`spec.py:1171,1312-1319,1843-1863`) with no provenance, so no lint can tell who wrote a row; `lint_spec` has no id-prefix↔section rule; the traceability check counts code-injected rows as coverage (`spec.py:2701-2716`). Regeneration pops whole sections by `kind != static` (`workflow.py:848-852`), so an injected-row defect forces a full rewrite and an injected section cannot be fixed at all. | structural lens |
| C7 | Cost is measured on a counter that omits the largest consumer: `stream_text` records calls and completion chars but never `prompt_chars` and emits no `model_call` event (`models.py:768,796`), so the 282,924-char figure covers 50 of 73 calls. Replaying the real writer prompt from the saved state: **26,792–27,369 chars per section call, 271,153 chars per 10-call drafting pass** (`prompt_cost_probe2.py`). | probe output |
| C8 | The interview stops by policy, not exhaustion: `max_questions_per_subject: 2` (`config.yaml:68`) closed 5 of 8 subjects, and 3 more closed on the first question through `probe_coverage`'s fail-open (`interview.py:229-239`, `workflow.py:499-511`). | run #9 events |
| C9 | Test validity: the stakeholder in the measured run produced 26 turns but only **8 unique texts** (min 35 chars, mean 200, 5,188 chars total) because the harness routes by keyword. Any fix evaluated on this harness measures the fixture, not the pipeline. | `scripts/e2e_lmstudio.py:43-113`; `interview.jsonl` of run #9 |

## 3. Goals and non-goals

Goals: no invented requirement survives review; every register row traces to a captured answer; ids are
contiguous per kind and kind-correct where they print; the reference corpus is present, valid and provable
for every project; cost is measured completely before it is optimised.

**The trade-off the author has to choose, because the plan cannot have both for free.** The goal document is
rich partly because the baseline was allowed to turn corpus vocabulary and model defaults (99.5 % uptime, PCI,
RTO/RPO) into registered requirements — content its own transcript never stated. A strict claim-to-answer audit
predicts a deliverable that is better grounded, correctly numbered, and **shorter and id-poorer than run #9**.
The compromise the plan takes is a three-class provenance tag on every register row:

| Tag | Meaning | Rendering |
|---|---|---|
| `said` | the stakeholder stated it | normal row |
| `confirmed` | the stakeholder answered a corpus-suggested question | normal row, basis = that question |
| `standard` | taken from the reference catalogue, not from the stakeholder | rendered as "proposed default — confirm at sign-off", counted by lint, listed in §14 |

Nothing untested enters as `said`. Richness comes back through `confirmed` (WP2/WP6 make the corpus drive
questions) instead of through invention, and a lint reports the `standard` count so an author can see how much
of the specification the stakeholder actually owns.

**Causal ranking, measured after this section was written (Transplant A, `03-writer-reviewer-rag-evidence.md`
§8).** Feeding the goal run's own transcript (22 turns, 8,326 chars) through `ingest_transcript`
(`analysis.py:195`) on current code, same model, **empty corpus**, produced **70 requirement rows and 9
constraints (79 requirement-class items, 269 ledger entries)** — 2.4× run #9's 33 requirements. The reference
document registers 125, so today's extraction policy still leaves roughly 37 % of a rich transcript
unregistered, but the dominant lever on requirement inventory is what the stakeholder says, not what the
corpus holds: the 12 pinned PDFs contain no instance of the reference document's own uptime, latency,
throughput or budget figures. Consequence for the plan: **WP6 and WP8 (elicitation and measurement validity)
carry the coverage gap; WP1 and WP2 (corpus and retrieval) carry structure and vocabulary; WP3, WP4 and WP5
(ids, provenance, reviewer) carry the hallucination and numbering defects.** That is also the honest answer to
the question the review was commissioned to settle.

The split is sharper than "input versus retrieval", and it lands on the user's own defect list. Repeating the
probe on a fresh ledger gave 229 items and 47 requirement rows, and its category census was
`functional 36, integration 4, reporting 3, non_functional 3, data 1`. Against the reference document's
**66 FR and 59 NFR**, from the *same transcript the baseline interviewed with*: functional capture is about
55 % complete, **non-functional capture is 3 of 59**. So the FR gap is elicitation, and the NFR/KPI gap
survives rich input — it is a taxonomy problem, which is precisely what the pinned NFR catalogue and
category-driven gap questions (WP1, WP2, WP6) are for. The 70 → 47 swing on identical input also sets the
measurement rule for everything below: **every before/after number needs at least two runs, or a 33 % effect
is indistinguishable from noise.**

Non-goals: porting the AutoGen runtime, payment integration, multi-user auth, replacing the local model,
LangGraph (§7).

## 4. Technical plan

Build order, given the author's answers: **WP0 → WP3 → WP4** (telemetry, provenance map, id authority, lints —
all offline-verifiable), then **WP9** (corpus in git, CPU embeddings, retrieval-quality gate), then **WP1**
(the fail-closed gate that validates that corpus before intake, plus the exemplar skeleton), then
**Transplant B**, then **WP6 / WP5 / WP2**, with **WP7 / WP8** last. WP9 comes before WP2 deliberately: wiring
retrieval into five more call sites before the retrieval itself is measured is how the poisoned index got into the
local state database.

That order becomes five OpenSpec changes, one phase each — each with its own proposal, spec deltas, design, tasks
and test gate, archived only after its own evidence:

| # | Change | Work packages | State (2026-11-24) |
|---|---|---|---|
| 1 | `fix-deterministic-spine-and-telemetry` | WP0, WP3, WP4 | code applied, suite green; live-run evidence owed before archive |
| 2 | `add-cpu-embedding-corpus-phase` | WP9, WP1 (corpus gate) | authored (`openspec validate --strict` clean), not yet applied |
| 3 | `ground-interview-questions-and-coverage` | WP6, WP2 (question-side retrieval, coverage plan) | named, not authored |
| 4 | `add-claims-and-coverage-review` | WP5 | named, not authored |
| 5 | `extend-spec-template-tiered` | WP7, WP8 (tiered template, measurement validity) | named, not authored |

Transplant B (the RAG falsification test, §8) is executed inside change 2's task 7.3 rather than as its own change,
because it is a measurement of that change's mechanism.

**Delivery status (2026-11-24).** WP0 + WP3 + WP4 are implemented as OpenSpec change
`fix-deterministic-spine-and-telemetry`; the measured before/after on run #9's own state is
`docs/baseline/06-deterministic-spine-measurement.md`. That measurement corrected two working claims recorded in
the change's `tasks.md`: run #9's §4 was drafted and populated (the empty drafts are §7 process flow and §9 user
stories, 15 generated rows shipped unlabelled), and the §4 defect is misfiled register rows rather than an empty
body — now the blocker lint `identifier_section_mismatch`, which reproduces the hand count of 8 exactly.
A live run closed the register-shape question: run #10 (`outputs/ba-20261124-130147-cb396b`, 27 questions,
268 ledger rows) numbers every register contiguously — `FR-001…FR-015`, `NFR-001…NFR-006`, `INT-001…INT-004`,
`KPI-001…KPI-005`, **0 holes** where run #9 had 15/18/9/27 — `register_identifiers_gapped` fell from 4 findings
to 0, `drafted_identifiers_invented` from 1 to 0, and `identifier_section_mismatch` caught a fresh defect on its
own (`FR-015` filed in §11 Integrations). Cost telemetry now counts streaming: 1,111,039 prompt chars across 81
calls, where run #9 recorded 282,924 across 50 of 73. The change is archived as
`2026-11-24-fix-deterministic-spine-and-telemetry`; `openspec validate --all --strict` reports 4 passed, 0 failed.

**WP2, and the first half of WP5 (later the same day).** WP2 is implemented, and it measured as a negative result:
the witness, gap and critic turns now retrieve from the pinned corpus and count it
(`metrics["knowledge_<kind>_{queries,chars,empty,refused}]`), and the live arm `ba-20261124-183223-8e0e59` shows the
counters firing — witness 9 queries / 6,916 characters, gaps 2 / 2,631, critic 3 / 2,470, 0 empty — while the
register still sits below the §3 floors (functional 29 ≥ 25 but non-functional 2 against 12, metrics 1 against 5)
and the gate fails on 8 unresolved blockers. Grounding the questions did not by itself buy coverage; recorded that
way in the change's `tasks.md` 6.1-6.2. A durable corpus-on / corpus-off pair then ran on the current tree
(`docs/baseline/09-elicitation-and-coverage.md`): 9 owned requirement-family rows on each side, +1 FR in the corpus
arm — the only gate-relevant difference — inside the same-config noise band, and the WP5 mask reporting all 17
sections shown whole in both arms.

The first half of WP5 landed ahead of change 4 being authored, which is a process deviation and is flagged here
rather than hidden: `roles/review.py` no longer hands the critic a 12k-head + 6k-tail slice. It packs **whole
sections** into the same 18,000-character budget, still one call per round, and keeps a `covered` bitmask in the
bundle so the next round spends its budget on sections the previous round could not reach; the sections left out are
named inside the prompt, and `critic_sections_{seen,omitted,total}` are counted. Measured on a real generated spec
(arm `b1`, 32,109 characters, 17 sections): the old slice carried 10 sections whole, cut one (§13 Glossary, 68 % of
its 200-character windows) and omitted six entirely — §7 process flow, §8 use cases, §9 user stories by role, §10
KPIs, §11 integrations, §12 acceptance criteria, which are exactly the sections whose thinness the lints keep
flagging. The new packing shows 0 partially-cut sections, and cumulative whole-section coverage is 10/17 after one
round, 15/17 after two, 17/17 at three — which is why `review.max_review_rounds` was raised from 2 to 3 in the same
sitting (`config.yaml:85`, `ReviewConfig` in `config.py`): two more model calls buys the last two sections, and the
step budget already scales as `2 * max_review_rounds` (`workflow.py:1083`). The claims audit and the
self-repairing-findings half of WP5 are not implemented; change 4 `add-claims-and-coverage-review` is still
unauthored.

Phase 2 (`add-cpu-embedding-corpus-phase`) was applied and archived 2026-11-24 (tasks 1.1-7.3 ticked except 1.4, open by decision). The pinned corpus is a shipped
artifact: 12 PDFs, 9 cleaned web documents, 1 link recorded unavailable with its reason (HTTP 403) — **21 documents,
594 chunks, 291,688 characters** in `corpus/manifest.json`, hash-checked, with `check` refusing drift, a source that
collapses to one oversized chunk, or a listed link with neither text nor recorded reason. The web-chunking defect is
fixed at its root (`extract_main_content` keeps block structure, `_heading_chunks` no longer truncates an oversized
single-section document to its first 900 characters): the requiment.com article went from 21,512 characters / 0
newlines / **1 chunk** to 21,682 characters / 252 newlines / **43 chunks**, and the corpus as a whole went from 191
chunks to 594. Two assumptions died in the process and are recorded in the change's `tasks.md`: fastembed needs the
`nomic-ai/`-prefixed model id, and its ONNX nomic build is blind past ~640 tokens (cos 0.99926 at 512, exactly 1.0
from 768), not 2,048. A third died later: the manifest counted **586** chunks because `corpus_manifest.py` measured
the front-matter-stripped body while the index chunks what `load_file` returns — the builder now uses the product
loader, and the census at 500 / 700 / 900 is **914 / 687 / 594** chunks. `chunk_size` stays at 900 until the audit in
task 6.1 says otherwise.

Embeddings are now live through the product path (tasks 3.1–3.4): `src/ba_agent/embeddings.py` resolves one producer
per process (`auto` → the profile's declared gateway model, else the CPU ONNX path) and a producer change clears the
index rather than mixing vector widths. Measured on this machine with LM Studio down: the whole corpus indexed in
**21.7 s**, **608/608 chunks carrying vectors**, a single `dim=768`, model load 0.47 s, and every smoke query
returning hits from **both** legs. That wiring surfaced two defects that only tests could find: `search()` embedded
the query through the **gateway** — so with the CPU producer active and no gateway embedding model the dense leg
never ran, despite 608 stored vectors and a `status()` that reported `active`; and `search()` tested `self._matrix`
before the index was loaded, so the first search after indexing was lexical-only. The corpus is also now a start-up
precondition in its positive form: `ensure_pinned_corpus()` indexes the manifest's 21 sources (never the folder —
`index_directory("corpus")` had swallowed `manifest.json` and the unavailable-link record as 22 chunks of
bookkeeping), from the server lifespan, the CLI index command, `POST /api/knowledge/corpus`, and once per process
inside `search()`. Fusion shipped **equal-weight (1.0 / 1.0)**: the labelled audit on the 594-chunk corpus
(`corpus/audit-summary-900.json`, `docs/baseline/07-corpus-indexed-measurement.md` §4) found the dense-first premise
false — at the shipped size, recall@6 / recall@10 / MRR@10 is 0.714 / 0.857 / 0.511 for BM25 alone, 0.786 / 0.857 /
0.541 for dense alone, and **0.857 / 0.857 / 0.565 fused**, so fusion beats both single legs and the design's
"dense ≥ BM25 by ≥0.05 MRR@10" acceptance clause does not hold and was not kept as a gate. That audit found three
more defects in the product and they are fixed: `min_score` was inert under RRF (now a deprecated alias), the BM25
leg's `score > 0` admissibility test was meaningless (rank_bm25 repairs negative idf; a four-term match on a
one-document index scores **−0.54930614**), and the RRF candidate window `[: k*4]` truncated the far leg (now
`max(60, k*10)`; recall@6 0.786 → 0.857). `chunk_size` 900 / overlap 140 is the measured pick on the window the
session actually shows (`top_k: 6`). The change is **archived as `2026-11-24-add-cpu-embedding-corpus-phase`**
(23 of 24 tasks; task 1.4 deliberately open), and its live measurement falsified its quality expectation — see the
phase-2 correction below and `docs/baseline/08-transplant-b-live-corpus-runs.md`.

### WP0 — Measure honestly first (0 model calls)

`stream_text` must record `prompt_chars` and emit the same `model_call` event as `chat`
(`models.py:768,796`). Without it, "keep prompts lean" is unfalsifiable, and the writer — the real cost
centre at 271,153 chars per pass — is invisible in every number this project has reported.

### WP1 — Corpus gate before intake; the exemplar is a skeleton, not an index entry

- **Pinned corpus** `corpus/reference/`: the 12 baseline PDFs and the 10 web links, checked in, plus
  `corpus/manifest.json` (sha256 per file and per fetched page). Indexed once into `origin=reference`;
  project uploads stay `origin=user` in a separate namespace; reference documents cannot be deleted by a
  project. Verified today against the current code: 12 PDFs + 9 reachable URLs → **21 documents / 191
  chunks**, no zero-chunk document, `datacamp.com` returns 403.
- **Integrity gate before the interview starts** (~20 lines, not a subsystem): pinned sources present, chunk
  count ≥ N, no zero-chunk document, and a frozen probe set (`non-functional requirement checklist`, `KPI
  baseline target owner cadence`, `requirements gathering questions`, `traceability matrix`) must return a
  reference document in the top 3. On failure: hard stop, or an explicit recorded degrade event if the
  operator accepts "no reference material". A poisoned index is worse than an empty one — measured top hits
  on the shipped DB were NVIDIA EULA and Windows credits.
- **Index path guard:** allow-list of roots (repo `corpus/`, the upload temp dir) and a per-file byte cap —
  this makes 244,678 chunks of `DriverStore` impossible. The existing poisoned `state/ba_agent.db` is
  deleted, not repaired.
- **The sample session is never indexed.** It is 99,852 chars → ~132 chunks against a 191-chunk corpus, and
  13 of the 15 section titles are byte-identical to the exemplar's own `##` headings, so the writer's query
  `f"{section.title} {seed[:200]}"` (`writing.py:54`) would retrieve another company's laundry application and
  a 27 B model copies the claims, not the structure. The exemplar instead ships as a **code-owned per-section
  skeleton** (heading list + one empty table shape, ≤600 chars per section, ≤9 KB total), injected
  deterministically. Structure is a contract, not a nearest-neighbour lookup; and WashLoop's facts (Stripe,
  Twilio, 200 customers/week) must never be groundable evidence in another project's spec.
- **Embeddings decided explicitly:** the baseline embedded 498 chunks locally with
  `paraphrase-multilingual-mpnet-base-v2`; 191 chunks is ~12 batched calls, once, offline, and an embedding
  model coexists with the chat model in one LM Studio slot. Until `embedding_model` is set the status line
  must say "BM25 only" — and the fused score must not be compared with `min_score: 0.05`, which gates the
  cosine branch only while BM25 passes at any score > 0 (`knowledge.py:667-678`; measured fused scores
  0.0154–0.0167).
- Corpus quality is part of the gate: PDF text extracts partially mangled (`"ENTE- STT"`, `"BNFR- 033"`), and
  the 9 URL documents contribute 1 chunk each (~8 k of 138,745 chars) of career-advice listicles. Vendor the
  fetched page text into tracked `.txt` next to the manifest; the 12 PDFs are the load-bearing set.

### WP2 — Retrieval where it cannot invent

Declare `knowledge_context` (and the prompt block) on: interview plan and next question (exist), section
writer (exists), **gap analysis / question generation** (new — the high-value safe place: the corpus suggests
the question, the stakeholder supplies the fact, so the ledger stays traceable to an answer), section repair
(new), claims audit (new).

Deliberately **not** a source of new rows for ledger extraction. Triage is the minting step, already 34 % of
logged model time (26 calls, 519 s, average 2,734 prompt chars — a 1,600-char block is +59 % prefill on each),
and grounding the minting step makes the requirement inventory depend on corpus state, which the claims audit
would then flag. Corpus text may reach triage only as vocabulary (category names, target phrasing), never as
rows, keeping `Never invent` in `prompts/triage.md.j2:3`.

### WP3 — Provenance map, then the deterministic checks that catch the reported defects

`assemble_spec` records per span `drafted` | `generated` | `generated-appended-into-drafted`, and the ids it
placed. Lint, section regeneration, PDF QA and any audit read that map instead of substring tests
(`spec.py:1317`, `2701-2716`, `workflow.py:848-852`). The audit unit becomes a **(span, ledger-id,
`source_q`)** triple: `LedgerItem.source_q` (`schemas.py:716`) already joins to `store.list_qa` (pattern at
`analysis.py:438`), so the mapping from document row to the interview turn that produced it is deterministic,
and the model only adjudicates whether the row actually matches the answer.

Then the deterministic checks that catch the author's findings at zero model cost: `id_not_in_ledger`,
`id_kind_section_mismatch` (§3 rows FR, §4 rows NFR, §10 rows KPI), `duplicate_id`, and a QA assertion that
every printed id resolves and that each prefix appears only in its owning section. **Delivered names** (WP0/WP3/WP4
in change `fix-deterministic-spine-and-telemetry`): `drafted_identifiers_invented` and
`identifier_section_mismatch` (blockers), `register_identifiers_gapped`, `register_empty_kind`,
`auto_filled_subsections`, `ungrounded_claims` (warnings) — `duplicate_id` proved unnecessary because the single
owner cannot allocate a number twice, and the gap check catches the shared-counter case instead. The QA grammar must be
corrected to what is actually minted: `artifacts/qa.py:136` recognises `ASM-\d{3}` and `DEC-\d{3}`, while
`analysis.py:96,117` mints `ASSUMPTION-7` and `DECISION-8` unpadded (also `OPEN-`, `FACT-`, `RISK-`,
`CONSTRAINT-`, all numbered `len(state.ledger) + 1`), so six of the seven ledger kinds are invisible to every
id check in the deliverable gate — which is why run #9's QA reported no id problem at all.

### WP4 — One id authority

A single module owns kind → sequence, padding and the canonical regex, imported by `analysis.py`, `spec.py`,
`workflow.py` and `qa.py`. `_unused_metric_ids` (`spec.py:1709-1725`) is deleted: an uncaptured metric becomes
a named gap in §14 and an id-less row in the metrics register, never a minted id. Placeholder policy is scoped
to **register rows** and made machine-visible (`[gap:<ledger-id>]`) so lint can count it, while code-owned gap
notes and `MISSING_ACCEPTANCE` stay — a blanket no-placeholder rule collides with the `required`/`min_chars`
gates and with the deliverable's honesty design.

Contiguity is only achievable if display ids are assigned once, with cross-references rewritten in the same
pass, because the ledger grows during review. Where that point sits is an open decision (§8.1). Ids are
printed in prose, the traceability appendix, use cases, diagram labels and PDF QA assertions, so any change
must include the remap pass and a QA assertion that every printed id resolves.

### WP5 — Reviewer: same total budget, no blind middle

- Replace the 12 k + 6 k head/tail slice with **per-section critic passes** under the same total character
  budget: each call sees its section's full text, that section's ledger rows, and the reference checklist for
  that section type. Same call count, and it removes an existing 76 % blind spot instead of adding a seventh
  role; it is also the natural host for claim checking.
- A claims audit is added **only after** WP3's deterministic checks are empty, at **table-row granularity**
  (264 current rows vs 453 goal rows). Not prose: the goal anchors 0.2 % of its sentences while the current
  document references ids in 29.8 %, so a prose-citation rule would fault the current document for behaviour
  the exemplar does not exhibit and would teach the writer to stop citing. It runs as **2–3 batched calls over
  the register tables**, not one call per claim or per section — a per-section audit at ~25–30 k prompt chars
  would add 9–11 minutes (15 sections) to 18–25 minutes (24 sections) on a single-slot server — and it is
  charged inside `max_review_rounds` (`config.yaml:80`) rather than as a permanent extra role.
- Machine-detected findings become **self-repairing** where the fix is mechanical (delete an orphan row,
  re-point an id) and are exempt from the round budget; only findings that need a model consume a round. The
  current loop shows why: 12-issue cap, 600-char fix hints (`workflow.py:1212-1218`), 2 rounds, 8 blockers
  listed and not fixed.
- One `ReviewerResult` contract with source-priority merge (lint > structural > claims > cosmetic) and
  per-source caps, replacing `MAX_REVIEW_ISSUES = 12` fighting a prompt that says 8 (`review.py:59` vs
  `prompts/critic.md.j2:17`). `Issue.section_id` is validated against `SECTION_BY_ID` at parse time — an
  invented id currently disables both the fix hint and the regeneration, silently.
- The critic's three divergent inputs are unified: published `spec_markdown` (`workflow.py:733`), lint
  computed on a fresh assembly (`workflow.py:751-755`), and `section_ids` from pre-assembly drafts
  (`review.py:85`).

### WP6 — Elicitation depth: the part retrieval does not fix

- Raise or remove `max_questions_per_subject` for gap rounds; close a subject on evidence, not on the
  `probe_coverage` fail-open (`interview.py:229-239`).
- Coverage targets by kind (FR ≥ 25, NFR ≥ 12 spread across the catalogue's categories, KPI ≥ 5 with
  baseline/target/owner/cadence): advisory in free chat, enforced in guided runs. Each unmet category becomes
  an OPEN item and a required question.
- The corpus's question sets (`RequirementsGatheringQuestions.pdf`, the three BA-question PDFs, the NFR
  catalogue categories) become the interviewer's candidate bank through WP2's gap-round retrieval. This is
  what "always there to guide the interviewer" means in practice, and it is the only cheap mechanism that
  raises id density without inventing: every corpus-suggested standard becomes a stakeholder confirmation
  that enters the ledger legitimately.
- Extract the NFR catalogue's numbered categories into `corpus/nfr_categories.yaml` (the probe chunk shows at
  least 11 categories ending in Data Management).

### WP7 — Template: two tiers, conditional gap-closure

14 always-on sections with kind, generator, `target_words` and `required` declared (they already are). The
reactive sections the goal document happens to have (Reconciliation of Contradictions, Revised Process Flow,
Additional Use Cases, Remaining Open Items) are emitted **when the corresponding finding exists** — they were
gap-closure residue of one baseline run, not a design. A session-level budget check (sections × target words
against the phase ceilings, `workflow.py:59,1041-1058`) must fail offline before any model time is spent.

### WP8 — Measurement validity (prerequisite for trusting any A/B)

- Replace the keyword-routed canned stakeholder with a model-simulated persona holding per-topic answer banks
  of goal-like density (mean ≈ 500 chars), seeded identically across runs.
- Raise the transcript-mode cap (24 chunks × 1,200 chars = 28.8 k, `config.yaml:75-76`); a real elicitation
  transcript is the input the pipeline exists to handle.
- Instrument the baseline comparison too: 0 of 115 baseline replay events log a retrieval injection, so its
  memory behaviour is currently unobservable from the outside.

## 4b. WP9 — The retrieval stack as its own phase (answers decision 2)

A separate phase because it is the only work package that touches dependencies, corpus data and an offline
evaluation loop; nothing in WP1-WP8 depends on it, and Transplant B depends on it landing.

**What is already true (measured).** Hybrid retrieval is already implemented — `KnowledgeService.search` runs
BM25 + cosine + a substring fallback and fuses with RRF (`knowledge.py:646-710`); `kb_chunks.embedding` and
`dim` already exist in the schema (`store.py:172`, `566-579`). It is only *disabled*: the active provider
reports no embedding model (`config.yaml:42`, `strata.embedding_model: null`; `GET /v1/models` on this box
returns one model, `iq3_s`), so 191 chunks carry 0 vectors and every hit is a BM25 hit. `lmstudio.embedding_model`
already names `text-embedding-nomic-embed-text-v1.5` (`config.yaml:28`) but LM Studio is not running here and
that model is not in the Hugging Face cache.

**2b — embeddings on CPU, no LM Studio: yes, and it is the recommended default.** Measured on this machine with
ONNX Runtime (`fastembed 0.9.1`, `onnxruntime 1.32.0`, no torch): `all-MiniLM-L6-v2` loaded in 22 s including
first download and embedded all **191 corpus chunks in 3.0 s on CPU** at 384 dimensions. Cost is a one-off
dependency (~40 MB onnxruntime, model 88 MB-1.1 GB cached under a pinned dir) and a seconds-long build; the
chat model stays where it is. This removes the failure mode the rewrite was built to avoid
(`knowledge.py:6`: "no torch/sentence-transformers download — embeddings come from LM Studio") without
re-introducing torch. Recommendation: ONNX embedder as the default, LM Studio embeddings kept as an option for
machines that already serve them, and the corpus gate reports which backend produced the vectors.

**2a — which model.** Two measured constraints decide it, not brand preference:

| Model | Dims | Sequence window | Chunks of ours it truncates | Size |
|---|---|---|---|---|
| `sentence-transformers/all-MiniLM-L6-v2` | 384 | 256 tokens (its own config) | 0 / 191 | 88 MB, already in the HF cache |
| `nomic-ai/nomic-embed-text-v1.5` | 768 | not published by fastembed's ONNX metadata; 768-token model upstream — **unverified here** | not measured | ~500 MB |
| `intfloat/multilingual-e5-base` | 768 | 512 tokens (fastembed's model card) | 0 / 191 | ~300 MB |
| `paraphrase-multilingual-mpnet-base-v2` (baseline's) | 768 | **128 tokens (its own config)** | **73 / 191 by word-token count** | 1.1 GB, in the cache |

Word-token counts are a proxy, not the model's own tokenizer count; the only hard truncation claim this plan
makes is the 128-token window of mpnet versus our 900-character chunks. `intfloat/e5-base-v2`, named in the
question, is **not available** in the CPU stack: fastembed's 41-model catalogue rejects it
(`ValueError: Model intfloat/e5-base-v2 is not supported`).

The baseline's own corpus was 498 chunks at **median 484 chars, max 500, none over 128 word tokens**
(`chromadb_storage/chroma.sqlite3`) — its chunker was sized to that model's 128-token window. Our chunker runs at
900 chars with **73 of 191 chunks above 128 word tokens**, so copying the baseline's model onto our chunking
silently truncates 38 % of the corpus at encode time. Either keep 900-char chunks with a ≥256-token model
(recommended: `all-MiniLM-L6-v2` first for speed, `multilingual-e5-base` if cross-lingual or higher recall wins
the eval), or copy the baseline's 500-char chunks with mpnet. The eval ran before the choice was made, and it decides: **default `nomic-embed-text-v1.5`** — best ranker
(MRR@10 0.869), already the name in `config.yaml:28`, 768 tokens of headroom so no chunk is truncated, and the
whole 191-chunk corpus encodes in 21.7 s on CPU. **`all-MiniLM-L6-v2` as the low-RAM/low-latency fallback**
(0.851, 88 MB, 3.8 s). **Not the baseline's mpnet**: it ranks worst of the three here (0.788) and its 128-token
window truncates 73 of our 191 chunks unless we also re-chunk at ~500 chars.

**Measured outcome (2026-11-24, this corpus, this CPU — `docs/baseline/05-retrieval-corpus-measurement.md`).**
Same 191 chunks, 14 labelled queries, ONNX Runtime (`fastembed 0.9.1`):

| System | recall@6 | recall@10 | MRR@10 | encode 191 chunks |
|---|---|---|---|---|
| BM25 only (as it stood before WP9) | 0.929 | 1.000 | 0.748 | 0 s |
| Hybrid, equal-weight RRF (the fusion WP9 shipped) | 0.952 | 1.000 | 0.789 | — |
| Dense `all-MiniLM-L6-v2` | 1.000 | 1.000 | 0.851 | 3.8 s |
| Dense `nomic-embed-text-v1.5` | 1.000 | 1.000 | **0.869** | 21.7 s |
| Dense `paraphrase-multilingual-mpnet-base-v2` (baseline's) | 1.000 | 1.000 | 0.788 | 19.2 s |

These are the retired 191-chunk probe corpus. The figures for the corpus and configuration that actually ship —
`corpus/manifest.json` at 594 chunks, `top_k: 6`, weights 1.0/1.0 — are
`docs/baseline/07-corpus-indexed-measurement.md` §4: recall@6 / recall@10 / MRR@10 = 0.714 / 0.857 / 0.511 for BM25
alone, 0.786 / 0.857 / 0.541 for dense alone, **0.857 / 0.857 / 0.565 fused**.

Four consequences for this plan:

1. **Embeddings buy ranking, not coverage.** BM25 already reaches the right document for 13 of 14 queries in
   the top 6; dense lifts MRR from 0.748 to 0.85-0.87. That matters because the writer quotes one
   1,593-char block per section, so *which chunk is first* is the whole effect.
2. **Today's equal-weight RRF is worse than pure dense** (0.789 vs 0.851/0.869) — fusion must be weighted
   toward the dense leg, with BM25 kept as the exact-phrase recall net. This is the same code path whose
   `min_score` gate is inert (`knowledge.py:667-678`).
3. **`top_k: 6` (`config.py:249`) is already enough** on a 191-chunk corpus — dense recall@6 = 1.000. Any
   "retrieve more" instinct should be treated as a prompt-budget leak, not a fix.
4. **Two content gaps, not retrieval gaps.** Across all 191 chunks: `precondition` 0 occurrences,
   `competenc` 0, `use case` 3, `actor` 5, `persona` 3. §9 Use Cases and §5 Roles/personas cannot be evidenced
   from this corpus at any recall. WP1's manifest must add a use-case template and a roles/responsibilities
   reference — or the plan must stop claiming those sections are evidence-backed and let `ensure_*` render them
   as explicit gaps.

**Retrieval quality test (2c) — the acceptance harness that ships with the phase.**
`scripts/corpus_audit.py` plus `tests/test_corpus_quality.py`:

1. `corpus/` committed: the 12 PDFs (1.4 MB), the web sources as **cleaned text**, and `corpus/manifest.json`
   with sha256 per file. Cleaning is a real fix, not a nicety: measured today, **every** URL document
   contributes exactly one 900-character chunk (`docs/baseline/05-retrieval-corpus-measurement.md` §2).
   `extract_main_content` collapses all whitespace (`knowledge.py:264`), so the text has 0 newlines,
   `_HEADING_SPLIT_RE` (`knowledge.py:46`) finds one section, and `_heading_chunks` hits its
   `if not body: chunks.append(heading[:chunk_size])` branch — for
   `requiment.com/the-most-asked-questions-…` that is **21,512 extracted characters → 1 chunk of 900**
   (96 % discarded); the same text through `_paragraph_chunks` gives 27 chunks of 790-893 characters.
   One source stored 103 characters (JS-only page) and still counts as indexed; one returns 403
   (datacamp). So the manifest pins the cleaned text as data — the fetch happens at corpus-build time, a 403
   must never break a session, and the indexer must reject a document whose chunk count is 1 while its raw
   text exceeds `chunk_size` by a wide margin.
2. Build: `index_directory` + `index_urls` with the ONNX embedder, then assert every document has ≥1 chunk,
   `kb_chunks.dim > 0` for every chunk, and no chunk exceeds the model's token window.
3. Score: a frozen query set (the 14 requirement-domain queries already written in
   `scratch/retrieval_quality.py`, expectations generated from the manifest titles, not typed) reporting
   **recall@6, recall@10 and MRR@10** per system. Acceptance gate: dense ≥ BM25 on MRR by at least 0.05
   (measured 0.851-0.869 vs 0.748), and any fusion must score **at least as well as the best single leg** —
   the shipped equal-weight RRF currently fails this (0.789 vs 0.869), so it is a gate the current code would
   fail today.
4. Fix the fusion honesty in the same pass: `min_score: 0.05` (`config.py:250`) gates only the cosine leg while
   BM25 passes at any score > 0 (`knowledge.py:667-678`), and RRF scores top out at ~0.0167 by construction
   (`1/(60+rank)`), so the config value can never fire. Thresholds must be per-leg (cosine ≥ 0.35, BM25 > 0)
   with RRF used only for ordering.
5. Guard the exemplar: the eval set includes adversarial queries ("what payment provider does the system use")
   that must **not** return the reference project's claims — the anti-copy assertion WP1 promises.

**Correction measured on the corpus that ships (2026-11-24)** — `docs/baseline/07-corpus-indexed-measurement.md` §4.
The three numbers above came from a 191-chunk corpus in which every fetched web document had collapsed to one
900-character chunk (`docs/baseline/07-*` §1). With the chunking fixed and 594 real chunks indexed, the picture
changes and three of these statements must be restated:

- **Item 3's premise fails, its clause survives.** Dense no longer beats BM25 by a margin (0.541 vs 0.511 MRR@10 at
  the shipped 900-character chunks; 0.030 — below the 0.05 gate), and equal-weight fusion is no longer the loser: it
  beats **both** single legs at every size measured (0.565 fused vs 0.541 dense vs 0.511 BM25 at 900; 0.627 at 700;
  0.604 at 500). The shipped fusion is therefore equal weight (`fusion_weight_dense: 1.0`,
  `fusion_weight_lexical: 1.0`), and the surviving acceptance clause — *fused ≥ best single leg* — is enforced by
  `tests/test_corpus_quality.py` against the recorded `corpus/audit-summary-*.json`.
- **Item 4's BM25 rule is wrong, and was wrong in the direction of silence.** `score > 0` is not an admissible
  lexical threshold on a small index: rank_bm25 repairs a negative idf with `epsilon * average_idf`, so on a
  one-document index a chunk matching four query terms scores **−0.549**. The leg answered nothing and the hit came
  back through the substring last resort, mislabelled. Admission is term overlap; cosine ≥ 0.35 stays as the
  vector-leg floor, `min_score` is now a documented deprecated alias.
- **`top_k: 6` "is already enough" was an artifact.** Recall@6 of 1.000 came from a corpus where a chunk *was* the
  whole document. On the fixed corpus, recall@6 is 0.786–0.857 depending on chunk size, and 900/140 is kept because
  it has the best recall@6 of the three sizes measured (0.857), not because coverage is complete.

**4 — the indexed corpus ships with the project.** Sources and manifest in git; the index itself is a build
artifact (rebuilt by the corpus gate in seconds with the ONNX backend) rather than a committed binary, because a
committed SQLite index drifts against every schema migration and silently becomes the poisoned-index failure
mode again. The gate's job is to prove it was built and is current before any interview question is asked.

**Live correction (2026-11-24 evening) — the corpus-raises-coverage expectation is falsified.**
`docs/baseline/08-transplant-b-live-corpus-runs.md`. Four live `serve` runs on the shipped `config.yaml`: the phase-1
control, two treatment runs with the corpus indexed (21 docs / 594 chunks, hybrid retrieval active), and one
isolation control with the corpus genuinely absent (`docs_dir`, `corpus_manifest` and `require_corpus` swapped,
everything else byte-identical). Register ids came out **30 / 3 / 4 / 9** — the run *without* a corpus beat both
runs with one — functional rows 15 / 2 / 3 / 2, and no run produced a section above 14. The corpus's live effect that
*is* measured is the gate, the index and the telemetry (`metrics["corpus"]`, and the escape hatch recording its own
reason); what is missing is the corpus reaching the model **where facts get supplied**. The seam map, after reading the
role modules rather than only `workflow.py`: retrieval already reaches the **asking** side (`roles/interview.py:42` plan
at 2,200 chars, `roles/interview.py:143` next question at 1,800, `roles/writing.py:54` section writer at 1,600), and
does **not** reach the **answering and gap-finding** side — the stakeholder simulator at `workflow.py:291-296`
(`prompts/human.md.j2` binds it to the brief alone), `analysis.gap_analysis` at `roles/analysis.py:354-368`
(`prompts/gaps.md.j2`) and the critic (`prompts/critic.md.j2`). Section repair is **not** a gap: the revision path at
`workflow.py:719` re-enters `writing.write_section`, which already carries the block. 13 of 16 simulated answers in the treatment run begin
"Unknown; the brief does not state", and that is where the register collapses — Transplant A's elicitation diagnosis
again, now visible inside a live run. Grounding the witness, the gap analysis and the claims audit is therefore the
first work package of `ground-interview-questions-and-coverage`, and its measurement design must include a citation
metric that can fail — both counters tried here (token overlap, distinctive vocabulary) saturated on generic BA
phrasing, and the token-overlap rule fires at 88.9 % for a run that had no index at all.

## 5. Prompt-cost position (corrected)

| | Measured | Note |
|---|---|---|
| Writer prompt | 26,792–27,369 chars per call, **271,153 per 10-call pass** | not counted at all in `llm_usage.prompt_chars` |
| Reported prompt total | 282,924 | covers 50 logged events of 73 calls |
| Pinned-corpus block | +1,593 chars per writer call (+5.9 %) | measured |
| Triage with retrieval | +1,600 chars × 26 calls (+59 %) | rejected for minting; vocabulary only |
| Critic | 3 calls, average 20,190 prompt chars, 35.6 s each | review phase 25 calls / 1,085 s |
| Whole run | 1,545.7 s | 15 section-scoped critic calls ≈ +9–11 min; must fit the existing review budget |

The lean lever is not retrieval. It is the 27 k-char writer payload: every section call ships the whole
requirements render, all facts and assumptions, the summary, risks and open questions. Scoping that to the
section's own ledger slice is the next measurement after WP0, and is deliberately out of this plan until it is
measured, because it can lower quality.

## 6. Verification plan

1. Offline re-assembly of `live_state7/8/9` for WP3/WP4 — contiguous per-kind ids, no `FR-` rows in §4, no
   `KPI-00x` placeholders, every printed id resolving, lint blockers 0.
2. The corpus gate promoted from the scratch probe into `tests/` as a frozen query → expected-title
   evaluation, shaped like `scripts/config_audit.py` (exit 1 on finding).
3. Two experiments that decide the causal question:
   - **Transplant A (offline, no interview) — DONE, both halves decided.** Feed the goal run's own transcript
     (`examples/sample_session/interview.jsonl`, 11 Q/A ≈ 6 k chars) through `ingest_transcript`
     (`analysis.py:195`) with the current model. ≥80 ids ⇒ input density and the harness dominated; ≈35 ids
     ⇒ triage policy and orchestration are the bottleneck. Result: **269 then 229 ledger items, 70 then 47
     requirement rows** (run #9: 33), with an empty corpus. Elicitation dominance confirmed for functional
     coverage; the 3-of-59 NFR capture from the same rich transcript keeps the taxonomy hypothesis alive for
     the non-functional half (`03-writer-reviewer-rag-evidence.md` §8, §8.1).
   - **Transplant B (one live run, frozen harness) — still owed.** Rerun with the pinned corpus and nothing
     else changed, then classify every claim as transcript-traceable, retrieved-chunk-traceable, or neither.
     ids up ≥2× with traceable provenance ⇒ RAG hypothesis confirmed; only skeletons change ⇒ refuted.
     Because identical input varied 70 → 47 requirement rows, **every configuration runs at least twice**.
4. Full gates per PR: suite, ruff, format, mypy, `openspec validate --all --strict`.

## 7. LangGraph

Not part of this plan. None of the nine root causes is an orchestration defect; the measured orchestration
pain is a 120 s schema-rung timeout and the two-round cap, neither of which a graph changes. The phases
already return `PhaseResult`, so a later port stays mechanical re-wiring. Revisit when checkpointing or
parallel branches are the requirement, and judge it on round-trips and telemetry, not prompt characters.

## 8. Decisions taken by the author (2026-11-24)

1. **Where display ids are minted — capture, per kind (best practice applied).** `new_requirement_id`
   (`schemas.py:905-917`) gets one counter per kind, mints at ledger commit, and assembly never renumbers.
   Rationale against the assembly-time option: ids already appear in model-written prose, use cases, diagram
   labels and the traceability appendix (`spec.py:1317`, `1760-1767`, `2772-2773`), so a late remap would have
   to rewrite model text. Rationale against "freeze at summary approval": the transplant probes show the ledger
   is complete before drafting starts, so capture-time and freeze-time minting give the same numbers, and
   capture-time keeps rows discovered during review in sequence.
2. **Embeddings — yes, local CPU, and the retrieval stack gets its own phase (WP9).** Details in WP9.
3. **Experiments — Transplant A ran first and re-ranked the plan; Transplant B runs immediately after the
   corpus gate (WP1), before the rest of the retrieval wiring (WP2) is built.** That is the cheapest point at
   which B can be run honestly, and it stops us building five new call sites before knowing whether retrieval
   moves requirement counts.
4. **The corpus ships with the project.** `corpus/` holds the 12 reference PDFs plus cleaned web text as
   vendored files with a `corpus/manifest.json` of sha256 digests; the index itself is a build artifact that the
   corpus gate validates (digests, chunk counts, embedding state, frozen query evaluation) and rebuilds when it
   is missing or wrong. The poisoned `state/ba_agent.db` (5,376 docs / 244,678 chunks of Windows files) is
   deleted, not migrated in place.
   Open: `IEEE 830 Std Software Requirements Specification.pdf` and the other third-party PDFs are redistributable
   only under their own terms — if this repository is ever published, the manifest stays and the blobs move to a
   setup download step. Flagged, not decided.
