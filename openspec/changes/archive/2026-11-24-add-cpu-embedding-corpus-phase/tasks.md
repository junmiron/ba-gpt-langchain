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
      *Status (2026-11-24, deliberately left open):* **not done, because the file is live and holds more than the
      index.** Re-measured on this machine: `state/ba_agent.db` is 364 MB with `sessions 94`, `qa_pairs 121`,
      `kb_docs 5,397` / `kb_chunks 245,272` — still poisoned, and 21 docs / 604 chunks larger than
      `docs/baseline/07-corpus-indexed-measurement.md` §1 recorded, because a `python -m ba_agent.cli serve` process
      (uv Python 3.12, pid seen at 35500) had the file open with a live WAL as recently as 16:16. Deleting a
      364 MB database that carries 94 sessions of the operator's own history, under a running server, is not a
      cleanup an implementation phase should do silently. When that server is stopped, the safe form is to drop the
      two index tables and let the start-up gate rebuild them:
      `DELETE FROM kb_chunks; DELETE FROM kb_docs;` then start any process so `ensure_pinned_corpus()` installs
      the 21 manifest sources / 594 chunks, and confirm with `/api/knowledge/status`
      (`document_count: 21, chunks: 594`). The four phase-2 measurement runs were unaffected either way: they each
      ran against their own scratch `state_dir`.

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
- [x] 2.3 Indexer rule: refuse any document that yields 1 chunk while its cleaned text exceeds the authoring
      threshold, and report it in the index result's `failed` list.
      *Verify (run + test):* `SingleChunkDocumentError` raised by `_store_document` and carried into
      `index_directory`, `index_urls`, `index_upload` and `ensure_pinned_corpus` as a named failure, so a refused
      document never reaches `kb_docs`. `test_the_indexer_refuses_a_document_that_chunked_to_one_block` feeds a
      4,000-character single-section document and asserts `indexed: 0`, `failed: [... "flat.md: single-chunk
      document: ..."]` and an empty `kb_docs()` — forcing the collapse through `chunk_text`, because with today's
      chunker it cannot happen on its own
      (`pytest tests/test_pinned_corpus.py tests/test_corpus_quality.py -q` → **14 passed, 1 warning in 7.53s**).
      Two honest adjustments to the task as written. The factor is **3 × chunk_size, not 4×**: the same rule
      already lives inside `_heading_chunks` at 3× and defers to the paragraph packer, so a looser runtime
      threshold could never fire and a stricter one would contradict the contract the manifest authors to. And the
      historical defect this phase actually shipped — a 2,700–5,700-character page that reached the chunker as 904
      characters — was **under** this threshold, caught by the manifest's authoring ratio instead; this rule is the
      backstop for a chunker regression, which is why the test manufactures the collapse.
- [x] 2.4 `chunk_size` decision (the plan proposed 900 → 600, overlap 140 → 100) plus a token census in the audit.
      *Measured decision: the change is not made — 900 / 140 stays, and the census below is superseded.* The size
      was chosen from the audit, not before it. Through the product's own chunker
      (`scripts/corpus_manifest.py` → `knowledge.chunk_text` with the shipped heading-aware options) the pinned
      corpus yields **914 / 687 / 594 chunks** (327,923 / 315,141 / 312,871 characters) at 500 / 700 / 900 — the
      earlier probe's 908 / 680 / 586 came from chunking front-matter-stripped bodies and is what the manifest
      contract bug (§5.1a) was fixed against. Quality (`docs/baseline/07-corpus-indexed-measurement.md` §4):
      recall@6 **0.857 at 900** vs 0.786 at 700 and 500, while MRR@10 is best at 500 (product 0.667, fusion 0.613).
      900 wins because `top_k: 6` is the window the writer is actually shown, and coverage inside that window is the
      binding constraint; the MRR trade is recorded rather than hidden. Token census from the audit: at 900, median
      81 tokens/chunk, **86 of 594** above 128 tokens, **0** above the ONNX window (~640); at 700 and 500, none
      above 128. If a later change raises `top_k`, that table is the input.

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

