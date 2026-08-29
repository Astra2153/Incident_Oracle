"""
Incident Oracle - Database Setup

Async SQLAlchemy engine + session management for PostgreSQL.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Base class for all ORM models."""

    pass


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def init_db() -> None:
    """
    Create all tables on startup.

    NOTE: For production use Alembic migrations instead of create_all.
    This is fine for MVP/local development.
    """
    try:
        # Import models here so they're registered on Base.metadata
        from app.models import chat, incident, knowledge  # noqa: F401

        async with engine.begin() as conn:
            # pgvector's extension must exist before create_all() can
            # build a table with a Vector column. Only relevant on
            # Postgres — SQLite (used in tests) uses a plain JSON column
            # instead via .with_variant(), so this is skipped there.
            if conn.dialect.name == "postgresql":
                from sqlalchemy import text

                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

            await conn.run_sync(Base.metadata.create_all)
        logger.info("database_initialized")
    except Exception as exc:
        logger.error("database_init_failed", error=str(exc))
        raise


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
