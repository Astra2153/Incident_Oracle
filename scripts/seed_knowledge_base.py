"""
Incident Oracle - Knowledge Base Seed Script

Loads the built-in incident-pattern corpus (app/services/embeddings/corpus.py)
into the knowledge_base table with embeddings, so the kb_search tool has
something to retrieve from.

Usage (with the stack running via `docker compose up`):
    docker compose exec api python scripts/seed_knowledge_base.py

Safe to re-run: it clears existing knowledge_base rows first, so running
it twice just re-seeds the same ~39 entries rather than duplicating them.
"""

import asyncio
import sys
from pathlib import Path

# Make sure the project root (parent of scripts/) is importable regardless
# of how this script is invoked — running `python scripts/seed_x.py`
# directly (as opposed to `python -m`) does NOT put the project root on
# sys.path by default, which breaks the `from app...` imports below.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select

from app.core.database import AsyncSessionLocal, engine, Base
from app.models.knowledge import KnowledgeBase
from app.services.embeddings.corpus import KNOWLEDGE_BASE_CORPUS
from app.services.embeddings.factory import get_embedding_provider


async def seed() -> None:
    # Make sure the table exists (in case this runs before the app has).
    async with engine.begin() as conn:
        from sqlalchemy import text

        if conn.dialect.name == "postgresql":
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

    provider = get_embedding_provider()
    texts = [f"{e['title']}. {e['content']}" for e in KNOWLEDGE_BASE_CORPUS]
    vectors = provider.embed_batch(texts)

    async with AsyncSessionLocal() as session:
        existing = await session.execute(select(KnowledgeBase.id))
        existing_count = len(existing.scalars().all())
        if existing_count:
            print(f"Clearing {existing_count} existing knowledge base entries...")
            await session.execute(delete(KnowledgeBase))
            await session.commit()

        for entry, vector in zip(KNOWLEDGE_BASE_CORPUS, vectors):
            session.add(
                KnowledgeBase(
                    title=entry["title"],
                    content=entry["content"],
                    embedding=vector,
                )
            )
        await session.commit()

    print(f"Seeded {len(KNOWLEDGE_BASE_CORPUS)} knowledge base entries.")
    print("The kb_search tool can now retrieve relevant incident patterns.")


if __name__ == "__main__":
    asyncio.run(seed())
