"""Where the knowledge base's vectors come from: local ONNX on CPU, or a model gateway.

Both paths exist for measured reasons. On the pinned reference corpus the dense leg reaches
MRR@10 0.869 with `nomic-embed-text-v1.5` against 0.748 for BM25 alone
(`docs/baseline/05-retrieval-corpus-measurement.md`), so a vector leg is worth having; and encoding the
whole corpus on CPU with fastembed/ONNX took 21.7 s for 191 chunks (3.8 s for the 384-dim MiniLM) with no
model loaded into an inference slot, so having it does not cost the one local model lane the interview
needs. The gateway path stays for a machine that already serves an embedding model.

Nothing here imports `fastembed` at module level: an install without the `local-embed` extra must still
start, index and retrieve in BM25-only mode, and say which provider it chose and why (the design's rule
is that a degrade is allowed, a silent degrade is not).
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .config import AppConfig

#: fastembed's registry is keyed by the Hugging Face id. The same model is named differently by LM Studio
#: (`text-embedding-nomic-embed-text-v1.5`) and in `config.yaml`, and handing that id to fastembed raises
#: `ValueError: Model nomic-embed-text-v1.5 is not supported in TextEmbedding` — the message even drops the
#: `text-` prefix, which is how a name mapping ends up looking like a missing model.
MODEL_ALIASES: dict[str, str] = {
    "nomic-embed-text-v1.5": "nomic-ai/nomic-embed-text-v1.5",
    "nomic-embed-text-v1.5-Q": "nomic-ai/nomic-embed-text-v1.5-Q",
    "text-embedding-nomic-embed-text-v1.5": "nomic-ai/nomic-embed-text-v1.5",
    "text-embedding-nomic-embed-text-v1.5-GGUF": "nomic-ai/nomic-embed-text-v1.5",
    "all-MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
    "MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
    "paraphrase-multilingual-mpnet-base-v2": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
}

#: The measured pick for quality (MRR@10 0.869 on the pinned corpus), and the fallback for a machine that
#: cannot fetch or fit it (0.851, 3.8 s, 384-dim, 0.09 GB). `paraphrase-multilingual-mpnet-base-v2` is not
#: a fallback: it measured 0.788 and its ONNX build truncates far earlier.
DEFAULT_LOCAL_MODEL = "nomic-ai/nomic-embed-text-v1.5"
FALLBACK_LOCAL_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

PROVIDERS = ("auto", "local_onnx", "gateway", "off")


class EmbeddingGateway(Protocol):
    """Only the part of `ModelGateway` an embedding producer needs — which is why the tests can stub it."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]] | None: ...


def local_model_id(name: str | None) -> str:
    """Map whatever a config or a gateway calls the model onto the id fastembed actually accepts."""
    raw = (name or "").strip()
    if not raw:
        return DEFAULT_LOCAL_MODEL
    if raw in MODEL_ALIASES:
        return MODEL_ALIASES[raw]
    lowered = raw.lower()
    for key, value in MODEL_ALIASES.items():
        if key.lower() in lowered:
            return value
    return raw


def fastembed_available() -> bool:
    try:
        import fastembed  # noqa: F401  # pyright: ignore[reportMissingImports]
    except Exception:  # noqa: BLE001 - a broken install is as unusable as a missing one
        return False
    return True


