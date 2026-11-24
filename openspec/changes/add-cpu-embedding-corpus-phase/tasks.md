# Tasks — add-cpu-embedding-corpus-phase

Rule for this change: every phase is gated by a measurement, not by an assertion of intent. Tasks 1-5 build the
mechanism; task 6 re-measures it; task 7 proves it live. **A task is not done until its Verify line has been run
and its output recorded in this file.**

## 1. The corpus becomes a shipped artifact

- [x] 1.1 Create `corpus/` and copy the 12 reference PDFs from `D:/Code/Ba_gpt/TFM_BA_GPT/data` verbatim.
      *Verify (run):* `corpus/pdf/*.pdf` = **12 files, 1,353,550 bytes (1.6 MB for the whole `corpus/`)**. They live in
      `corpus/pdf/` rather than `corpus/` so the web text sits in `corpus/web/` beside them.
- [x] 1.2 `scripts/corpus_fetch.py`: read the pinned link list, fetch each through `knowledge.fetch_url`, write
      `corpus/web/<slug>.md`, and record every failure with its exception type.
      *Verify (run):* **9/10** links clean into `corpus/web/` (180,651 bytes): interviewprep 33,250 chars → 65 chunks,
      requiment interview-questions 29,974 → 69, businessanalyst 28,196 → 50, morebusiness 23,026 → 97,
      requiment most-asked 21,682 → 43, interviewplan 13,065 → 34, careertestprep 8,849 → 19, practicalanalyst
      7,872 → 15, modernanalyst 8,540 → 13. `datacamp.com` returned **HTTP 403** and is recorded in
      `corpus/links-unavailable.json` rather than left as a log line.
      *Deviation, recorded:* the link list is `corpus/links-source.txt` (copied from the reference project's
      `web link for RAG.txt`) and the manifest allows-lists that name. `modernanalyst.com` serves 103 characters
      without JavaScript, so its text was recovered from the reference project's own Chroma index
      (`--baseline-index`, 22 chunks ordered by `chunk_index`) and is labelled **`origin: baseline_index`** with
      `recovered_from` recorded — it is not presented as a fresh fetch.
- [x] 1.3 `scripts/corpus_manifest.py`: write `corpus/manifest.json` with
      `source_url, sha256, bytes, title, chunks, embedded, fetched_at` per entry.
      *Verify (run):* `build` → **21 documents, 586 chunks, 289,508 characters, 1 unavailable link**; `check` →
      `checked 22 source(s), 586 chunk(s): 0 problem(s)`. Appending one space to
      `corpus/web/morebusiness-…md` made `check` print
      `PROBLEM drift: … sha256 766642b7643e != manifest 67d945f0a1c6` and report 1 problem. The subcommand is
      `check`, not `--check`, and it additionally refuses a source that cleans to one chunk while its text exceeds
      `3 × chunk_size`, and a listed link with neither text nor a recorded reason.
      *Accident, recorded:* restoring that probe with `git checkout --` deleted the file instead (the corpus was not
      yet tracked, so there was nothing to check out); it was re-fetched and the manifest rebuilt to the same
      21/586. Committing the corpus is what makes that path safe.
- [ ] 1.4 Delete the poisoned local index and record it in a `CHANGELOG`-style note in `docs/baseline/07-*`.
      *Verify:* `state/ba_agent.db` is absent before the first gated run; `kb_status` afterwards reports only
      manifest sources (no `.csv`/`.txt` system files).

## 2. Chunking stops destroying web text

- [x] 2.1 `extract_main_content`: join block-level nodes (`p`, `li`, `h1..h6`, `blockquote`, `pre`, `dt`, `dd`,
      `caption`, `summary`) with blank lines and render headings as markdown `##` lines; keep `_STRIP_TAGS`.
      *Verify (run + unit):* the requiment.com most-asked article now cleans to **21,682 characters with 252 newlines
      and 43 chunks** (was 21,512 characters, **0 newlines**, 1 chunk); `test_web_extraction_keeps_block_structure_so_the_page_chunkes`
      in `tests/test_units.py` asserts `≥ 90 %` of the cleaned text reaches the index.
