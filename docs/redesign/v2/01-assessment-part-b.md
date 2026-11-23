# Phase 1b — RAG and MCP (part B of the v2 assessment)

Task `t_c980a4ae`. Sections 4 (RAG) and 5 (MCP). Sections 1-3 are in `01-assessment.md` (Phase 1a), sections 6-7 in `01-assessment-part-c.md` (Phase 1d). Nothing here is carried over from the earlier `docs/redesign/` documents; every finding below was produced by reading the current tree or running a command on it.

**Evidence rule applied.** Each finding cites `file:line` or a command whose output I read. Labels: **fact** (I saw it), **assumption** (inferred, not proven), **recommendation** (my judgement). Severity: Critical / Major / Minor.

**Commands actually run** (outputs read, not assumed):

```
PYTHONPATH= uv run pytest -q tests/test_chunking.py tests/test_retriever.py \
  tests/test_knowledge_vector_index.py tests/test_knowledge_url_indexing.py tests/test_embedding_selection.py
  -> 24 passed, 1 warning in 1.21s
grep -rn -i "mcp" src/ba_agent --include="*.py" tests --include="*.py"   -> 2 hits, both comments
uv pip list | grep -i -E "mcp|modelcontext"                               -> empty
git log --all --diff-filter=A --name-only | grep -i mcp                   -> empty
find . -iname "*mcp*" -not -path "./.venv/*" -not -path "./.git/*" -not -path "*/__pycache__/*"  -> empty
PYTHONPATH=src uv run python <4 probe scripts>                            -> outputs quoted inline
```

**Files read in full:** `src/ba_agent/knowledge.py` (743 lines), `src/ba_agent/retriever.py` (82 lines), `tests/test_chunking.py` (105), `tests/test_retriever.py` (99), `tests/test_knowledge_vector_index.py` (128), `tests/test_knowledge_url_indexing.py` (82), `tests/test_embedding_selection.py` (78), `tests/test_langchain_core.py` (184). Read in part: `config.py` (KnowledgeConfig + provider profiles), `models.py` (embed path), `store.py` (kb schema, vector pack/unpack), `server/app.py` (knowledge endpoints), `tools/chat_tools.py` (retrieval tool), `tools/sandbox.py` (surface).

---

## 4. RAG

### 4.1 What exists (orientation, all fact)

The knowledge base is a hand-built hybrid index over SQLite, not a vector-store library:

- Ingest: directory scan (`knowledge.py:447-478`), URL fetch (`knowledge.py:480-500`), multipart upload (`knowledge.py:502-540`), each keyed to `kb_docs` / `kb_chunks` (`store.py:154-176`).
- Chunking: heading-aware via `langchain_text_splitters.RecursiveCharacterTextSplitter` when available (`knowledge.py:51-86`), else a hand-written paragraph/sentence packer (`knowledge.py:106-165`). Defaults: `chunk_size=900`, `chunk_overlap=140`, `heading_aware=True`, `top_k=6`, `min_score=0.05`, `embed_batch_size=16` (`config.py:238-248`).
- Embeddings: HTTP `/embeddings` against the active provider (`models.py:810-838`). LM Studio declares an embedding model (`config.py:114`); the Strata profile declares none (`config.py:147`), so the shipped default configuration runs BM25-only.
- Ranking: cosine over a numpy matrix + BM25 (`rank_bm25`), fused with Reciprocal Rank Fusion, plus a token-overlap fallback (`knowledge.py:646-708`).
- Surface: `KnowledgeService` (roles, HTTP API) and `KnowledgeRetriever(BaseRetriever)` (`retriever.py:52-82`) exposed via `services.retriever` (`services.py:35-37`) and wired into the chat tools (`runtime.py:475`, `chat_tools.py:72-79`).

The ingest path is deliberately defensive: SSRF guard with redirect-by-redirect host resolution (`knowledge.py:269-370`), 25 MB upload cap and 10 MB fetch cap (`knowledge.py:37-39`), per-file failure isolation (`knowledge.py:465-467`), 200-page PDF bound (`knowledge.py:188`).

### 4.2 Findings

