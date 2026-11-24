"""The pinned corpus is always on — and it is the manifest list, not whatever sits in the folder.

Design WP1: the 12 PDFs and 9 cleaned web documents are what the interviewer is expected to reason over, so
they have to be retrievable in every project. Two failure modes are tested here: the corpus quietly absent
(a fresh state database, an interview running against BM25 over nothing), and the corpus gate indexing the
folder instead of the list (which put `manifest.json`, `links-unavailable.json` and `links-source.txt` into
the search index as 22 chunks of bookkeeping).
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import ba_agent.knowledge as knowledge_module
from ba_agent.config import AppConfig
from ba_agent.knowledge import CORPUS_SOURCE, KnowledgeService
from ba_agent.store import Store

REPO = Path(__file__).resolve().parents[1]
BOOKKEEPING = ("manifest.json", "links-unavailable.json", "links-source.txt")


class NoEmbeddings:
    """The suite never encodes: these tests are about which documents exist, not about vectors."""

    async def embed(self, texts):
        return None


def _corpus_knowledge(tmp_path: Path, root: Path = REPO) -> KnowledgeService:
    config = AppConfig(root=root)
    config.paths.state_dir = str(tmp_path)
    config.knowledge.embedding_provider = "off"
    return KnowledgeService(Store(tmp_path / "kb.db"), NoEmbeddings(), config)  # type: ignore[arg-type]


def _manifest() -> dict:
    return json.loads((REPO / "corpus" / "manifest.json").read_text(encoding="utf-8"))


def _corpus_docs(knowledge: KnowledgeService) -> dict[str, int]:
    return {
        str(doc["uri"]): int(doc["chunks"] or 0) for doc in knowledge.store.kb_docs() if doc["source"] == CORPUS_SOURCE
    }


def test_the_gate_indexes_the_manifest_list_not_the_folder(tmp_path: Path) -> None:
    knowledge = _corpus_knowledge(tmp_path)
    report = asyncio.run(knowledge.ensure_pinned_corpus())

    assert report["ok"], report
    assert report["indexed"] == 21, report
    manifest = _manifest()
    listed = {entry["path"] for entry in manifest["sources"] if entry.get("path")}
    assert listed and len(listed) == 21
    assert set(_corpus_docs(knowledge)) == listed, "the index must hold exactly the manifest's sources"
    for name in BOOKKEEPING:
        assert not any(uri.endswith(name) for uri in _corpus_docs(knowledge)), f"{name} is bookkeeping, not a source"
    assert sum(_corpus_docs(knowledge).values()) == manifest["totals"]["chunks"], (
        "the manifest's chunk count must equal what the product chunks (the builder once counted the "
        "front-matter-stripped body and disagreed with the index by 8 chunks)"
    )
    assert report["recorded_unavailable"] == 1, "the one 403 link is recorded, not indexed"


def test_the_gate_is_idempotent_and_a_forced_rebuild_does_not_duplicate(tmp_path: Path) -> None:
    first = _corpus_knowledge(tmp_path)
    report = asyncio.run(first.ensure_pinned_corpus())
    assert report["indexed"] == 21, report

    # A new process over the same database: the point is that the second start-up costs one file hash, not
    # 21 PDF extractions. (One instance caches its own report, which is a different guarantee.)
    second = _corpus_knowledge(tmp_path)
    again = asyncio.run(second.ensure_pinned_corpus())
    assert again["indexed"] == 0 and again["skipped"] == 21, again
    assert "unchanged" in again["reason"], again

    forced = asyncio.run(second.ensure_pinned_corpus(force=True))
    assert forced["indexed"] == 21, forced
    docs = _corpus_docs(second)
    assert len(docs) == 21, "re-indexing the same uri must replace, not append"
    assert sum(docs.values()) == _manifest()["totals"]["chunks"]


def test_a_chunking_change_reindexes_instead_of_keeping_the_old_chunks(tmp_path: Path) -> None:
    """Idempotency must key on how the text was cut, not only on what the text is.

    Keyed on the manifest digest alone, a `chunk_size` change would keep the previous index: the digest
    matches and the promised chunk count is already satisfied by differently-sized chunks, so the
    retrieval a session runs would not be the retrieval `config.yaml` describes. This is not hypothetical —
    the chunk-size sweep in `scripts/corpus_audit.py` reuses one state directory per size and would have
    measured 900-character chunks three times over.

    Two services over one database, because the gate caches its report per process: the second instance is
    the "process started with a different chunk_size" case. The promise stays 594 (it was authored at
    `chunk_size` 900) while `chunks` grows — that difference is the audit's `NOTE` path, not a failure here.
    """
    first = asyncio.run(_corpus_knowledge(tmp_path).ensure_pinned_corpus())
    assert first["ok"], first
    assert first["indexed"] == 21 and first["chunks"] == 594, first

    second_service = _corpus_knowledge(tmp_path)
    second_service.config.knowledge.chunk_size = 500
    second_service.config.knowledge.chunk_overlap = 80
    second = asyncio.run(second_service.ensure_pinned_corpus())
    assert second["indexed"] == 21, f"a smaller chunk_size kept the old index: {second}"
    assert second["chunks"] > 594, second
    assert second["promised_chunks"] == 594, second
    assert "chunk_size=500" in second["chunking_signature"], second
    assert "chunk_size=900" in first["chunking_signature"], first
    assert sum(_corpus_docs(second_service).values()) == second["chunks"]


def test_a_missing_manifest_is_reported_rather_than_passing_as_an_empty_corpus(tmp_path: Path) -> None:
    knowledge = _corpus_knowledge(tmp_path, root=tmp_path)  # a root with no corpus/ directory
    report = asyncio.run(knowledge.ensure_pinned_corpus())
    assert not report["ok"], report
    assert "no corpus manifest" in report["reason"], report
    assert report["indexed"] == 0


def test_search_never_ranks_against_a_project_with_no_pinned_corpus(tmp_path: Path) -> None:
    """`search()` calls the gate itself, so a session cannot retrieve over an empty knowledge base."""
    knowledge = _corpus_knowledge(tmp_path)
    hits = asyncio.run(knowledge.search("what questions should an analyst ask to elicit requirements", k=6))
    assert hits, "search returned nothing without the gate being called first"
    # `Retrieved.source` carries the chunk's *uri*, not the `kb_docs.source` tag (`_load_index` prefers the uri
    # so citations stay addressable), so the pinned corpus is identified by path here.
    assert any(hit.source.replace("\\", "/").startswith("corpus/") for hit in hits), (
        f"no pinned-corpus document in the top hits: {[hit.source[:50] for hit in hits]}"
    )


def test_the_indexer_refuses_a_document_that_chunked_to_one_block(tmp_path: Path, monkeypatch) -> None:
    """2.3 — the single-chunk rule lives in the indexer, not only in ``corpus_manifest.py``.

    With today's chunker the collapse is normally impossible: `_heading_chunks` already defers to the
    paragraph packer at the same ``3 * chunk_size`` factor. And the historical defect this phase fixed — a
    2,700-5,700-character page that reached the chunker as 904 characters — was *under* that threshold, so it
    was caught by the manifest's authoring ratio, not here. What this rule protects is the fallback path: if a
    chunker change reintroduces the collapse, the document is refused with a named reason instead of being
    stored as a hit that cannot reach the text. Forcing the collapse through ``chunk_text`` is how a backstop
    gets tested.
    """
    config = AppConfig(root=tmp_path)
    config.paths.state_dir = str(tmp_path)
    config.knowledge.embedding_provider = "off"
    knowledge = KnowledgeService(Store(tmp_path / "kb.db"), NoEmbeddings(), config)  # type: ignore[arg-type]

    docs = tmp_path / "docs"
    docs.mkdir()
    body = "x" * 4000  # four times the window, one section
    (docs / "flat.md").write_text(body, encoding="utf-8")
    monkeypatch.setattr(knowledge_module, "chunk_text", lambda *args, **kwargs: [body])

    result = asyncio.run(knowledge.index_directory(docs))
    assert result["indexed"] == 0, result
    assert result["failed"] and "single-chunk document" in result["failed"][0], result
    assert "flat.md" in result["failed"][0], result
    assert not knowledge.store.kb_docs(), "a refused document must not sit in the index"
