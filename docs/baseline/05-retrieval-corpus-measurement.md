# 05 — Retrieval and corpus measurement (pinned corpus, CPU embeddings)

Everything below was measured on this machine on 2026-11-24 against the pinned reference corpus
(`TFM_BA_GPT/data`: 12 PDFs + 10 web links). No live model calls; the only model involved is a local CPU
embedding model. Probe: `retrieval_quality_v2.py` (scratch), results `retrieval_quality.json`.

## 1. Index state

| Measurement | Value |
|---|---|
| Documents indexed | 21 of 22 sources (9 URL + 12 PDF files) |
| Chunks | 191 |
| Chunk characters | min 103, median 858, mean 726, max 900 |
| Whitespace tokens per chunk | min 16, median 122, **max 164**; **73 / 191 above 128 tokens** |
| Chunks carrying a vector in the shipped config | **0 / 191** |
| Provider embedding model | `null` (`config.yaml:42`) → `vector_search: False`, BM25 only |
| Embedding model LM Studio names | `text-embedding-nomic-embed-text-v1.5` (`config.yaml:28`) — LM Studio not running here; `GET /v1/models` on Strata returns one model: `iq3_s` |
| Documents with a visible extraction artifact in the PDF leg | 0 / 191 (an earlier claim of mangled PDF text did not reproduce and is withdrawn) |

## 2. The web leg is being thrown away (root cause of a 10 % corpus)

Every URL document contributes **exactly one chunk**:

| URL doc | stored chars |
|---|---|
| techcanvass, interviewplan.ai, interviewprep.org, practicalanalyst, careertestprep, morebusiness, requiment ×2 | 900 each |
| modernanalyst.com (`8 Questions Every BA Should Ask`) | **103** (title only; page needs JS) |
| datacamp.com | not indexed — `403 Forbidden` |

Mechanism, reproduced live: `extract_main_content` (`knowledge.py:243-268`) joins the readable text and
collapses all whitespace (`re.sub(r"\s{2,}", " ", …)`) — the output has **0 newlines**. `_HEADING_SPLIT_RE`
(`knowledge.py:46`) splits on `\n(?=#{1,6}\s)`, so there is one "section"; `_heading_chunks`
(`knowledge.py:51-79`) then hits `if not body: chunks.append(heading[:chunk_size])`.

```
https://www.requiment.com/the-most-asked-questions-about-requirements-gathering/
  extracted chars: 21,512   newlines: 0
  _heading_chunks  -> n=1,  sizes [900]          <- 96 % of the page discarded
  _paragraph_chunks -> n=27, sizes 790-893, avg 835
```

So the "web links as part of the corpus" feature today stores about 5 % of what it fetches, and the one
document that failed (103 chars) is silently kept as a valid chunk.

## 3. Corpus content gaps (not retrieval gaps)

Across all 191 chunks: `precondition` **0**, `competenc` **0**, `use case` **3**, `persona` 3, `actor` 5.
The pinned corpus therefore cannot evidence §9 Use Cases (actors, pre/postconditions) or §5 Roles/personas.
Independently, the zoom-out reviewer measured that 0 of 20 headline values in the reference deliverable
(2–5 s, 300, 2 min, 6, 85 %, 48 h) appear anywhere in the baseline's own PDFs and web text — those numbers come
from the stakeholder, never from the corpus.

## 4. Embeddings on CPU, no LM Studio (decision 2b)

`fastembed 0.9.1` + `onnxruntime 1.32.0` in a scratch venv (no torch). The project venv has no
sentence-transformers, torch, transformers or chromadb.

| Model | Dim | Cold download | Load (warm) | Encode 191 chunks |
|---|---|---|---|---|
| `sentence-transformers/all-MiniLM-L6-v2` | 384 | 22.2 s | 0.2 s | **3.0-3.8 s** |
| `nomic-ai/nomic-embed-text-v1.5` | 768 | 138 s | 1.4 s | 21.7 s |
| `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` | 768 | 148.5 s | 2.9 s | 19.2 s |

Whole-corpus embedding is therefore a **seconds** operation, not a service dependency.
`intfloat/e5-base-v2` (asked about directly) is **not supported** by fastembed's 41-model catalogue:
`ValueError: Model intfloat/e5-base-v2 is not supported in TextEmbedding`. The supported equivalents are
`nomic-ai/nomic-embed-text-v1.5` (already named in `config.yaml:28`), `intfloat/multilingual-e5-base`
(768-d, 512 tokens), `BAAI/bge-base-en-v1.5` and the MiniLM/mpnet family.

Chunk-size/model interaction, measured from the models' own configs:
`paraphrase-multilingual-mpnet-base-v2` declares `max_seq_length: 128` and `all-MiniLM-L6-v2` declares 256.
Our chunks: 73 / 191 exceed 128 tokens (0 exceed 256). The baseline avoided this by chunking far smaller —
its Chroma holds 498 chunks at min 17 / median 484 / max 500 characters, 0 of 498 above 128 tokens.

## 5. Retrieval quality, same 191 chunks, 14 labelled queries

| System | recall@6 | recall@10 | MRR@10 |
|---|---|---|---|
| BM25 only (what runs today) | 0.929 | 1.000 | 0.748 |
| Hybrid, equal-weight RRF (what the code would do) | 0.952 | 1.000 | 0.789 |
| Dense `all-MiniLM-L6-v2` | 1.000 | 1.000 | 0.851 |
| Dense `nomic-embed-text-v1.5` | 1.000 | 1.000 | **0.869** |
| Dense `mpnet-base-v2` (the baseline's model) | 1.000 | 1.000 | 0.788 |

Reading: on this corpus every system eventually finds the right document; the difference is **rank**, which is
what matters because the writer quotes one ~1.6 k-character block per section. Equal-weight RRF as implemented
(`knowledge.py:668-678`) drags the best leg down — dense alone beats the fusion. `min_score: 0.05`
(`config.py:250`) is inert for the BM25 leg and unreachable for fused scores: RRF adds `1/(60+rank)`, so a top
hit scores ≈0.0167.

A first version of this table reported recall@6 = 0.571 for every system; the labels were typed from memory
(`NFRs - Overview`) instead of the stored titles (`NFRs Overview.doc.pdf`). Expectations in the shipped audit
must be generated from the corpus manifest.

## 6. Consequences for the plan

1. Fix the web-chunk truncation before adding embeddings; 9 of 21 documents are 900-character stubs.
2. Keep BM25 and add dense, but fuse with weights (dense primary, BM25 as exact-phrase net) and per-leg
   thresholds; an equal-weight RRF with a 0.05 gate is not a hybrid system today.
3. Default embedder `nomic-embed-text-v1.5` on CPU (best rank, already the configured name, 768-token window);
   MiniLM as the low-latency fallback. Do not port mpnet unless the chunker also drops to ~500 characters.
4. Chunk size and model window must be chosen together and asserted at index time.
5. Add a use-case template and a roles/responsibilities reference to the corpus, or stop claiming §5/§9 are
   evidence-backed; and keep `examples/sample_session` out of the index (13 of 15 section titles are
   byte-identical to `SPEC_TEMPLATE`, so BM25 returns the exemplar for almost every section query).
6. Retrieval must be logged per call site (which query, which sources, how many characters) — 0 of 115 events
   in the baseline replay recorded an injection, and nothing in the rewrite records one either.
