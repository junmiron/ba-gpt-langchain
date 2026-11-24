"""Which producer gives the knowledge base its vectors, and what happens when one is missing.

The design being implemented (OpenSpec `add-cpu-embedding-corpus-phase`, task 3) is a CPU ONNX path, because
the measurement in `docs/baseline/05-retrieval-corpus-measurement.md` says the dense leg is what lifts
MRR@10 from 0.748 (BM25) to 0.869 — and the interview already occupies the only local model lane. The rules
these tests hold: a configured embedding model is used before downloading weights; a missing producer
degrades to BM25 **and names the extra to install**; an unsupported model id substitutes the measured
fallback and reports the substitution; and switching model clears the index rather than mixing vector spaces.
"""

from __future__ import annotations

import pytest

from ba_agent import embeddings as emb
from ba_agent.config import AppConfig, KnowledgeConfig
from ba_agent.knowledge import KnowledgeService
from ba_agent.store import Store

POLICY = """## Claims triage
The junior broker opens the claim in the portal and the triage queue assigns it to an adjuster within one
business day, which is the workflow the stakeholders described in the kickoff call.

## Auto and property handling
Auto claims and property claims follow different escalation paths, and the adjuster responsible for each
category is decided by the policy type recorded on the claim when it is opened.
"""


class StubGateway:
    """Stands in for `ModelGateway`: serves vectors, or declares no embedding model."""

    def __init__(self, dim: int = 4):
        self.dim = dim

    async def embed(self, texts):
        return [[0.0] * self.dim for _ in texts]


class StubEmbedder:
    """A resolved producer whose model name and vector width the test controls."""

    provider = "local_onnx"

    def __init__(self, model: str, dim: int):
        self.model = model
        self.dim = dim
        self.calls = 0

    async def embed(self, texts):
        self.calls += 1
        return [[float(index % 3)] * self.dim for index, _ in enumerate(texts)]


def _config(tmp_path, *, provider: str = "strata", embedding_model: str | None = None, **knowledge) -> AppConfig:
    config = AppConfig()
    config.root = tmp_path
    config.provider = provider
    if embedding_model is not None:
        config.lmstudio.embedding_model = embedding_model
    for key, value in knowledge.items():
        setattr(config.knowledge, key, value)
    return config


def test_the_lm_studio_name_maps_onto_the_id_fastembed_accepts():
    # `TextEmbedding("nomic-embed-text-v1.5")` raises `ValueError: Model nomic-embed-text-v1.5 is not
    # supported in TextEmbedding`, so a config written for the gateway cannot be passed through unchanged.
    assert emb.local_model_id("text-embedding-nomic-embed-text-v1.5") == "nomic-ai/nomic-embed-text-v1.5"
    assert emb.local_model_id("nomic-embed-text-v1.5") == "nomic-ai/nomic-embed-text-v1.5"
    assert emb.local_model_id("sentence-transformers/all-MiniLM-L6-v2") == "sentence-transformers/all-MiniLM-L6-v2"
    assert emb.local_model_id("") == emb.DEFAULT_LOCAL_MODEL


def test_auto_uses_a_declared_embedding_model_before_downloading_onnx_weights(tmp_path, monkeypatch):
    monkeypatch.setattr(emb, "fastembed_available", lambda: True)
    config = _config(tmp_path, provider="lmstudio", embedding_model="text-embedding-nomic-embed-text-v1.5")

    embedder, choice = emb.resolve_embedder(config, StubGateway())

    assert isinstance(embedder, emb.GatewayEmbedder)
    assert choice == "auto->gateway:text-embedding-nomic-embed-text-v1.5"


def test_auto_takes_the_cpu_path_when_the_profile_declares_no_embedding_model(tmp_path, monkeypatch):
    monkeypatch.setattr(emb, "fastembed_available", lambda: True)
    config = _config(tmp_path, local_embedding_model="nomic-embed-text-v1.5")

    embedder, choice = emb.resolve_embedder(config, StubGateway())

    assert isinstance(embedder, emb.LocalOnnxEmbedder)
    assert embedder.model == "nomic-ai/nomic-embed-text-v1.5", "the alias map has to run here too"
    assert choice.startswith("auto->local_onnx:")


def test_a_missing_local_embed_extra_degrades_to_bm25_and_names_the_fix(tmp_path, monkeypatch):
    monkeypatch.setattr(emb, "fastembed_available", lambda: False)
    config = _config(tmp_path)  # strata: `embedding_model: null`

    embedder, reason = emb.resolve_embedder(config, StubGateway())

    assert embedder is None
    assert "fastembed" in reason, reason


