"""
Incident Oracle - Anthropic LLM Provider

Real Claude Sonnet (fast tier) + Opus (deep tier) via the Anthropic API.

NOT active by default. Activate by setting in .env:
    LLM_PROVIDER=anthropic
    ANTHROPIC_API_KEY=sk-ant-...

Everything else in the codebase (orchestrator, routers, schemas) is
already written against the LLMProvider interface, so flipping this
switch is the only change needed to go from free mock data to real
Claude-powered analysis.
"""

import time

from anthropic import AsyncAnthropic

from app.core.config import settings
from app.services.llm.base import LLMProvider, LLMResponse, Tier


class AnthropicLLMProvider(LLMProvider):
    """Routes 'fast' tier to Sonnet and 'deep' tier to Opus."""

    def __init__(self) -> None:
        self._client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    def _model_for_tier(self, tier: Tier) -> str:
        return settings.SONNET_MODEL if tier == "fast" else settings.OPUS_MODEL

    def _cost_for_tier(self, tier: Tier, input_tokens: int, output_tokens: int) -> float:
        if tier == "fast":
            in_rate, out_rate = settings.SONNET_COST_PER_1K_INPUT, settings.SONNET_COST_PER_1K_OUTPUT
        else:
            in_rate, out_rate = settings.OPUS_COST_PER_1K_INPUT, settings.OPUS_COST_PER_1K_OUTPUT
        return (input_tokens / 1000) * in_rate + (output_tokens / 1000) * out_rate

    async def complete(
        self,
        prompt: str,
        system: str = "",
        tier: Tier = "fast",
        max_tokens: int = 2048,
    ) -> LLMResponse:
        model = self._model_for_tier(tier)
        start = time.monotonic()

        response = await self._client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )

        latency = time.monotonic() - start
        text = "".join(block.text for block in response.content if hasattr(block, "text"))

        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        return LLMResponse(
            text=text,
            model_used=model,
            tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_seconds=latency,
            estimated_cost_usd=self._cost_for_tier(tier, input_tokens, output_tokens),
        )
