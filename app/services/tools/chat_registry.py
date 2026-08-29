"""
Incident Oracle - Chat Tool Registry

Same pattern as app/services/tools/registry.py, but for tools the chat
agent uses. Kept separate because these tools operate on (db, input) —
no single "current incident" context, since the chatbot can be asked
about anything across the whole system.
"""

from dataclasses import dataclass
from typing import Awaitable, Callable, Type

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.tools import chat_implementations
from app.services.tools.schemas import (
    GetIncidentDetailsInput,
    GetIncidentStatsInput,
    KBSearchInput,
    SearchIncidentsInput,
)


@dataclass
class ChatToolSpec:
    schema: Type[BaseModel]
    fn: Callable[[AsyncSession, BaseModel], Awaitable[str]]
    description: str


CHAT_TOOLS: dict[str, ChatToolSpec] = {
    "search_incidents": ChatToolSpec(
        schema=SearchIncidentsInput,
        fn=chat_implementations.search_incidents,
        description=(
            "Search past incidents by keyword (matches title or service) and/or "
            'severity. Input: {"query": "<keyword or empty>", "severity": '
            '"critical"|"warning"|"info"|"any", "limit": <int>}'
        ),
    ),
    "get_incident_details": ChatToolSpec(
        schema=GetIncidentDetailsInput,
        fn=chat_implementations.get_incident_details,
        description=(
            "Get full details and the latest analysis for one specific incident "
            'by its exact ID. Input: {"incident_id": "<id>"}'
        ),
    ),
    "get_incident_stats": ChatToolSpec(
        schema=GetIncidentStatsInput,
        fn=chat_implementations.get_incident_stats,
        description=(
            "Get aggregate statistics: total incident count, breakdown by "
            "severity, top services by incident count, average analysis "
            "confidence. Input: {}"
        ),
    ),
    "kb_search": ChatToolSpec(
        schema=KBSearchInput,
        fn=chat_implementations.kb_search,
        description=(
            "Search the knowledge base of known incident patterns and general "
            'SRE fixes. Input: {"query": "<search text>"}'
        ),
    ),
}


def render_chat_tools_for_prompt() -> str:
    lines = []
    for name, spec in CHAT_TOOLS.items():
        lines.append(f"- {name}: {spec.description}")
    return "\n".join(lines)
