# Writer, reviewer and RAG — measured evidence (2026-11-24)

Everything below is read out of files and databases, not from the driver's prose. Two systems are compared:
the current rewrite (`src/ba_agent`, live bundle `outputs/ba-20261124-062828-4ecd92`, state
`…/cache/scratch/live_state9/ba_agent.db`) and the AutoGen baseline whose output is the quality goal
(`D:/Code/Ba_gpt/TFM_BA_GPT/examples/sample_session/functional_specification.md`).

## E1 — the reference (quality goal) vs the current live document

| Measure | GOAL (AutoGen sample_session) | current run #9 |
|---|---|---|
| words | 15,272 | 12,440 |
| `##` sections | 1..24 (incl. Document Information, Reconciliation of Contradictions, RBAC matrix, Revised Process Flow) | 1..14 + Appendix A |
| FR rows in §3 | 60 (`FR-001`…`FR-060`) | 16 (`FR-001…FR-031`, **15 gaps**) |
| unique FR ids in document | 66, **contiguous 1..66** | 16, non-contiguous |
| unique NFR ids | 59, **contiguous 1..59** | 8: `4,18,19,21,24,26,27,29` |
| unique KPI ids | 7, contiguous | 10: `1…9` **plus `32`** |
| §4 rows whose id is not `NFR-` | 0 | **8** (`DAT-005`, `FR-009/016/017/020/023`, 2× `INT-`) |
| `TBD` markers | **5** | **164** |
| `not captured` markers | 0 | 45 |
| tables | 40 | 27 |
| interview records / mean answer length | 11 Q + 11 A, mean **551** chars, max 2,410 | 26 Q+A, mean **199** chars, max 248 |
| ids minted per interview answer | ≈ 11 | ≈ 1.3 |

## E2 — RAG: the corpus was empty during the run that produced the document

- `live_state9/ba_agent.db`: `kb_docs` = **1 row**, `kb_chunks` = **1 row**; that document is
  `data/claims_policy_6.txt`, **281 bytes**, `embedded = 0`.
- `metadata.json`: `backend.embedding_model: null` → vector search off, BM25 only.
- `scripts/e2e_lmstudio.py:319` uploads that 281-byte stub **after** the pipeline finished
  (artifacts registered 08:04, upload 08:04) and only then queries it (line 330). So `--rag` proves
  retrieval plumbing, not that the interview or the writer ever saw a retrieved chunk.
- Repo corpus directory `data/` holds only `claims_policy*.txt` (7 × 281 B). The baseline corpus is
  `TFM_BA_GPT/data` (12 PDFs: NFR catalogue, NFR checklist, RTM guidelines, FR template, BA question sets;
  `data/web link for RAG.txt`: 10 URLs), `index_state.json` (12 files + URLs indexed),
  `chromadb_storage/chroma.sqlite3` = **4.0 MB**, `cleaned_pages/` = 120 KB.

## E3 — who gets retrieved context in the current system

Retrieval call sites (`services.knowledge.context_block`):

- `roles/interview.py:42` — interview **planning**, 2,200 chars
- `roles/interview.py:143` — next **question**, 1,800 chars
- `roles/writing.py:54` — section **writer**, 1,600 chars

No retrieval in: `roles/analysis.py` (the ledger extractor that decides which requirements exist),
`roles/review.py` (the critic), `roles/diagram.py`, the gap round, use-case and glossary passes.

## E4 — what the critic actually sees

`src/ba_agent/roles/review.py:43-55`: head `12,000` chars + tail `6,000` chars of the assembled document.
Run #9's document is 75,712 chars → the critic reads **24 %** of it; §5–§11 fall in the elided middle.
It receives the lint report and a comma list of section ids (`review.py:81-87`), **not** the interview
transcript, not the ledger, not the knowledge base. `MAX_REVIEW_ISSUES = 12` (`review.py:59`), and the
prompt caps it at 8 issues with "Never invent missing information yourself" (`prompts/critic.md.j2`).
Review rounds are capped at 2 (`metadata.json: review_rounds: 2`), after which 8 unresolved blockers were
listed rather than fixed.

## E5 — where the numbering comes from

`spec.py` mints every register id from one shared sequence (`requirement_seq` / `new_requirement_id`), so
the kinds interleave by capture order: `FR-001, FR-002, FR-003, NFR-004, DAT-005, FR-006 … INT-011 …
KPI-032, DAT-033`. Registers are emitted with those capture-time numbers, which is why §3 shows
`FR-001,002,003,006,007,008,009,010,014,016,017,020,023,028,030,031` and §4 starts at `NFR-004`.

## E6 — where the nine empty KPIs come from