- [x] 4.1 Dense-weighted RRF (dense 1.5, lexical 1.0, `k=60`) replacing the equal-weight fusion.
      *Measured, and the premise fails: equal weights ship (1.0 / 1.0), dense-first does not.* The 1.5 came from
      fused 0.789 < dense 0.869 on the pre-fix 191-chunk corpus. On the shipped corpus that ordering is gone —
      fusion beats **both** single legs at every size: 900 → fused 0.565 vs dense 0.541 vs BM25 0.511 (MRR@10);
      700 → 0.627 / 0.547 / 0.521; 500 → 0.613 / 0.550 / 0.490 — and 1.5/1 never beats 1/1 at the sizes with the
      best recall (900 ties at 0.565, 700 is 0.562 vs 0.627). The table is in the `config.py` comment beside
      `fusion_weight_dense`, and the measurement lives in `docs/baseline/07-corpus-indexed-measurement.md` §4.
      *Verify (run):* `scripts/corpus_audit.py --weights 1.0,1.0 --weights 1.5,1.0` at 500 / 700 / 900, each writing
      `corpus/audit-summary-<size>.json`; `tests/test_corpus_quality.py::test_fusion_beats_both_single_legs_in_every_recorded_audit`
      reads those files and fails if fused < max(BM25, dense) at the shipped size.
      *Defect the comparison exposed:* the product's own `rank()` scored 0.786 / 0.786 / 0.530 on the same corpus and
      weights where the audit's fusion scored 0.857 / 0.857 / 0.565, because it fused only the top `k * 4` (24)
      candidates of each leg. Candidate depth is now `max(60, k * 10)` (`knowledge.py:_candidate_depth`), measured at
      **0.857 / 0.857 / 0.548** — recall@6 equal to the audit's fusion, MRR still 0.017 behind because the product
      fuses a 60-deep window and the audit fuses the full legs. Recorded in the same doc rather than tuned away.
- [x] 4.2 `min_cosine: 0.35` gates the vector leg; positive BM25 score gates the lexical leg; `min_score` kept as a
      deprecated alias of `min_cosine`.
      *Verify (unit):* `tests/test_local_embedding_providers.py::test_a_candidate_at_cosine_020_is_dropped_by_the_vector_leg_not_by_the_lexical_one`
      — a fake producer makes one chunk score exactly 0.20 cosine: absent from `search(vector=True)` with
      `vector_search_reason: "below min_cosine 0.35"`, present in `search(lexical=True)`, kept by `rank()`.
      `test_min_score_still_loads_as_the_deprecated_alias_of_min_cosine` covers the alias.
      *The lexical half changed under measurement:* the gate is **term overlap**, not `score > 0`. rank_bm25 repairs
      a negative idf with `epsilon * average_idf`, so on a one-document index a chunk matching four query terms
      scores **−0.54930614** (`avgdl 19.0`; add one empty document and both scores become exactly `0.0`). A
      positive-score rule would have left the lexical leg silently dead on a small corpus, with hits arriving through
      the substring last resort labelled `fallback` — the assertion in the test above (`bm25_score < 0`) is the
      measurement that keeps that from being re-introduced.
- [x] 4.3 `rank()` returns the leg provenance per hit (bm25 / vector / both) for the audit and the session log.
      *Verify (unit + run):* `Retrieved.leg` (`"both" | "vector" | "lexical" | "fallback"`) and `Retrieved.fallback`
      are populated from the candidate depth and the cosine floor; `POST /api/knowledge/search` rows now carry
      `leg` and `fallback` next to `mode`, and `mode` keeps the vocabulary the API has always published through an
      explicit leg→mode map instead of the constant `"bm25+vector"` that labelled every hit fused (renaming `mode`
      outright was rejected: `tests/test_api.py` is its only consumer, so the rename would move a public field for
      nothing);
      `scripts/corpus_audit.py` prints the mix (`{'both': 84}` over 84 top-6 hits at all three sizes), and each
      `corpus/audit-summary-*.json` records it. `tests/test_retriever.py`, `tests/test_knowledge_vector_index.py`
      and `tests/test_knowledge_url_indexing.py` pass on the new field; `context_block()` output is unchanged in
      shape. The last-resort path contributed 0 hits on the pinned corpus, asserted by the `fallback: 0` clause in
      `tests/test_corpus_quality.py::test_both_legs_are_alive_in_the_products_own_ranking`.

