"""/auth/login and /auth/logout routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.deps import (
    SESSION_COOKIE,
    client_ip,
    current_session_and_user,
    get_session,
)
from hoiho.auth.audit import count_recent_login_failures, write_audit
from hoiho.auth.passwords import verify_password
from hoiho.auth.sessions import SESSION_DURATION, create_session, revoke_session
from hoiho.config import get_settings
from hoiho.db.models import AuditEventType, SessionRow, User

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

# Simple permissive email-shape regex — full RFC 5322 is not worth the dep.
_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

_RATE_LIMIT_MAX_FAILURES = 5
_RATE_LIMIT_WINDOW = timedelta(minutes=15)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(
        ...,
        pattern=_EMAIL_PATTERN,
        max_length=254,
        description="User email.",
    )
    password: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="User password (plaintext; transmitted over TLS).",
    )


class LoginOut(BaseModel):
    ok: bool = True


class LogoutOut(BaseModel):
    ok: bool = True


@router.post(
    "/login",
    response_model=LoginOut,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"description": "Invalid credentials."},
        status.HTTP_429_TOO_MANY_REQUESTS: {"description": "Rate-limited (too many failures)."},
    },
)
async def login(
    request: Request,
    response: Response,
    payload: LoginIn,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> LoginOut:
    ip = client_ip(request)
    user_agent = request.headers.get("user-agent", "")
    email = payload.email.lower()

    # Rate limit: per IP+email. Counts LOGIN_FAILURE rows in the recent window.
    # See ADR-0002 and `skills/security-review`.
    failures = await count_recent_login_failures(
        session, ip=ip, email=email, window=_RATE_LIMIT_WINDOW
    )
    if failures >= _RATE_LIMIT_MAX_FAILURES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "RATE_LIMITED",
                "message": "Too many failed login attempts. Try again later.",
            },
        )

    # Look up user; do not disclose existence in the response.
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()

    password_ok = (
        user is not None
        and user.is_active
        and verify_password(payload.password, user.password_hash)
    )

    if not password_ok:
        await write_audit(
            session,
            event_type=AuditEventType.LOGIN_FAILURE.value,
            actor_user_id=user.id if user else None,
            ip=ip,
            user_agent=user_agent,
            detail={"email": email},
        )
        # Commit the audit row BEFORE raising — the session dep rolls back on
        # any exception (including HTTPException), and the failure row must
        # persist so the rate-limit counter sees it on the next request.
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Email or password incorrect."},
        )

    # From this point `user` is non-None and active (password_ok implied both).
    assert user is not None  # narrowing for mypy
    token, _ = await create_session(session, user.id, ip=ip, user_agent=user_agent)
    user.last_login_at = datetime.now(timezone.utc)
    await write_audit(
        session,
        event_type=AuditEventType.LOGIN_SUCCESS.value,
        actor_user_id=user.id,
        ip=ip,
        user_agent=user_agent,
    )

    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=int(SESSION_DURATION.total_seconds()),
        path="/",
    )
    return LoginOut()


@router.post("/logout", response_model=LogoutOut)
async def logout(
    request: Request,
    response: Response,
    hit: Annotated[tuple[SessionRow, User], Depends(current_session_and_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> LogoutOut:
    _, user = hit
    raw_token = request.cookies.get(SESSION_COOKIE, "")
    await revoke_session(session, raw_token)
    await write_audit(
        session,
        event_type=AuditEventType.LOGOUT.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return LogoutOut()
