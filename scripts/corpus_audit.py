#!/usr/bin/env python3
"""Measure retrieval quality on the pinned corpus: lexical, dense, and weighted fusion.

This is the promotion of the throwaway probe behind ``docs/baseline/05-retrieval-corpus-measurement.md``
into a maintained script (OpenSpec change ``add-cpu-embedding-corpus-phase``, task 6.1). It exists because
two decisions in that change are supposed to be made on evidence, not on feel: ``knowledge.chunk_size``
(task 2.4) and the fusion weights plus per-leg thresholds (task 4.1/4.2). Run it after any change to the
corpus, the chunking, or the embedding producer, and paste the table it prints into
``docs/baseline/07-corpus-indexed-measurement.md``.

The corpus is indexed **through the product** — ``KnowledgeService.ensure_pinned_corpus()`` — so the audit
cannot drift from what a real session ranks against. Chunk vectors come from the store the product wrote;
the dense query vector comes from the same producer that made them.

What it scores is a 14-query labelled set: each query names the corpus sources that would answer it. The
labels are the audit's only subjective part and they were written by hand against the corpus file list
(the v1 mislabels and the correction are recorded in ``docs/baseline/05-*``). A query counts as a hit when
a retrieved chunk's document title contains one of its acceptable source strings.

The lexical leg is a small pure-Python Okapi BM25 over the product's chunks, not the product's own
``rank_bm25`` call: the audit needs each leg scored separately (the product only exposes the fused result),
and it must stay runnable without optional dependencies. Its numbers therefore rank *documents*, and the
fusion it sweeps reproduces the product's reciprocal-rank math (``1 / (60 + rank)``) rather than its score
scale. If the two lexical implementations ever disagree materially, that disagreement is itself a finding
worth writing down — do not quietly average them.

Usage::

    .venv/Scripts/python.exe scripts/corpus_audit.py \
        --state-dir /path/to/scratch/audit_state \
        --weights 1.0,1.0 --weights 1.5,1.0 --weights 2.0,1.0 \
        --out /path/to/scratch/corpus_audit.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ba_agent.config import AppConfig  # noqa: E402
from ba_agent.knowledge import KnowledgeService  # noqa: E402
from ba_agent.store import Store  # noqa: E402

# (query, acceptable source strings). Source strings are matched against the document
# title after normalisation, so a substring like "NFRs - Catalogue" covers the file stem
# and any decorated title.
QUERIES: list[tuple[str, list[str]]] = [
    ("non functional requirements performance security availability", ["NFRs Overview", "NFRs - Catalogue"]),
    ("response time target uptime recovery time objective", ["NFRs Overview", "NFRs - Catalogue", "NFRs Guidance"]),
    ("audit trail logging retention", ["NFRs - Catalogue", "Traceability"]),
    ("requirements traceability matrix", ["Traceability"]),
    ("functional requirements specification template fields", ["Functional Requirements Specification Template"]),
    (
        "how to gather requirements from stakeholders questions",
        ["RequirementsGatheringQuestions", "Effective Questions", "crucial questions", "Requirements Elicitation"],
    ),
    (
        "elicitation techniques workshop interview",
        ["Requirements Elicitation", "RequirementsGatheringQuestions", "crucial questions"],
    ),
    (
        "use case actors preconditions postconditions",
        ["Functional Requirements Specification Template", "NFRs Guidance"],
    ),
    (
        "business analyst competency categories skills",
        ["Effective Questions", "crucial questions", "BA questions for functional"],
    ),
    (
        "KPI definition measure reporting cadence dashboard",
        ["NFRs - Catalogue", "NFRs Checklist", "Functional Requirements Specification Template"],
    ),
    (
        "integration interface inventory protocol",
        ["NFRs - Catalogue", "Functional Requirements Specification Template"],
    ),
    (
        "software requirements specification table of contents sections",
        ["Functional Requirements Specification Template", "NFRs - Catalogue"],
    ),
    ("data retention backup restore policy", ["NFRs - Catalogue", "NFRs Checklist", "NFRs Assumptions"]),
    (
        "stakeholder roles personas responsibilities",
        ["Effective Questions", "crucial questions", "Requirements Elicitation"],
    ),
]

TOKENS = re.compile(r"[a-z0-9]+")
K_RRF = 60


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").replace(".doc", " ").replace(".pdf", " ")).strip().lower()


def _hit(title: str, wanted: list[str]) -> bool:
    name = _norm(title)
    return any(_norm(w) in name for w in wanted)


def bm25_ranking(query: str, docs: list[list[str]]) -> list[int]:
    """Okapi BM25 (k1=1.5, b=0.75) over tokenised chunks; chunk indices by score."""
    n = len(docs)
    df: dict[str, int] = {}
    for doc in docs:
        for token in set(doc):
            df[token] = df.get(token, 0) + 1
    avg = sum(len(d) for d in docs) / max(1, n)
    scores = [0.0] * n
    for token in set(TOKENS.findall(query.lower())):
        count = df.get(token)
        if not count:
            continue
        idf = math.log(1 + (n - count + 0.5) / (count + 0.5))
        for i, doc in enumerate(docs):
            freq = doc.count(token)
            if freq:
                scores[i] += idf * freq * (1.5 + 1) / (freq + 1.5 * (1 - 0.75 + 0.75 * len(doc) / avg))
    return sorted(range(n), key=lambda i: -scores[i])


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b, strict=True))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(x * x for x in b))
    return num / (da * db) if da and db else 0.0


def metrics(order: list[int], wanted: list[str], titles: list[str]) -> dict[str, float]:
    top = [_hit(titles[i], wanted) for i in order[:10]]
    rank = next((1.0 / p for p, hit in enumerate(top, 1) if hit), 0.0)
    return {
        "recall@6": float(sum(top[:6]) > 0),
        "recall@10": float(sum(top) > 0),
        "reciprocal_rank": rank,
    }


def fuse(lex: list[int], den: list[int], w_dense: float, w_lex: float, k: int = K_RRF) -> list[int]:
    scores: dict[int, float] = {}
    for rank, idx in enumerate(lex):
        scores[idx] = scores.get(idx, 0.0) + w_lex / (k + rank)
    for rank, idx in enumerate(den):
        scores[idx] = scores.get(idx, 0.0) + w_dense / (k + rank)
    return sorted(scores, key=lambda i: -scores[i])


async def audit(args: argparse.Namespace) -> dict:
    config = AppConfig()
    config.paths.state_dir = str(Path(args.state_dir).resolve())
    config.knowledge.embedding_provider = "local_onnx"
    config.knowledge.local_embedding_model = args.model
    config.knowledge.chunk_size = args.chunk_size
    config.knowledge.chunk_overlap = args.chunk_overlap
    config.knowledge.top_k = 6

    started = time.perf_counter()
    store = Store(config.paths.state_dir)
    # No model gateway: retrieval ranking needs no LLM, and the producer that matters here is the CPU
    # embedder `resolve_embedder` picks from the config below.
    knowledge = KnowledgeService(store, None, config)  # pyright: ignore[reportArgumentType]
    gate = await knowledge.ensure_pinned_corpus(force=True)
    index_s = time.perf_counter() - started
    if not gate["ok"]:
        store.close()
        raise SystemExit(f"pinned corpus could not be indexed: {gate}")

    try:
        rows = store.kb_all_chunks()
    except Exception:
        store.close()
        raise
    # The store stays open: `knowledge._embed` re-enters it (single-vector-space check), and closing it
    # here fails mid-audit with `Cannot operate on a closed database` — found by running this script, not
    # by reading it.
    embedded = [row for row in rows if row.get("vector")]
    print(
        f"corpus gate: {gate['indexed']} documents, {gate.get('chunks')} chunks "
        f"(manifest promises {gate.get('promised_chunks')}) in {index_s:.1f}s (model load included); "
        f"chunks with vectors: {len(embedded)}/{len(rows)}",
        flush=True,
    )
    promised = gate.get("promised_chunks")
    manifest_authored_at = gate.get("manifest_chunk_size")
    if promised is not None and gate.get("chunks") != promised:
        if manifest_authored_at not in (None, args.chunk_size):
            print(
                f"NOTE: this run indexes at chunk_size {args.chunk_size}; the manifest was authored at "
                f"{manifest_authored_at} and promises {promised} chunks there, so the two counts are not "
                f"comparable ({gate.get('chunks')} indexed here).",
                flush=True,
            )
        else:
            print(
                f"FINDING: the index holds {gate.get('chunks')} chunks against a manifest promise of "
                f"{promised} — the contract and the product disagree.",
                flush=True,
            )
    if len(embedded) != len(rows):
        print(
            "FINDING: chunks without vectors — the dense leg cannot rank them and they will never appear "
            "from that leg.",
            flush=True,
        )
    if not embedded:
        raise SystemExit("no stored vectors: the embedding producer is off; nothing to audit")

    titles = [row["title"] for row in embedded]
    # First chunk carrying each title, so the product's own ranking (which reports titles, not row ids) can be
    # scored through the same metrics function as every other system.
    title_index: dict[str, int] = {}
    for position, title in enumerate(titles):
        title_index.setdefault(title, position)
    texts = [row["text"] for row in embedded]
    vectors = [list(row["vector"]) for row in embedded]
    dims = {len(v) for v in vectors}
    print(
        f"chunks scored: {len(embedded)}; dims {sorted(dims)}; avg {sum(map(len, texts)) // len(texts)} chars",
        flush=True,
    )
    if len(dims) != 1:
        raise SystemExit("mixed embedding dimensions in one index — one vector space per index, fix the producer")

    docs = [TOKENS.findall(t.lower()) for t in texts]
    token_census = [len(d) for d in docs]
    over_128 = sum(1 for n in token_census if n > 128)
    over_640 = sum(1 for n in token_census if n > 640)
    print(
        f"chunk token census: median {sorted(token_census)[len(token_census) // 2]}, "
        f">128 tokens {over_128}/{len(docs)}, >640 tokens {over_640}/{len(docs)} "
        "(the ONNX nomic build returns identical vectors past ~640 tokens)",
        flush=True,
    )

    # Query vectors come from the producer the service itself resolved and already used to embed the
    # corpus — the same object, so a mismatch between index and query vectors cannot hide in this script.
    embedder = knowledge._embedder
    if embedder is None or getattr(embedder, "provider", "") != "local_onnx":
        raise SystemExit(f"expected a local ONNX producer, got {embedder!r}; check knowledge.embedding_provider")
    encode_started = time.perf_counter()
    query_vectors = await knowledge._embed([q for q, _ in QUERIES])
    encode_s = time.perf_counter() - encode_started
    if not query_vectors:
        raise SystemExit(f"the producer returned no query vectors: {knowledge._embed_note or 'no reason recorded'}")
    print(
        f"producer {embedder.describe()}: {len(QUERIES)} queries encoded in {encode_s:.1f}s",
        flush=True,
    )

    systems: dict[str, dict[str, list[float]]] = {}
    # The product's own fused ranking, so the leg mix and the top hits below describe what a session would
    # actually be shown — not this script's reimplementation of fusion.
    product_mix: dict[str, int] = {}

    def record(system: str, sample: dict[str, float]) -> None:
        bucket = systems.setdefault(system, {"recall@6": [], "recall@10": [], "MRR@10": []})
        bucket["recall@6"].append(sample["recall@6"])
        bucket["recall@10"].append(sample["recall@10"])
        bucket["MRR@10"].append(sample["reciprocal_rank"])

    per_query = []
    for (query, wanted), qvec in zip(QUERIES, query_vectors, strict=True):
        lex = bm25_ranking(query, docs)
        cosines = [cosine(qvec, vec) for vec in vectors]
        den = sorted(range(len(vectors)), key=lambda i: -cosines[i])
        den_filtered = [i for i in den if cosines[i] >= args.min_cosine]
        lex_filtered = [i for i in lex if sum(1 for t in set(TOKENS.findall(query.lower())) if t in docs[i]) > 0]

        sample = metrics(lex_filtered or lex, wanted, titles)
        record("bm25", sample)
        sample = metrics(den_filtered or den, wanted, titles)
        record("dense", sample)
        fusions = {}
        for spec in args.weights:
            w_dense, w_lex = (float(part) for part in spec.split(","))
            order = fuse(lex_filtered or lex, den_filtered or den, w_dense, w_lex)
            label = f"fusion {w_dense:g}/{w_lex:g}"
            fusions[label] = order
            record(label, metrics(order, wanted, titles))
        # The product's own ranking, scored over the same windows as every other system. Asking it only
        # for `top_k` would make its "@10" column a copy of its "@6" and quietly flatter it, so the
        # metrics run at max(10, top_k) while the leg mix is taken at the width a session really sees.
        probe_k = max(10, config.knowledge.top_k)
        product_wide = knowledge.rank(query, k=probe_k, query_vector=list(qvec))
        for hit in knowledge.rank(query, k=config.knowledge.top_k, query_vector=list(qvec)):
            product_mix[hit.leg] = product_mix.get(hit.leg, 0) + 1
        product_order = [title_index[h.title] for h in product_wide if h.title in title_index]
        record(f"product rank() top-{probe_k}", metrics(product_order, wanted, titles))
        per_query.append(
            {
                "query": query,
                "expected": wanted,
                f"product_top{probe_k}": [
                    {"title": h.title, "leg": h.leg, "score": round(h.score, 4)} for h in product_wide
                ],
                "bm25_top5": [titles[i] for i in (lex_filtered or lex)[:5]],
                "dense_top5": [titles[i] for i in (den_filtered or den)[:5]],
                "dense_top_cosine": round(cosines[(den_filtered or den)[0]], 3),
                "fusion_top5": {label: [titles[i] for i in order[:5]] for label, order in fusions.items()},
            }
        )

    store.close()
    summary = {
        system: {key: round(sum(values) / len(values), 3) for key, values in bucket.items()}
        for system, bucket in systems.items()
    }
    return {
        "corpus": {
            "documents": gate["indexed"],
            "chunks": len(rows),
            "scored_chunks": len(embedded),
            "dimensions": sorted(dims),
            "avg_chunk_chars": round(sum(map(len, texts)) / len(texts)),
            "chunks_over_128_tokens": over_128,
            "chunks_over_640_tokens": over_640,
            "chunk_size": args.chunk_size,
            "chunk_overlap": args.chunk_overlap,
        },
        "producer": embedder.describe(),
        "index_build_s": round(index_s, 1),
        "query_encode_s": round(encode_s, 1),
        "queries": per_query,
        "summary": summary,
        "product_rank_leg_mix": product_mix,
        "product_fusion_weights": {
            "dense": config.knowledge.fusion_weight_dense,
            "lexical": config.knowledge.fusion_weight_lexical,
            "k": K_RRF,
        },
        "top_k": config.knowledge.top_k,
        "min_cosine": args.min_cosine,
        "k_rrf": K_RRF,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrieval-quality audit for the pinned corpus.")
    parser.add_argument("--state-dir", required=True, help="Scratch state dir to build the index in.")
    parser.add_argument("--model", default="nomic-ai/nomic-embed-text-v1.5", help="ONNX embedding model id.")
    parser.add_argument("--chunk-size", type=int, default=900, help="Override knowledge.chunk_size for the run.")
    parser.add_argument("--chunk-overlap", type=int, default=140, help="Override knowledge.chunk_overlap.")
    parser.add_argument(
        "--weights",
        action="append",
        default=[],
        metavar="DENSE,LEXICAL",
        help="Fusion weight pair to evaluate; repeat for a sweep.",
    )
    parser.add_argument("--min-cosine", type=float, default=0.35, help="Dense-leg cosine floor (knowledge.min_cosine).")
    parser.add_argument("--out", help="Write the full report (per-query detail included) as JSON here.")
    parser.add_argument(
        "--summary-out",
        help="Write the compact summary (no per-query detail) here — this is the file tests read, so keep it "
        "in the repository (corpus/audit-summary-<chunk_size>.json).",
    )
    args = parser.parse_args()
    if not args.weights:
        args.weights = ["1.0,1.0", "1.5,1.0", "2.0,1.0", "3.0,1.0"]

    report = asyncio.run(audit(args))
    print("\nSUMMARY (14 labelled queries)")
    print("| system | recall@6 | recall@10 | MRR@10 |")
    print("| --- | --- | --- | --- |")
    for system, values in report["summary"].items():
        print(
            f"| {system} | {values['recall@6']:.3f} | {values['recall@10']:.3f} | {values['MRR@10']:.3f} |",
            flush=True,
        )
    print(f"\nproduct rank() leg mix over top-6 hits: {report['product_rank_leg_mix']}", flush=True)
    if args.summary_out:
        summary_report = {key: value for key, value in report.items() if key != "queries"}
        Path(args.summary_out).write_text(json.dumps(summary_report, indent=1), encoding="utf-8")
        print(f"wrote {args.summary_out}", flush=True)
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"wrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
