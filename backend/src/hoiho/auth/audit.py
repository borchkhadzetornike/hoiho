"""Audit-log writer and read-side helpers for rate-limiting.

Every security-relevant event writes to ``audit_log``. Never swallow exceptions
here — if the DB is unreachable, the outer request transaction rolls back
anyway, and the client gets a 5xx which is the right signal.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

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
