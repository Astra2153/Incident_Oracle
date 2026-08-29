"""
End-to-end API test: create an incident, run /analyze on it, fetch it back.

Uses an in-memory SQLite database (overriding the real Postgres
dependency) so this test needs no Docker, no Postgres, and no Redis —
just proves the full request/response flow works against the mock LLM
provider.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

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
async def test_create_incident(client: AsyncClient):
    resp = await client.post(
        "/api/incidents",
        json={
            "title": "Test incident",
            "service": "test-service",
            "severity": "warning",
            "error_logs": "something broke",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Test incident"
    assert data["status"] == "pending"
    assert "id" in data


@pytest.mark.asyncio
async def test_full_pipeline_create_then_analyze(client: AsyncClient):
    create_resp = await client.post(
        "/api/incidents",
        json={
            "title": "Payment API timeouts",
            "service": "payment-api",
            "severity": "critical",
            "error_logs": "connection pool exhausted, requests timing out",
            "metrics": "db_connections_active: 100/100",
        },
    )
    assert create_resp.status_code == 201
    incident_id = create_resp.json()["id"]

    analyze_resp = await client.post(f"/api/incidents/{incident_id}/analyze")
    assert analyze_resp.status_code == 200
    analysis = analyze_resp.json()

    assert analysis["incident_id"] == incident_id
    assert "connection pool" in analysis["root_cause"].lower()
    assert 0 <= analysis["confidence_score"] <= 100
    assert analysis["model_used"] in ("mock-fast", "mock-deep")
    # Step 3: the default /analyze path is now agentic — confirm the
    # trace metadata proves it actually investigated with tools.
    assert analysis["iterations"] >= 1
    assert len(analysis["tool_calls_made"]) >= 1
    assert any(call["tool"] == "fetch_logs" for call in analysis["tool_calls_made"])
    assert len(analysis["recommended_actions"]) > 0

    # Fetch the incident back and confirm the analysis is attached
    get_resp = await client.get(f"/api/incidents/{incident_id}")
    assert get_resp.status_code == 200
    incident_data = get_resp.json()
    assert incident_data["status"] == "analyzed"
    assert len(incident_data["analyses"]) == 1


@pytest.mark.asyncio
async def test_analyze_nonexistent_incident_returns_404(client: AsyncClient):
    resp = await client.post("/api/incidents/does-not-exist/analyze")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_incidents(client: AsyncClient):
    await client.post(
        "/api/incidents",
        json={"title": "Incident A", "service": "svc-a", "severity": "info"},
    )
    await client.post(
        "/api/incidents",
        json={"title": "Incident B", "service": "svc-b", "severity": "critical"},
    )

    resp = await client.get("/api/incidents")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 2

    filtered = await client.get("/api/incidents", params={"service": "svc-a"})
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["service"] == "svc-a"
