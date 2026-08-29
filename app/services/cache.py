"""
Incident Oracle - Cache Service

Caches analysis results by a hash of the incident content, so re-analyzing
identical incident data doesn't trigger another LLM call. Degrades
gracefully: if Redis is unreachable, caching is silently skipped rather
than failing the request.
"""

import hashlib
import json

import redis.asyncio as redis

from app.core.config import settings
from app.core.logging_config import get_logger

logger = get_logger(__name__)

_redis_client: redis.Redis | None = None


def _get_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def make_cache_key(incident_data: dict) -> str:
    """Deterministic key from the parts of the incident that affect analysis."""
    relevant = {
        "title": incident_data.get("title"),
        "service": incident_data.get("service"),
        "error_logs": incident_data.get("error_logs"),
        "metrics": incident_data.get("metrics"),
        "code_diff": incident_data.get("code_diff"),
        "api_traces": incident_data.get("api_traces"),
        "db_logs": incident_data.get("db_logs"),
    }
    raw = json.dumps(relevant, sort_keys=True)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return f"analysis:{digest}"


async def get_cached_analysis(key: str) -> dict | None:
    try:
        client = _get_client()
        value = await client.get(key)
        if value:
            logger.info("cache_hit", key=key)
            return json.loads(value)
        return None
    except Exception as exc:
        logger.warning("cache_read_failed", error=str(exc))
        return None


async def set_cached_analysis(key: str, analysis: dict) -> None:
    try:
        client = _get_client()
        await client.set(key, json.dumps(analysis), ex=settings.CACHE_TTL_SECONDS)
        logger.info("cache_set", key=key)
    except Exception as exc:
        logger.warning("cache_write_failed", error=str(exc))
