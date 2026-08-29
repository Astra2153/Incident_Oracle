"""
Incident Oracle - Incidents Router

REST endpoints:
    POST /api/incidents              - submit a new incident
    GET  /api/incidents              - list incidents (optionally filtered)
    GET  /api/incidents/{id}         - get one incident + its analyses
    POST /api/incidents/{id}/analyze - run the Oracle pipeline on it
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.logging_config import get_logger
from app.models.incident import Analysis, Incident, IncidentStatus
from app.schemas.analysis import (
    AnalysisResponse,
    IncidentCreate,
    IncidentResponse,
    IncidentWithAnalyses,
)
from app.services.agent.agent_orchestrator import run_agent_analysis
from app.services.orchestrator import OrchestrationError, analyze_incident

logger = get_logger(__name__)

router = APIRouter()


@router.post("", response_model=IncidentResponse, status_code=201)
async def create_incident(payload: IncidentCreate, db: AsyncSession = Depends(get_db)):
    """Submit a new incident for later or immediate analysis."""
    incident = Incident(
        title=payload.title,
        service=payload.service,
        severity=payload.severity,
        external_id=payload.external_id,
        source=payload.source,
        error_logs=payload.error_logs,
        metrics=payload.metrics,
        code_diff=payload.code_diff,
        api_traces=payload.api_traces,
        db_logs=payload.db_logs,
        status=IncidentStatus.PENDING,
    )
    db.add(incident)
    await db.commit()
    await db.refresh(incident)
    logger.info("incident_created", incident_id=incident.id, service=incident.service)
    return incident


@router.get("", response_model=list[IncidentResponse])
async def list_incidents(
    service: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List incidents, optionally filtered by service/severity/status."""
    stmt = select(Incident).order_by(Incident.created_at.desc()).limit(limit)
    if service:
        stmt = stmt.where(Incident.service == service)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status:
        stmt = stmt.where(Incident.status == status)

    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{incident_id}", response_model=IncidentWithAnalyses)
async def get_incident(incident_id: str, db: AsyncSession = Depends(get_db)):
    """Get a single incident along with all its past analyses."""
    stmt = (
        select(Incident)
        .options(selectinload(Incident.analyses))
        .where(Incident.id == incident_id)
    )
    result = await db.execute(stmt)
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.post("/{incident_id}/analyze", response_model=AnalysisResponse)
async def analyze(
    incident_id: str,
    use_agent: bool = Query(
        True,
        description=(
            "If true (default), runs the agentic investigation pipeline "
            "(RAG + tool calling, multi-step). If false, runs the "
            "original single-shot Step 2 analysis for comparison."
        ),
    ),
    db: AsyncSession = Depends(get_db),
):
    """
    Run the Oracle pipeline on an existing incident.

    Default (use_agent=true): the agent investigates using fetch_logs,
    fetch_metrics, fetch_code_diff, and kb_search (RAG over the
    knowledge base) before concluding — a genuine multi-step
    investigation, not a single prompt.

    use_agent=false: the original Step 2 single-shot analysis, kept
    available for comparison/fallback.
    """
    incident = await db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    incident.status = IncidentStatus.ANALYZING
    await db.commit()

    incident_data = {
        "title": incident.title,
        "service": incident.service,
        "severity": incident.severity.value,
        "started_at": incident.started_at.isoformat() if incident.started_at else None,
        "error_logs": incident.error_logs,
        "metrics": incident.metrics,
        "code_diff": incident.code_diff,
        "api_traces": incident.api_traces,
        "db_logs": incident.db_logs,
    }

    try:
        if use_agent:
            output = await run_agent_analysis(incident_data, db)
        else:
            output = await analyze_incident(incident_data)
    except OrchestrationError as exc:
        incident.status = IncidentStatus.FAILED
        await db.commit()
        logger.error("analysis_failed", incident_id=incident_id, error=str(exc))
        raise HTTPException(status_code=502, detail=f"Analysis failed: {exc}") from exc

    analysis = Analysis(
        incident_id=incident.id,
        root_cause=output.get("root_cause"),
        confidence_score=output.get("confidence_score"),
        confidence_reasoning=output.get("confidence_reasoning"),
        evidence=output.get("evidence"),
        missing_info=output.get("missing_info"),
        recommended_actions=output.get("recommended_actions"),
        prevention_tips=output.get("prevention_tips"),
        model_used=output.get("model_used"),
        routing_tier=output.get("routing_tier"),
        complexity_score=output.get("complexity_score"),
        tool_calls_made=output.get("tool_calls_made"),
        iterations=output.get("iterations"),
        analysis_time_seconds=output.get("analysis_time_seconds"),
        estimated_cost_usd=output.get("estimated_cost_usd"),
    )
    db.add(analysis)

    incident.status = IncidentStatus.ANALYZED
    await db.commit()
    await db.refresh(analysis)

    logger.info(
        "analysis_complete",
        incident_id=incident_id,
        tier=output.get("routing_tier"),
        confidence=output.get("confidence_score"),
        tool_calls=len(output.get("tool_calls_made") or []),
        from_cache=output.get("from_cache", False),
    )

    return analysis
