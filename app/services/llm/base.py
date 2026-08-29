"""
Incident Oracle - LLM Provider Interface

This is THE key abstraction in the whole system. Every part of the
orchestrator talks to an LLMProvider, never to a specific vendor SDK
directly. That means switching from free dummy responses to real
Claude Sonnet/Opus later is a one-line config change
(settings.LLM_PROVIDER = "anthropic"), not a rewrite.

Two tiers, matching the two-model strategy:
  - "fast": cheap/quick model (Sonnet equivalent) — used for triage,
            complexity scoring, and straightforward analyses.
  - "deep": stronger/slower model (Opus equivalent) — used when the
            complexity score crosses the escalation threshold.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

Tier = Literal["fast", "deep"]


@dataclass
class LLMResponse:
    """Normalized response shape, regardless of which provider produced it."""

    text: str
    model_used: str
    tier: Tier
    input_tokens: int
    output_tokens: int
    latency_seconds: float
    estimated_cost_usd: float


class LLMProvider(ABC):
    """Base interface every LLM backend (mock, Anthropic, ...) must implement."""

    @abstractmethod
    async def complete(
        self,
        prompt: str,
        system: str = "",
        tier: Tier = "fast",
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """
        Send a prompt to the model and get back a normalized response.

        Args:
            prompt: The user-turn content (the actual incident analysis request).
            system: System prompt / instructions.
            tier: "fast" or "deep" — which model tier to use.
            max_tokens: Max output tokens to generate.
        """
        raise NotImplementedError
