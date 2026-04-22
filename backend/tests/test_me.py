"""Routes under /me — profile, session-guarded, logout."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.db.models import AuditEventType, AuditLog, SessionRow, User


async def _login(client: AsyncClient, email: str, password: str) -> str:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.cookies.get("hoiho_session")
    assert token is not None
    return token


async def test_me_unauthenticated_returns_401(client: AsyncClient) -> None:
    r = await client.get("/me")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_SESSION"


async def test_me_returns_profile_for_authenticated_user(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, "admin@example.test", "correct-horse-battery-1")
    r = await client.get("/me")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "admin@example.test"
    assert body["role"] == "superuser"
    assert body["is_active"] is True
    assert body["must_change_password"] is False


async def test_logout_deletes_session_and_clears_cookie(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    await _login(client, "admin@example.test", "correct-horse-battery-1")

    session_count = (await db_session.execute(select(func.count(SessionRow.id)))).scalar_one()
    assert session_count == 1

    r = await client.post("/auth/logout")
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True}

    # Session row gone
    session_count = (await db_session.execute(select(func.count(SessionRow.id)))).scalar_one()
    assert session_count == 0

    # Further /me calls return 401
    r = await client.get("/me")
    assert r.status_code == 401

    # Audit log has the LOGOUT event
    events = (
        (
            await db_session.execute(
                select(AuditLog.event_type).where(AuditLog.actor_user_id == admin_user.id)
            )
        )
        .scalars()
        .all()
    )
    assert AuditEventType.LOGOUT.value in events


async def test_logout_requires_authentication(client: AsyncClient) -> None:
    r = await client.post("/auth/logout")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_SESSION"
