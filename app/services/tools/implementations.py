"""
Incident Oracle - Tool Implementations

Each tool takes the incident data (already loaded, as a dict — same
shape used throughout app/services/orchestrator.py), a DB session (used
only by kb_search), and its validated input schema. Returns a plain
text observation that gets fed back to the agent.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.rag.retriever import search_knowledge_base
from app.services.tools.schemas import (
    FetchCodeDiffInput,
    FetchLogsInput,
    FetchMetricsInput,
    KBSearchInput,
)


async def fetch_logs(incident: dict, db: AsyncSession, input: FetchLogsInput) -> str:
    value = incident.get(input.source)
    if not value:
        return f"No {input.source} recorded for this incident."
    return f"{input.source}:\n{value}"


async def fetch_metrics(incident: dict, db: AsyncSession, input: FetchMetricsInput) -> str:
    value = incident.get("metrics")
    return value or "No metrics recorded for this incident."


async def fetch_code_diff(incident: dict, db: AsyncSession, input: FetchCodeDiffInput) -> str:
    value = incident.get("code_diff")
    return value or "No recent code diff/deploy recorded for this incident."


async def kb_search(incident: dict, db: AsyncSession, input: KBSearchInput) -> str:
    results = await search_knowledge_base(db, input.query, top_k=3)
    if not results:
        return "No matching knowledge base entries found."
    lines = []
    for r in results:
        lines.append(f"[{r.title}] (similarity: {r.score:.2f})\n{r.content}")
    return "\n\n".join(lines)