@dataclass
class LocalOnnxEmbedder:
    """CPU embeddings through fastembed's ONNX runtime: no torch, no inference slot, no network after the
    first fetch of the weights (0.52 GB for nomic, 0.09 GB for MiniLM)."""

    model: str = DEFAULT_LOCAL_MODEL
    batch_size: int = 16
    provider: str = "local_onnx"

    def __post_init__(self) -> None:
        # Name the id that will actually be handed to fastembed, so `status()` and the model-change check
        # speak the same language as the registry even before the weights load.
        self.model = local_model_id(self.model)

    _engine: Any = field(default=None, repr=False)
    _dim: int | None = field(default=None, repr=False)
    load_seconds: float = 0.0
    #: Set when the requested id was rejected and the fallback was used instead, so the status panel can
    #: report which model the vectors really came from.
    substituted_from: str | None = None

    def _require_engine(self) -> Any:
        if self._engine is not None:
            return self._engine
        from fastembed import TextEmbedding  # imported lazily on purpose  # pyright: ignore[reportMissingImports]

        started = time.perf_counter()
        wanted = local_model_id(self.model)
        try:
            engine = TextEmbedding(wanted)
        except (ValueError, KeyError):
            # An unsupported or unfetchable id is a configuration fact, not a crash: the fallback is the
            # model whose quality was measured next-best, and the substitution is reported.
            self.substituted_from = wanted
            engine = TextEmbedding(FALLBACK_LOCAL_MODEL)
        self._engine = engine
        self.model = str(getattr(engine, "model_name", None) or (self.substituted_from or wanted))
        self._dim = int(getattr(engine, "embedding_size", 0) or 0) or None
        self.load_seconds = round(time.perf_counter() - started, 3)
        return engine

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Encode in batches. Synchronous by design: the caller puts it on a worker thread."""
        engine = self._require_engine()
        vectors: list[list[float]] = []
        step = max(1, int(self.batch_size))
        for start in range(0, len(texts), step):
            batch = list(texts[start : start + step])
            vectors.extend(
                [
                    vector.tolist() if hasattr(vector, "tolist") else [float(x) for x in vector]
                    for vector in engine.embed(batch)
                ]
            )
        return vectors

    @property
    def dim(self) -> int:
        self._require_engine()
        return int(self._dim or 0)

    def describe(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "dim": self._dim,
            "load_seconds": self.load_seconds,
            "substituted_from": self.substituted_from,
        }


@dataclass
class GatewayEmbedder:
    """The model gateway's `/v1/embeddings` path (LM Studio, or a served slot that offers one)."""

    gateway: EmbeddingGateway
    model: str
    provider: str = "gateway"

    async def embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        """`None` means the gateway has no embedding model or the call failed — the caller reports it."""
        return await self.gateway.embed(list(texts))

    def describe(self) -> dict[str, Any]:
        return {"provider": self.provider, "model": self.model, "dim": None}


def resolve_embedder(config: AppConfig, gateway: EmbeddingGateway) -> tuple[Any, str]:
    """Pick the producer from config, and say out loud why there is none.

    `auto` prefers the local ONNX path when `fastembed` is importable — that is the case on a machine with
    no embedding model served — and falls back to the gateway. An explicit provider never silently
    switches to another one; it returns `None` with the reason instead.
    """
    knowledge = config.knowledge
    provider = str(getattr(knowledge, "embedding_provider", "auto") or "auto").strip().lower()
    if provider not in PROVIDERS:
        return None, f"knowledge.embedding_provider='{provider}' is not one of {'|'.join(PROVIDERS)}; embeddings off"
    if provider == "off":
        return None, "knowledge.embedding_provider: off"

    gateway_model = str(getattr(config.active_profile, "embedding_model", None) or "").strip()

    if provider == "local_onnx":
        if not fastembed_available():
            return (
                None,
                "knowledge.embedding_provider: local_onnx but `fastembed` is not installed (pip install -e '.[local-embed]')",
            )
        embedder = LocalOnnxEmbedder(
            model=str(getattr(knowledge, "local_embedding_model", "") or "") or DEFAULT_LOCAL_MODEL,
            batch_size=int(knowledge.embed_batch_size),
        )
        return embedder, f"local_onnx:{embedder.model}"

    if provider == "gateway":
        if not gateway_model:
            return (
                None,
                f"knowledge.embedding_provider: gateway but provider '{config.provider}' sets no embedding_model",
            )
        return GatewayEmbedder(gateway=gateway, model=gateway_model), f"gateway:{gateway_model}"

    # auto: an explicitly configured embedding model wins, because a machine that already serves one has
    # no reason to download 0.52 GB of ONNX weights for the same model. With nothing declared — the strata
    # profile on this box sets `embedding_model: null` — the local CPU path takes over, which is the whole
    # point of task 3: a dense retrieval leg that costs no inference slot.
    if gateway_model:
        return GatewayEmbedder(gateway=gateway, model=gateway_model), f"auto->gateway:{gateway_model}"
    if fastembed_available():
        embedder = LocalOnnxEmbedder(
            model=str(getattr(knowledge, "local_embedding_model", "") or "") or DEFAULT_LOCAL_MODEL,
            batch_size=int(knowledge.embed_batch_size),
        )
        return embedder, f"auto->local_onnx:{embedder.model}"
    return None, "no embedding producer: this profile sets no embedding_model and `fastembed` is not installed"