**F-D1 — The "hybrid" ranking is BM25 + cosine, but on a small corpus BM25 contributes nothing.** (fact — Major)
`rank_bm25`'s default BM25Okapi idf is `log((N-df+0.5)/(df+0.5))`. With N=2 documents and df=1 that is `log(1)=0`, so every term scores 0. Probe output (six-doc corpus vs two-doc corpus, same query):

```
BM25 scores on 2-doc corpus: [0.0, 0.0]
BM25 scores on 6-doc corpus: [0.6107, 0.0, 3.5172, 0.0, 0.0, 0.0]
```

A BA session's knowledge base is typically one to a few documents (the repo's own sample corpus is one file: `ls data` → `claims_policy.txt`, `wc -l` confirms a single entry). In that regime `knowledge.py:674-681` yields an empty `fused` dict and the token-overlap fallback at `knowledge.py:684-691` is the only ranking that runs. So the advertised hybrid retrieval is, for the default corpus size, a single-signal keyword search with an unmeasured scorer.
*Implication:* any Phase 2 "improve retrieval" work that tunes RRF weights is tuning a code path that does not fire for real sessions.

**F-D2 — The fallback score and the fusion score are not comparable units.** (fact — Minor)
Vector and BM25 candidates enter `fused` as RRF reciprocals `1/(60+rank)` (`knowledge.py:671`, `knowledge.py:681`), capped at 0.0167. The fallback writes the raw overlap score directly (`knowledge.py:689-691`). Probe: a fallback hit reports `score 0.8321` while a genuine hybrid hit reports `0.0167`. The citation string the model sees (`Retrieved.citation`, `knowledge.py:386-389`) prints that number as "score", so the role is shown a relevance number whose scale depends on which scorer produced the hit.
*Implication:* do not use `score` for any thresholding, logging or UI confidence display without normalising.

**F-D3 — Mixed embedding dimensions silently disable vector search for the whole corpus, and the status message states the wrong cause.** (fact — Major)
`_load_index` builds one matrix only if all vectors share a length (`knowledge.py:618`); otherwise `_matrix` stays `None` and `has_vectors` is False. The `dim` column exists in `kb_chunks` (`store.py:170`) but is never read or compared anywhere (`grep -n "dim" src/ba_agent/store.py` shows it only in the INSERT). Nothing detects an embedding-model swap, and nothing re-embeds existing chunks.
Probe (doc A embedded 4-d, doc B embedded 8-d, via `index_upload` twice):

```
chunks: 2  vector_search: False
reason: text-embedding-nomic-embed-text-v1.5 — only 2 of 2 chunk(s) vectorised; re-index once embeddings work
hits: [('## Claims triage\nThe adju', vector=None, bm25=0.832, score=0.832)]
```

The reason text is false: 2 of 2 chunks *are* vectorised. The actual cause (dimension mismatch between two embedding models) is never reported. `test_knowledge_vector_index.py:64-74` proves the opposite case is handled correctly (a partially embedded index still gets vector search), so this specific failure mode is untested and unreported.
*Implication:* a user who switches embedding providers gets silent BM25-only retrieval plus a status panel that tells them to re-index without saying why.

**F-D4 — Upload dedupe and directory-scan dedupe use different keys, so the same file can be indexed twice.** (fact — Major)
`index_directory` dedupes on `sha256` of the *extracted text* keyed by `file::<path>` (`knowledge.py:468-471`); `index_upload` dedupes on `sha256` of the *raw bytes* (`knowledge.py:513-515`) and then writes to disk with a collision-avoiding name (`knowledge.py:526-531`). For PDF/DOCX the two digests differ, so scanning then uploading the same bytes creates a second document. Probe with a PDF placed in `docs/` and then uploaded as the same bytes:

```
scan:   {'scanned': 1, 'indexed': 1, 'skipped': 0, 'failed': [], 'embedded': False}
upload: {'ok': True, 'path': '...\\docs\\spec_1.pdf', 'embedded': False}
raw-bytes sha: b37a58fb5102   extracted-text sha: e3b0c44298fc
documents: 2  titles: ['spec.pdf', 'spec.pdf']
files in docs dir: ['spec.pdf', 'spec_1.pdf']
```

