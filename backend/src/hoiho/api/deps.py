"""Shared FastAPI dependencies.

Session dependency, cookie-based ``current_user`` resolver, role gating.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.auth.sessions import load_session
from hoiho.db.engine import AsyncSessionLocal
from hoiho.db.models import Role, SessionRow, User

SESSION_COOKIE = "hoiho_session"


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield a transactional async session. Commits on clean exit; rolls back on
    exception."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def _load_user_from_cookie(
    session: AsyncSession,
    cookie_token: str | None,
) -> tuple[SessionRow, User]:
    """Shared lookup; raises 401 on any failure. Does not disclose which step
    failed — "no cookie" vs "bad cookie" vs "expired" all map to the same
    INVALID_SESSION response."""
    if not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_SESSION", "message": "Not authenticated."},
        )
    hit = await load_session(session, cookie_token)
    if hit is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_SESSION", "message": "Not authenticated."},
        )
    return hit


async def current_user(
    session: Annotated[AsyncSession, Depends(get_session)],
    cookie_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """Authenticated-only dependency. Returns the current ``User`` or 401."""
    _, user = await _load_user_from_cookie(session, cookie_token)
    return user


async def current_session_and_user(
    session: Annotated[AsyncSession, Depends(get_session)],
    cookie_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> tuple[SessionRow, User]:
    """When the handler needs the session row itself (e.g. logout to delete it)."""
    return await _load_user_from_cookie(session, cookie_token)


async def require_superuser(user: Annotated[User, Depends(current_user)]) -> User:
    """Role gate — only superusers pass. 403 otherwise."""
    if user.role != Role.SUPERUSER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN_ROLE", "message": "Requires superuser."},
        )
    return user


async def require_password_change_done(
    user: Annotated[User, Depends(current_user)],
) -> User:
    """Gates authenticated routes while ``must_change_password`` is true. The
    user can still hit ``/me/change-password`` and ``/auth/logout``; every
    other route that declares this dependency returns 403 until the flag is
    cleared by a successful change-password call.

    See ADR-0002 § Forced change, plus the ``must_change_password`` persistence
    test in ``skills/testing``.
    """
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PASSWORD_CHANGE_REQUIRED",
                "message": "You must change your password before using hoiho.",
            },
        )
    return user


def client_ip(request: Request) -> str:
    """Best-effort client IP. Honour an upstream X-Forwarded-For when present
    (deploy docs note the expectation of a trusted reverse proxy); otherwise
    the direct peer. Never trust the header for security decisions that fail
    closed — rate-limit bucketing and audit-log IP are both fine."""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
