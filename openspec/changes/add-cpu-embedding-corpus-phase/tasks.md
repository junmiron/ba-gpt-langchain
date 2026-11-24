# Tasks — add-cpu-embedding-corpus-phase

Rule for this change: every phase is gated by a measurement, not by an assertion of intent. Tasks 1-5 build the
mechanism; task 6 re-measures it; task 7 proves it live. **A task is not done until its Verify line has been run
and its output recorded in this file.**

## 1. The corpus becomes a shipped artifact

- [ ] 1.1 Create `corpus/` and copy the 12 reference PDFs from `D:/Code/Ba_gpt/TFM_BA_GPT/data` verbatim.
      *Verify:* `ls corpus/*.pdf | wc -l` = 12; total `du -h corpus` ≤ 2 MB; `git ls-files corpus | wc -l` = 12.
- [ ] 1.2 `scripts/corpus_fetch.py`: read `corpus/links.txt` (the 10 reference URLs), fetch each through
      `knowledge.fetch_url`, write `corpus/web/<slug>.md`, and record every failure with its exception type.
      *Verify:* one run prints `fetched` and `failed` counts; failures are present in the output, not swallowed
      (`modernanalyst` timed out and `datacamp` returned 403 in the probe run).
- [ ] 1.3 `scripts/corpus_manifest.py`: write `corpus/manifest.json` with
      `source_url, sha256, bytes, title, chunks, embedded, fetched_at` per entry.
      *Verify:* the manifest validates (`python -m json.tool`), lists 12 files + N web pages, and a deliberate
      byte edit to a corpus file makes `--check` exit non-zero naming that file.
- [ ] 1.4 Delete the poisoned local index and record it in `CHANGELOG`-style note in `docs/baseline/07-*`.
      *Verify:* `state/ba_agent.db` is absent before the first gated run; `kb_status` afterwards reports only
      manifest sources (no `.csv`/`.txt` system files).

## 2. Chunking stops destroying web text

- [ ] 2.1 `extract_main_content`: join block-level nodes (`p`, `li`, `h1..h6`, `blockquote`, `pre`, `td`) with
      blank lines and render headings as markdown `#` lines; keep `_STRIP_TAGS`.
      *Verify:* the requiment.com article yields **>1 section** after cleaning (today: `newlines: 0`, 21,512 chars);
      unit test on a fixture page with 3 headings and 12 paragraphs.
- [ ] 2.2 `_heading_chunks`: a section consisting of a heading and no body is dropped rather than emitted as
      `heading[:chunk_size]`.
      *Verify:* unit test — a document whose first section is a bare heading produces no 20-character chunk.
- [ ] 2.3 Indexer rule: refuse any document that yields 1 chunk while its cleaned text exceeds
      `4 × chunk_size`, and report it in the index result's `failed` list.
      *Verify:* unit test with a 4,000-character single-section document → `indexed: 0`, `failed: ["…single-chunk…"]`.
- [ ] 2.4 `chunk_size: 900 → 600`, `chunk_overlap: 140 → 100` in `config.yaml`; token census in the audit.
      *Verify:* audit prints the token distribution; share of chunks over 128 word tokens **≤ 10 %** (today 38 %).

## 3. Embeddings on CPU

- [ ] 3.1 `src/ba_agent/embeddings.py`: provider protocol, `LocalOnnxEmbedder` (fastembed; default
      `nomic-embed-text-v1.5`, fallback `all-MiniLM-L6-v2`), `GatewayEmbedder` (existing `/v1/embeddings` path).
      *Verify:* embedding the 191 pinned chunks completes on CPU; recorded wall time and dimension (3.8 s / 384 for
      MiniLM, 21.7 s / 768 for nomic in the probe).
- [ ] 3.2 Config: `knowledge.embedding_provider: auto | local_onnx | gateway | off`; `fastembed` in a
      `local-embed` extra in `pyproject.toml`.
      *Verify:* with the extra uninstalled the provider resolves to BM25-only and `status()` says so; no silent
      degrade.
- [ ] 3.3 `_store_document` embeds through the provider and stores vectors in the existing
      `kb_chunks.embedding` BLOB with `dim` (no migration).
      *Verify:* after indexing, `SELECT COUNT(*) FROM kb_chunks WHERE embedding IS NOT NULL` = total chunk count;
      `vector_search: true` in `status()`.
- [ ] 3.4 Changing the embedding model forces a full re-index rather than a mixed index.
      *Verify:* unit test — index with model A, switch to B, assert the stored `dim`/model tag is uniform.

## 4. Fusion and thresholds

- [ ] 4.1 Dense-weighted RRF (dense 1.5, lexical 1.0, `k=60`) replacing the equal-weight fusion.
      *Verify:* on the 14-query labelled set, fused MRR@10 ≥ max(BM25, dense) (today 0.789 < 0.869 — a failure).
- [ ] 4.2 `min_cosine: 0.35` gates the vector leg; positive BM25 score gates the lexical leg; `min_score` kept as a
      deprecated alias of `min_cosine`.
      *Verify:* unit test — a candidate at cosine 0.20 is excluded while the lexical leg can still return it on
      name match; `min_score: 0.05` in an existing config still loads with a deprecation note.
- [ ] 4.3 `rank()` returns the leg provenance per hit (bm25 / vector / both) for the audit and the session log.
      *Verify:* the audit prints the mix; `context_block()` output unchanged in shape.

## 5. The corpus precondition

- [ ] 5.1 `workflow.py`: refuse `Phase.INTAKE` when the manifest documents are not present and embedded; emit an
      event naming the missing count and the command to build the index.
      *Verify:* a scripted start against an empty store returns the refusal and asks no question (the current
      behaviour asks 26 questions against 281 bytes of knowledge).
- [ ] 5.2 `knowledge.require_corpus: true` default; `false` is recorded in `metadata.json` and in the refusal event
      stream.
      *Verify:* a run with the hatch off reports `corpus_required: false` in its metadata.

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
