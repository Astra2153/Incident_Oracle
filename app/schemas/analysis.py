"""
Incident Oracle - API Schemas

Pydantic models for request/response validation. These are deliberately
separate from the SQLAlchemy ORM models in app/models/ — the API shape
and the DB shape are allowed to drift independently.
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------- Incident ----------

class IncidentCreate(BaseModel):
    title: str = Field(..., max_length=255)
    service: str = Field(..., max_length=100)
    severity: Literal["critical", "warning", "info"] = "warning"
    external_id: Optional[str] = None
    source: Optional[str] = None

    error_logs: Optional[str] = None
    metrics: Optional[str] = None
    code_diff: Optional[str] = None
    api_traces: Optional[str] = None
    db_logs: Optional[str] = None


class IncidentResponse(BaseModel):
    id: str
    external_id: Optional[str]
    title: str
    service: str
    severity: str
    status: str
    source: Optional[str]
    started_at: datetime
    resolved_at: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------- Analysis ----------

class RecommendedAction(BaseModel):
    action: str
    service: str
    risk: Literal["low", "medium", "high"]


class AnalysisResult(BaseModel):
    """The structured output of the 6-step analysis - what the LLM produces."""

    root_cause: str
    confidence_score: int = Field(..., ge=0, le=100)
    confidence_reasoning: str
    evidence: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    recommended_actions: list[RecommendedAction] = Field(default_factory=list)
    prevention_tips: list[str] = Field(default_factory=list)


class AnalysisResponse(BaseModel):
    id: str
    incident_id: str
    root_cause: Optional[str]
    confidence_score: Optional[int]
    confidence_reasoning: Optional[str]
    evidence: Optional[list[str]]
    missing_info: Optional[list[str]]
    recommended_actions: Optional[list[dict]]
    prevention_tips: Optional[list[str]]
    model_used: Optional[str]
    routing_tier: Optional[str]
    complexity_score: Optional[int]
    tool_calls_made: Optional[list[dict]]
    iterations: Optional[int]
    analysis_time_seconds: Optional[float]
    estimated_cost_usd: Optional[float]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IncidentWithAnalyses(IncidentResponse):
    analyses: list[AnalysisResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