Duplicate chunks crowd `top_k` with the same text, and the duplicate is re-embedded (a wasted round-trip per chunk). For plain text files the digests happen to coincide, which is why this has not surfaced in tests (`test_knowledge_url_indexing.py:65-68` only exercises the URL path).

**F-D5 — The synchronous retriever path is a different, weaker retrieval.** (fact — Minor)
`KnowledgeRetriever.invoke` calls `search_sync`, which passes `query_vector=None` (`retriever.py:63-68`, `knowledge.py:642-644`); `ainvoke` calls `search` and embeds the query (`retriever.py:70-73`). `test_langchain_core.py:53-56` asserts the sync path makes zero gateway calls — that is intentional, not a bug. But the two paths return different documents for the same query, and the sync-only helper `KnowledgeRetriever.context_block` (`retriever.py:75-82`) is used only by tests (`grep -rn "context_block"` → `test_retriever.py:79,90`; production roles call `KnowledgeService.context_block`, `interview.py:42,143`, `writing.py:54`).
*Assumption:* no production code path currently uses the sync retriever except `services.retriever` handed to the chat tool, which uses `ainvoke` (`chat_tools.py:76`).
*Recommendation:* either make the asymmetry explicit in the class docstring or drop the sync helper; a "retriever" whose two entry points rank differently is a trap for the next contributor.

**F-D6 — Every hybrid query makes a live embedding call with a 600-second read timeout.** (fact — Major)
`search` embeds the query on each call (`knowledge.py:637-639`); `ModelGateway.embed` builds a new `httpx.AsyncClient` per call with `request_timeout_s` from the active profile (`models.py:813-817`), and the LM Studio profile sets `request_timeout_s: float = 600.0` (`config.py:110`). There is no query-vector cache and no separate, shorter embedding timeout.
*Implication:* with LM Studio running but the embedding model not loaded (a common state), an interactive `search_knowledge` tool call or a role's grounding block can stall up to ten minutes before the BM25 degradation kicks in. Phase 2 should give embeddings their own timeout (seconds, not minutes) and cache the query vector.

**F-D7 — The index is rebuilt in memory on every search session and invalidated on every ingest.** (fact — Minor)
`_load_index` reads all chunks (`store.py:600-605`), tokenises them, constructs `BM25Okapi` and a numpy matrix (`knowledge.py:585-627`); `invalidate()` (`knowledge.py:578-581`) is called after every `index_directory`, `index_urls` and `index_upload` (`knowledge.py:477, 499, 539`). There is no SQLite FTS5 table — the BM25 inverted index lives only in Python memory (`grep -n "fts" src/ba_agent/store.py` → no match).
*Implication:* ingest is cheap, first query is O(corpus). Acceptable for tens of documents; a knowledge base of hundreds of PDFs pays a full rebuild per upload. Recommendation: FTS5 would remove both the `rank_bm25` dependency and the rebuild cost.

**F-D8 — The RRF claim in the module docstring is not backed by anything in the repo.** (fact / assumption split — Minor)
`knowledge.py:8` asserts hybrid RRF "measurably beats cosine alone for BA vocabulary". `grep -rn -i -E "rrf|reciprocal|benchmark|measurab" tests/ src/ba_agent/` returns that comment and nothing else: no benchmark script, no golden query set, no recall numbers anywhere. The claim is an unverified assertion inside production code.
*Recommendation:* replace with a measured number from an eval corpus, or delete the sentence.

**F-D9 — No retrieval quality is tested at all.** (fact — Major)
The 24 tests in the five RAG test files pass (command above), and they are good tests — but they cover the *plumbing*: degenerate chunk sizes don't hang (`test_chunking.py:16-20`), overlap cannot exceed chunk size (`test_chunking.py:23-27, 95-105`), partially embedded indices still vector-search (`test_knowledge_vector_index.py:64-74`), dedupe and failure isolation (`test_knowledge_url_indexing.py:52-82`), the embedding-model control persists (`test_embedding_selection.py:24-78`), and the langchain-core adapter returns documents (`test_langchain_core.py:31-65`). No test asserts that a relevant chunk ranks above an irrelevant one, or that a known query returns a known chunk. F-D1, F-D3 and F-D4 above are all invisible to the suite for exactly this reason.
*Recommendation:* before touching ranking, add a fixed corpus (10-20 documents with distractors) and assert recall@6 / rank-of-gold for ~20 BA-shaped queries ("NFR", "RACI", "SLA", "escalation path"). That is what makes the fusion design defensible.

