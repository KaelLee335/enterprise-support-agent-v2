"""SQLAlchemy engine and connectivity helpers for the V2.5 data layer.

This module is deliberately opt-in. Importing the existing FastAPI application
does not connect to PostgreSQL or change its SQLite-backed behavior.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from support_agent.config import Settings, get_settings


def create_database_engine(settings: Settings | None = None) -> Engine:
    """Create a PostgreSQL engine from explicit settings or environment config."""
    resolved = settings or get_settings()
    if not resolved.database_url:
        raise ValueError("DATABASE_URL is required to initialize PostgreSQL persistence")
    if not resolved.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
        raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")
    if resolved.database_pool_size < 1 or resolved.database_max_overflow < 0:
        raise ValueError("Database pool size must be positive and overflow non-negative")
    if resolved.database_pool_timeout_seconds <= 0:
        raise ValueError("Database pool timeout must be positive")
    url = resolved.database_url
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(
        url,
        pool_size=resolved.database_pool_size,
        max_overflow=resolved.database_max_overflow,
        pool_timeout=resolved.database_pool_timeout_seconds,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache(maxsize=4)
def _cached_engine(url: str, pool_size: int, max_overflow: int, timeout: float) -> Engine:
    # This factory is only used with a URL that was explicitly supplied locally.
    settings = get_settings()
    from dataclasses import replace

    return create_database_engine(
        replace(
            settings,
            database_url=url,
            database_pool_size=pool_size,
            database_max_overflow=max_overflow,
            database_pool_timeout_seconds=timeout,
        )
    )


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    """Return a process-shared pool for the explicitly configured V2.5 store."""
    resolved = settings or get_settings()
    if not resolved.database_url:
        raise ValueError("DATABASE_URL is required to initialize PostgreSQL persistence")
    engine = _cached_engine(
        resolved.database_url,
        resolved.database_pool_size,
        resolved.database_max_overflow,
        resolved.database_pool_timeout_seconds,
    )
    return sessionmaker(engine, expire_on_commit=False)


def dispose_database_engine(settings: Settings | None = None) -> None:
    resolved = settings or get_settings()
    if resolved.database_url:
        _cached_engine(
            resolved.database_url,
            resolved.database_pool_size,
            resolved.database_max_overflow,
            resolved.database_pool_timeout_seconds,
        ).dispose()


def check_database_connection(engine: Engine) -> str:
    """Run a read-only connectivity check and return the server version."""
    with engine.connect() as connection:
        return str(connection.execute(text("SELECT version()")).scalar_one())