def test_an_explicit_provider_never_silently_becomes_another_one(tmp_path, monkeypatch):
    monkeypatch.setattr(emb, "fastembed_available", lambda: False)
    config = _config(tmp_path, provider="lmstudio", embedding_model="text-embedding-nomic-embed-text-v1.5")
    config.knowledge.embedding_provider = "local_onnx"

    embedder, reason = emb.resolve_embedder(config, StubGateway())

    assert embedder is None, "local_onnx asked for, gateway must not be substituted silently"
    assert "local-embed" in reason, reason

    config.knowledge.embedding_provider = "gateway"
    embedder, choice = emb.resolve_embedder(config, StubGateway())
    assert isinstance(embedder, emb.GatewayEmbedder)
    assert choice == "gateway:text-embedding-nomic-embed-text-v1.5"

    # The same explicit `gateway` on a profile that declares nothing is a refusal, not a surprise download.
    strata_config = _config(tmp_path)
    strata_config.knowledge.embedding_provider = "gateway"
    embedder, reason = emb.resolve_embedder(strata_config, StubGateway())
    assert embedder is None and "no embedding_model" in reason, reason


async def test_indexing_stores_vectors_from_the_resolved_producer_and_reports_the_choice(tmp_path):
    config = _config(tmp_path, provider="lmstudio", embedding_model="text-embedding-nomic-embed-text-v1.5")
    knowledge = KnowledgeService(Store(tmp_path / "kb.db"), StubGateway(dim=6), config)  # type: ignore[arg-type]

    outcome = await knowledge.index_upload("policy.txt", POLICY.encode())
    assert outcome["ok"], outcome

    status = knowledge.status()
    assert status["vector_search"] is True, status["vector_search_reason"]
    assert status["embedding_provider"] == "auto->gateway:text-embedding-nomic-embed-text-v1.5"
    assert all(int(doc["chunks"]) > 0 for doc in status["documents"])
    vectors = [entry.vector for entry in knowledge._load_index()]
    assert all(vector and len(vector) == 6 for vector in vectors), "every stored vector must carry the model's width"


async def test_switching_the_embedding_model_clears_the_index_instead_of_mixing_dimensions(tmp_path):
    config = _config(tmp_path, provider="lmstudio", embedding_model="text-embedding-nomic-embed-text-v1.5")
    store = Store(tmp_path / "kb.db")
    knowledge = KnowledgeService(store, StubGateway(dim=4), config)  # type: ignore[arg-type]

    knowledge._embedder = StubEmbedder("model-a", dim=4)
    assert await knowledge.index_upload("policy-a.txt", POLICY.encode())
    first_docs = knowledge.status()["document_count"]

    knowledge._embedder = StubEmbedder("model-b", dim=8)
    # Different content: `index_upload` dedupes on the content hash, and a duplicate upload would never
    # reach the producer at all — which is exactly the kind of silent no-op this test must not depend on.
    assert await knowledge.index_upload(
        "policy-b.txt", (POLICY + "\n## Parking badges\nStaff badges renew annually.\n").encode()
    )

    status = knowledge.status()
    assert status["document_count"] == 1, f"a model switch left {first_docs} old documents in a mixed index"
    assert {len(entry.vector or []) for entry in knowledge._load_index()} == {8}, "vector widths must stay uniform"
    assert "embedding model changed" in (knowledge._embed_note or ""), knowledge._embed_note


async def test_provider_off_reports_why_there_is_no_vector_search(tmp_path):
    config = _config(tmp_path, embedding_provider="off")
    knowledge = KnowledgeService(Store(tmp_path / "kb.db"), StubGateway(), config)  # type: ignore[arg-type]
    await knowledge.index_upload("policy.txt", POLICY.encode())

    status = knowledge.status()
    assert status["vector_search"] is False
    assert status["vector_search_reason"] == "knowledge.embedding_provider: off", status["vector_search_reason"]
    assert knowledge.rank("claims triage"), "BM25 must still work with embeddings off"


class DirectionalEmbedder:
    """One-hot on the first word, so a query can be aimed at a specific chunk on purpose."""

    provider = "local_onnx"
    model = "directional"

    def __init__(self, width: int = 6):
        self.width = width

    async def embed(self, texts):
        vectors = []
        for text in texts:
            seed = (text or "").strip().split()[0].lower() if (text or "").strip() else ""
            vector = [0.0] * self.width
            vector[sum(map(ord, seed)) % self.width] = 1.0
            vectors.append(vector)
        return vectors


class GatewayWithoutEmbeddings:
    """The strata profile on this box: no embedding model, so the gateway path produces nothing."""

    async def embed(self, texts):
        return None


async def test_the_query_is_embedded_by_the_producer_not_the_gateway(tmp_path):
    """A stored vector is useless if retrieval forgets to embed the query with the same producer.

    `search()` used to call `self.gateway.embed([query])` unconditionally. On a machine where the vectors came
    from the CPU producer and the gateway serves no embedding model, that returned None, the vector leg was
    skipped, and the index looked healthy in `status()` while search stayed lexical.
    """
    config = _config(tmp_path, provider="lmstudio", embedding_model="text-embedding-nomic-embed-text-v1.5")
    knowledge = KnowledgeService(Store(tmp_path / "kb.db"), GatewayWithoutEmbeddings(), config)  # type: ignore[arg-type]
    knowledge._embedder = DirectionalEmbedder()

    alpha = await knowledge.index_upload(
        "alpha.txt",
        b"Alpha claims are triaged by the junior broker and routed to an adjuster within one business day, "
        b"which is the process described on the kickoff call.\n",
    )
    assert alpha["ok"], alpha
    beta = await knowledge.index_upload(
        "beta.txt",
        b"Beta parking badges are renewed annually by facilities and have nothing to do with claims.\n",
    )
    assert beta["ok"], beta

    hits = await knowledge.search("Alpha claims triage routing", k=2)
    assert hits, "search returned nothing"
    assert any(hit.vector_score is not None for hit in hits), (
        f"no hit carries a vector score, so the vector leg never ran: {[(h.title, h.vector_score) for h in hits]}"
    )


