# Grounded writer, layered reviewer, pinned corpus — design proposal

**Status:** draft v1, awaiting author approval
**Date:** 2026-11-24
**Author:** jm
**Review inputs:** `docs/baseline/03-writer-reviewer-rag-evidence.md`, `docs/baseline/04-baseline-vs-current-writer-reviewer-rag.md`
**Goldfish lenses in flight at time of writing:** design critic, structural, zoom-out (findings folded in when they land)

---

## 1. The problem, measured

The rewrite's own live run (`outputs/ba-20261124-062828-4ecd92`) against the reference
(`D:/Code/Ba_gpt/TFM_BA_GPT/examples/sample_session/functional_specification.md`):

| Measure | Reference | Current run |
|---|---|---|
| Requirements (all kinds) | 132 (66 FR + 59 NFR + 7 KPI) | 33 (16 FR + 8 NFR + 1 INT + 8 constraint) |
| `TBD` markers | 5 | 164 |
| Interview turns | 26 Q, 551 chars/answer | 26 Q, 199 chars/answer |
| Evidence anchors (claim → Q-number or source) | 0 | 0 |
| KPI register rows | 7, with baseline/target/owner/cadence | 1 real (`KPI-032`) + 9 invented placeholders |

The reviewer's own report on that run listed 3 blockers; four defects you found are in the shipped PDF and
are not blockers in the current checker at all: an empty §4, `FR-` ids inside §4, `FR-`-shaped gaps inside
§3, and nine empty `KPI-001…KPI-009` rows.

## 2. Root causes

| # | Cause | Evidence |
|---|---|---|
| C1 | The reference corpus is absent or poisoned. The run that produced the measured document had 1 KB doc (281 bytes). The shipped index has 5,376 docs / 244,678 chunks, all Windows system files, zero embeddings. | `03-writer-reviewer-rag-evidence.md` §1, §4 |
| C2 | Retrieval reaches 3 of ~9 call sites, and `prompt_context.py` + `prompts.py:44-52` make that structural: a role cannot see retrieved text it did not declare. The ledger extractor and the critic declare nothing. | `roles/analysis.py:18` (chunking only), `roles/review.py` (no knowledge) |
| C3 | The critic sees 24 % of the document (12,000 + 6,000 of 75,712 chars), no transcript, no ledger, no KB, ≤12 issues, 2 rounds. Everything you found sits in the omitted middle. | `roles/review.py:43-55` |
| C4 | One shared capture-order counter mints every id. | `schemas.py:913-917`, `store.next_requirement_seq` |
| C5 | Ids are minted for rows the model invented and labelled placeholders. | `spec.py:1709-1725`, `outputs/.../functional_specification.md:872-884` |
| C6 | No lint compares an id's kind with the section printing it; the drafted §4 table is passed through verbatim. | `spec.py:1312-1319`; 18 lint codes, none of that kind |
| C7 | Elicitation depth is a second, independent bottleneck: 26 short answers cannot yield 66 requirements, with or without RAG. | §1 table above |

C1–C6 support the "no RAG / weak reviewer" reading. **C7 is the counter-argument to it**: grounding alone
will not produce reference-level coverage, so the proposal fixes coverage explicitly (WP6).

## 3. Goals and non-goals

Goals: no invented requirements pass review; every row traces to a captured answer; ids are contiguous per
kind and kind-correct in their section; the reference corpus is always available and provably valid; prompt
cost stays near today's. Non-goals: payment integration, multi-user auth, a new model, porting the AutoGen
runtime.

## 4. Work packages

### WP1 — Pinned reference corpus with an integrity gate (user items 4, 5)

- `corpus/reference/` holds the 12 baseline PDFs and the 10 web links, checked in; `corpus/snapshots/`
  holds fetched page text so link rot and a 403 cannot silently shrink the corpus.
- The corpus is indexed once into its own namespace (`origin=reference`); user uploads stay
  `origin=user`. Reference documents cannot be deleted by a project.
- **Integrity gate**, reported by `GET /api/kb` and checked before a run starts: document count ≥ 20,
  zero-chunk documents = 0, and a fixed probe set (`non-functional requirement checklist`, `KPI baseline
  target owner cadence`, `requirements gathering questions`, `traceability matrix`) must return a reference
  document in the top 3. Failure refuses the run with the reason, instead of silently writing a spec from
  an empty corpus.
- Indexing safety: allow-list of roots (repo `corpus/`, the upload temp dir) and a per-file byte cap. This
  is what makes the 5,376-Windows-files state impossible: `index_directory` currently accepts any path
  (`knowledge.py:447-478`).
