"""
Incident Oracle - RAG Retriever

Given a query string, embeds it and returns the top-k most similar
knowledge base entries by cosine similarity.

Deliberately dialect-agnostic: fetches all KB rows and computes cosine
similarity in Python with numpy, rather than using pgvector's SQL-level
`<=>` operator. At KB scale (tens to low thousands of rows) this is
fast and — importantly — works identically whether the underlying
table is real Postgres/pgvector or the SQLite fallback used in tests.
See app/models/knowledge.py for the note on switching to an
index-accelerated `ORDER BY embedding.cosine_distance(...)` query if
the KB ever grows large enough to need it.
"""

from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import KnowledgeBase
from app.services.embeddings.factory import get_embedding_provider


@dataclass
class KBResult:
    title: str
    content: str
    score: float


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    a_arr, b_arr = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    denom = np.linalg.norm(a_arr) * np.linalg.norm(b_arr)
    if denom == 0:
        return 0.0
    return float(np.dot(a_arr, b_arr) / denom)


async def search_knowledge_base(
    db: AsyncSession, query: str, top_k: int = 3
) -> list[KBResult]:
    """Return the top_k KB entries most similar to `query`."""
    provider = get_embedding_provider()
    query_vector = provider.embed(query)

    result = await db.execute(select(KnowledgeBase))
    rows = result.scalars().all()

    scored: list[KBResult] = []
    for row in rows:
        if row.embedding is None:
            continue
        score = _cosine_similarity(query_vector, list(row.embedding))
        scored.append(KBResult(title=row.title, content=row.content, score=score))

    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:top_k]
