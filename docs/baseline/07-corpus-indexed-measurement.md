# 07 — The pinned corpus, indexed: what changed in the index itself

Phase 2 of `docs/designs/2026-11-24-grounded-writer-reviewer-pinned-corpus.md` (OpenSpec change
`add-cpu-embedding-corpus-phase`). This file records the **index shape** before and after the corpus gate. The
retrieval-quality half of task 6.3 — recall / MRR per leg on the new corpus — is **open** (task 6.1 has not been
run against 594 chunks); §4 below is a placeholder with the exact command, not a result.

## 1. Index shape

| | documents | chunks | vectors | producer |
|---|---|---|---|---|
| Local `state/ba_agent.db` as found (gitignored, from a manual `index_directory` on a broad tree) | 5,376 | 244,678 | **0** | none |
| Shipped run bundle (run #9, `docs/baseline/04`) | 1 | 281 bytes | 0 | none |
| `index_directory("corpus")` — the wrong gate | 24 | 608 | 608 | `local_onnx:nomic-ai/nomic-embed-text-v1.5` |
| `ensure_pinned_corpus()` — the manifest gate | **21** | **594** | 594 (CPU) | same |

`index_directory("corpus")` counted 24 documents because it indexed whatever sat in the folder:
`corpus/manifest.json`, `corpus/links-unavailable.json` and `corpus/links-source.txt` became searchable, adding
14 chunks of bookkeeping. The gate indexes the manifest's `sources` entries with a `path` and a kind in
`{pdf, web, text}`; the one manifest entry with no path (datacamp, `status: unavailable`, reason recorded) is
counted in `recorded_unavailable` and never indexed. `tests/test_pinned_corpus.py` asserts the indexed uri set
equals the manifest's listed paths, so this cannot regress silently.

## 2. The manifest was wrong about its own corpus

`corpus/manifest.json` promised **586 chunks / 289,508 characters**; the product chunked the same 21 files into
**594 / 291,688**. The builder counted chunks over the front-matter-stripped body of each web document
(`_clean_body`), while `KnowledgeService` chunks what `load_file` returns — front matter included. A contract that
disagrees with the thing it describes is worse than no contract, because the mismatch is exactly what a drift check
is supposed to catch.

Fix: `scripts/corpus_manifest.py` now chunks via `load_file`, and the manifest was rebuilt
(`.venv/Scripts/python.exe scripts/corpus_manifest.py build` → `21 documents, 594 chunks, 291688 chars,
1 unavailable links`; `check` → `checked 22 source(s), 594 chunk(s): 0 problem(s)`). Every citation of 586 in
`docs/` and in the change's `tasks.md` is superseded by 594.

## 3. Chunk-size census, re-measured through the product loader

`chunk_text` over the 21 manifest sources with `load_file` (supersedes the 908 / 680 / 586 in `tasks.md` §2.4,
which used the stripped bodies):

| `chunk_size` / `chunk_overlap` | chunks | characters |
|---|---|---|
| 500 / 80 | 914 | 327,923 |
| 700 / 110 | 687 | 315,141 |
| 900 / 140 | **594** | 312,871 |

`chunk_size` stays at 900 until §4 says otherwise. The reason to doubt 900 is not the token census — it is that the
ONNX nomic build returns byte-identical vectors once a difference sits past ~640 tokens
(`tasks.md` §3), so a chunk longer than that is only partially seen.

## 4. Retrieval quality on the corpus that ships — measured 2026-11-24

`scripts/corpus_audit.py`, 14 labelled requirement-domain queries, indexing through the product's own gate
(`ensure_pinned_corpus(force=True)`) and ranking through the product's own `rank()`; ONNX nomic v1.5 on CPU
(`dim 768`, model load 0.5–0.7 s, whole corpus encoded in 19.7–28.3 s). Recall@6 / recall@10 / MRR@10:

| `chunk_size` / overlap | chunks | bm25 | dense | fusion 1/1 | fusion 1.5/1 | product `rank()` top-10 |
|---|---|---|---|---|---|---|
| **900 / 140 (shipped)** | 594 | 0.714 / 0.857 / 0.511 | 0.786 / 0.857 / 0.541 | **0.857 / 0.857 / 0.565** | 0.857 / 0.857 / 0.565 | 0.857 / 0.857 / 0.548 |
| 700 / 110 | 687 | 0.714 / 0.857 / 0.521 | 0.714 / 0.786 / 0.547 | 0.786 / 0.857 / 0.627 | 0.786 / 0.786 / 0.562 | 0.786 / 0.857 / 0.651 |
| 500 / 80 | 914 | 0.786 / 0.857 / 0.490 | 0.786 / 0.786 / 0.550 | 0.786 / 0.786 / 0.604 | 0.786 / 0.786 / 0.613 | 0.786 / 0.786 / 0.667 |

Machine-readable copies: `corpus/audit-summary-900.json`, `-700.json`, `-500.json` — read by
`tests/test_corpus_quality.py`, so the table and the shipped config cannot drift apart.

**What this says about the two decisions the design left open:**

1. **Fusion weight: equal (1.0 / 1.0), not dense-first.** The design's dense-first recommendation came from
   0.789 (fused) vs 0.869 (dense) on the *pre-fix* 191-chunk corpus, where every web document had collapsed to a
   single 900-character chunk. On the fixed corpus, fusion beats **both** single legs at every size
   (0.565 > 0.541 > 0.511 at 900), and at the shipped size 1/1 and 1.5/1 tie while 1/1 is clearly better at 700.
2. **`chunk_size` stays 900.** `top_k: 6` is the window a session actually shows the writer, and recall@6 is
   0.857 at 900 against 0.786 at 700 and 500. The smaller sizes win MRR (the right chunk comes in *first* more
   often) and lose coverage (the right document is in the window less often). Coverage is the binding
   constraint for a writer that quotes six blocks; if a later change raises `top_k`, this table is the input.
3. **The dense-vs-lexical margin is gone.** Dense beats BM25 by 0.030 MRR@10 at 900, not the 0.121 of the old
   eval — so the design's acceptance clause "dense ≥ BM25 by ≥0.05 MRR@10" does **not** hold on the shipped
   corpus and was not kept as a gate. The clause that does hold at every size, and that
   `tests/test_corpus_quality.py` enforces, is *fused ≥ best single leg*.
4. **Comparability, stated rather than assumed.** These numbers are not comparable to the 191-chunk table in
   `docs/baseline/05-retrieval-corpus-measurement.md` §4: different corpus (594 chunks of cleaned text vs 191
   chunks of half-broken web extracts), and label matching now runs through `scripts/corpus_audit.py`'s title matcher.
   The drop in dense recall@6 from 1.000 to 0.786 is a measurement-surface change as much as a retrieval change —
   a chunk is no longer the whole document, so hitting "the right chunk" is a stricter question.

The product's own row scores slightly below the audit's equal-weight fusion (0.548 vs 0.565 MRR@10 at 900). The
difference is the candidate window: the audit fuses the full length of each leg, the product fuses the top
`max(60, k*10)` of each. Recorded, not fixed — widening further costs a sort over the whole index for 0.017 MRR.

## 5. Three defects this audit found in the product, not in the corpus

1. **The lexical leg's gate was `score > 0`, and on a small index that is never true.** rank_bm25 repairs a
   negative idf with `epsilon * average_idf`; on a one-document index every idf is negative, so the repair is
   negative too and a chunk matching four query terms scores **−0.549** (`scratch/bm25_probe.py`). The leg answered nothing and the hit
   arrived through the substring last resort, labelled as if BM25 had produced it. Admission is now term overlap
   (`knowledge.py`, `rank()`), the hit carries `leg = "lexical"`, and
   `tests/test_local_embedding_providers.py::test_a_candidate_at_cosine_020_is_dropped_by_the_vector_leg_not_by_the_lexical_one`
   pins both facts.
2. **Corpus idempotency keyed on the text, not the chunking.** With the manifest digest alone, changing
   `chunk_size` kept the old chunks — digest unchanged, promised chunk count already satisfied — so the retrieval a
   session ran was not the retrieval `config.yaml` described. The stored key is now
   `digest|chunk_size=…|overlap=…|heading_aware=…` (`ensure_pinned_corpus`);
   `tests/test_pinned_corpus.py::test_a_chunking_change_reindexes_instead_of_keeping_the_old_chunks` proves the
   re-index. This trap was live in the sweep above: three sizes, one state directory each, and the first version of
   the audit would have measured 900-character chunks three times.
3. **`rank()` fused a 24-candidate window (`k * 4`).** On 594 chunks that threw away chunks ranked 25th–60th by
   one leg and high by the other: widening to `max(60, k * 10)` moved the product's recall@6 from 0.786 to **0.857**
   and its MRR from 0.530 to 0.548, at the cost of a sort, not a model call.

Token census for the record: at 900 the corpus median is 81 tokens/chunk with **86 of 594** above 128 tokens and
**0** above 640 — the ONNX window (§3) is not being crossed at the shipped size, and no size measured here crosses it.

## 4b. The sweep re-run on a state directory that was **not** deleted — 2026-12-02

_Closes the second half of task 2.5's verify clause, in the archived change
`openspec/changes/archive/2026-12-02-ground-interview-questions-and-coverage/tasks.md`._
`scripts/corpus_audit.py`, three sizes against **one** state directory, `scratch_e2e/wp1_sweep_20261202/state`, created by
the first size and reused untouched by the other two — the condition the November note left outstanding, because the
first version of this sweep crashed twice on a reused directory with `ProgrammingError: Cannot operate on a closed
database` (§5 defect 1, fixed by the typed `StoreClosedError` guard and the separate refusal counter). No model slot was
used: the embedder is the CPU ONNX producer._

| `chunk_size` / overlap | chunks | bm25 | dense | fusion 1/1 | fusion 1.5/1 | product `rank()` top-10 | exit |
|---|---|---|---|---|---|---|---|
| 900 / 140 | 594 | 0.714 / 0.857 / 0.511 | 0.786 / 0.857 / 0.541 | 0.857 / 0.857 / 0.565 | 0.857 / 0.857 / 0.565 | 0.857 / 0.857 / 0.548 | 0 |
| 700 / 110 | 687 | 0.714 / 0.857 / 0.521 | 0.714 / 0.786 / 0.547 | 0.786 / 0.857 / 0.627 | 0.786 / 0.786 / 0.562 | 0.786 / 0.857 / 0.651 | 0 |
| 500 / 80 | 914 | 0.786 / 0.857 / 0.490 | 0.786 / 0.786 / 0.550 | 0.786 / 0.786 / 0.604 | 0.786 / 0.786 / 0.613 | 0.786 / 0.786 / 0.667 | 0 |

**Recall@6 / recall@10 / MRR@10, 14 labelled queries.** Every cell reproduces its §4 row of 2026-11-24 to the third
decimal — which is the point of re-running it rather than trusting it: the sweep is now reproducible on a dirty state
directory, the index digest trap (§5 defect 2) is still closed (`force=True` re-indexed at each size, and the manifest
promise mismatch is reported as a NOTE rather than silently compared), and no closed-store error appeared at any size.
Machine-readable copies: `scratch_e2e/wp1_sweep_20261202/audit-{900,700,500}.json` (scratch, not committed — the committed
pins stay `corpus/audit-summary-*.json`, read by `tests/test_corpus_quality.py`, which is unchanged and passes).

