# Baseline (AutoGen) vs current (LangChain rewrite) — writer, reviewer, RAG

Facts read out of both trees, with `path:line`. The current system's measured output is
`outputs/ba-20261124-062828-4ecd92`; the baseline's is `D:/Code/Ba_gpt/TFM_BA_GPT/examples/sample_session`
(declared quality goal). Companion measurement file: `03-writer-reviewer-rag-evidence.md`.

## 1 — Control flow

| | AutoGen baseline | current rewrite |
|---|---|---|
| Orchestration | One `SelectorGroupChat` of 11 participants, `TFM_BA_GPT/lib/pipeline.py:792-800`; a code-enforced `selector_func` (`lib/agents_tools_helpers.py:1368-1458`) routes every turn back through a planner agent that emits one `[ASSIGNMENT] agent=…` marker (`lib/pipeline.py:280-291`) | No planner agent: a dict maps phase → handler in `src/ba_agent/workflow.py:78-88,141-152`; phases `intake → interview ↔ clarify → summary → approval → draft → review ↔ fix → diagram → deliver → done` (`schemas.py:327-338`) |
| Order enforced by | planner marker + selector, plus `MaxMessageTermination(300)` and `TextMentionTermination('TERMINATE')` from `terminate_agent` only (`lib/pipeline.py:790`, `:217`) | engine transitions; `MAX_STEPS_PER_ADVANCE=40` and a derived step ceiling (`workflow.py:59,1041-1058`) |
| Review rounds | `MAX_CHECKER_ROUNDS = 3` (`lib/agents_tools_helpers.py:1139`), counted on checker messages containing `NEEDS_INFO`; past the cap the selector goes to the diagram agent (`:1423-1436`) | `max_review_rounds = 2` (`config.py:219`, `config.yaml:80`), checked at `workflow.py:777`; a round is only consumed when a user blocker is asked or LLM sections regenerate (`:794,853`) |
| Post-cap closure | Deterministic: `ensure_template_sections` appends missing headings filled from text already in the document or with a visible placeholder (`lib/agents_tools_helpers.py:1045-1088`), and `finalize_deliverables` reports auto-filled / placeholder / missing (`:1091-1113`) | `assemble_spec` rebuilds the canonical spine; `lint_spec` warnings ride into the deliverable; unresolved blockers are logged (`workflow.py:871-880`) |
| Structure checked against | 9 sections only (`TEMPLATE_SECTIONS` `lib/agents_tools_helpers.py:876-886`) — the 24-section reference document is **not** a code contract | 15 sections in `SPEC_TEMPLATE` (`spec.py`), with `ensure_*` spines per section |

## 2 — Where the prose prompt budget goes

