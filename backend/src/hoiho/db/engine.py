"""Async SQLAlchemy engine and sessionmaker.

DSN prefix is ``postgresql+psycopg://`` — the same for sync and async; the engine
factory picks the mode (see ADR-0001).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from hoiho.config import get_settings

_settings = get_settings()

engine: AsyncEngine = create_async_engine(
    _settings.database_url,
    echo=False,
    pool_pre_ping=True,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession,
)

__all__ = ["engine", "AsyncSessionLocal"]
