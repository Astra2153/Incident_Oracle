"""
Incident Oracle - Chat Router

    POST /api/chat                    - send a message (creates a conversation if needed)
    GET  /api/chat                    - list conversations
    GET  /api/chat/{conversation_id}  - get a conversation's full message history
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.logging_config import get_logger
from app.models.chat import Conversation, Message
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationWithMessages,
)
from app.services.agent.chat_orchestrator import run_chat_agent
from app.services.orchestrator import OrchestrationError

logger = get_logger(__name__)

router = APIRouter()


@router.post("", response_model=ChatResponse)
async def chat(payload: ChatRequest, db: AsyncSession = Depends(get_db)):
    if payload.conversation_id:
        conversation = await db.get(Conversation, payload.conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = Conversation(title=payload.message[:80])
        db.add(conversation)
        await db.flush()

    history_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at)
    )
    history = [{"role": m.role, "content": m.content} for m in history_result.scalars().all()]

    user_message = Message(conversation_id=conversation.id, role="user", content=payload.message)
    db.add(user_message)
    await db.commit()

    try:
        output = await run_chat_agent(payload.message, history, db)
    except OrchestrationError as exc:
        logger.error("chat_failed", conversation_id=conversation.id, error=str(exc))
        raise HTTPException(status_code=502, detail=f"Chat failed: {exc}") from exc

    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=output["reply"],
        tool_calls_made=output["tool_calls_made"],
        model_used=output["model_used"],
    )
    db.add(assistant_message)
    await db.commit()

    logger.info(
        "chat_turn_saved",
        conversation_id=conversation.id,
        tool_calls=len(output["tool_calls_made"]),
    )

    return ChatResponse(
        conversation_id=conversation.id,
        reply=output["reply"],
        tool_calls_made=output["tool_calls_made"],
        iterations=output["iterations"],
        model_used=output["model_used"],
        analysis_time_seconds=output["analysis_time_seconds"],
        estimated_cost_usd=output["estimated_cost_usd"],
    )


@router.get("", response_model=list[ConversationResponse])
async def list_conversations(
    limit: int = Query(50, le=200), db: AsyncSession = Depends(get_db)
):
    stmt = select(Conversation).order_by(Conversation.updated_at.desc()).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{conversation_id}", response_model=ConversationWithMessages)
async def get_conversation(conversation_id: str, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    result = await db.execute(stmt)
    conversation = result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation
