"""
Incident Oracle - LLM Provider Factory

The single switch point. Change settings.LLM_PROVIDER (via .env) and
every part of the app that asks for a provider gets the new one
automatically — no other code changes needed.
"""

from functools import lru_cache

from app.core.config import settings
from app.services.llm.base import LLMProvider


@lru_cache
def get_llm_provider() -> LLMProvider:
    if settings.LLM_PROVIDER == "anthropic":
        from app.services.llm.anthropic_provider import AnthropicLLMProvider

        return AnthropicLLMProvider()

    from app.services.llm.mock_provider import MockLLMProvider

    return MockLLMProvider()
