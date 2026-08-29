"""
Tests for the chat agent - tool selection, conversational flow, and
persistence across turns.
"""

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.chat import Conversation, Message
from app.models.incident import Incident, IncidentStatus, SeverityLevel
from app.models.knowledge import KnowledgeBase
from app.services.agent.chat_orchestrator import run_chat_agent
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS
from app.services.embeddings.factory import get_embedding_provider


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def db_session_with_data():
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
        # Seed knowledge base
        texts = [f"{e['title']}. {e['content']}" for e in KNOWLEDGE_BASE_CORPUS]
        vectors = provider.embed_batch(texts)
        for entry, vector in zip(KNOWLEDGE_BASE_CORPUS, vectors):
            session.add(KnowledgeBase(title=entry["title"], content=entry["content"], embedding=vector))

        # Seed a couple of incidents
        session.add(
            Incident(
                title="Payment API returning 504 Gateway Timeout",
                service="payment-api",
                severity=SeverityLevel.CRITICAL,
                status=IncidentStatus.ANALYZED,
                error_logs="connection pool exhausted",
            )
        )
        session.add(
            Incident(
                title="Checkout memory leak",
                service="checkout-service",
                severity=SeverityLevel.WARNING,
                status=IncidentStatus.ANALYZED,
                error_logs="OOMKilled",
            )
        )
        await session.commit()
        yield session

    await engine.dispose()


# ---------- Tool selection tests ----------


@pytest.mark.asyncio
async def test_greeting_gets_direct_reply_no_tools(db_session):
    output = await run_chat_agent("hello", [], db_session)
    assert output["iterations"] == 0
    assert "incident oracle" in output["reply"].lower()


@pytest.mark.asyncio
async def test_stats_question_calls_stats_tool(db_session_with_data):
    output = await run_chat_agent("how many incidents do we have?", [], db_session_with_data)

    tool_names = [c["tool"] for c in output["tool_calls_made"]]
    assert "get_incident_stats" in tool_names
    assert "Total incidents: 2" in output["reply"]


@pytest.mark.asyncio
async def test_howto_question_calls_kb_search(db_session_with_data):
    output = await run_chat_agent(
        "how do we fix connection pool exhaustion?", [], db_session_with_data
    )
    tool_names = [c["tool"] for c in output["tool_calls_made"]]
    assert "kb_search" in tool_names
    assert "connection pool" in output["reply"].lower()


@pytest.mark.asyncio
async def test_incident_question_calls_search_incidents(db_session_with_data):
    output = await run_chat_agent("what critical incidents happened recently?", [], db_session_with_data)
    tool_names = [c["tool"] for c in output["tool_calls_made"]]
    assert "search_incidents" in tool_names
    assert "payment-api" in output["reply"].lower() or "504" in output["reply"]


# ---------- Conversation persistence tests ----------


@pytest.mark.asyncio
async def test_full_chat_endpoint_creates_conversation_and_persists_messages(db_session_with_data):
    from httpx import ASGITransport, AsyncClient

    from app.core.database import get_db
    from app.main import app

    async def override_get_db():
        yield db_session_with_data

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp1 = await client.post("/api/chat", json={"message": "hello"})
            assert resp1.status_code == 200
            data1 = resp1.json()
            conversation_id = data1["conversation_id"]
            assert data1["reply"]

            # Second turn in the SAME conversation
            resp2 = await client.post(
                "/api/chat",
                json={"conversation_id": conversation_id, "message": "how many incidents do we have?"},
            )
            assert resp2.status_code == 200
            data2 = resp2.json()
            assert data2["conversation_id"] == conversation_id
            assert "Total incidents: 2" in data2["reply"]

            # Fetch the full conversation
            resp3 = await client.get(f"/api/chat/{conversation_id}")
            assert resp3.status_code == 200
            conv = resp3.json()
            assert len(conv["messages"]) == 4  # 2 user + 2 assistant
            assert conv["messages"][0]["role"] == "user"
            assert conv["messages"][1]["role"] == "assistant"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_chat_with_nonexistent_conversation_returns_404(db_session):
    from httpx import ASGITransport, AsyncClient

    from app.core.database import get_db
    from app.main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/chat", json={"conversation_id": "does-not-exist", "message": "hi"}
            )
            assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_conversations_endpoint(db_session):
    from httpx import ASGITransport, AsyncClient

    from app.core.database import get_db
    from app.main import app

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/api/chat", json={"message": "hello"})
            await client.post("/api/chat", json={"message": "hi there"})

            resp = await client.get("/api/chat")
            assert resp.status_code == 200
            assert len(resp.json()) == 2
    finally:
        app.dependency_overrides.clear()