- [x] 2.2 `_heading_chunks`: a section consisting of a heading and no body is packed through the paragraph packer
      rather than emitted as `heading[:chunk_size]`, and a document with one pseudo-section larger than
      `3 × chunk_size` defers to the paragraph packer instead of keeping its first 900 characters.
      *Verify (unit):* `test_a_long_single_line_document_is_not_indexed_as_one_truncated_chunk` — a 120-sentence
      single-line document yields >1 chunk, none longer than `chunk_size`, and `≥ 90 %` coverage.
      *Measured cause, for the reviewer:* the baseline's own Chroma index shows the same flattening — two of its URL
      sources average **0.0 newlines per chunk** (`requiment…interview-questions-answers` 68 chunks,
      `requiment…most-asked` 51) while its PDF sources average 5–36; the defect was inherited, not invented here.
- [ ] 2.3 Indexer rule: refuse any document that yields 1 chunk while its cleaned text exceeds
      `4 × chunk_size`, and report it in the index result's `failed` list.
      *Verify:* unit test with a 4,000-character single-section document → `indexed: 0`, `failed: ["…single-chunk…"]`.
      (The manifest already refuses this shape at authoring time; the runtime rule is still open.)
- [ ] 2.4 `chunk_size: 900 → 600`, `chunk_overlap: 140 → 100` in `config.yaml`; token census in the audit.
      *Deliberately not done yet:* the census was measured instead of assumed — at `chunk_size` 500 / 700 / 900 the
      pinned corpus yields **908 / 680 / 586 chunks** (327,307 / 313,366 / 310,958 characters). The size changes only
      when task 6.1 shows which one retrieves better; changing it before the audit would be an unmeasured tuning knob.

## 3. Embeddings on CPU

Measured before writing the producer, because two assumptions in the plan were wrong:

- fastembed does **not** accept the LM Studio model name. The supported ids are `nomic-ai/nomic-embed-text-v1.5`
  (768-dim, 0.52 GB) and `nomic-ai/nomic-embed-text-v1.5-Q` (0.13 GB); bare `nomic-embed-text-v1.5` raises
  `ValueError: Model nomic-embed-text-v1.5 is not supported in TextEmbedding`. `config.yaml` currently stores
  `text-embedding-nomic-embed-text-v1.5` for LM Studio, so a name mapping is part of task 3.1.
- The ONNX nomic build does **not** honour a 2,048-token window. Probing with two texts that share a prefix and
  differ one word deeper in: the embeddings still differ when the difference sits at token 512
  (cos 0.99926) and are **identical (cos 1.00000) from 768 onward**. Treat the usable window as ~512–640 tokens.
  At `chunk_size: 900` the corpus averages 531 characters per chunk, so the corpus fits; the limit matters for
  user-uploaded whole-document chunks, which is the argument for the per-chunk cap in task 2.3.

- [x] 3.1 `src/ba_agent/embeddings.py`: provider protocol, `LocalOnnxEmbedder` (fastembed; default
      `nomic-ai/nomic-embed-text-v1.5`, fallback `sentence-transformers/all-MiniLM-L6-v2`), `GatewayEmbedder`
      (existing `/v1/embeddings` path).
      *Verify (run):* the whole pinned corpus encoded on CPU through the product path — **608 chunks in 21.7 s**
      (model load 0.47 s), `dim=768`, `substituted_from: null`. Probe on 191 chunks had been 3.8 s / 384-dim for
      MiniLM and 21.7 s / 768-dim for nomic; the corpus is now 586 chunks, not 191.
      *Defect found while verifying:* `search()` embedded the query with `self.gateway.embed([query])`, so with the
      CPU producer active and no gateway embedding model the query vector was `None` and the dense leg never ran —
      608 stored vectors, lexical-only search, and a `status()` that looked healthy. The query now goes through the
      resolved producer; `test_the_query_is_embedded_by_the_producer_not_the_gateway` fails on the old code.
