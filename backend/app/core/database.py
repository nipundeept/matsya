# FILE:                  backend/app/core/database.py
# PURPOSE:               Async SQLAlchemy 2.0 engine, `async_sessionmaker`, declarative `Base` with UUID/TIMESTAMPTZ conventions, and FastAPI `get_db` dependency.
# FEATURES:              PostgreSQL + PostGIS + pgvector async persistence
# TECH:                  SQLAlchemy 2.0 (`create_async_engine`, `async_sessionmaker`, `AsyncAttrs`, `DeclarativeBase`), `asyncpg`, `geoalchemy2`, `pgvector`.
# CONTENTS TO IMPLEMENT:
#   - `NAMING_CONVENTION: dict[str, str]` for deterministic constraint/index names across Alembic migrations
#   - `class Base(AsyncAttrs, DeclarativeBase)` with `metadata = MetaData(naming_convention=NAMING_CONVENTION)`
#   - `engine: AsyncEngine` created from `settings.DATABASE_URL`
#   - `async_session_factory: async_sessionmaker[AsyncSession]` (`expire_on_commit=False`)
#   - `async def get_db() -> AsyncGenerator[AsyncSession, None]`
#   - `async def check_db_health() -> bool` (executes `SELECT 1`)
# INPUTS:                `Settings.DATABASE_URL` (`postgresql+asyncpg://...`).
# OUTPUTS:               Scoped async database sessions for FastAPI routes and background jobs.
# CONNECTS TO:           app/core/config.py, alembic/env.py, all domain `models.py` and `service.py` files.
# DATA NOTES:            All primary keys are UUID and all datetime columns use `DateTime(timezone=True)` (`TIMESTAMPTZ`).
# GOTCHAS:               `expire_on_commit=False` is critical in async SQLAlchemy to prevent implicit sync lazy-loading errors; background jobs must open independent sessions via `async_session_factory()`, never reusing request sessions.
# TODO:                  1) Configure `NAMING_CONVENTION` and `Base` 2) Create async engine & session factory 3) Implement `get_db` and `check_db_health`.
from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime

from sqlalchemy import DateTime, MetaData, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

logger = logging.getLogger(__name__)

__all__ = [
    "NAMING_CONVENTION",
    "Base",
    "engine",
    "async_session_factory",
    "get_db",
    "check_db_health",
    "dispose_engine",
]

# Deterministic constraint/index names so Alembic autogenerate and migrations stay stable.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(AsyncAttrs, DeclarativeBase):
    """Declarative base: UUID primary keys and TIMESTAMPTZ datetimes by default."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        uuid.UUID: PG_UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
    }


settings = get_settings()

engine: AsyncEngine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    hide_parameters=True,  # keep phone numbers and locations out of error logs
    pool_pre_ping=True,
)

async_session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a request-scoped session; rolls back on error."""
    async with async_session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_db_health() -> bool:
    """Return True if the database answers `SELECT 1`, else False."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database health check failed (%s)", type(exc).__name__)
        return False


async def dispose_engine() -> None:
    """Close the connection pool (call from the FastAPI lifespan shutdown)."""
    await engine.dispose()