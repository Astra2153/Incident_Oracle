"""
Incident Oracle - Tool Input Schemas

Each tool the agent can call has a Pydantic schema describing its
inputs. The agent (LLM) must produce JSON matching one of these when it
decides to call a tool; we validate it before executing anything.
"""

from typing import Literal

from pydantic import BaseModel, Field


class FetchLogsInput(BaseModel):
    source: Literal["error_logs", "db_logs", "api_traces"] = Field(
        default="error_logs",
        description="Which log source to fetch for this incident.",
    )


class FetchMetricsInput(BaseModel):
    pass


class FetchCodeDiffInput(BaseModel):
    pass


class KBSearchInput(BaseModel):
    query: str = Field(..., description="Search query describing the symptom or pattern to look up.")


# ---------- Chat-specific tools (operate over the whole DB, not one incident) ----------


class SearchIncidentsInput(BaseModel):
    query: str = Field(
        default="",
        description="Keyword to match against incident title or service name. Empty matches all.",
    )
    severity: Literal["critical", "warning", "info", "any"] = Field(
        default="any", description="Filter by severity, or 'any' for no filter."
    )
    limit: int = Field(default=5, ge=1, le=20)


class GetIncidentDetailsInput(BaseModel):
    incident_id: str = Field(..., description="The exact incident ID to fetch full details for.")


class GetIncidentStatsInput(BaseModel):
    pass
