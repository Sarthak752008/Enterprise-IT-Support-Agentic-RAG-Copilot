"""Embedding provider abstraction with lazy CPU SentenceTransformer loading."""

from abc import ABC, abstractmethod
from functools import lru_cache
import hashlib
import math
from threading import Lock
from typing import TYPE_CHECKING

from app.core.config import get_settings

if TYPE_CHECKING:
    from fastembed import TextEmbedding


# Transformer constructors can share PyTorch's weight-initialization context.
transformer_load_lock = Lock()


class EmbeddingLoadError(RuntimeError):
    """Raised when the configured embedding model cannot be loaded."""


class EmbeddingProvider(ABC):
    """Interface for text embedding providers."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Return embedding vector dimensionality."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document texts into normalized vectors."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text into a normalized vector."""


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Lazy-loaded CPU-compatible SentenceTransformer embedding provider."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._model: object | None = None
        self._dimension: int | None = None

    def _get_model(self) -> object:
        if self._model is not None:
            return self._model
        with transformer_load_lock:
            if self._model is not None:
                return self._model
            try:
                from sentence_transformers import SentenceTransformer

                model = SentenceTransformer(self.model_name, device="cpu")
                self._dimension = int(model.get_sentence_embedding_dimension() or 384)
                self._model = model
                return model
            except Exception as exc:
                raise EmbeddingLoadError(
                    f"Failed to load embedding model '{self.model_name}': {exc}"
                ) from exc

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            self._get_model()
        return self._dimension or 384

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(  # type: ignore[attr-defined]
            texts, normalize_embeddings=True, convert_to_numpy=True
        )
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        model = self._get_model()
        vec = model.encode(  # type: ignore[attr-defined]
            text, normalize_embeddings=True, convert_to_numpy=True
        )
        return vec.tolist()


class DeterministicHashEmbeddingProvider(EmbeddingProvider):
    """Fast deterministic token embeddings for offline tests and low-memory demos."""

    def __init__(self, dim: int = 128) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def _encode_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = [t for t in text.lower().split() if t]
        if not tokens:
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode_one(text)


class FastEmbedEmbeddingProvider(EmbeddingProvider):
    """Lazy ONNX embeddings for hosts with a small memory budget."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: TextEmbedding | None = None

    def _get_model(self) -> "TextEmbedding":
        if self._model is None:
            with transformer_load_lock:
                if self._model is None:
                    try:
                        from fastembed import TextEmbedding

                        self._model = TextEmbedding(model_name=self.model_name, threads=1, enable_cpu_mem_arena=False)
                    except Exception as exc:
                        raise EmbeddingLoadError(f"Failed to load embedding model '{self.model_name}': {exc}") from exc
        return self._model

    @property
    def dimension(self) -> int:
        return self._get_model().get_embedding_size(self.model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vector.tolist() for vector in self._get_model().passage_embed(texts, batch_size=4)]

    def embed_query(self, text: str) -> list[float]:
        return next(self._get_model().query_embed(text)).tolist()


@lru_cache
def get_default_embedding_provider() -> EmbeddingProvider:
    """Reuse the configured embedding provider for the lifetime of the process."""
    settings = get_settings()
    if settings.embedding_backend == "hash":
        return DeterministicHashEmbeddingProvider()
    if settings.embedding_backend == "fastembed":
        return FastEmbedEmbeddingProvider(settings.embedding_model)
    return SentenceTransformerEmbeddingProvider()
