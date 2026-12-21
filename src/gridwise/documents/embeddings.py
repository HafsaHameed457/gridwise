"""Pluggable text embeddings.

The interface is provider-agnostic. HashEmbedder is a deterministic local
default for development and tests; swap in a real model (stored in
DocumentChunk.embedding_model) without changing retrieval code.
"""

import hashlib
import math
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

from gridwise.config import get_settings
from gridwise.documents.text import tokenize


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic bag-of-words embedding via feature hashing. Not semantic."""

    name = "hash-v1"

    def __init__(self, dimensions: int = 256) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self._dimensions = dimensions

    def _bucket(self, token: str) -> int:
        digest = hashlib.sha256(token.encode()).digest()
        return int.from_bytes(digest[:8], "big") % self._dimensions

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        for token in tokenize(text):
            vector[self._bucket(token)] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_one(text) for text in texts]


class FastEmbedder:
    """Free local CPU embeddings via fastembed. No API key or account required."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise RuntimeError(
                "fastembed is not installed; run: pip install 'gridwise[embeddings]'"
            ) from exc
        self.name = f"fastembed:{model_name}"
        self._model = TextEmbedding(model_name=model_name)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(list(texts))]


@lru_cache
def get_embedder() -> Embedder:
    """The configured embedder: local fastembed model or the hash default."""
    settings = get_settings()
    if settings.embedding_provider == "fastembed":
        return FastEmbedder(settings.embedding_model)
    return HashEmbedder()


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Vectors must have the same length")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