Baseline prompts are inline Python strings: planner 5,561 chars (`lib/pipeline.py:208-299`), interviewer 3,858
(`:306-374`), writer 4,413 (`:473-537`), checker 2,113 (`:552-592`), diagram 1,805, terminate 2,129. A second,
**drifted copy** of every prompt lives in `lib/agents_config.yaml` (writer there says "call `write_md_file_tool`
exactly once / pass the ENTIRE final spec", pipeline says chunked write+append) and is loaded only by
`tests/test_end_to_end.py:235`; `docs/architecture.md:42` and `CONTRIBUTING.md:29` still point at it. That is a
live documentation-to-code contradiction in the baseline.

Current prompts are 15 Jinja templates totalling 497 lines (`prompts/`), largest `probe.md.j2` 52 lines.
Measured whole-session prompt spend: **282,924 chars over 73 calls** (`metadata.json.llm_usage`), i.e. ≈3.9 k
chars per call — the writer call carries the ledger + summary + one 1,600-char knowledge block.

## 3 — RAG: the load-bearing difference

| | AutoGen baseline | current rewrite |
|---|---|---|
| Injection mechanism | `TemplateSafeChromaDBVectorMemory.update_context` (`lib/rag_helpers.py:114-128`) is called by the framework **before every model call of every agent that carries the memory**; retrieved chunks arrive as a `UserMessage` labelled "Relevant reference material from the knowledge base:" | Three explicit calls: `roles/interview.py:42` (plan, 2,200 chars), `roles/interview.py:143` (next question, 1,800), `roles/writing.py:54` (section writer, 1,600). Nothing else retrieves |
| Which roles | interviewer `lib/pipeline.py:382`, summarizer `:405`, use-case `:440`, glossary `:466`, **writer `:545`**, **checker/reviewer `:600`** — six agents, same corpus object (`rag_memories` built at `:137`); planner, diagram creator `:647`, mermaid reviewer `:692` and terminate get no retrieval | interviewer (plan+question) and the section writer only. `roles/analysis.py` (the ledger extractor that decides which requirements exist), `roles/review.py` (the critic), the gap round, use cases, glossary and diagram roles get **none**; `prompt_context.py` declares no `knowledge_context` field for them and `prompts.py:44-52` rejects undeclared variables, so it cannot leak in |
| Retrieval params | `k=3`, `score_threshold=0.4` (`lib/rag_helpers.py:170-178`), chunks 500 chars / overlap 50 (`:36-84,186-187`), embedding `paraphrase-multilingual-mpnet-base-v2` (`:160-164`) — so vectors are always on | `top_k=6`, `min_score=0.05`, hybrid BM25 + cosine fused with RRF `1/(60+rank)` (`knowledge.py:646-693`); embeddings **off** (`embedding_model: null` for provider `strata`, `config.yaml:42`) → BM25 + token-overlap fallback |
| Corpus | `data/` 12 PDFs (NFR catalogue 108 chunks, NFR RFP catalogue 44, NFR checklist 21, FR template 12, RTM guidelines 11 …) + web links → **498 chunks stored** (`chromadb_storage/chroma.sqlite3`, `embeddings` = 498), state in `index_state.json` | `data/` holds 8 files, all 281-byte `claims_policy*.txt`. In the run that produced the measured document: `kb_docs` = 1, `kb_chunks` = 1, `embedded = 0` |
| Second corpus | `approved_experiences` collection from prior feedback (`lib/experience_indexer.py:51-67`), appended to the same `rag_memories` (`lib/pipeline.py:141-148`), gated by `FEEDBACK_ENABLED`; currently 0 documents | none; `chat_tools.py:98-106` exposes `search_knowledge` to the interactive chat agent only |
| Known break in the baseline | `lib/rag_helpers.py:357` calls `text_splitter.split_text`, a name that no longer exists after the splitter was replaced; the `except` at `:369-370` swallows it, so a **new** URL indexes 0 chunks while `cleaned_pages/*.txt` still appears written; `index_state.json:16-21` already lists all 5 URLs so `:429` never retries them | — |

## 4 — The two corpus hazards found in the current system

1. **`index_directory` has no provenance guard** (`src/ba_agent/knowledge.py:447-477`): any path is accepted
   (`base = Path(directory or cfg.docs_dir)`, then `base.rglob("*")`), no root allow-list, no depth or byte cap.
   The shipped `state/ba_agent.db` shows the consequence: **5,376 documents / 244,678 chunks, 0 embedded**, and
   the documents are Windows system files — `C:\Windows\System32\DriverStore\…\dlsnetparams.csv` (22,483 chunks),
   `C:\Windows\Help\en-US\credits.txt` (11,891 chunks, three times), `VoiceAccessCommon\…json` (10,160).
2. **With that index, retrieval is poison rather than empty.** A BM25 probe for `requirement` returns, in order:
   `C:\Windows\WinSxS\…help-credits.resources…`, `C:\Windows\Help\en-US\credits.txt`, NVIDIA `EULA.txt`,
   `NarratorMCAT\NOTICE.txt`. Feeding 1,600 characters of that into `prompts/section.md.j2` explains invented
   content better than "the model is bad": the reference slot is filled with unrelated text.

Both hazards are avoided in the scratch-config runs only because those runs start from an empty index — which is
the other half of the same finding: **nothing in the pipeline guarantees the reference corpus is present**. The
e2e driver uploads a 281-byte stub at `scripts/e2e_lmstudio.py:319`, *after* the pipeline finished, then probes
retrieval at `:330`. So `--rag` has never exercised the interview or the writer.

## 5 — Requirement ids and the KPI placeholders

Baseline: no id scheme at all. `grep 'FR-' lib/*.py` yields one hit, an extraction regex
(`lib/agents_tools_helpers.py:1029`); the writer prompt asks only for a "Numbered list of all requirements"
(`lib/pipeline.py:489`) and the checker repeats it (`:563`). The contiguous `FR-001…FR-066` in the reference
document is **model behaviour**, not a guarantee; positional `FR{idx}`/`BR{idx}` numbering exists only in the
export-side RTM tables (`mcp_servers/Final_deliverable_MCP_server/PDF_format_mcp_server.py:129-141,273-289`).
The reference's sections 15–24 (Document Information, Reconciliation of Contradictions, RBAC matrix, Revised
Process Flow) appear nowhere in baseline code or prompts — they were written by the model during a checker-driven
gap-closure round, with the FR-template and RTM chunks retrieved from RAG as the plausible source of those names.

