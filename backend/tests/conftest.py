"""Shared test fixtures.

Slice 0: just the ASGI client against the FastAPI app. Postgres testcontainer
fixture arrives in slice 2 along with the first ORM models.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest

# Populate required settings BEFORE importing the app so BaseSettings validates.
os.environ.setdefault(
    "HOIHO_DATABASE_URL",
    "postgresql+psycopg://hoiho:hoiho@localhost:5432/hoiho",
)
os.environ.setdefault("HOIHO_SECRET_KEY", "test-secret-key-not-for-production-use")
os.environ.setdefault("HOIHO_DB_ENCRYPTION_KEY", "test-db-encryption-key-placeholder-0000")
os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_EMAIL", "admin@example.test")
os.environ.setdefault("HOIHO_INITIAL_SUPERUSER_PASSWORD", "test-password-1234")
os.environ.setdefault("HOIHO_ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("HOIHO_COOKIE_SECURE", "false")

from httpx import ASGITransport, AsyncClient  # noqa: E402 — env must be set first


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Yield an httpx.AsyncClient wired to the FastAPI app via ASGITransport."""
    # Imported lazily so the env vars above are in place before Settings is built.
    from hoiho.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
