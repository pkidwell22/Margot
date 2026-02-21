"""Database connection and session management for Margot."""
import logging
from typing import AsyncGenerator, Optional
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    create_async_engine,
    async_sessionmaker
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings

logger = logging.getLogger(__name__)

# SQLAlchemy Base for models
Base = declarative_base()

# Global engine and session maker
_engine: Optional[AsyncEngine] = None
_async_session_maker: Optional[async_sessionmaker[AsyncSession]] = None


def get_database_url() -> str:
    """
    Construct database URL from settings.

    For asyncpg (async PostgreSQL driver), use postgresql+asyncpg://
    """
    return (
        f"postgresql+asyncpg://{settings.postgres_user}:{settings.postgres_password}"
        f"@{settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}"
    )


def get_engine() -> AsyncEngine:
    """Get or create the global database engine."""
    global _engine

    if _engine is None:
        database_url = get_database_url()

        # Create async engine
        _engine = create_async_engine(
            database_url,
            echo=settings.debug,  # Log SQL queries in debug mode
            pool_pre_ping=True,  # Verify connections before using
            pool_size=20,  # Connection pool size
            max_overflow=10,  # Max overflow connections
            pool_recycle=3600,  # Recycle connections after 1 hour
        )

        logger.info(f"Database engine created: {settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}")

    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """Get or create the global session maker."""
    global _async_session_maker

    if _async_session_maker is None:
        engine = get_engine()
        _async_session_maker = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )
        logger.info("Database session maker created")

    return _async_session_maker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for FastAPI routes to get database sessions.

    Usage:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            ...
    """
    session_maker = get_session_maker()
    async with session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for getting database sessions in services.

    Usage:
        async with get_db_session() as db:
            result = await db.execute(query)
    """
    session_maker = get_session_maker()
    async with session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """
    Initialize database - create all tables.

    Note: In production, use Alembic migrations instead.
    """
    engine = get_engine()
    async with engine.begin() as conn:
        # Import all models to ensure they're registered
        from app.models import memory  # noqa: F401
        from app.models import task_trace  # noqa: F401
        from app.models import failure_diagnosis  # noqa: F401
        from app.models import learning_audit_log  # noqa: F401

        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created")


async def close_db():
    """Close database connections on shutdown."""
    global _engine, _async_session_maker

    if _engine:
        await _engine.dispose()
        logger.info("Database engine closed")
        _engine = None
        _async_session_maker = None
