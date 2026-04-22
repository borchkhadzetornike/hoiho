"""ORM models (SQLAlchemy 2.0).

Slice 2 tables: users, sessions, audit_log.
Slice 4 will add: clusters.

Naming follows the attribute-name convention (snake_case columns; __tablename__
is plural). See ADR-0001 (Postgres), ADR-0002 (auth).

Session tokens: ``sessions.token_hash`` stores ``sha256(token)``; the raw token
never touches disk. See ADR-0002 § "Session token storage".
"""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from hoiho.db.base import Base


class Role(StrEnum):
    """Role enum — two-role system for v1 (see `CLAUDE.md` non-goals on RBAC)."""

    SUPERUSER = "superuser"
    USER = "user"


class AuditEventType(StrEnum):
    """Audit-log event discriminator."""

    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGIN_RATE_LIMITED = "login_rate_limited"
    LOGOUT = "logout"
    PASSWORD_CHANGED = "password_changed"
    PASSWORD_RESET = "password_reset"


class User(Base):
    """Local-auth user. Soft-delete via ``is_active=False`` because
    ``audit_log`` / ``sessions`` FKs point at ``users.id`` with ON DELETE
    RESTRICT."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    # Role stored as plain string (``Role`` enum values). Not a Postgres ENUM
    # type — Alembic migrations for ENUM changes are painful; string + Python
    # validation at boundaries is simpler and the values are stable.
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SessionRow(Base):
    """Server-side session. Named ``SessionRow`` to avoid collision with
    ``sqlalchemy.ext.asyncio.AsyncSession`` in callers; table name stays
    ``sessions``.

    ``token_hash`` is sha256 of the raw cookie token; never store the raw
    token. See ADR-0002 § "Session token storage".
    """

    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True, index=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(512), default=None)


class AuditLog(Base):
    """Append-only security/audit log. FK to ``users`` is RESTRICT — deleting
    a user with audit history is rejected; deactivate instead."""

    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), default=None, index=True
    )
    target_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), default=None, index=True
    )
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(512), default=None)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
