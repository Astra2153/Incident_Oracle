"""
Incident Oracle - Embedding Provider Factory

Cached singleton: the TF-IDF+SVD pipeline fits once per process (it's
fast, but there's no reason to refit it on every call).
"""

from functools import lru_cache

from app.services.embeddings.base import EmbeddingProvider


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    from app.services.embeddings.tfidf_provider import TfidfEmbeddingProvider

    return TfidfEmbeddingProvider()
