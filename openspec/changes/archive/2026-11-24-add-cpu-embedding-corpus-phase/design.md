# Design — add-cpu-embedding-corpus-phase

Phase 2 of `docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md` (work package **WP9**, plus the
corpus precondition half of **WP1**). Every number below was measured on this machine; see
`docs/baseline/05-retrieval-corpus-measurement.md`.

## 1. What is actually broken, with the measurement

| Defect | Evidence |
|---|---|
| The reference corpus is not in this product | `TFM_BA_GPT/data` holds 12 PDFs (1.4 MB) + `web link for RAG.txt`, outside this repository. When they *are* indexed they do yield content (12 files → 182 chunks), but the product's own default index directory is `data/` and a live run indexes whatever is dropped there: run #9's store held **1 doc / 281 B / 0 embedded chunks** |
| The local index is poisoned | `state/ba_agent.db` → 5,376 docs / 244,678 chunks, top producers `dlsnetparams.csv` (52,960 chunks) and `credits.txt` (35,677) — `index_directory` walks `rglob("*")` (`knowledge.py:457`) so any accidental file type that passes the suffix filter is absorbed |
| Most reference links never make it in | `index_urls {scanned: 10, indexed: 1, skipped: 8}` — 8 of 10 fail or are re-skipped by digest match, and each stored URL doc is **one chunk** |
| Web pages collapse to one chunk | `extract_main_content` (`knowledge.py:256`) joins text with `" "`, so 0 newlines survive → `_HEADING_SPLIT_RE` (`:46`) finds one section → `_heading_chunks` keeps `heading[:chunk_size]` (`:73`). Measured: **21,512 chars → 1 chunk [900]** vs `_paragraph_chunks` n=27 |
| There are no vectors | `strata.embedding_model: null` (`config.yaml:42`) → `gateway.embed` raises → `_store_document` (`:547-558`) stores `vectors=None` |
| The quality threshold cannot bind | `min_score: 0.05` (`config.py:250`) gates only the cosine leg while RRF scores top out at **≈0.0167** (`1/(60+rank)`) |
| Retrieval ordering is mediocre and fusion hurts | 191 chunks / 14 labelled queries: BM25 recall@6 0.929 / MRR@10 **0.748**; dense nomic-embed-text-v1.5 **1.000 / 0.869**; equal-weight RRF 0.952 / **0.789** (worse than dense alone) |
| 38 % of chunks exceed a 128-token window | ours: chars 103/726/900, tokens 16/122/164, **73/191 > 128**; baseline: 498 chunks, tokens median 67, **0/498 > 128** |

## 2. Decisions

**D1 — the corpus is a shipped artifact, not a user upload.** `corpus/` inside the repository: the 12 PDFs copied
verbatim from `TFM_BA_GPT/data`, plus `corpus/web/<slug>.md` for the web pages, cleaned and committed. No runtime
network dependency: the 8 of 10 URLs that currently fail (403 / timeout) are recorded as failures in the manifest
instead of being silently skipped at index time, which is what hides the gap today.

**D2 — the manifest is the contract.** `corpus/manifest.json`: `{path, source_url, sha256, bytes, title, chunks,
embedded}` written by `scripts/corpus_manifest.py`. The audit and the gate both read it; a sha256 mismatch is a
drift failure, not a re-index. This is also what makes a poisoned index impossible to reintroduce: `index_directory`
keeps its extension allow-list and the pinned corpus is indexed from the manifest, never by walking a directory.

**D3 — extraction preserves structure.** `extract_main_content` walks block-level nodes (`p`, `li`, `h1..h6`,
`blockquote`, `td`) and joins them with blank lines, rendering headings as markdown `#` lines. The existing
`_STRIP_TAGS` nav/footer removal stays. Then `_heading_chunks` gets one rule change: a heading-only section is
dropped, not truncated into a fake chunk, and the indexer refuses any document that yields a single chunk while its
cleaned text exceeds `4 × chunk_size` (the measured signature of the 21,512 → 900 failure).

**D4 — embeddings run on CPU through ONNX, and say so.** New `src/ba_agent/embeddings.py`: a provider protocol with
`LocalOnnxEmbedder` (fastembed; `nomic-embed-text-v1.5` default, `all-MiniLM-L6-v2` fallback) and
`GatewayEmbedder` (the existing `/v1/embeddings` POST, kept for served models). `knowledge.embedding_provider:
auto | local_onnx | gateway | off`. Vectors go into the existing `kb_chunks.embedding BLOB` column with the `dim`
bookkeeping already implemented (`store.kb_replace_chunks`, `_pack_vector`) — no schema migration. Chunks embed in
batches of `embed_batch_size`. `fastembed` lands in the `local-embed` extra: without it the config resolves to
BM25-only **and reports that**, rather than the current silent degrade.

**D5 — fusion is weighted, thresholds are per-leg.** Dense-weighted reciprocal rank fusion (dense 1.5, lexical 1.0
at `k=60`), with `min_cosine: 0.35` gating the vector leg and any positive BM25 score gating the lexical leg. The
flat `min_score` is retained as a deprecated alias for `min_cosine` so existing config files keep loading.
Rationale for the weights: measured MRR@10 0.869 (dense) vs 0.748 (BM25) vs 0.789 (equal-weight) — equal weighting
lets the weaker leg outrank the stronger one on 4 of 14 queries.

**D6 — chunk size 600, verified by token census, not by guess.** `chunk_size: 900 → 600`, `chunk_overlap: 100`.
The audit prints the token-length distribution and fails if more than 10 % of chunks exceed 128 word tokens
(today 38 %). Re-measure after the change; if BM25 recall drops below 0.90 the size goes back up and the model
choice (2048-token nomic) carries the truncation problem instead.

**D7 — the corpus precondition belongs to the workflow, not the script.** `workflow.py` refuses `Phase.INTAKE`
when the manifest's documents are not present and embedded in the session's store; the refusal is an event in the
session log and an API error with the command to run. `knowledge.require_corpus: true` by default; setting it to
`false` is the documented escape hatch and is recorded per session, so a run without the corpus cannot be mistaken
for a run with it.

## 3. Out of scope for this change

Question-side retrieval (WP6), the coverage/claims audit (WP5), the exemplar as a code-owned skeleton (WP2/WP7),
and Transplant B as a formal experiment (WP8) all stay in later phases. This change stops at: the corpus is
present, chunked honestly, embedded on CPU, ranked better than BM25, and its absence blocks intake.

## 4. Risks

- **Model download on first index** (nomic ≈ 500 MB once, into the fastembed cache). Fallback MiniLM is 90 MB;
  both are documented, and the audit prints which provider it used.
- **ONNX vs. GGUF vectors differ.** The pinned numbers here are ONNX-specific; a gateway provider's vectors are
  stored under a different `dim`/model tag and a change of provider forces a re-index rather than a mixed index.
- **Chunk-size change moves BM25 behaviour.** Mitigated by D6's explicit rollback condition and by the audit gate.
- **Deleting the poisoned state database** discards nothing the product owns (it is random local files), but it is
  user-visible: the change ships a one-line note in the changelog and the gate rebuilds the index on next start.