**F-D10 — Context budgets are hardcoded per role and truncation cuts mid-sentence.** (fact — Minor)
`interview.py:42` (2200), `interview.py:143` (1800), `writing.py:54` (1600) are literals; `KnowledgeConfig` has no context-budget field (`config.py:238-248`). `fit_blocks` cuts the last block to the remaining budget (`knowledge.py:424-426`), which `test_retriever.py:95-99` confirms (`fit_blocks(["abcdefghij"], 4) == "abcd"`).
*Assumption:* a truncated citation loses the section heading's usefulness less than it loses acceptance criteria in the tail.
*Recommendation:* make the budget config-driven and truncate at a sentence boundary rather than a character count.

**F-D11 — `min_score` filters cosine only.** (fact — Minor)
`knowledge.py:667` applies `cfg.min_score` (0.05, `config.py:247`) to vector candidates; `knowledge.py:678` uses `score <= 0` for BM25, and the fallback has no threshold at all (`knowledge.py:687-691`). A query with no plausible match still returns whatever BM25 scored above zero.

**F-D12 — Ingest is security-conscious; parsing of untrusted files is not bounded.** (fact — Minor, plus one assumption)
Facts: `check_fetch_url` rejects non-http schemes, loopback, private/link-local/multicast/reserved addresses, and requires *every* resolved address to be public (`knowledge.py:273-317`); redirects are followed one at a time with the guard re-applied and a 10 MB streamed cap (`knowledge.py:330-366`); uploads are capped at 25 MB and extension-allow-listed (`knowledge.py:34-37, 504-509`); the HTTP layer rejects oversized bodies with 413 (`app.py:490, 621, 638`).
Assumption: `pypdf` and `python-docx` parse the uploaded bytes directly (`knowledge.py:183-206`) with only a 200-page bound for PDFs; a decompression-bomb or a pathological DOCX is not bounded beyond the 25 MB upload cap, and the broad `except Exception` at `knowledge.py:191` hides parser failures as empty text rather than reporting them. Worth a Phase 2 hardening pass, not a blocker.

**F-D13 — Recommendation: keep RAG local, fix the three silent-failure modes first.** (recommendation — Major)
The architecture is the right shape for this product: no external vector DB, graceful degradation to BM25, provenance in metadata (`retriever.py:24-36`), a `langchain-core` adapter so the index can feed any Runnable. The defects are not design flaws but missing truth-telling: F-D3 (wrong reason), F-D4 (silent duplicates), F-D1 (a signal that does not fire on real corpora). Fix those before adding reranking, MMR or a bigger model.

---

## 5. MCP

### 5.1 What exists: nothing (all fact)

MCP is not implemented anywhere in this codebase.

- **F-E1 — No MCP code, dependency, config, or history.** (fact — Major, as a planning fact)
  `grep -rn -i "mcp" src/ba_agent --include="*.py" tests --include="*.py"` returns exactly two lines, both comments that describe what v1 *used to* do:
  ```
  src/ba_agent/export.py:1:    """Deliverable assembly — the deterministic replacement for v1's ``terminate_agent`` MCP pipeline.
  src/ba_agent/mermaid_utils.py:3: v1 delegated this to an MCP server plus ``xelatex`` ...
  ```
  `uv pip list | grep -i -E "mcp|modelcontext"` → empty. `pyproject.toml:15-23` lists `langchain-core`, `langchain-openai`, `langchain-text-splitters`, `numpy`, `rank-bm25` — no MCP SDK. `find . -iname "*mcp*" -not -path "./.venv/*" -not -path "./.git/*" -not -path "*/__pycache__/*"` → empty. `git log --all --diff-filter=A --name-only | grep -i mcp` → empty, i.e. no MCP server file has ever been added to this repository's history. There is no `mcp_servers/` directory.
  Any statement that "MCP integration exists" is false for this repo.

