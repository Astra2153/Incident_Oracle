"""
HTTP-level test for the knowledge base search endpoint — confirms the
RAG layer is reachable and correct via the actual API, not just the
underlying retriever function.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models.knowledge import KnowledgeBase
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS
from app.services.embeddings.factory import get_embedding_provider


@pytest_asyncio.fixture
async def client_with_kb():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Seed the knowledge base directly (same data the real seed script loads)
    provider = get_embedding_provider()
    async with TestSessionLocal() as session:
        texts = [f"{e['title']}. {e['content']}" for e in KNOWLEDGE_BASE_CORPUS]
        vectors = provider.embed_batch(texts)
        for entry, vector in zip(KNOWLEDGE_BASE_CORPUS, vectors):
            session.add(KnowledgeBase(title=entry["title"], content=entry["content"], embedding=vector))
        await session.commit()

    async def override_get_db():
        async with TestSessionLocal() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_kb_search_endpoint_returns_relevant_results(client_with_kb: AsyncClient):
    resp = await client_with_kb.get(
        "/api/knowledge-base/search",
        params={"query": "connection pool exhausted timeout", "top_k": 3},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["query"] == "connection pool exhausted timeout"
    assert len(data["results"]) == 3
    assert data["results"][0]["title"] == "Database connection pool exhaustion"
    assert data["results"][0]["similarity_score"] > 0.5


@pytest.mark.asyncio
async def test_kb_search_respects_top_k(client_with_kb: AsyncClient):
    resp = await client_with_kb.get(
        "/api/knowledge-base/search", params={"query": "memory leak", "top_k": 1}
    )
    assert resp.status_code == 200
    assert len(resp.json()["results"]) == 1


@pytest.mark.asyncio
async def test_kb_search_requires_query_param(client_with_kb: AsyncClient):
    resp = await client_with_kb.get("/api/knowledge-base/search")
    assert resp.status_code == 422  # missing required query param