The drafted §10 block in the saved state says, in the model's own words: *"The draft includes placeholder
KPI-001 through KPI-009, but none has an approved baseline… No requirement id is shown here because no KPI
requirement was captured"*, and its table rows are `| KPI-001 — TBD | TBD — not captured | … |`.
`ensure_kpi_subsections` / `_drafted_metric_rows` then minted a fresh id per drafted row, so the emitted
table carries `KPI-001…KPI-009` with `Traces to KPI-001` (self-reference) next to the one real captured
reporting requirement, `KPI-032`.

## E7 — prompt budget

`metadata.json:llm_usage`: 73 calls, **282,924 prompt chars total** (≈ 3.9 k chars per call), 136,902
completion chars. Interview phase: 7 model calls, 57 s of model time for 26 questions. Review phase:
25 calls, 18 m 19 s.

## Defects confirmed by the above

| # | Reported | Verdict |
|---|---|---|
| D1 | FR numbering incorrect | **Confirmed** — shared capture-order sequence, gaps in §3 |
| D2 | §3.5 titled "Requirements" redundant | **Confirmed** — it is the change's catch-all subsection; the GOAL's §3.5 is a real capability ("Notification Requirements") |
| D3 | §4 table contains FR ids | **Confirmed** — 8 of 16 rows; no lint enforces id-prefix↔section agreement |
| D4 | NFR numbering random | **Confirmed** — same shared sequence |
| D5 | KPI ids 1-9 then 32 | **Confirmed** — ids for drafted placeholders minted first; the one captured metric got 32 |
| D6 | nine empty KPIs with no captured metric | **Confirmed** — model-authored placeholders were promoted to register ids instead of being dropped |
| D7 | reviewer weak, writer under-grounded vs baseline | **Confirmed in part** — E2/E3/E4: empty corpus, no retrieval for ledger/critic, critic sees 24 % of the document and no transcript. Not yet quantified for hallucination rate (needs a claim-vs-answer audit) |

## 8. Transplant A — the goal run's own transcript through the current pipeline (measured)

Input: `TFM_BA_GPT/examples/sample_session/interview.jsonl` (22 turns, 8,326 chars, 11 Q/A), fed through
`roles/analysis.py:195 ingest_transcript` on this repo's current code, model `iq3_s`, provider `strata`,
with an **empty corpus** (`docs_dir` pointed at an empty scratch directory) and no interview.
Driver: `transplant_a.py` in the Hermes scratch dir; 11 triage calls, 1 call failed.

| Measure | Run #9 (canned e2e harness) | Transplant A (goal transcript, no corpus) | Goal document |
|---|---|---|---|
| Ledger items | 215 | 269 | — |
| Requirement rows (`kind=requirement`) | 33 | 70 | 125 (66 FR + 59 NFR) |
| Requirement-class rows (+ constraints) | 33 + 8 | 79 | — |
| Facts / decisions / assumptions / risks | 60 / 40 / 28 / 19 | 98 / 43 / 21 / 17 | — |
| Open questions | 27 | 11 | — |

**Reading.** Replacing only the *input* — same model, same code, same (zero) retrieval — multiplied captured
requirements by 2.4x and closed most of the open-question backlog. Requirement inventory is dominated by
what the stakeholder says, not by what the corpus holds. This is consistent with the corpus probe: the pinned
PDFs contain no instance of the reference document's own numbers (uptime, latency, throughput, budget), so
they can supply taxonomy and vocabulary but not content. It does not measure whether the corpus improves
structure or wording; that needs Transplant B (§6 of the design).

### 8.1 Run-to-run variance and the category split (second transplant, same input)

The same probe repeated on a fresh ledger (`transplant_a2.log`):

| Measure | Transplant A run 1 | Transplant A run 2 |
|---|---|---|
| Ledger items | 269 | 229 |
| `kind=requirement` rows | 70 | 47 |
| constraints | 9 | 7 |
| facts / decisions / assumptions / risks / open | 98 / 43 / 21 / 17 / 11 | 83 / 37 / 26 / 18 / 11 |
| Model calls (1 failure each) | 11 | 11 |

Requirement-category census of run 2: `functional 36`, `integration 4`, `reporting 3`, `non_functional 3`,
`data 1`. Against the reference document's **66 FR + 59 NFR**, from the *same transcript the baseline
interviewed with*: functional capture is ~55 % complete, non-functional capture is **3 of 59**, reporting
metrics **3**.

Two conclusions the design depends on:

1. **Elicitation explains the functional gap, taxonomy explains the non-functional gap.** Identical rich
   input still produced 3 NFRs, because nothing in the current intake asks NFR-category questions. The
   pinned catalogue's load-bearing value is the NFR/KPI half, not the FR half — which is exactly the defect
   list the user reported (empty §10, FR rows inside §4, no KPI captured).
2. **Run-to-run variance on identical input is 70 → 47 requirement rows (−33 %).** Any before/after claim in
   the verification plan needs at least two runs per configuration, or the measured "improvement" is noise.
