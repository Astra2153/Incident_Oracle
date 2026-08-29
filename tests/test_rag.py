"""
Tests for the embedding provider and RAG retriever.

These confirm the TF-IDF+SVD embeddings actually capture meaningful
similarity (not just "it runs without crashing") and that the retriever
correctly ranks relevant knowledge base entries above irrelevant ones —
across both the real dialect-agnostic code path and a SQLite-backed DB,
matching what the test suite uses everywhere else.
"""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.knowledge import KnowledgeBase
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS
from app.services.embeddings.factory import get_embedding_provider
from app.services.rag.retriever import search_knowledge_base


def test_embedding_dimension_is_consistent():
    provider = get_embedding_provider()
    v1 = provider.embed("connection pool exhausted")
    v2 = provider.embed("a completely different short phrase")
    assert len(v1) == len(v2) == 32


def test_embed_batch_matches_individual_embed_count():
    provider = get_embedding_provider()
    texts = ["memory leak incident", "replica lag incident", "dns failure incident"]
    batch = provider.embed_batch(texts)
    assert len(batch) == 3
    assert all(len(v) == 32 for v in batch)


def test_similar_texts_score_higher_than_dissimilar():
    """The actual point of embeddings: related text should be closer."""
    import numpy as np

    provider = get_embedding_provider()

    def cos_sim(a, b):
        a, b = np.array(a), np.array(b)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

    query = provider.embed("payment API connection pool exhausted, requests timing out")
    related = provider.embed("database connection pool ran out of available connections")
    unrelated = provider.embed("DNS lookup failing after infrastructure change")

    assert cos_sim(query, related) > cos_sim(query, unrelated)


@pytest_asyncio.fixture
async def seeded_kb_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    Session = async_sessionmaker(engine, expire_on_commit=False)
    provider = get_embedding_provider()

    async with Session() as session:
        texts = [f"{e['title']}. {e['content']}" for e in KNOWLEDGE_BASE_CORPUS]
        vectors = provider.embed_batch(texts)
        for entry, vector in zip(KNOWLEDGE_BASE_CORPUS, vectors):
            session.add(KnowledgeBase(title=entry["title"], content=entry["content"], embedding=vector))
        await session.commit()
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_retriever_finds_connection_pool_entry(seeded_kb_session):
    results = await search_knowledge_base(
        seeded_kb_session, "payment api timing out connection pool exhausted", top_k=3
    )
    assert len(results) == 3
    assert results[0].title == "Database connection pool exhaustion"
    assert results[0].score > 0.5


@pytest.mark.asyncio
async def test_retriever_finds_memory_leak_entry(seeded_kb_session):
    results = await search_knowledge_base(
        seeded_kb_session, "checkout service heap usage climbing OOMKilled memory leak", top_k=3
    )
    assert results[0].title == "Memory leak causing OOM kills"


@pytest.mark.asyncio
async def test_retriever_finds_dns_entry(seeded_kb_session):
    results = await search_knowledge_base(
        seeded_kb_session, "DNS lookup failing after infrastructure change", top_k=3
    )
    assert results[0].title == "DNS resolution failures after infrastructure change"


@pytest.mark.asyncio
async def test_retriever_results_are_sorted_descending(seeded_kb_session):
    results = await search_knowledge_base(seeded_kb_session, "memory leak", top_k=5)
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.asyncio
async def test_retriever_on_empty_kb_returns_empty_list():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as session:
        results = await search_knowledge_base(session, "anything", top_k=3)
        assert results == []

    await engine.dispose()
