"""
Incident Oracle - Chat API Schemas
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = Field(
        default=None,
        description="Existing conversation to continue, or omit to start a new one.",
    )
    message: str = Field(..., min_length=1)


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    tool_calls_made: Optional[list[dict]]
    model_used: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    tool_calls_made: list[dict]
    iterations: int
    model_used: Optional[str]
    analysis_time_seconds: float
    estimated_cost_usd: float


class ConversationResponse(BaseModel):
    id: str
    title: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationWithMessages(ConversationResponse):
    messages: list[MessageResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