Current: ids are minted by `SessionState.new_requirement_id` (`schemas.py:903-918`) from **one shared counter**
`requirement_seq` (`schemas.py:810,913-917`), so every NFR/DAT/INT/KPI consumes a number of the FR space — the
measured gaps. KPI rows are numbered a second way: `_unused_metric_ids` (`spec.py:1709-1725`) fills low free
numbers for **drafted-only** rows while the shared sequence parks the one real captured metric at `KPI-032`.
Those minted KPI ids never enter `state.ledger` (`spec.py:1735-1790`), so nothing but the
`kpi_rows_uncaptured` lint (`spec.py:2920-2939`) can chase them. The strings "TBD — not captured" are
writer-authored and survive the merge path (`spec.py:1763-1765`).

## 6 — §4 holding FR ids, and what the critic can see

`ensure_nfr_subsections` keeps a drafted subsection verbatim and only **appends** a generated table for ids not
already in that text (`spec.py:1312-1319`); its generator filters to `non_functional|data` (`:1012-1026`) and so
cannot emit `FR-`/`INT-` rows. The `FR-016`, `FR-017`, `INT-013` rows measured in §4 are therefore writer-authored
tables that passed through untouched. **No lint compares an id prefix with the section that prints it**
(`lint_spec` `spec.py:2719-3034`; the only `startswith` checks on ids are against `TBD`, `:1033,1054`). PDF QA only
checks that ids present in markdown also render (`artifacts/qa.py:138,156,208`).

The critic receives four things — project name, lint lines, a comma list of section ids, and the document
(`roles/review.py:81-87`, `prompt_context.py:149-153`) — with the document truncated to 12,000 head + 6,000 tail
chars (`review.py:43-55`). For the measured 75,712-char document that is 24 % of it: sections 6, 7, 8, 9, 10, 11,
12, 13 and 14 are entirely omitted, **including the whole KPI table the prompt tells it to police**. It also reads
`state.spec_markdown` (published at draft end, `workflow.py:740`) while the lint report it is told to trust was
computed on a freshly assembled document (`workflow.py:748-755`) — the two can differ. `MAX_REVIEW_ISSUES = 12`
drops critic issues silently beyond the cap (`review.py:59-72`); the prompt's "at most 8 issues" is not enforced.
The only writer-side feedback channel is `_fix_hint_for`, hints joined and truncated to 600 chars
(`workflow.py:1212-1218`), and regeneration pops **only LLM-authored sections** (`workflow.py:848-852`) — a defect
introduced by `ensure_nfr_subsections` or the swimlane renderer can never be regenerated away.