- Embeddings: set `embedding_model` on the provider profile so `vector_search` is active, and keep BM25 as
  the fallback. Until that is set the status line must say "BM25 only", as it does now.
- Measured on today's code (scratch probe, `corpus_validation.json`): 12 PDFs + 10 links → **21 documents,
  191 chunks**, one URL failed (`datacamp.com` 403), no zero-chunk documents; the §4 writer's query returns
  `NFRs - Overview`, `NFRs - RFP Catalogue`, `NFRs - Guidance`; the KPI question returns the NFR overview,
  the requirements-gathering question sets and `interviewprep.org`. That is 1,593 chars per injected block.
- Retrieval tuning defect found by the probe: `knowledge.py:668-678` fuses ranks into Reciprocal Rank Fusion
  scores (≈0.016–0.017 for the top hits) while `config.yaml` `min_score: 0.05` is applied to cosine scores
  only. On a BM25-only provider the threshold does nothing. Either scale-normalise or document it.

### WP2 — Retrieval at every call site that needs it

Add a declared `knowledge_context` (and the prompt block) to: gap/plan analysis, **ledger extraction
(triage)**, section repair, glossary, critic and claims audit. Keep it off the model-free generators.

| Call site | Query seed | Block budget |
|---|---|---|
| Interview plan (exists) | brief | 2,200 |
| Next question (exists) | last answer + subject + topic + gap reason | 1,800 |
| Section writer (exists) | section title + brief head | 1,600 |
| Ledger extraction (new) | latest answer + open subjects | 1,200 |
| Section repair (new) | blocker description + section head | 1,200 |
| Claims audit (new) | the claim text being audited | 1,500 |

Cost: the measured run spent 282,924 prompt chars over 73 calls. Adding ~4,000–5,000 chars to ~12 calls is
roughly +7 % prompt volume. That is the price of grounding and it is paid in this plan.

### WP3 — Evidence anchors, so hallucination becomes checkable

- Every requirement row, user story and KPI row carries a basis: the interview turn (`Q9`) or a ledger id
  (`FACT-012`). The transcript already numbers turns (`interview.jsonl` has `q_index`).
- The assembler validates the anchor: an unknown `Qn` or an anchor-less register row is a **blocker**
  (`citation_not_found`, `missing_evidence_anchor`).
- Reference has 0 anchors, so this is an improvement on the reference, not a port. Basis is rendered as a
  compact footnote column so the PDF stays readable; PDF QA must still show zero markdown leaks.

### WP4 — Numbering and register rules (user item 6)

| Defect | Fix |
|---|---|
| `FR-` gaps in §3 | Per-kind sequences (`FR`, `NFR`, `INT`, `KPI`, `DAT`, `ASM`, `CON`, `RISK`, `OPEN`, `DEC`), contiguous per kind. Legacy sessions keep frozen ids; a schema version marks the change. |
| `NFR-004, NFR-018…` random | Same fix — NFRs no longer lose numbers to facts, decisions and integrations. |
| `FR-`/`INT-` rows in §4 | New lint `id_kind_section_mismatch`: §3 rows must be FR, §4 rows NFR (INT only when the row is an interface requirement named in §11). The register, not the drafted table, decides placement. |
| `KPI-001…009` then `KPI-032` | Remove id minting for drafted-but-uncaptured rows (`spec.py:1709-1725`). An uncaptured metric becomes a named gap in §14 and an id-less row in the metrics register. Lint `placeholder_ids_in_register` blocks any id-bearing row with no register item. |
| §3.5 "Requirements" redundant | Catch-all only when ≥3 uncaptioned FRs exist, and then named `Cross-cutting requirements`; a lint blocks a catch-all that duplicates its parent heading. |

All of this is verifiable offline by re-assembling the three saved live states, as the last two sessions did.

### WP5 — Reviewer: three layers instead of one truncated call

- **L1 deterministic** — today's 18 lints plus the new ones from WP3/WP4, plus `coverage_below_target`.
- **L2 per-section critic** — one call per LLM section with that section's full text, its ledger rows and the
  reference checklist for that section type. No middle-of-document omission possible; 8 issues max per call.
- **L3 cross-cutting, 2 calls** — a claims audit over the compact register table only (id, text, acceptance,
  basis, section) and a coverage audit against the reference section list and the NFR category checklist.
