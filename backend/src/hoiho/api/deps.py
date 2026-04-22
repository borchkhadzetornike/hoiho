"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.db.engine import AsyncSessionLocal


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield a transactional async session.

    Commits on clean exit; rolls back and re-raises on exception. Per
    ``skills/python-backend`` § "Database (SQLAlchemy 2.0 async + psycopg 3)".
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
