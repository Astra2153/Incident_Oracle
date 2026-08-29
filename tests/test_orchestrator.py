"""
Tests for the orchestrator - the core LLM routing and analysis pipeline.

These run entirely against the mock provider (the default), so they
need no Docker, no database, no Redis, and no API key. They prove the
orchestration logic itself is correct before any real money is spent
on Claude API calls.
"""

import pytest

from app.services.orchestrator import (
    analyze_incident,
    run_full_analysis,
    score_complexity,
)

SIMPLE_INCIDENT = {
    "title": "Third-party API rate limiting notifications",
    "service": "notifications-service",
    "severity": "warning",
    "error_logs": "429 Too Many Requests from vendor API starting 12:03 UTC",
    "metrics": "request_rate: normal",
}

COMPLEX_INCIDENT = {
    "title": "Cascading failure across multiple services after deploy",
    "service": "checkout-service",
    "severity": "critical",
    "error_logs": "Multiple services reporting errors, data corruption suspected in orders table",
    "metrics": "error_rate: 45x baseline across 4 services",
    "code_diff": "large refactor of the checkout flow, touches 12 files",
}


@pytest.mark.asyncio
async def test_score_complexity_returns_valid_range():
    score, reasoning = await score_complexity(SIMPLE_INCIDENT)
    assert 1 <= score <= 10
    assert isinstance(reasoning, str)


@pytest.mark.asyncio
async def test_complex_incident_scores_higher_than_simple():
    simple_score, _ = await score_complexity(SIMPLE_INCIDENT)
    complex_score, _ = await score_complexity(COMPLEX_INCIDENT)
    assert complex_score > simple_score


@pytest.mark.asyncio
async def test_full_analysis_returns_valid_structure():
    result, meta = await run_full_analysis(SIMPLE_INCIDENT, tier="fast")

    assert result.root_cause
    assert 0 <= result.confidence_score <= 100
    assert isinstance(result.evidence, list)
    assert isinstance(result.recommended_actions, list)
    assert meta["tier"] == "fast"
    assert meta["model_used"] == "mock-fast"


@pytest.mark.asyncio
async def test_full_analysis_deep_tier():
    result, meta = await run_full_analysis(COMPLEX_INCIDENT, tier="deep")
    assert meta["tier"] == "deep"
    assert meta["model_used"] == "mock-deep"
    assert result.root_cause


@pytest.mark.asyncio
async def test_analyze_incident_full_pipeline_simple_routes_to_fast():
    output = await analyze_incident(SIMPLE_INCIDENT, use_cache=False)

    assert output["routing_tier"] == "fast"
    assert output["model_used"] == "mock-fast"
    assert "root_cause" in output
    assert 0 <= output["confidence_score"] <= 100
    assert output["from_cache"] is False


@pytest.mark.asyncio
async def test_analyze_incident_full_pipeline_complex_routes_to_deep():
    output = await analyze_incident(COMPLEX_INCIDENT, use_cache=False)

    assert output["routing_tier"] == "deep"
    assert output["model_used"] == "mock-deep"
    assert "root_cause" in output


@pytest.mark.asyncio
async def test_analyze_incident_scenario_matching():
    """Mock provider should surface the timeout scenario for timeout-y logs."""
    timeout_incident = {
        "title": "API timeouts",
        "service": "payment-api",
        "severity": "critical",
        "error_logs": "connection pool exhausted, requests timing out",
    }
    output = await analyze_incident(timeout_incident, use_cache=False)
    assert "connection pool" in output["root_cause"].lower()
