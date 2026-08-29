"""
Incident Oracle - TF-IDF + SVD Embedding Provider

Deliberately lightweight: no torch, no model downloads, no GPU. This
fits a TF-IDF vectorizer + truncated SVD (i.e. LSA — Latent Semantic
Analysis) on the built-in incident-pattern corpus once, at import time,
in well under a second. It captures term co-occurrence patterns well
enough to distinguish "memory leak" incidents from "connection pool"
incidents from "replica lag" incidents — which is exactly the
granularity Incident Oracle's knowledge base needs.

This keeps the Docker image small and the build fast, which matters a
lot for local development. A real transformer-based embedding model
(e.g. sentence-transformers, or an API-based embedding service) is a
drop-in upgrade later: implement EmbeddingProvider and swap it in
factory.py — nothing else in the codebase changes.
"""

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline

from app.services.embeddings.base import EMBEDDING_DIM, EmbeddingProvider
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS


def _corpus_texts() -> list[str]:
    return [f"{e['title']}. {e['content']}" for e in KNOWLEDGE_BASE_CORPUS]


def _build_pipeline() -> Pipeline:
    pipeline = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    stop_words="english",
                    ngram_range=(1, 2),
                    max_features=2000,
                ),
            ),
            ("svd", TruncatedSVD(n_components=EMBEDDING_DIM, random_state=42)),
        ]
    )
    pipeline.fit(_corpus_texts())
    return pipeline


class TfidfEmbeddingProvider(EmbeddingProvider):
    """Fits once (at construction) on the built-in corpus, then transforms."""

    def __init__(self) -> None:
        self._pipeline = _build_pipeline()

    def _normalize(self, vector: np.ndarray) -> list[float]:
        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
        return vector.astype(float).tolist()

    def embed(self, text: str) -> list[float]:
        vector = self._pipeline.transform([text])[0]
        return self._normalize(np.asarray(vector))

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vectors = self._pipeline.transform(texts)
        return [self._normalize(np.asarray(v)) for v in vectors]