## 5. The corpus precondition

Both halves are in. The gate in 5.1a indexes the corpus; the refusal in 5.1 stops a run that would plan an
interview over an empty index, and the hatch in 5.2 is a config value whose use is recorded in the session's own
metadata. The decision the section owed — what "present **and embedded**" means — is answered in 5.1: the rule is
on the index, not on the vectors, and the spec's scenario wording was amended to match.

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
- [x] 5.1 `workflow.py`: refuse the intake step when the pinned corpus is not in the index; emit an event naming
      the missing count and the command to build the index.
      *Verify (unit):* `tests/test_pinned_corpus.py::test_the_workflow_halts_instead_of_planning_against_an_empty_corpus`
      — a session created against a root with no corpus ends `error` with
      "the pinned corpus is not in the knowledge index … no corpus manifest at … : the pinned corpus is not
      installed … repair: run `ba-agent index`", with `state.questions == []` and `state.plan` unset, so nothing was
      asked and no model call happened; the warning event is emitted before the halt, and
      `state.metrics["corpus"]["blocked"] is True`.
      *The decision the task left open:* the task said "not present **and embedded**". Implemented as **index, not
      vectors**, and the spec scenario was amended from "no embedded pinned-corpus document" to the index rule with a
      new scenario for the degrade. Reason: `local-embed` is an optional extra, so requiring vectors would halt an
      interview on any install that never installed fastembed — a BM25-only corpus is a reported degrade
      (`status()["vector_search_reason"]`), asserted by
      `test_a_corpus_without_vectors_is_a_degrade_and_not_a_halt`. The chunk-count clause blocks only when the
      manifest was authored at the configured `chunk_size`, the same condition that turns the audit's FINDING into a
      NOTE (`scripts/corpus_audit.py` §5). The check lives in `_step_plan` rather than `advance()` so it fires where
      the interview begins — before transcript ingestion, which is where the model calls start.
- [x] 5.2 `knowledge.require_corpus: true` default; `false` is recorded in `metadata.json` and in the refusal event
      stream.
      *Verify (unit):* `test_a_corpusless_run_with_the_escape_hatch_proceeds_and_records_the_choice` — same
      corpusless root, `require_corpus: False`: `corpus_block_reason()` returns None, and the session's recorded
      metrics read `{"required": false, "blocked": false, "reason": "no corpus manifest … not installed"}`. The
      value is written in `config.yaml` as `knowledge.require_corpus: true`, which `test_config_audit.py` and
      `test_config_audit_rules.py` require for any new `AppConfig` field.
      *Where the record actually lives:* `metadata.json` → `metrics.corpus.required`, not a top-level
      `corpus_required` key. `metrics` is already carried verbatim by `build_metadata`, so the run summary did not
      need a new top-level field; the gate still runs under the hatch (the corpus stays always-on content — the flag
      turns the halt off, not the indexing), so the report is populated either way.
      *Test-suite consequence of the precondition:* `tests/conftest.py` now installs a **mini corpus** (one markdown
      file plus a manifest authored at the test config's own `chunk_size`, promising exactly the chunk count
      `chunk_text` produces) in the `config` fixture. Without it, every tmp-root workflow test would trip the new
      refusal — which would mean the suite tested the rule only by accident. The refusal and the hatch have their own
      tests; the other 700 run with the precondition satisfied.
      *Measured context for whoever lands this:* the shipped `docs_dir` is `data`, and `index_directory` has two
      callers — `cli.py:98` and `server/app.py:476` — both explicit, no start-up auto-scan. The 5,376 documents /
      244,678 chunks with **0** vectors in the local `state/ba_agent.db` came from pointing one of those at a
      broad tree, and are still there (the file is gitignored, so it is not a shipped artifact).

