"""Change-password route — happy path, validation, AND the
``must_change_password`` persistence regression test called out in the brief.

The persistence test is the entire point of this file: if a user with
``must_change_password=True`` crashes their browser mid-change (no POST to
``/me/change-password`` ever completes), the flag MUST remain true. A naïve
implementation that clears the flag on login will fail this test.
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.auth.passwords import verify_password
from hoiho.db.models import AuditEventType, AuditLog, User


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def test_change_password_happy_path_clears_the_flag(
    client: AsyncClient, user_must_change: User, db_session: AsyncSession
) -> None:
    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.post(
        "/me/change-password",
        json={
            "current_password": "correct-horse-battery-1",
            "new_password": "new-pass-tromboner-2026",
        },
    )
    assert r.status_code == 200, r.text

    await db_session.refresh(user_must_change)
    assert user_must_change.must_change_password is False
    assert verify_password("new-pass-tromboner-2026", user_must_change.password_hash)

    events = (
        (
            await db_session.execute(
                select(AuditLog.event_type).where(AuditLog.actor_user_id == user_must_change.id)
            )
        )
        .scalars()
        .all()
    )
    assert AuditEventType.PASSWORD_CHANGED.value in events


async def test_change_password_rejects_wrong_current(
    client: AsyncClient, user_must_change: User, db_session: AsyncSession
) -> None:
    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.post(
        "/me/change-password",
        json={
            "current_password": "wrong-current-password-00",
            "new_password": "new-pass-tromboner-2026",
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "INVALID_CURRENT_PASSWORD"

    # Flag unchanged
    await db_session.refresh(user_must_change)
    assert user_must_change.must_change_password is True


async def test_change_password_rejects_same_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.post(
        "/me/change-password",
        json={
            "current_password": "correct-horse-battery-1",
            "new_password": "correct-horse-battery-1",
        },
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "PASSWORD_UNCHANGED"


async def test_change_password_enforces_min_length_12(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.post(
        "/me/change-password",
        json={
            "current_password": "correct-horse-battery-1",
            "new_password": "short-11",
        },
    )
    assert r.status_code == 422  # Pydantic validation error


async def test_must_change_password_persists_across_crashed_session(
    client: AsyncClient, user_must_change: User, db_session: AsyncSession
) -> None:
    """Regression pin for the flag-persistence requirement.

    Flow:
      1. User with must_change_password=True logs in.
      2. They immediately "crash" (no change-password call; we just drop the
         session by re-using the same client for the next login, which simply
         creates a new session — the flag should still be true).
      3. User logs in again (maybe via a new browser).
      4. /me still reports must_change_password=True; nothing has been cleared.

    A buggy implementation that clears the flag on login success would FAIL
    this test immediately.
    """
    # First "session" — login and immediately abandon. We never POST to
    # /me/change-password, so the change-password endpoint is the only path
    # that could clear the flag; if it doesn't run, the flag must persist.
    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.get("/me")
    assert r.status_code == 200, r.text
    assert r.json()["must_change_password"] is True

    # Simulate a full session drop — log out, then log in anew.
    r = await client.post("/auth/logout")
    assert r.status_code == 200

    await _login(client, "mustchange@example.test", "correct-horse-battery-1")
    r = await client.get("/me")
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True, (
        "must_change_password was cleared without a successful change-password call — "
        "this breaks ADR-0002 § Forced change."
    )

    # The DB row agrees.
    await db_session.refresh(user_must_change)
    assert user_must_change.must_change_password is True
