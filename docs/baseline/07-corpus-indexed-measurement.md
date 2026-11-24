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

## 4. Retrieval quality on this corpus — OPEN

The 14-query labelled set in `docs/baseline/05-retrieval-corpus-measurement.md` measured
BM25 recall 0.929 / MRR@10 0.748, dense nomic 1.000 / 0.869, equal-weight fused 0.952 / 0.789 — on **191** chunks,
before the chunking fix and before the manifest fix. Those numbers do not describe the corpus that ships now.

Task 6.1 promotes the probe to `scripts/corpus_audit.py` and re-runs it here; the fusion weights in task 4.1 are
chosen from that table, not before it. Until then this section is a placeholder by design — writing a number here
first would be the mistake the design's WP0 exists to prevent.
