"""
Incident Oracle - Database Models

SQLAlchemy ORM models for incidents and their AI analyses.
"""

import enum
import uuid
from datetime import datetime, timezone


def _utcnow() -> datetime:
    """
    Naive UTC datetime, matching the TIMESTAMP WITHOUT TIME ZONE columns
    below. Using datetime.now(timezone.utc) directly here would produce a
    timezone-aware value, which asyncpg refuses to insert into a naive
    timestamp column ("can't subtract offset-naive and offset-aware
    datetimes"). We still avoid the deprecated datetime.utcnow() call by
    building the aware value first and stripping the tzinfo.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class SeverityLevel(str, enum.Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class IncidentStatus(str, enum.Enum):
    PENDING = "pending"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    RESOLVED = "resolved"
    FAILED = "failed"


def _uuid() -> str:
    return str(uuid.uuid4())


class Incident(Base):
    """A production incident submitted for analysis."""

    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    external_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    service: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[SeverityLevel] = mapped_column(
        Enum(SeverityLevel), default=SeverityLevel.WARNING, index=True
    )
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(IncidentStatus), default=IncidentStatus.PENDING, index=True
    )

    # Raw incident inputs
    error_logs: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics: Mapped[str | None] = mapped_column(Text, nullable=True)
    code_diff: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_traces: Mapped[str | None] = mapped_column(Text, nullable=True)
    db_logs: Mapped[str | None] = mapped_column(Text, nullable=True)

    source: Mapped[str | None] = mapped_column(String(50), nullable=True)  # datadog, pagerduty, manual...

    started_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow
    )

    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )


class Analysis(Base):
    """AI-generated analysis of an incident (the actual Oracle output)."""

    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    incident_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("incidents.id"), nullable=False, index=True
    )

    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)

    evidence: Mapped[list | None] = mapped_column(JSON, nullable=True)
    missing_info: Mapped[list | None] = mapped_column(JSON, nullable=True)
    recommended_actions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    prevention_tips: Mapped[list | None] = mapped_column(JSON, nullable=True)

    # Free-form so it can hold "mock-fast"/"mock-deep" today and real
    # Claude model ids (e.g. "claude-sonnet-4-5-20250929") once live.
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    routing_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "fast" | "deep"
    complexity_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tool_calls_made: Mapped[list | None] = mapped_column(JSON, nullable=True)
    iterations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    analysis_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    incident: Mapped["Incident"] = relationship(back_populates="analyses")