- **F-E2 — The tool surface is six in-process `@tool` functions plus a sandbox.** (fact)
  `chat_tools.py:36,55,72,83,99,127` define `get_session_state`, `list_requirements`, `search_knowledge`, `read_artifact`, `add_ledger_note`, `skip_subject`; `tools/sandbox.py:19-84` is a root-restricted file read/write class. There is no tool registry, no discovery mechanism, no allow-list, and nothing that could host an external tool — `bind_tools(list(tools))` (`models.py:806`) takes a plain Python list.

- **F-E3 — The only external I/O is direct HTTP.** (fact)
  Web fetching (`knowledge.py:330-370`) and the model/embedding gateway (`models.py`) talk to hosts over httpx. Everything else — diagram rendering, PDF assembly — is deterministic local code (`export.py`, `artifacts/`, `mermaid_utils.py`). No transport, no stdio subprocess, no session negotiation exists.

### 5.2 What MCP would have to earn

- **F-E4 — The only gap MCP plausibly fills is external-system adapters, and that is a Phase 3 question.** (recommendation — Major)
  Nothing in the product today needs an MCP server: retrieval, sandboxing and export are local and measurable. External integrations (GitHub for spec storage, Jira/Confluence/SharePoint for handoff) are the only candidates. Before writing one, define the adapter interface in-process first — an `Integration` protocol with read/write methods and tests. If that interface is clean, an MCP wrapper is a thin transport layer; if it is not, an MCP server just moves the mess out of the repo.
  *Assumption:* the owner's stated interest in MCP is about integrations, not about replacing the deterministic pipeline. That assumption should be confirmed before Phase 3 work is scheduled.

- **F-E5 — Replacing the deterministic export pipeline with MCP would break the run contract.** (fact + recommendation — Major)
  `export.py:1` states the pipeline is "the deterministic replacement for v1's `terminate_agent` MCP pipeline", and `mermaid_utils.py:3` records why v1's MCP-plus-`xelatex` route was abandoned (absolute Linux paths baked into YAML, broken on Windows). The current pipeline emits `pdf_qa.json` and `metadata.json` — machine-checkable QA that the test suite asserts (`grep -rn pdf_qa tests/` shows assertions in `test_pdf_export.py`). An MCP-rendered deliverable cannot produce that contract without an eval harness on the far side. Keep export deterministic.

- **F-E6 — If MCP is adopted, the v1 failure modes are already documented and must be prevented.** (fact + recommendation — Minor)
  `docs/ANALYSIS.md:77` (hard-coded Linux paths in `mcp_tools` kwargs), `docs/ANALYSIS.md:92` ("two sources of truth for tools": Python function tools, MCP servers on disk, agent-as-tool), `docs/ANALYSIS.md:108` (`mcp_debug.log` committed to the repo as the only observability). Concrete guardrails for a Phase 3 server: prefix every tool name with the service, `readOnlyHint`/`destructiveHint` annotations are hints and not authorization (server-side checks on every call), bounded responses with pagination, and one pinned SDK version in `pyproject.toml` plus a lockfile — the repo currently has neither an MCP SDK nor a protocol revision to record.

- **F-E7 — Prior v2 drafts assert an integration shape the code does not have.** (fact — Minor)
  `docs/redesign/v2/_out_of_order/03-diagrams.md:145-156` contains a section "Integration rollout — native core, MCP periphery" with an MCP subgraph. I did not read that file in full; the grep output shows it diagrams servers that do not exist in `src/`. Flag it so Phase 2/3 planning does not treat it as an implemented boundary.

## Not assessed (sections 4 and 5)

Deliberately out of scope or not read (this is the honest remainder):

- **RAG:** live embedding behaviour against a real LM Studio server — every test above runs offline against `FakeGateway`/toy gateways, so nothing here is evidence about real embedding quality, dimension or latency; `data/` contains one sample document, so no corpus-scale measurement is possible.
- **RAG:** `store.py` beyond the `kb_docs`/`kb_chunks` schema and vector pack/unpack; `server/app.py` beyond the knowledge endpoints; the web UI's retrieval controls (Phase 1d).
- **MCP:** the v1 MCP servers referenced in `docs/ANALYSIS.md` do not exist in this repository and were never in its git history, so their configuration could not be inspected.
- **Neither:** `docs/redesign/` (the superseded Phase 0-1 documents) and `docs/redesign/v2/_out_of_order/` were grepped but not read end-to-end, per the card's "no reuse" rule.

