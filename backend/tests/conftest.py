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


# Fernet key for the test run only. Regenerated each session — the key is
# irrelevant to test outcomes (what we verify is "encrypt+decrypt round-trip
# works and no plaintext leaks"), so a fresh random key every run is fine.
from cryptography.fernet import Fernet as _Fernet  # noqa: E402

_TEST_FERNET_KEY = _Fernet.generate_key().decode("ascii")


# Populate required HOIHO_* env vars at conftest *import time*, EXCEPT
# ``HOIHO_DATABASE_URL`` — that one is set by ``postgres_url`` when the
# testcontainer comes up. Keeping it unset at import time is intentional:
# it means any test module that accidentally triggers
# ``hoiho.db.engine`` load at collection time fails fast with a clear
# error, rather than silently binding the engine to a placeholder URL
# that nothing can connect to.
os.environ.setdefault("HOIHO_SECRET_KEY", "test-secret-key-not-for-production-use")
os.environ.setdefault("HOIHO_DB_ENCRYPTION_KEY", _TEST_FERNET_KEY)
os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_EMAIL", "admin@example.test")
os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_PASSWORD", "test-password-1234567890")
os.environ.setdefault("HOIHO_ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("HOIHO_COOKIE_SECURE", "false")


def _set_test_env(database_url: str) -> None:
    """Overwrite HOIHO_DATABASE_URL to match the running container and clear
    the ``get_settings`` cache so the new URL is picked up."""
    os.environ["HOIHO_DATABASE_URL"] = database_url
    # Invalidate cached Settings so subsequent ``get_settings()`` calls use
    # the real DSN rather than the placeholder set above.
    from hoiho.config import get_settings

    get_settings.cache_clear()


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
        # cluster_probe_history + cluster_status_snapshots (Alembic 0004 /
        # 0005) are CASCADE'd via the clusters FK, but listing them
        # explicitly makes the order of operations obvious and survives
        # a future FK change.
        await conn.execute(
            text(
                "TRUNCATE TABLE "
                "cluster_probe_history, cluster_status_snapshots, "
                "clusters, audit_log, sessions, users "
                "RESTART IDENTITY CASCADE"
            )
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
