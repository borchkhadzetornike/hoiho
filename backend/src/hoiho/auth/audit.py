"""Audit-log writer and read-side helpers for rate-limiting.

Every security-relevant event writes to ``audit_log``. Never swallow exceptions
here — if the DB is unreachable, the outer request transaction rolls back
anyway, and the client gets a 5xx which is the right signal.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, NoReturn
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.db.models import AuditEventType, AuditLog


async def write_audit(
    session: AsyncSession,
    *,
    event_type: str,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Append a single audit_log row in the caller's transaction."""
    session.add(
        AuditLog(
            id=uuid4(),
            at=datetime.now(timezone.utc),
            event_type=event_type,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            ip=ip,
            user_agent=(user_agent[:512] if user_agent else None),
            detail=detail,
        )
    )


async def audit_and_raise(
    session: AsyncSession,
    *,
    # audit row
    event_type: str,
    actor_user_id: UUID | None = None,
    target_user_id: UUID | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    detail: dict[str, Any] | None = None,
    # HTTP error
    status_code: int,
    code: str,
    message: str,
) -> NoReturn:
    """Write an audit row, commit, and raise an :class:`HTTPException`.

    This is the three-line dance that bit us once per slice since slice 2
    (LOGIN_FAILURE rate-limit rows, QUERY_REJECTED, QUERY_FAILED): if we
    ``raise HTTPException`` before committing, ``get_session``'s
    rollback-on-exception discards the audit row we just added, and the
    security-relevant event silently disappears.

    Rule of three — promoting to a helper in slice 4. All new audit-then-
    reject sites must go through this helper; the three legacy sites are
    retrofitted in the same commit.

    Returns ``NoReturn`` so type-checkers know control never returns to the
    caller — anything after this call is unreachable.
    """
    await write_audit(
        session,
        event_type=event_type,
        actor_user_id=actor_user_id,
        target_user_id=target_user_id,
        ip=ip,
        user_agent=user_agent,
        detail=detail,
    )
    await session.commit()
    raise HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


async def count_recent_login_failures(
    session: AsyncSession,
    *,
    ip: str,
    email: str,
    window: timedelta,
) -> int:
    """Count LOGIN_FAILURE audit rows for a specific IP + email in a window.

    Used by the login handler to enforce the IP+email rate limit per ADR-0002
    (default 5 failures per 15 min). JSONB ``detail`` carries the attempted
    email on LOGIN_FAILURE rows, so the count is precise even when the user
    doesn't exist.
    """
    threshold = datetime.now(timezone.utc) - window
    stmt = (
        select(func.count(AuditLog.id))
        .where(AuditLog.event_type == AuditEventType.LOGIN_FAILURE.value)
        .where(AuditLog.ip == ip)
        .where(AuditLog.detail["email"].astext == email)
        .where(AuditLog.at > threshold)
    )
    return int((await session.execute(stmt)).scalar_one())
