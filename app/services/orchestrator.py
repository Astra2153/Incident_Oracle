"""
Incident Oracle - Orchestrator

This is the brain of the product. Given raw incident data, it:

  1. Runs a cheap "fast" tier call to score complexity (1-10).
  2. Routes the real analysis to "fast" or "deep" tier based on that
     score crossing settings.COMPLEXITY_ESCALATION_THRESHOLD.
  3. Runs the 6-step analysis prompt on the chosen tier.
  4. Parses and validates the structured JSON result.
  5. Checks/writes a cache entry so repeat analyses of identical incident
     data don't re-trigger LLM calls.

This same code path works unchanged whether LLM_PROVIDER is "mock" or
"anthropic" — the provider is injected via get_llm_provider().
"""

import json
import time

from app.core.config import settings
from app.core.logging_config import get_logger
from app.prompts.templates import (
    COMPLEXITY_SCORING_SYSTEM,
    FULL_ANALYSIS_SYSTEM,
    build_complexity_prompt,
    build_full_analysis_prompt,
)
from app.schemas.analysis import AnalysisResult
from app.services.cache import get_cached_analysis, make_cache_key, set_cached_analysis
from app.services.json_utils import extract_json
from app.services.llm.factory import get_llm_provider

logger = get_logger(__name__)


class OrchestrationError(Exception):
    """Raised when the LLM pipeline fails to produce a usable result."""


async def score_complexity(incident: dict) -> tuple[int, str]:
    """Run the cheap triage call. Always uses the 'fast' tier."""
    provider = get_llm_provider()
    prompt = build_complexity_prompt(incident)

    response = await provider.complete(
        prompt=prompt,
        system=COMPLEXITY_SCORING_SYSTEM,
        tier="fast",
        max_tokens=256,
    )

    try:
        data = extract_json(response.text)
        score = int(data.get("complexity_score", 5))
        score = max(1, min(10, score))
        return score, data.get("reasoning", "")
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning("complexity_parse_failed", error=str(exc), raw=response.text[:200])
        return 5, "Defaulted to medium complexity - scoring response was unparseable."


async def run_full_analysis(incident: dict, tier: str) -> tuple[AnalysisResult, dict]:
    """Run the real 6-step analysis on the given tier. Returns (result, meta)."""
    provider = get_llm_provider()
    prompt = build_full_analysis_prompt(incident)

    response = await provider.complete(
        prompt=prompt,
        system=FULL_ANALYSIS_SYSTEM,
        tier=tier,
        max_tokens=2048,
    )

    data = extract_json(response.text)
    result = AnalysisResult.model_validate(data)

    meta = {
        "model_used": response.model_used,
        "tier": response.tier,
        "latency_seconds": response.latency_seconds,
        "estimated_cost_usd": response.estimated_cost_usd,
        "input_tokens": response.input_tokens,
        "output_tokens": response.output_tokens,
    }
    return result, meta


async def analyze_incident(incident: dict, use_cache: bool = True) -> dict:
    """
    Full pipeline entry point. Returns a dict combining the AnalysisResult
    fields with orchestration metadata (model_used, timing, cost, and
    whether it was escalated from fast -> deep tier).
    """
    start = time.monotonic()
    cache_key = make_cache_key(incident)

    if use_cache:
        cached = await get_cached_analysis(cache_key)
        if cached:
            cached["from_cache"] = True
            return cached

    complexity_score, complexity_reasoning = await score_complexity(incident)
    tier = "deep" if complexity_score >= settings.COMPLEXITY_ESCALATION_THRESHOLD else "fast"

    logger.info(
        "incident_routed",
        complexity_score=complexity_score,
        tier=tier,
        service=incident.get("service"),
    )

    try:
        result, meta = await run_full_analysis(incident, tier)
    except (json.JSONDecodeError, ValueError) as exc:
        logger.error("analysis_parse_failed", error=str(exc), tier=tier)
        raise OrchestrationError(f"Failed to parse analysis from {tier} tier: {exc}") from exc

    total_time = time.monotonic() - start

    output = result.model_dump()
    output.update(
        {
            "model_used": meta["model_used"],
            "complexity_score": complexity_score,
            "complexity_reasoning": complexity_reasoning,
            "routing_tier": tier,
            "analysis_time_seconds": round(total_time, 3),
            "estimated_cost_usd": round(meta["estimated_cost_usd"], 6),
            "from_cache": False,
        }
    )

    if use_cache:
        await set_cached_analysis(cache_key, output)

    return output