class FadedEmbedder:
    """Aims a query at a chunk at a *known* cosine: `Query…` against `Alpha…` scores exactly 0.20.

    The floor for the vector leg is only testable if a candidate can be placed on a chosen side of it, and
    one-hot embedders sit at 0.0 or 1.0. This one puts the alpha chunk at cos 0.20 — above the old inert
    `min_score: 0.05`, below `min_cosine: 0.35`.
    """

    provider = "local_onnx"
    model = "faded"

    async def embed(self, texts):
        vectors = []
        for text in texts:
            head = (text or "").strip().split()[0].lower() if (text or "").strip() else ""
            if head == "alpha":
                vectors.append([0.2, 0.9797958971, 0.0])
            elif head == "beta":
                vectors.append([0.0, 0.0, 1.0])
            else:
                vectors.append([1.0, 0.0, 0.0])
        return vectors


async def _faded_service(tmp_path, **knowledge):
    config = _config(tmp_path, provider="strata", embedding_model=None, **knowledge)
    knowledge_service = KnowledgeService(Store(tmp_path / "kb.db"), GatewayWithoutEmbeddings(), config)  # type: ignore[arg-type]
    knowledge_service._embedder = FadedEmbedder()
    stored = await knowledge_service.index_upload(
        "alpha.txt",
        b"Alpha widget claims are triaged by the junior broker and routed to an adjuster within one day.\n",
    )
    assert stored["ok"], stored
    return knowledge_service


async def test_a_candidate_at_cosine_020_is_dropped_by_the_vector_leg_not_by_the_lexical_one(tmp_path):
    """`min_cosine` has a meaning now, and it does not silence the other leg.

    The same chunk sits at cos 0.20 — under the 0.35 floor, over the 0.05 that used to gate the fused score.
    The lexical leg shares the word "widget", so the hit must survive on provenance it can name.
    """
    service = await _faded_service(tmp_path, min_cosine=0.35)
    hits = await service.search("Query widget claims triage", k=3)
    assert hits, "the lexical leg should still answer on a shared word"
    faded = [hit for hit in hits if hit.title == "alpha.txt"]
    assert faded, [(hit.title, hit.vector_score, hit.bm25_score) for hit in hits]
    assert faded[0].vector_score is None, f"a cos {faded[0].vector_score} candidate passed a 0.35 floor"
    assert faded[0].bm25_score is not None, "the lexical leg should have carried it"
    # The measured reason the gate is term overlap and not `score > 0`: on a one-document index every idf is
    # negative, rank_bm25's repair (`epsilon * average_idf`) is therefore negative too, and a chunk that
    # matches the query on four terms scores about -0.55. A `score > 0` gate answers nothing on a small
    # corpus — the lexical leg would have been silently dead, and the hit would arrive labelled `fallback`.
    assert faded[0].bm25_score < 0, faded[0].bm25_score
    assert faded[0].leg == "lexical", faded[0].leg


async def test_the_same_candidate_survives_when_min_cosine_is_lowered(tmp_path):
    """The 0.20 candidate is excluded by the floor, not by the ranking — lower it and the vector score appears."""
    service = await _faded_service(tmp_path, min_cosine=0.1)
    hits = await service.search("Query widget claims triage", k=3)
    faded = [hit for hit in hits if hit.title == "alpha.txt"]
    assert faded, [(hit.title, hit.vector_score) for hit in hits]
    assert faded[0].vector_score is not None and faded[0].vector_score < 0.35, faded[0].vector_score
    assert faded[0].leg in ("vector", "both"), faded[0].leg


def test_min_score_is_documented_as_a_deprecated_alias():
    field = KnowledgeConfig.model_fields["min_score"]
    description = (field.description or "").lower()
    assert "deprecated" in description, field.description
    assert "min_cosine" in description, field.description


def test_a_rejected_model_id_substitutes_the_measured_fallback_and_says_so():
    try:
        import fastembed  # noqa: F401
    except ImportError:
        pytest.skip("`fastembed` is not installed (pip install -e '.[local-embed]')")

    embedder = emb.LocalOnnxEmbedder(model="not-a-real-embedding-model", batch_size=8)
    try:
        vectors = embedder.embed(["The adjuster approves the settlement note.", "Parking badges are renewed annually."])
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"the fallback model's weights are not reachable on this machine: {type(exc).__name__}: {exc}")

    assert len(vectors) == 2
    assert embedder.substituted_from == "not-a-real-embedding-model"
    assert "MiniLM" in embedder.model, embedder.model
    assert embedder.dim == len(vectors[0]) == 384, (embedder.dim, len(vectors[0]))
