"""
Incident Oracle - Tool Registry

The single source of truth mapping a tool name to its input schema,
implementation function, and a human-readable description (which gets
included in the agent's system prompt so it knows what's available).
"""

from dataclasses import dataclass
from typing import Awaitable, Callable, Type

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.tools import implementations
from app.services.tools.schemas import (
    FetchCodeDiffInput,
    FetchLogsInput,
    FetchMetricsInput,
    KBSearchInput,
)


@dataclass
class ToolSpec:
    schema: Type[BaseModel]
    fn: Callable[[dict, AsyncSession, BaseModel], Awaitable[str]]
    description: str


TOOLS: dict[str, ToolSpec] = {
    "fetch_logs": ToolSpec(
        schema=FetchLogsInput,
        fn=implementations.fetch_logs,
        description=(
            "Fetch a specific log source for this incident. "
            'Input: {"source": "error_logs" | "db_logs" | "api_traces"}'
        ),
    ),
    "fetch_metrics": ToolSpec(
        schema=FetchMetricsInput,
        fn=implementations.fetch_metrics,
        description="Fetch recorded metrics for this incident. Input: {}",
    ),
    "fetch_code_diff": ToolSpec(
        schema=FetchCodeDiffInput,
        fn=implementations.fetch_code_diff,
        description=(
            "Fetch the recent code diff/deploy associated with this "
            "incident, if any. Input: {}"
        ),
    ),
    "kb_search": ToolSpec(
        schema=KBSearchInput,
        fn=implementations.kb_search,
        description=(
            "Search the knowledge base of known incident patterns and "
            'fixes. Input: {"query": "<search text>"}'
        ),
    ),
}


def render_tools_for_prompt() -> str:
    """Human-readable tool list for the agent's system prompt."""
    lines = []
    for name, spec in TOOLS.items():
        lines.append(f"- {name}: {spec.description}")
    return "\n".join(lines)
