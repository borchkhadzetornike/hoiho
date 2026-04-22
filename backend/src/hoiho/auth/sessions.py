"""Session tokens: generate / hash / persist / revoke.

See ADR-0002 § "Session token storage". Summary:
- Token = ``secrets.token_urlsafe(32)`` → 43 URL-safe base64 chars, 256 bits.
- At-rest storage = ``sha256(token)`` in ``sessions.token_hash``; raw token
  never touches disk or log.
- Lookup joins on the hash; cookie carries the raw token.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.db.models import SessionRow, User

SESSION_DURATION = timedelta(days=14)


def generate_token() -> str:
    """Cryptographically-random 32-byte session token, URL-safe base64."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    """SHA-256 of the raw token for at-rest storage."""
    return hashlib.sha256(token.encode("utf-8")).digest()


async def create_session(
    session: AsyncSession,
    user_id: UUID,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
    lifetime: timedelta = SESSION_DURATION,
) -> tuple[str, SessionRow]:
    """Persist a new session row; return ``(raw_token, row)``.

    The raw token is what goes in the Set-Cookie header; only the hash
    touches the DB. Caller is responsible for setting the cookie.
    """
    now = datetime.now(timezone.utc)
    token = generate_token()
    row = SessionRow(
        id=uuid4(),
        token_hash=hash_token(token),
        user_id=user_id,
        expires_at=now + lifetime,
        last_seen_at=now,
        created_at=now,
        ip=ip,
        user_agent=(user_agent[:512] if user_agent else None),
    )
    session.add(row)
    await session.flush()
    return token, row


async def load_session(
    session: AsyncSession,
    token: str,
    *,
    now: datetime | None = None,
) -> tuple[SessionRow, User] | None:
    """Look up a session by its raw cookie token. Returns ``(row, user)`` iff:

    - a row with matching ``token_hash`` exists,
    - the row is not expired, and
    - the owning user is ``is_active=True``.

    Side effect: updates ``last_seen_at`` on a successful hit. Returns
    ``None`` otherwise — callers raise 401; session middleware never
    distinguishes "no cookie" from "bad cookie" externally.
    """
    now = now or datetime.now(timezone.utc)
    stmt = (
        select(SessionRow, User)
        .join(User, User.id == SessionRow.user_id)
        .where(SessionRow.token_hash == hash_token(token))
        .where(SessionRow.expires_at > now)
    )
    hit = (await session.execute(stmt)).one_or_none()
    if hit is None:
        return None
    s_row, u_row = hit
    if not u_row.is_active:
        return None
    s_row.last_seen_at = now
    return s_row, u_row


async def revoke_session(session: AsyncSession, token: str) -> None:
    """Delete the session matching ``token``. Idempotent — no error if absent."""
    await session.execute(delete(SessionRow).where(SessionRow.token_hash == hash_token(token)))