## 6. Measurement

- [x] 6.1 Promote `scratch/retrieval_quality_v2.py` to `scripts/corpus_audit.py`: labelled query set generated
      from manifest titles, recall@6 / recall@10 / MRR@10 per system (bm25, dense, fused), corpus shape, token
      census, provider used.
      *Verify (run):* it indexes through the product's own gate (`ensure_pinned_corpus(force=True)`) and ranks the
      shipped row through the product's own `rank()`, so the measurement cannot drift from what a session runs;
      `--chunk-size/--chunk-overlap` and repeated `--weights` sweep the configurations. Three runs (900/140,
      700/110, 500/80 × weights 1/1 and 1.5/1) at
      `docs/baseline/07-corpus-indexed-measurement.md` §4; each writes a machine-readable
      `corpus/audit-summary-<size>.json` (tracked — the quality tests read it) and a full per-query
      `--out` detail (gitignored, kept in scratch). It also prints corpus shape per run (chunks, avg chars,
      median/>128/>640 token census, index build seconds, producer and load time), the product's leg mix, and
      `FINDING:`/`NOTE:` lines when the index and the manifest contract disagree — the note that guards the
      914-vs-594 comparison explains that the manifest promise is authored at one `chunk_size` only.
      *The recorded ordering is not the one the task expected:* dense ≥ BM25 by ≥0.05 MRR@10 fails on the shipped
      corpus (0.541 vs 0.511, margin 0.030) and fused ≥ best single leg holds everywhere; the spec delta's scenario
      was corrected to the measured clause rather than the guessed one.
- [x] 6.2 `tests/test_corpus_quality.py`: asserts the ordering and the corpus-shape rules; skips with an explicit
      reason when `fastembed` or the corpus is missing.
      *Verify (run — the test is proved to bite, per the original instruction):* eight tamper cases against a copy of
      `corpus/audit-summary-900.json` (fusion MRR below both legs; fusion recall@6 below both; a `fallback` hit in the
      product mix; one leg dead; recorded weights disagreeing with `config.yaml`; a chunk outside the ONNX window; the
      shipped `chunk_size` no longer the best window; the product row below its own dense leg) — **all eight fail the
      named test**, and the artefact is restored byte-identical afterwards
      (`sha256 08edc613e378…`, script in scratch: `quality_test_falsification.py`). Clean run:
      `pytest tests/test_corpus_quality.py tests/test_pinned_corpus.py -q` → **13 passed, 1 warning in 7.17s**.
      *What the falsification found was in the test, not the corpus:* the first version asked "does **any** recorded
      fusion row beat the single legs", so lowering the shipped pair's MRR passed (the 1.5/1 row still carried it), and
      the chunk-size test looked up the label `fusion 1.0/1.0` while the audit writes `fusion 1/1`, silently falling
      back to "best fused row". Both now resolve the row by parsing the weights and comparing them to
      `config.yaml`, and the product's own `rank()` row is held to the same bar.
- [x] 6.3 `docs/baseline/07-corpus-indexed-measurement.md`: before/after tables — chunk counts per URL doc (1 → n),
      token distribution (38 % → x %), recall/MRR per leg (0.929/0.748 → …), index shape (poisoned → manifest-only).
      *Verify (run):* §4 carries the three-configuration recall/MRR table with the script command and the three
      recorded JSON artefacts named beside it; §5 records the three product defects the audit exposed (the
      `score > 0` lexical gate, digest-only corpus idempotency, the 24-candidate fusion window). The before/after
      non-comparability is stated instead of smoothed over: the 191-chunk numbers in `docs/baseline/05-*` §4 are
      kept as history with a pointer, because a chunk there *was* a whole document.

## 7. Gates

