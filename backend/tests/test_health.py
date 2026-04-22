"""Slice-0 smoke test for ``/healthz``."""

from __future__ import annotations

from httpx import AsyncClient


async def test_healthz_returns_ok(client: AsyncClient) -> None:
    """``GET /healthz`` returns 200 and the canonical liveness payload."""
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
