"""FastAPI application entrypoint.

Slice 2: adds auth + me routers, initial-superuser seeding, and keeps the
``/healthz`` + ``/readyz`` probes. Readyz still pokes Postgres.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from hoiho.api import auth as auth_api
from hoiho.api import clusters as clusters_api
from hoiho.api import fleet as fleet_api
from hoiho.api import me as me_api
from hoiho.api import node_detail as node_detail_api
from hoiho.api import queries as queries_api
from hoiho.api import schema as schema_api
from hoiho.auth.passwords import hash_password
from hoiho.config import Settings, get_settings
from hoiho.crypto import init_cipher
from hoiho.db.engine import AsyncSessionLocal, engine
from hoiho.db.models import Role, User

settings = get_settings()

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("hoiho")


async def _seed_initial_superuser(s: Settings) -> None:
    """Ensure at least one superuser exists at startup.

    - If any superuser exists: no-op.
    - Else: create one from ``HOIHO_INITIAL_SUPERUSER_{EMAIL,PASSWORD}`` with
      ``must_change_password=true``. Those env vars are required by
      ``Settings`` (Pydantic raises at construction if missing); if we reach
      this code they are populated.
    """
    async with AsyncSessionLocal() as session:
        existing = (
            await session.execute(select(User).where(User.role == Role.SUPERUSER.value).limit(1))
        ).scalar_one_or_none()
        if existing is not None:
            log.info("initial_superuser_seed_skipped existing_id=%s", existing.id)
            return

        session.add(
            User(
                id=uuid4(),
                email=s.initial_superuser_email.lower(),
                password_hash=hash_password(s.initial_superuser_password),
                role=Role.SUPERUSER.value,
                is_active=True,
                must_change_password=True,
            )
        )
        await session.commit()
        log.info("initial_superuser_seeded email=%s", s.initial_superuser_email)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup: validate the Fernet key, seed the initial superuser.

    ``init_cipher()`` runs first and loudly: if ``HOIHO_DB_ENCRYPTION_KEY``
    is missing or malformed we refuse to come up, instead of booting "healthy"
    and 500-ing on the first cluster-CRUD request. See ``hoiho.crypto``.
    """
    log.info("hoiho starting up")
    init_cipher()
    await _seed_initial_superuser(settings)
    try:
        yield
    finally:
        log.info("hoiho shutting down; disposing engine")
        await engine.dispose()


app = FastAPI(title="hoiho", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_api.router)
app.include_router(me_api.router)
app.include_router(clusters_api.router)
app.include_router(queries_api.router)
app.include_router(queries_api.history_router)
app.include_router(schema_api.router)
app.include_router(fleet_api.router)
app.include_router(node_detail_api.router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    error_id = str(uuid.uuid4())
    log.exception(
        "unhandled_exception",
        extra={"error_id": error_id, "path": request.url.path, "method": request.method},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error_id": error_id, "detail": "Internal server error"},
    )


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness probe. No I/O."""
    return {"status": "ok"}


@app.get("/readyz")
async def readyz() -> JSONResponse:
    """Readiness probe. 200 iff Postgres answers ``SELECT 1`` within a short timeout."""
    try:
        async with AsyncSessionLocal() as session:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)
    except Exception as exc:  # noqa: BLE001
        log.warning("readyz_failed", extra={"reason": str(exc)})
        payload: dict[str, Any] = {"status": "not_ready", "reason": str(exc)}
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload)
    return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