- [x] 7.1 Unit/lint/type gate: full pytest suite, `ruff check`, `ruff format --check`, `mypy src`.
      *Verify (run):* `pytest -q` → **716 passed, 1 deselected in 188.36 s**; `ruff check src tests scripts` →
      All checks passed; `ruff format --check` → 121 files already formatted; `mypy src` → no issues in 40 source
      files. Every test this change added runs in the default selection — the corpus audit reads recorded JSON
      instead of loading ONNX (conftest's `_no_cpu_onnx_in_tests` keeps the suite off the 0.52 GB weights), and the
      one test that does drive the real ONNX producer is `tests/test_local_embedding_providers.py`'s own, which
      patches that fixture back per test.
- [x] 7.2 `openspec validate --all --strict` for this change.
      *Verify (run):* `Totals: 4 passed, 0 failed (4 items)` — re-run after the spec delta's two scenario edits
      (term-overlap admissibility, fused-not-below-best-leg) and after the corpus-precondition edit that replaced
      "no embedded pinned-corpus document" with the index rule plus the new degrade scenario.
      `scripts/doc_link_check.py` on the same tree: checked 17 documents, 1 allow-listed pattern
      (`corpus/nfr_categories.yaml`, held for `extend-spec-template-tiered`), **0 broken citations**.
- [x] 7.3 **Live proof:** one scripted interview with the corpus gate satisfied (task 5.1) — record the document
      size, `spec_stats`, requirement-row count and lint findings; ≥2 runs because run-to-run variance measured
      33 %.
      *Verify:* **four** live `serve` runs, each scored against **its own** state database, written up in
      `docs/baseline/08-transplant-b-live-corpus-runs.md` and committed as
      `docs/baseline/08-transplant-b-measurements.json`: control #10 (`ba-20261124-130147-cb396b`, transcript
      supplied), b1 (`ba-20261124-154032-29d2b4`) and b2 (`ba-20261124-160210-cdc158`) with the corpus on and answered
      by the product's own stakeholder simulator, and b0 (`ba-20261124-162532-efe6f3`, `--no-corpus`: the shipped
      `config.yaml` with only `docs_dir`, `corpus_manifest` and `require_corpus` swapped).
      The **plumbing and the precondition are proven**: `metrics["corpus"]` = `{required: true, blocked: false,
      indexed: 21, chunks: 594, promised_chunks: 594, failed: 0}` in both treatment runs against `kb_docs 21 /
      kb_chunks 594` in the live index, `/api/knowledge/status` reporting `bm25 true, vector_search true,
      vector_search_reason "active"`, and b0 recording `{required: false, indexed: 0, reason: "no corpus manifest
      at …: the pinned corpus is not installed"}` while still interviewing — the visible escape hatch, live.
      The **quality delta is negative, so the claim is falsified**: register ids 30 (control) / 3 (b1) / 4 (b2) /
      **9 (b0, corpus absent)**; functional rows 15 / 2 / 3 / 2; no run reached section 15.
      The two counters built to *count* corpus-citing questions were themselves falsified: the token-overlap rule
      scores the corpusless b0 at **88.9 %** against the treatment index — above the treatment runs' 68.8 % / 82.4 % —
      and the distinctive-vocabulary probe saturates at 100 % on both runs, so neither can support a grounding claim.
      The cause is in the code, not the corpus. **Correction the same evening, verified by reading the role modules
      rather than only `workflow.py`** (the first version of this sentence said the interview never queries the index,
      which was wrong): retrieval already reaches the **asking** side — `roles/interview.py:42` (plan, 2,200-char
      corpus block), `roles/interview.py:143` (next question, 1,800), `roles/writing.py:54` (section writer, 1,600) —
      and does **not** reach the **answering and gap-finding** side: the stakeholder simulator at
      `workflow.py:291-296` (`prompts/human.md.j2` binds it to the brief alone), `analysis.gap_analysis` at
      `roles/analysis.py:354-368` (`prompts/gaps.md.j2`) and the critic (`prompts/critic.md.j2`). Section repair is not
      a gap — `workflow.py:719` re-enters `writing.write_section`, which already carries the block. 13 of b1's 16 simulated
      answers begin "Unknown; the brief does not state", which is where the register collapses. The handoff to
      `ground-interview-questions-and-coverage` is §4-§6 of that document.
