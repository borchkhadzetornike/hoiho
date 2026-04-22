"""Auth login route — happy path, invalid credentials, rate limit, audit log."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.db.models import AuditEventType, AuditLog, SessionRow, User


async def test_login_happy_path_sets_session_cookie_and_audit(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    r = await client.post(
        "/auth/login",
        json={"email": "admin@example.test", "password": "correct-horse-battery-1"},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True}

    # Cookie set on response
    cookie = r.cookies.get("hoiho_session")
    assert cookie is not None and len(cookie) >= 40

    # Session row persisted (lookup by user_id, since raw token never hits DB)
    rows = (
        (await db_session.execute(select(SessionRow).where(SessionRow.user_id == admin_user.id)))
        .scalars()
        .all()
    )
    assert len(rows) == 1

    # Audit row
    events = (
        (
            await db_session.execute(
                select(AuditLog.event_type).where(AuditLog.actor_user_id == admin_user.id)
            )
        )
        .scalars()
        .all()
    )
    assert AuditEventType.LOGIN_SUCCESS.value in events


async def test_login_wrong_password_returns_401_and_writes_failure_audit(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    r = await client.post(
        "/auth/login",
        json={"email": "admin@example.test", "password": "wrong-password-1234"},
    )
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_CREDENTIALS"

    # No session row
    session_count = (await db_session.execute(select(func.count(SessionRow.id)))).scalar_one()
    assert session_count == 0

    # LOGIN_FAILURE audit row exists
    failures = (
        (
            await db_session.execute(
                select(AuditLog).where(AuditLog.event_type == AuditEventType.LOGIN_FAILURE.value)
            )
        )
        .scalars()
        .all()
    )
    assert len(failures) == 1
    assert failures[0].detail == {"email": "admin@example.test"}


async def test_login_unknown_email_returns_same_401_as_wrong_password(
    client: AsyncClient,
) -> None:
    r = await client.post(
        "/auth/login",
        json={"email": "ghost@example.test", "password": "whatever-1234-please"},
    )
    # Error must not disclose whether the email exists — same code as wrong-password.
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_CREDENTIALS"


async def test_login_rate_limit_kicks_in_after_five_failures(
    client: AsyncClient, admin_user: User
) -> None:
    email = "admin@example.test"
    bad_password = "wrong-password-1234"

    for _ in range(5):
        r = await client.post("/auth/login", json={"email": email, "password": bad_password})
        assert r.status_code == 401

    # Sixth attempt: rate-limited.
    r = await client.post("/auth/login", json={"email": email, "password": bad_password})
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "RATE_LIMITED"

    # Even a correct password while rate-limited is rejected (the counter is
    # evaluated BEFORE we check credentials).
    r = await client.post(
        "/auth/login",
        json={"email": email, "password": "correct-horse-battery-1"},
    )
    assert r.status_code == 429


async def test_login_validates_input_shape(client: AsyncClient) -> None:
    # Missing fields → 422
    r = await client.post("/auth/login", json={"email": "x@y.z"})
    assert r.status_code == 422
    # Extra fields (extra="forbid") → 422
    r = await client.post(
        "/auth/login",
        json={"email": "x@y.z", "password": "p", "extra": "nope"},
    )
    assert r.status_code == 422
    # Bad email shape → 422
    r = await client.post("/auth/login", json={"email": "not-an-email", "password": "p"})
    assert r.status_code == 422


async def test_inactive_user_cannot_log_in(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    admin_user.is_active = False
    await db_session.commit()
    r = await client.post(
        "/auth/login",
        json={"email": "admin@example.test", "password": "correct-horse-battery-1"},
    )
    # Correct password, but the user is inactive — same 401 as wrong password.
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_CREDENTIALS"
