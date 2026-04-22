"""FastAPI application entrypoint.

Slice 0: lifespan, CORS, logging, a global exception handler, and two health
endpoints (``/healthz``, ``/readyz``). Routers for auth/users/clusters/fleet
land in later slices.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from hoiho.config import get_settings
from hoiho.db.engine import AsyncSessionLocal, engine

settings = get_settings()

# Basic logging for slice 0. Structured JSON logger comes later.
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("hoiho")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup/shutdown hooks. Disposes the engine on shutdown."""
    log.info("hoiho starting up")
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


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all 500 handler.

    Logs the full traceback with a generated error ID and returns the same ID
    to the client so users can reference an incident without leaking internals.
    """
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
    """Liveness probe. No I/O — cheap to call."""
    return {"status": "ok"}


@app.get("/readyz")
async def readyz() -> JSONResponse:
    """Readiness probe. 200 iff Postgres answers ``SELECT 1`` within a short timeout."""
    try:
        async with AsyncSessionLocal() as session:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2.0)
    except Exception as exc:  # noqa: BLE001 — we convert any failure to a 503
        log.warning("readyz_failed", extra={"reason": str(exc)})
        payload: dict[str, Any] = {"status": "not_ready", "reason": str(exc)}
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=payload)
    return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ready"})
