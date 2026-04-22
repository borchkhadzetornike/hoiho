"""Shared test fixtures for slice 2+.

Brings up a Postgres container once per session, runs Alembic migrations, and
truncates data tables between tests. Sets every required ``HOIHO_*`` env var
BEFORE any ``hoiho.*`` module is imported so ``get_settings()`` resolves against
the test container, not the docker-compose default.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Iterator

# On Windows the default asyncio loop policy is ProactorEventLoop, which
# psycopg's async client refuses to run against. Force the Selector policy
# before pytest-asyncio spins up the loop.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Disable Ryuk before testcontainers imports anything that would try to
# start the reaper. On Windows Docker Desktop the reaper's port-exposure step
# can fail (port-mapping unavailable). We lose automatic orphan cleanup on
# crashes — acceptable for local dev; in CI we rely on the CI runner tearing
# down the VM.
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

import pytest  # noqa: E402 — env must be set first
from alembic import command as alembic_command  # noqa: E402
from alembic.config import Config as AlembicConfig  # noqa: E402
from testcontainers.postgres import PostgresContainer  # noqa: E402


def _set_test_env(database_url: str) -> None:
    """Populate every required ``HOIHO_*`` env var if missing. Safe to call
    multiple times — uses ``setdefault`` except for the DB URL which must match
    the running container."""
    os.environ["HOIHO_DATABASE_URL"] = database_url
    os.environ.setdefault("HOIHO_SECRET_KEY", "test-secret-key-not-for-production-use")
    os.environ.setdefault("HOIHO_DB_ENCRYPTION_KEY", "test-db-encryption-key-placeholder-0000")
    os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_EMAIL", "admin@example.test")
    os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_PASSWORD", "test-password-1234567890")
    os.environ.setdefault("HOIHO_ALLOWED_ORIGINS", "http://localhost:3000")
    os.environ.setdefault("HOIHO_COOKIE_SECURE", "false")


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Start Postgres, run Alembic migrations, yield the async SQLA DSN.

    Uses the psycopg driver so the emitted URL is already
    ``postgresql+psycopg://...`` — no string replacement needed.
    """
    with PostgresContainer("postgres:16-alpine", driver="psycopg") as pg:
        async_url = pg.get_connection_url()
        _set_test_env(async_url)
        cfg = AlembicConfig("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", async_url)
        alembic_command.upgrade(cfg, "head")
        yield async_url


@pytest.fixture(scope="session")
async def db_engine(postgres_url: str):
    """Session-scoped AsyncEngine for test-side DB manipulation (seeding
    users, asserting on rows written by the app, truncating between tests)."""
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(postgres_url, echo=False)
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _truncate_between_tests(postgres_url: str, db_engine) -> AsyncIterator[None]:
    """Run before each test: clear data tables so state from earlier tests
    can't leak into this one. Cheap on Postgres for small tables."""
    from sqlalchemy import text

    async with db_engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE TABLE audit_log, sessions, users RESTART IDENTITY CASCADE")
        )
    yield


@pytest.fixture
async def db_session(db_engine):
    """Per-test AsyncSession for test-side reads/writes."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    maker = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with maker() as s:
        yield s


@pytest.fixture
async def client(postgres_url: str):
    """ASGI client wired to the test DB. No lifespan — tests that need seeded
    data use the ``admin_user`` / ``user_must_change`` fixtures instead."""
    from httpx import ASGITransport, AsyncClient

    from hoiho.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as c:
        yield c


@pytest.fixture
async def admin_user(db_session):
    """Persist a superuser (``admin@example.test`` / ``correct-horse-battery-1``)
    with ``must_change_password=False``. Use when the test wants an ordinary
    authenticated session."""
    from uuid import uuid4

    from hoiho.auth.passwords import hash_password
    from hoiho.db.models import Role, User

    user = User(
        id=uuid4(),
        email="admin@example.test",
        password_hash=hash_password("correct-horse-battery-1"),
        role=Role.SUPERUSER.value,
        is_active=True,
        must_change_password=False,
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.fixture
async def user_must_change(db_session):
    """Persist a regular user with ``must_change_password=True``. Email
    ``mustchange@example.test`` / password ``correct-horse-battery-1``."""
    from uuid import uuid4

    from hoiho.auth.passwords import hash_password
    from hoiho.db.models import Role, User

    user = User(
        id=uuid4(),
        email="mustchange@example.test",
        password_hash=hash_password("correct-horse-battery-1"),
        role=Role.USER.value,
        is_active=True,
        must_change_password=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user
