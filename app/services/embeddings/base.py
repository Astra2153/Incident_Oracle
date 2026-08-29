"""
Incident Oracle - Embedding Provider Interface

Mirrors the LLMProvider pattern from app/services/llm/: a small
interface so the embedding backend can be swapped later (e.g. for a
real transformer-based model) without touching any calling code.
"""

from abc import ABC, abstractmethod

EMBEDDING_DIM = 32


class EmbeddingProvider(ABC):
    @abstractmethod
    def embed(self, text: str) -> list[float]:
        """Embed a single piece of text into a fixed-length vector."""
        raise NotImplementedError

    @abstractmethod
    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed multiple texts at once (more efficient for seeding)."""
        raise NotImplementedError
