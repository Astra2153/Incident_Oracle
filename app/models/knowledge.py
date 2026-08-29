"""
Incident Oracle - Knowledge Base Model

Stores the curated incident-pattern corpus with embeddings for RAG
retrieval (the kb_search tool queries this table).

The `embedding` column uses pgvector's Vector type on PostgreSQL (a
real vector database column, queryable with `<=>` cosine-distance
operators) and falls back to a plain JSON column on SQLite via
`.with_variant()`. This is what lets the same model power both the
real Docker/Postgres stack AND fast in-memory SQLite tests, with no
per-dialect branching anywhere else in the code — the retriever always
gets back a plain Python list[float] either way.

At the KB's current scale (a few dozen to low thousands of rows),
fetching all rows and computing cosine similarity in Python (see
app/services/rag/retriever.py) is fast and dialect-agnostic. If the KB
ever grows large enough for that to matter, swap the retriever to use
`KnowledgeBase.embedding.cosine_distance(query_vector)` in an
`ORDER BY` clause for index-accelerated search directly in Postgres —
the column is already the right type for it.
"""

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.services.embeddings.base import EMBEDDING_DIM


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class KnowledgeBase(Base):
    """A single retrievable incident-pattern entry (root cause + fix)."""

    __tablename__ = "knowledge_base"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIM).with_variant(JSON(), "sqlite"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
