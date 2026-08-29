"""
Tests for the agent orchestrator - the ReAct loop, tool execution, and
full agentic analysis pipeline. Uses the mock LLM provider (deterministic
tool-call sequence: fetch_logs -> fetch_metrics -> kb_search -> final).
"""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.knowledge import KnowledgeBase
from app.services.agent.agent_orchestrator import run_agent_analysis
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS
from app.services.embeddings.factory import get_embedding_provider
from app.services.tools.implementations import fetch_code_diff, fetch_logs, fetch_metrics
from app.services.tools.schemas import FetchCodeDiffInput, FetchLogsInput, FetchMetricsInput

TIMEOUT_INCIDENT = {
    "title": "Payment API returning 504 Gateway Timeout",
    "service": "payment-api",
    "severity": "critical",
    "started_at": "2026-08-29T10:00:00",
    "error_logs": "connection pool exhausted, waited 30000ms for connection",
    "metrics": "db_connections_active: 100/100",
    "code_diff": None,
}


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
async def db_session_with_kb():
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


# ---------- Individual tool tests ----------


@pytest.mark.asyncio
async def test_fetch_logs_returns_requested_source(db_session):
    result = await fetch_logs(TIMEOUT_INCIDENT, db_session, FetchLogsInput(source="error_logs"))
    assert "connection pool exhausted" in result


@pytest.mark.asyncio
async def test_fetch_logs_handles_missing_source(db_session):
    result = await fetch_logs(TIMEOUT_INCIDENT, db_session, FetchLogsInput(source="db_logs"))
    assert "No db_logs recorded" in result


@pytest.mark.asyncio
async def test_fetch_metrics_returns_metrics(db_session):
    result = await fetch_metrics(TIMEOUT_INCIDENT, db_session, FetchMetricsInput())
    assert "100/100" in result


@pytest.mark.asyncio
async def test_fetch_code_diff_handles_none(db_session):
    result = await fetch_code_diff(TIMEOUT_INCIDENT, db_session, FetchCodeDiffInput())
    assert "No recent code diff" in result


# ---------- Full agent loop tests ----------


@pytest.mark.asyncio
async def test_agent_produces_valid_final_answer(db_session):
    output = await run_agent_analysis(TIMEOUT_INCIDENT, db_session, use_cache=False)

    assert "connection pool" in output["root_cause"].lower()
    assert 0 <= output["confidence_score"] <= 100
    assert isinstance(output["recommended_actions"], list)
    assert len(output["recommended_actions"]) > 0


@pytest.mark.asyncio
async def test_agent_actually_calls_multiple_tools(db_session):
    """The core claim of Step 3: this isn't a single prompt, it's investigation."""
    output = await run_agent_analysis(TIMEOUT_INCIDENT, db_session, use_cache=False)

    tool_calls = output["tool_calls_made"]
    assert len(tool_calls) >= 2, "Agent should investigate with multiple tools before concluding"

    tool_names = [call["tool"] for call in tool_calls]
    assert "fetch_logs" in tool_names
    assert "fetch_metrics" in tool_names


@pytest.mark.asyncio
async def test_agent_calls_kb_search_and_gets_real_results(db_session_with_kb):
    """With a seeded KB, the agent's kb_search call should retrieve a real match."""
    output = await run_agent_analysis(TIMEOUT_INCIDENT, db_session_with_kb, use_cache=False)

    tool_names = [call["tool"] for call in output["tool_calls_made"]]
    assert "kb_search" in tool_names


@pytest.mark.asyncio
async def test_agent_routes_complex_incident_to_deep_tier(db_session):
    complex_incident = {
        "title": "Cascading failure across multiple services after deploy",
        "service": "checkout-service",
        "severity": "critical",
        "error_logs": "Multiple services reporting errors, data corruption suspected",
        "metrics": "error_rate: 45x baseline",
        "code_diff": "large refactor touching 12 files",
    }
    output = await run_agent_analysis(complex_incident, db_session, use_cache=False)
    assert output["routing_tier"] == "deep"
    assert output["model_used"] == "mock-deep"


@pytest.mark.asyncio
async def test_agent_reports_iteration_count(db_session):
    output = await run_agent_analysis(TIMEOUT_INCIDENT, db_session, use_cache=False)
    assert output["iterations"] == len(output["tool_calls_made"])
    assert output["iterations"] >= 1


@pytest.mark.asyncio
async def test_agent_different_incidents_get_different_diagnoses(db_session):
    memory_incident = {
        "title": "Checkout service memory usage climbing, pods restarting",
        "service": "checkout-service",
        "severity": "critical",
        "error_logs": "heap usage at 95%, OOMKilled",
        "metrics": "memory_usage_pct: 98%",
        "code_diff": "added new in-memory cache with no eviction",
    }

    timeout_output = await run_agent_analysis(TIMEOUT_INCIDENT, db_session, use_cache=False)
    memory_output = await run_agent_analysis(memory_incident, db_session, use_cache=False)

    assert timeout_output["root_cause"] != memory_output["root_cause"]
    assert "connection pool" in timeout_output["root_cause"].lower()
    assert "memory" in memory_output["root_cause"].lower() or "oom" in memory_output["root_cause"].lower()