- [x] 3.2 Config: `knowledge.embedding_provider: auto | local_onnx | gateway | off`; `fastembed` in a
      `local-embed` extra in `pyproject.toml`.
      *Verify (unit):* `tests/test_local_embedding_providers.py` — no `fastembed` + no declared model → producer is
      `None` and the reason names `fastembed`; explicit `local_onnx` without the extra refuses rather than
      substituting the gateway (the reason names the extra to install: `pip install -e '.[local-embed]'`).
      *Decision, recorded because `auto` is a policy choice:* `auto` uses the profile's declared `embedding_model`
      first and the CPU path only when nothing is declared — a machine already serving an embedding model has no
      reason to download 0.52 GB of ONNX weights for the same model. This also keeps the existing suite (which
      stubs the gateway) on the gateway path; `tests/conftest.py` now pins `fastembed_available` false for every
      test so indexing cannot fetch weights inside a suite whose promise is "milliseconds, never VRAM".
- [x] 3.3 `_store_document` embeds through the provider and stores vectors in the existing
      `kb_chunks.embedding` BLOB with `dim` (no migration).
      *Verify (run):* after indexing `corpus/` on a fresh state db,
      `SELECT COUNT(*), SUM(embedding IS NOT NULL) FROM kb_chunks` = **608 / 608**, `DISTINCT dim` = `[768]`,
      `status()["vector_search"] is True`, `vector_search_reason: active`,
      `embedding_model_tag: local_onnx:nomic-ai/nomic-embed-text-v1.5`. Three smoke queries returned hits from
      **both** legs (fused ≈0.031–0.033, i.e. both `1/(60+rank)` terms present) — a liveness check, not the
      labelled-set quality number, which stays task 6.1.
      *Found on the way (input to task 5.1):* `index_directory("corpus")` indexes whatever is in the folder,
      so `corpus/manifest.json`, `corpus/links-unavailable.json` and `corpus/links-source.txt` became searchable
      documents too (24 documents / 608 chunks instead of 21 / 586). The corpus gate must index the manifest's
      listed sources, not the directory.
- [x] 3.4 Changing the embedding model forces a full re-index rather than a mixed index.
      *Verify (unit):* index with producer `model-a` (4-dim), re-point at `model-b` (8-dim), index a second
      document → `document_count == 1`, `DISTINCT dim == {8}`, and `_embed_note` says
      `embedding model changed (local_onnx:model-a → local_onnx:model-b): the index was cleared and must be
      rebuilt`. The tag lives in the existing `settings` table (`embedding_model`), so no migration.

## 4. Fusion and thresholds

- [ ] 4.1 Dense-weighted RRF (dense 1.5, lexical 1.0, `k=60`) replacing the equal-weight fusion.
      *Verify:* on the 14-query labelled set, fused MRR@10 ≥ max(BM25, dense) (today 0.789 < 0.869 — a failure).
- [ ] 4.2 `min_cosine: 0.35` gates the vector leg; positive BM25 score gates the lexical leg; `min_score` kept as a
      deprecated alias of `min_cosine`.
      *Verify:* unit test — a candidate at cosine 0.20 is excluded while the lexical leg can still return it on
      name match; `min_score: 0.05` in an existing config still loads with a deprecation note.
      *Half done by the §3 work:* the field exists and is read — the vector leg gates on `min_cosine`, falling back
      to `min_score` when it is unset, instead of the inert fused floor. The repo's own config-audit test
      (`test_no_config_field_is_dead`) forced that into the open rather than letting a declared-but-unused knob
      ship. Still open: the BM25 `score > 0` rule, the deprecation note, and the dedicated 0.20-cosine test.
- [ ] 4.3 `rank()` returns the leg provenance per hit (bm25 / vector / both) for the audit and the session log.
      *Verify:* the audit prints the mix; `context_block()` output unchanged in shape.

## 5. The corpus precondition

The positive half of this section is in and measured; the refusal half is not, and saying so here is the point of
the section — an always-on corpus that is only ever *tried* is not a precondition.

