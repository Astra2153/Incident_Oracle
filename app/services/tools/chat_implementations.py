"""
Incident Oracle - Chat Tool Implementations

Unlike the Step 3 investigation tools (which operate on one incident's
already-loaded data), these operate over the whole database — the
chatbot can be asked about any incident, aggregate statistics, or
general SRE knowledge.
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.incident import Analysis, Incident
from app.services.rag.retriever import search_knowledge_base
from app.services.tools.schemas import (
    GetIncidentDetailsInput,
    GetIncidentStatsInput,
    KBSearchInput,
    SearchIncidentsInput,
)


async def search_incidents(db: AsyncSession, input: SearchIncidentsInput) -> str:
    stmt = select(Incident).options(selectinload(Incident.analyses)).order_by(
        Incident.created_at.desc()
    ).limit(input.limit)

    if input.query:
        like = f"%{input.query}%"
        stmt = stmt.where((Incident.title.ilike(like)) | (Incident.service.ilike(like)))
    if input.severity != "any":
        stmt = stmt.where(Incident.severity == input.severity)

    result = await db.execute(stmt)
    incidents = result.scalars().all()

    if not incidents:
        return "No incidents found matching that criteria."

    lines = []
    for inc in incidents:
        latest = max(inc.analyses, key=lambda a: a.created_at) if inc.analyses else None
        summary = (
            f"[{inc.id}] {inc.title} (service: {inc.service}, "
            f"severity: {inc.severity.value}, status: {inc.status.value})"
        )
        if latest:
            summary += f"\n  Root cause: {latest.root_cause} (confidence: {latest.confidence_score}%)"
        else:
            summary += "\n  Not yet analyzed."
        lines.append(summary)

    return "\n\n".join(lines)


async def get_incident_details(db: AsyncSession, input: GetIncidentDetailsInput) -> str:
    stmt = select(Incident).options(selectinload(Incident.analyses)).where(
        Incident.id == input.incident_id
    )
    result = await db.execute(stmt)
    incident = result.scalar_one_or_none()

    if incident is None:
        return f"No incident found with id '{input.incident_id}'."

    lines = [
        f"Title: {incident.title}",
        f"Service: {incident.service}",
        f"Severity: {incident.severity.value}",
        f"Status: {incident.status.value}",
        f"Started: {incident.started_at}",
    ]
    if incident.analyses:
        latest = max(incident.analyses, key=lambda a: a.created_at)
        lines.append(f"\nLatest analysis:")
        lines.append(f"Root cause: {latest.root_cause}")
        lines.append(f"Confidence: {latest.confidence_score}%")
        if latest.recommended_actions:
            actions = "; ".join(a.get("action", "") for a in latest.recommended_actions)
            lines.append(f"Recommended actions: {actions}")
    else:
        lines.append("\nNot yet analyzed.")

    return "\n".join(lines)


async def get_incident_stats(db: AsyncSession, input: GetIncidentStatsInput) -> str:
    total_result = await db.execute(select(func.count()).select_from(Incident))
    total = total_result.scalar_one()

    by_severity_result = await db.execute(
        select(Incident.severity, func.count()).group_by(Incident.severity)
    )
    by_severity = {row[0].value: row[1] for row in by_severity_result.all()}

    by_service_result = await db.execute(
        select(Incident.service, func.count())
        .group_by(Incident.service)
        .order_by(func.count().desc())
        .limit(5)
    )
    by_service = by_service_result.all()

    avg_confidence_result = await db.execute(select(func.avg(Analysis.confidence_score)))
    avg_confidence = avg_confidence_result.scalar_one()

    lines = [f"Total incidents: {total}"]
    if by_severity:
        lines.append("By severity: " + ", ".join(f"{k}={v}" for k, v in by_severity.items()))
    if by_service:
        lines.append(
            "Top services by incident count: "
            + ", ".join(f"{svc}={count}" for svc, count in by_service)
        )
    if avg_confidence is not None:
        lines.append(f"Average analysis confidence: {avg_confidence:.1f}%")

    return "\n".join(lines)


async def kb_search(db: AsyncSession, input: KBSearchInput) -> str:
    results = await search_knowledge_base(db, input.query, top_k=3)
    if not results:
        return "No matching knowledge base entries found."
    return "\n\n".join(f"[{r.title}] (similarity: {r.score:.2f})\n{r.content}" for r in results)