- Critic findings become lint-shaped records (`source=critic`) so the deterministic pass can re-check them;
  status advances only when L1 blockers are 0.
- Budget: 15–24 L2 calls + 2 L3 calls, against the 25 calls / 18m19s the current 2-round review already
  costs. Fewer, shorter repair passes are expected because blockers are found before the repair step.

### WP6 — Elicitation depth (the part RAG does not fix)

- Extract the NFR catalogue's numbered categories into `corpus/nfr_categories.yaml` (task 1 — the probe
  chunk shows at least 11 categories ending in Data Management). Each category with no captured requirement
  becomes an OPEN item and a required question.
- Same for the question sets in the PDFs: they become the interviewer's candidate bank, which is precisely
  "always there to guide the interviewer".
- Config-declared coverage targets per kind (FR ≥ 25, NFR ≥ 12, KPI ≥ 5 with baseline/target/owner/cadence)
  gate the end of the interview: gap analysis must propose questions until the targets are met or the user
  says stop. Targets are advisory for a free-text chat session and enforced for a guided run.

### WP7 — LangGraph

Recommended **after** WP1–WP6, not inside them. The current phases are a linear machine; LangGraph buys
checkpointing, resume and parallel branches, none of which reduce hallucination. WP1–WP6 keep each phase
behind its existing `PhaseResult` contract so a later port is mechanical re-wiring rather than a redesign.

## 5. Template changes

Reference has 24 sections; the current template has 15. Add, with kind and generator declared: Document
Information, Reconciliation of Contradictions, RBAC Matrix, Revised Process Flow. Sections that stay absent
until the ledger has the data are gated, not padded — an empty section is a lint finding, never a heading
with `TBD` inside.

## 6. Prompt-cost position

| | Now | Proposed |
|---|---|---|
| Model calls | 73 | ≤ 100 |
| Prompt chars | 282,924 | ≤ 400,000 |
| Model time (this laptop) | 25m45s | ≤ 40m |
| Reference checklist in prompts | never | every writer, extractor, critic call |

The added cost is deliberate and bounded. A leaner alternative (one whole-document critic with a bigger
window) is rejected: the local slot has finite context, and 75 KB of document plus a checklist has already
been shown to overflow.

## 7. Alternatives considered

- **Port the AutoGen pipeline as-is.** Rejected: no deterministic register, ids are model text, no anchors,
  the checker has no severity or exit code, and the existing UI, tests and renderer are thrown away.
- **Put the whole reference document into every writer prompt (102 KB).** Rejected on cost and on
  prompt-injection surface; the exemplar is used as section guidance plus a short excerpt instead.
- **Vector-only retrieval.** Rejected: needs an embedding endpoint; BM25 works today and is kept as the
  fallback path.
- **Bigger critic window.** Rejected: truncation is the failure mode, not its cause.

## 8. Risks

1. Retrieval noise becomes prompt noise. Mitigation: the integrity gate, the probe set, and a per-block
   character budget.
2. Anchors can be invented. Mitigation: `citation_not_found` validates the Q-index against the transcript.
3. Per-kind ids break existing traceability tests. Mitigation: versioned migration, offline re-assembly of
   the three saved states as the regression evidence.
4. More calls, longer runs, 90-minute e2e deadline. Mitigation: call caps per phase, measured in CI.
5. Third-party PDFs checked into the repo. Proposed default: commit them (the corpus is the product's
   baseline knowledge); alternative is fetch-at-setup, which fails offline. **Open decision.**

## 9. Verification plan

1. Offline re-assembly of `live_state7/8/9` for WP4 — ids contiguous per kind, no `FR-` in §4, no
   `KPI-00x` placeholders, lint blockers 0.
2. Corpus integrity probe as a CI test (counts, zero-chunk, top-3 probe hits).
3. Live A/B on the same brief: pinned corpus on, same model, same driver. Compare requirement counts, TBD
   count, anchors present, unresolved blockers, PDF QA warnings. This is the only honest test of the RAG
   hypothesis; the numbers in §1 are the before column.
4. Full gates before each PR: suite, ruff, format, mypy, `openspec validate --all --strict`.

## 10. Sequencing

1. WP4 numbering and register rules — deterministic, offline-verifiable, unblocks your six defects.
2. WP1 pinned corpus + integrity gate + index path guard.
3. WP2 retrieval wiring + prompt contracts + budgets.
4. WP3 anchors + claims audit.
5. WP5 reviewer layering + WP6 elicitation targets.

Each step lands with its own before/after evidence, as the last two sessions did.