---

## Verdict

**RAG:** the design is sound and the plumbing is well tested; ranking itself is untested and three silent failures (dimension mismatch, duplicate ingest, BM25-on-small-corpora) mean the "hybrid" label overstates what runs in a real session. Fix F-D1/F-D3/F-D4 and add a recall test before anything else.

**MCP:** there is no MCP. Any plan that assumes one exists is describing an aspiration. The decision to make is not "which MCP server" but "which external integrations, behind what in-process interface" — and that decision belongs to the owner, not to Phase 2 code.

---

## Orchestrator verification of part B (independent re-check, same session)

Every claim above that drives a design decision was re-run or re-read. Results:

| Finding | Check | Outcome |
|---|---|---|
| F-D6 600 s embedding timeout | `sed -n '105,115p' config.py` → `request_timeout_s: float = 600.0` on the LM Studio profile | confirmed |
| F-D6 default profile is BM25-only | `config.py:147` → Strata profile `embedding_model: str \| None = None  # no embeddings served -> BM25-only retrieval` | confirmed |
| F-D3 matrix built only when all vectors share a length | `knowledge.py:618` `if len({len(vector) for vector in vectors}) == 1:` | confirmed |
| F-D3 `dim` column never read | `grep -n dim src/ba_agent/store.py` → schema at :173, INSERT at :579, nothing else | confirmed |
| F-D2 RRF reciprocals | `knowledge.py:671, 681` both `+ 1.0 / (60 + position/rank)` | confirmed |
| F-D4 dedupe keys differ | `index_directory` uses `sha256_text(raw)` (`knowledge.py:468`), `index_upload` uses `hashlib.sha256(data)` on the bytes (`knowledge.py:513`) | confirmed |
| F-D8 unverified docstring claim | `knowledge.py:8` literally says "hybrid retrieval with Reciprocal Rank Fusion, which measurably beats cosine alone for BA vocabulary" | confirmed - no benchmark exists |
| F-D9 no ranking-quality test | `test_knowledge_vector_index.py:81` asserts only `assert hits, "ranking returned nothing"` plus a misalignment guard | confirmed |
| F-D7 no FTS5 | `grep -n fts src/ba_agent/store.py` → no matches | confirmed |

**One correction to F-D1.** The mechanism is broader than "two documents". BM25Okapi's idf is `log((N-df+0.5)/(df+0.5))`, which is exactly 0 when `df = N/2`. Probe run in this session:

```
corpus 2 docs, query term in 1 doc:  [0.0, 0.0]
corpus 6 docs, query terms in 3 docs: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
```

So BM25 contributes nothing not only for tiny corpora but whenever a query term appears in half the documents - which is the normal case for a term like "claims" across a few related policy files. The practical conclusion is unchanged and stronger: on a realistic BA corpus the "hybrid" ranking is carried by cosine plus the substring fallback, and the BM25 leg is often silent.

**One finding part B missed.** Step 2 asks how "the knowledge collection (templates and style) and the approved-session collection are organised". There is no approved-session collection. `grep -rn approved src/ba_agent/` returns only approval-state flags (`schemas.py:611`, `schemas.py:721 approved_summary`, `runtime.py:415 approve`, `spec.py:148`); no session is ever re-ingested into `kb_chunks`. The only thing that survives a run is the `lessons` table (`store.py:34-75`, written at deliver time in `workflow.py:985-1030`, ranked by recurrence then recency per `store.py:508`, injected into the next plan prompt as `prior_lessons` limited to 8 in `roles/interview.py:50`).

This is **F-D14 · Critical · fact**: the memory layer the Phase 3 design must choose between (notes / vectors / ADRs) has exactly one of the three implemented, and it is a flat 8-item list, not a retrieval corpus. Any Phase 2 memory decision that assumes approved sessions are searchable is assuming something that does not exist.
