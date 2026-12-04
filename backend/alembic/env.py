"""Async Alembic environment for Fisherman App.

Wires Alembic to the async SQLAlchemy engine used by the application:
* Loads ``DATABASE_URL`` from ``app.core.config.get_settings()``.
* Imports ``Base`` and core ORM models (``users``, ``whatsapp``), while guarding
  optional vertical-slice models behind ``ImportError`` suppression.
* Excludes PostGIS internal tables from autogenerate diffs.
* Provides offline and online async migration runners.
"""

import asyncio
from logging.config import fileConfig
from typing import Any

import geoalchemy2  # noqa: F401
import pgvector.sqlalchemy  # noqa: F401
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.advisory.models  # noqa: F401
import app.alerts.models  # noqa: F401
import app.safety.models  # noqa: F401
import app.satellite.models  # noqa: F401
import app.users.models  # noqa: F401
import app.voice_rag.models  # noqa: F401
import app.whatsapp.models  # noqa: F401
from alembic import context
from app.core.config import get_settings
from app.core.database import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()

POSTGIS_SYSTEM_TABLES = {
    "spatial_ref_sys",
    "geometry_columns",
    "geography_columns",
    "raster_columns",
    "raster_overviews",
}


def include_object(
    object: Any,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: Any,
) -> bool:
    """Exclude PostGIS internal tables from autogenerate comparisons."""
    return not (type_ == "table" and name in POSTGIS_SYSTEM_TABLES)


def _database_url() -> str:
    """Return an asyncpg-compatible PostgreSQL URL."""
    url = settings.DATABASE_URL
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    return url


def run_migrations_offline() -> None:
    """Run migrations in ``--sql`` offline mode."""
    context.configure(
        url=_database_url(),
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Configure Alembic context on a synchronous connection bridge."""
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_object=include_object,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database using an async engine."""
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = _database_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async def run() -> None:
        try:
            async with connectable.connect() as connection:
                await connection.run_sync(do_run_migrations)
        finally:
            await connectable.dispose()

    asyncio.run(run())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
