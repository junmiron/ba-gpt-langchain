# add-cpu-embedding-corpus-phase

## Why

The design's central premise — that a grounded, always-on knowledge base lifts deliverable quality — has never
been testable in this repository, and the measurements in `docs/baseline/05-retrieval-corpus-measurement.md` show
why not, three ways at once:

1. **The interview starts with nothing.** A scripted live run (run #9) indexed **1 document, 281 bytes, zero
   embedded chunks**. The 12 reference PDFs and 10 reference links that make the baseline output good exist only
   in the sibling AutoGen project (`D:/Code/Ba_gpt/TFM_BA_GPT/data`, 1.4 MB), outside this product's reach.
2. **The web half of the corpus is silently destroyed by chunking.** `extract_main_content`
   (`knowledge.py:256`) joins a page's text with `" "` and no block separators, so the document has no headings
   to split on, and `_heading_chunks` then keeps only `heading[:chunk_size]` (`knowledge.py:71-74`). Measured on
   `https://www.requiment.com/the-most-asked-questions-about-requirements-gathering/`: **21,512 characters of
   cleaned text became one 900-character chunk (≈96 % discarded)**; 8 of 10 reference URLs contribute a single
   boilerplate-first chunk apiece.
3. **The vector leg produces no vectors.** `store.py:172` has an `embedding BLOB` column, `_load_index` reads it,
   `search` scores it — and `strata.embedding_model` is `null` (`config.yaml:42`), so `_store_document` embeds
   nothing and every document degrades to BM25 (`knowledge.py:547-558`). BM25 measures recall@6 0.929 / MRR@10
   **0.748** on the 191-chunk pinned corpus against **1.000 / 0.869** for a CPU ONNX `nomic-embed-text-v1.5`, and
   the current equal-weight RRF fusion lands at 0.952 / **0.789** — *worse than the dense leg alone*.

Retrieval quality is now measured on this repository's own corpus, so it can be gated rather than argued about.

## What Changes

- **The pinned corpus ships inside this project.** `corpus/` with the 12 reference PDFs +
  `corpus/links-source.txt`, and a committed `corpus/manifest.json` (source, sha256, title, chunk count) produced by a
  deterministic index step. The poisoned local index — `state/ba_agent.db`, gitignored, holding **244,678 chunks
  of random Windows files** indexed by `index_directory`'s unbounded `rglob("*")` — is deleted and the state
  directory rebuilt from the pinned corpus. (Correction to the design draft: that database was never committed to
  git; it is the local state file the product initialises, which is worse in one way and better in another.)
- **Corpus gate, fail-closed.** Before `Phase.INTAKE`, the workflow refuses to start an interview when the pinned
  corpus is not indexed and embedded, so "RAG was on" stops being a flag on a script and becomes a precondition
  with a reason string.
- **Web extraction preserves block structure** (`<p>`, `<li>`, headings → markdown headings), and
  `_heading_chunks` no longer emits a heading-only chunk. **BREAKING** for stored documents: re-indexing is
  required after this change, so the manifest sha256 changes and the gate forces it.
- **Embeddings computed locally on CPU** through ONNX `fastembed` (no torch, no LM Studio slot, model download
  once): `nomic-embed-text-v1.5` default, `all-MiniLM-L6-v2` fallback for speed (21.7 s vs 3.8 s for the 191
  pinned chunks). `embedding_provider: local_onnx`; the existing OpenAI-compatible `/embeddings` path stays for
  anyone who prefers a served model.
- **Fusion stops being equal-weight.** Dense-weighted reciprocal rank fusion with per-leg thresholds
  (cosine ≥ 0.35, BM25 score > 0) replaces the flat `min_score: 0.05`, which is inert on RRF output: fused scores
  top out at ≈0.0167, so every hit passed and weak hits ranked first.
- **Chunk size reduced and token-censused**: `chunk_size: 900 → 600`, because 73 of the 191 pinned chunks exceed
  128 word tokens and every 128-token model truncates them silently (the AutoGen baseline's 498 chunks max out at
  90 tokens).
- **`scripts/corpus_audit.py` + `tests/test_corpus_quality.py`**: the retrieval-quality harness becomes a
  maintained gate. Acceptance on the 14-query labelled set: dense ≥ BM25 MRR@10 + 0.05, and fused ≥ best single
  leg. Recorded numbers stay in `docs/baseline/05`; the test asserts the ordering, not the digits.

## Outcomes for later phases

Phase 3 (`ground-interview-questions-and-coverage`) can only ask corpus-grounded questions once the corpus is
reliably *retrievable* — its top slices are BM25-friendly boilerplate today. Phase 4 (`add-claims-and-coverage-review`)
audits prose against the ledger; phase 5 (`extend-spec-template-tiered`) adds the tiered template and the
measurement-validity work package. Both stay out of this change.

## Impact

- Affected specs: `knowledge-retrieval` (new capability, 5 requirements),
  `functional-specification-document` (MODIFIED: the corpus precondition).
- Affected code: `src/ba_agent/knowledge.py` (extraction, fusion, thresholds), `src/ba_agent/embeddings.py`
  (new: ONNX provider), `src/ba_agent/config.py` (`embedding_provider`, chunk size, per-leg thresholds),
  `src/ba_agent/workflow.py` (corpus gate), `pyproject.toml` (`local-embed` extra), new `corpus/`,
  `scripts/corpus_audit.py`, `tests/test_corpus_quality.py`.
- **Dependency**: `fastembed` (~15 MB wheel + onnxruntime) as an **optional extra** so the base install stays
  lean; without it the product runs BM25-only with a loud config error rather than a silent degrade, and the
  corpus audit skips with an explicit reason instead of passing vacuously.
- Risk: model download (~500 MB for nomic, ~90 MB for MiniLM) on first index on an offline machine; mitigated by
  the documented `--model` fallback and by caching the file under the user's HF-style cache directory.
- Rollback: the corpus gate is one config boolean (`knowledge.require_corpus`); turning it off restores today's
  behaviour without touching the retrieval code.
