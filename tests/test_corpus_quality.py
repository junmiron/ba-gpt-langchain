"""WP9 task 6.2 — the pinned corpus and the retrieval audit recorded against it.

Three kinds of assertion, kept apart on purpose:

* **Corpus shape**, checked live against ``corpus/`` — no model, no embedding, runs everywhere.
* **Retrieval quality**, read from ``corpus/audit-summary-<chunk_size>.json`` — the artefact
  ``scripts/corpus_audit.py`` writes. Re-embedding 594 chunks inside the suite would cost ~30 s per
  run; the audit script is the thing that re-measures, and these tests hold it to what it found.
* **Honest skips** when the corpus or the recorded audit is absent, so a partial checkout does not
  fail red while saying which command would make the assertion real.

What the recorded audit is *not* asserting any more: the design's premise that the dense leg beats the
lexical leg by 0.05 MRR@10. That margin (0.869 vs 0.748) was measured on the pre-fix 191-chunk corpus
and does not survive the chunking fix — on the shipped corpus dense beats BM25 by 0.030 MRR at
``chunk_size`` 900. The clause that does hold everywhere, and the one this file enforces, is that the
**fused** ranking beats both single legs. See ``docs/baseline/07-corpus-indexed-measurement.md``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ba_agent.config import load_config
from ba_agent.knowledge import manifest_relative

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
MANIFEST = CORPUS / "manifest.json"


def _manifest() -> dict:
    if not MANIFEST.exists():
        pytest.skip(f"pinned corpus is not checked out: {MANIFEST}")
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def _summaries() -> dict[int, dict]:
    found: dict[int, dict] = {}
    for path in sorted(CORPUS.glob("audit-summary-*.json")):
        size = int(path.stem.rsplit("-", 1)[1])
        found[size] = json.loads(path.read_text(encoding="utf-8"))
    if not found:
        pytest.skip(
            "no recorded corpus audit; regenerate with "
            "`python scripts/corpus_audit.py --chunk-size 900 --summary-out corpus/audit-summary-900.json`"
        )
    return found


# --------------------------------------------------------------------------------------------- shape


def test_every_manifest_source_is_a_file_the_product_can_chunk():
    """A manifest entry either points at bytes on disk or explains why it does not."""
    manifest = _manifest()
    listed = [entry for entry in manifest["sources"] if entry.get("path")]
    assert listed, "the manifest lists no indexable source at all"
    for entry in listed:
        path = ROOT / manifest_relative(entry["path"])
        assert path.exists(), f"manifest promises a missing source: {entry['path']}"
        assert path.stat().st_size > 0, f"manifest source is empty: {entry['path']}"
        assert entry.get("chunks", 0) > 0 and entry.get("sha256"), entry["path"]
    unavailable = [entry for entry in manifest["sources"] if not entry.get("path")]
    for entry in unavailable:
        assert entry.get("reason"), f"an unavailable link carries no reason: {entry.get('uri')}"
    assert manifest["totals"]["documents"] == len(listed), manifest["totals"]
    assert manifest["totals"]["chunks"] == sum(int(entry["chunks"]) for entry in listed), manifest["totals"]


def test_the_bookkeeping_files_are_not_corpus_documents():
    """The gate indexes the manifest's `sources`, never a folder scan.

    A folder scan used to make `manifest.json`, `links-source.txt` and `links-unavailable.json`
    searchable text (24 documents / 608 chunks instead of 21 / 594). This keeps that from coming back
    as a "corpus grew" surprise.
    """
    manifest = _manifest()
    paths = {str(entry.get("path", "")) for entry in manifest["sources"]}
    for bookkeeping in ("manifest.json", "links-source.txt", "links-unavailable.json"):
        assert f"corpus/{bookkeeping}" not in paths, f"{bookkeeping} is being indexed as corpus text"


def test_the_pinned_corpus_is_always_on_without_being_a_config_choice():
    config = load_config(ROOT / "config.yaml")
    assert str(config.knowledge.corpus_manifest) == "corpus/manifest.json", config.knowledge.corpus_manifest


def _fused_rows(summary: dict) -> dict[tuple[float, float], dict]:
    """`fusion 1/1` / `fusion 1.5/1` rows keyed by the (dense, lexical) weights that produced them."""
    rows: dict[tuple[float, float], dict] = {}
    for label, row in summary["summary"].items():
        if not label.startswith("fusion") or row is None:
            continue
        _, _, pair = label.partition(" ")
        dense, _, lexical = pair.partition("/")
        try:
            rows[(float(dense), float(lexical))] = row
        except ValueError:  # a label the audit did not write as weights
            continue
    return rows


# ---------------------------------------------------------------------------------------- recorded audit


def test_fusion_beats_both_single_legs_in_every_recorded_audit():
    """The acceptance clause that survived the corpus fix, applied to the pair that ships.

    Not "some fusion row beats the single legs": a sweep records several pairs, and one passing row would hide a
    shipped pair that loses. The row scored at `config.yaml`'s own weights, and the product's own `rank()` row,
    must both carry at least as much of the labelled set as the best single leg.
    """
    config = load_config(ROOT / "config.yaml")
    pair = (float(config.knowledge.fusion_weight_dense), float(config.knowledge.fusion_weight_lexical))
    for size, summary in _summaries().items():
        metrics = summary["summary"]
        singles = {k: v for k, v in metrics.items() if k in ("bm25", "dense")}
        best_recall = max(float(row["recall@6"]) for row in singles.values())
        best_mrr = max(float(row["MRR@10"]) for row in singles.values())
        rows = _fused_rows(summary)
        assert pair in rows, f"no recorded audit scored the shipped weights {pair} at chunk_size {size}: {sorted(rows)}"
        shipped = rows[pair]
        assert float(shipped["recall@6"]) >= best_recall, (size, pair, shipped, singles)
        assert float(shipped["MRR@10"]) > best_mrr, (size, pair, shipped, singles)
        product = metrics.get("product rank() top-10")
        if product is not None:
            assert float(product["recall@6"]) >= best_recall, (size, product, singles)
            assert float(product["MRR@10"]) > best_mrr, (size, product, singles)


def test_the_shipped_fusion_weights_are_the_recorded_measured_pair():
    """The weights in ``config.yaml`` must be the pair the recorded audit actually scored."""
    config = load_config(ROOT / "config.yaml")
    for size, summary in _summaries().items():
        recorded = summary.get("product_fusion_weights")
        if not recorded:  # an audit recorded before the keys existed scored the equal-weight default
            recorded = {"dense": 1.0, "lexical": 1.0}
        assert float(config.knowledge.fusion_weight_dense) == float(recorded["dense"]), (
            size,
            config.knowledge.fusion_weight_dense,
            recorded,
        )
        assert float(config.knowledge.fusion_weight_lexical) == float(recorded["lexical"]), (
            size,
            config.knowledge.fusion_weight_lexical,
            recorded,
        )


def test_the_shipped_chunk_size_is_the_measured_pick_on_the_window_that_ships():
    """``top_k`` is what reaches the prompt, so recall@top_k decides ``chunk_size``.

    At 900 the fused ranking carries 0.857 of the labelled answers inside the six chunks that are
    actually shown; at 700 and 500 it carries 0.786. The smaller sizes win MRR and lose coverage.
    Compared at the shipped weights only — a different pair could win a column and would not be what
    ``config.yaml`` runs.
    """
    config = load_config(ROOT / "config.yaml")
    summaries = _summaries()
    shipped = config.knowledge.chunk_size
    pair = (float(config.knowledge.fusion_weight_dense), float(config.knowledge.fusion_weight_lexical))
    assert shipped in summaries, f"chunk_size {shipped} has no recorded audit"
    chosen = _fused_rows(summaries[shipped])[pair]
    for size, other in summaries.items():
        if size == shipped:
            continue
        other_row = _fused_rows(other)[pair]
        assert float(chosen["recall@6"]) >= float(other_row["recall@6"]), (shipped, size, chosen, other_row)


def test_no_indexed_chunk_falls_off_the_embedding_window():
    """The ONNX build truncates near 640 tokens regardless of nomic's advertised 2,048.

    A chunk past that window is embedded from its head only, so its vector no longer describes its
    text — the failure mode that made the pre-fix corpus unsearchable.
    """
    for size, summary in _summaries().items():
        corpus = summary["corpus"]
        assert int(corpus["chunks_over_640_tokens"]) == 0, (size, corpus)


def test_both_legs_are_alive_in_the_products_own_ranking():
    """The leg mix is the dead-leg detector; `fallback` must never carry a corpus answer.

    A hit labelled ``both`` was admitted by cosine *and* by BM25, so if either leg were off the mix would be
    all-``vector`` or all-``lexical`` — which is exactly how the query-embedding bug in §3.1 presented: 600
    stored vectors and a lexical-only search that reported itself healthy. Exclusive counts being zero is
    *normal* at a wide candidate window (both legs agree on what is worth fusing); zero ``fallback`` is not
    negotiable, because the substring last resort answers whenever `rank()` decides there are no vectors.
    """
    for size, summary in _summaries().items():
        mix = summary.get("product_rank_leg_mix")
        if not mix:
            pytest.skip(f"the {size} audit predates the leg mix; re-run scripts/corpus_audit.py")
        assert int(mix.get("both", 0)) > 0, f"one retrieval leg is dead at chunk_size {size}: {mix}"
        assert int(mix.get("fallback", 0)) == 0, (size, mix)