- [x] 5.1a (added, not in the original list) `KnowledgeService.ensure_pinned_corpus()`: index the manifest's
      sources — never the folder — and call it from the start-up paths (`server` lifespan, `cli index`,
      `POST /api/knowledge/corpus`) and once per process from `search()`.
      *Verify (unit):* `tests/test_pinned_corpus.py`, 4 tests — indexed **21 documents / 594 chunks**, the indexed
      uri set equals the manifest's `path` entries, `manifest.json` / `links-unavailable.json` /
      `links-source.txt` are absent from the index, `recorded_unavailable == 1` (the 403 link is recorded, not
      indexed); a second process over the same database returns `indexed: 0, skipped: 21` with
      "manifest digest unchanged"; `force=True` replaces instead of duplicating (still 21 rows); a root with no
      manifest reports `no corpus manifest …` rather than passing as an empty corpus; and `search()` alone brings
      the corpus into the ranked set.
      *Contract bug found here:* `corpus/manifest.json` promised **586** chunks while the product chunks the same
      files into **594** — the builder counted chunks over the front-matter-stripped body, the index chunks what
      `load_file` returns. The builder now uses `load_file`, the manifest rebuilt at **21 documents / 594 chunks /
      291,688 characters**, `check` reports 0 problems, and the census is **914 / 687 / 594** chunks
      (327,923 / 315,141 / 312,871 characters) at 500 / 700 / 900 — superseding the 908 / 680 / 586 in §2.4.
- [ ] 5.1 `workflow.py`: refuse `Phase.INTAKE` when the manifest documents are not present and embedded; emit an
      event naming the missing count and the command to build the index.
      *Verify:* a scripted start against an empty store returns the refusal and asks no question (the current
      behaviour asks 26 questions against 281 bytes of knowledge).
      *Not implemented:* what exists indexes the corpus instead of refusing without it. A refusal also needs a
      decision this change has not made: "present **and embedded**" would block an interview on a machine without
      `fastembed` installed, where BM25-only retrieval over the corpus is a legitimate degrade.
- [ ] 5.2 `knowledge.require_corpus: true` default; `false` is recorded in `metadata.json` and in the refusal event
      stream.
      *Verify:* a run with the hatch off reports `corpus_required: false` in its metadata.
      *Measured context for whoever lands this:* the shipped `docs_dir` is `data`, and `index_directory` has two
      callers — `cli.py:98` and `server/app.py:476` — both explicit, no start-up auto-scan. The 5,376 documents /
      244,678 chunks with **0** vectors in the local `state/ba_agent.db` came from pointing one of those at a
      broad tree, and are still there (the file is gitignored, so it is not a shipped artifact).

## 6. Measurement

- [ ] 6.1 Promote `scratch/retrieval_quality_v2.py` to `scripts/corpus_audit.py`: labelled query set generated
      from manifest titles, recall@6 / recall@10 / MRR@10 per system (bm25, dense, fused), corpus shape, token
      census, provider used.
      *Verify:* the script runs against the repository corpus and reproduces the recorded ordering
      (dense ≥ BM25 by ≥0.05 MRR@10; fused ≥ best single leg).
- [ ] 6.2 `tests/test_corpus_quality.py`: asserts the ordering and the corpus-shape rules; skips with an explicit
      reason when `fastembed` or the corpus is missing.
      *Verify:* the test fails when the fusion weights are reverted to equal (prove it once, then restore).
- [ ] 6.3 `docs/baseline/07-corpus-indexed-measurement.md`: before/after tables — chunk counts per URL doc (1 → n),
      token distribution (38 % → x %), recall/MRR per leg (0.929/0.748 → …), index shape (poisoned → manifest-only).
      *Verify:* two audit runs agree within the stated tolerance; the file cites the script command.

## 7. Gates

- [ ] 7.1 Unit/lint/type gate: full pytest suite, `ruff check`, `ruff format --check`, `mypy src`.
      *Verify:* zero failures; the new tests run in the default (non-live) selection or are marked accordingly.
- [ ] 7.2 `openspec validate --all --strict` for this change.
- [ ] 7.3 **Live proof:** one scripted interview with the corpus gate satisfied (task 5.1) — record the document
      size, `spec_stats`, requirement-row count and lint findings; ≥2 runs because run-to-run variance measured
      33 %.
      *Verify:* bundle path recorded here; `interview.jsonl` questions that cite corpus content are counted, not
      assumed.
