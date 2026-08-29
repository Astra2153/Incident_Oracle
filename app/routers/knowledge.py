"""
Incident Oracle - Knowledge Base Router

A small standalone endpoint to search the RAG knowledge base directly —
useful for demoing/debugging retrieval quality independent of the full
agent pipeline.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.rag.retriever import search_knowledge_base

router = APIRouter()


@router.get("/search")
async def search(
    query: str = Query(..., description="Search text describing an incident symptom or pattern."),
    top_k: int = Query(3, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
):
    """Search the knowledge base by semantic similarity."""
    results = await search_knowledge_base(db, query, top_k=top_k)
    return {
        "query": query,
        "results": [
            {"title": r.title, "content": r.content, "similarity_score": round(r.score, 4)}
            for r in results
        ],
    }
