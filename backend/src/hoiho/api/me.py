"""/me and /me/change-password routes."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.deps import client_ip, current_user, get_session
from hoiho.auth.audit import write_audit
from hoiho.auth.passwords import hash_password, verify_password
from hoiho.db.models import AuditEventType, User

router = APIRouter(prefix="/me", tags=["me"])


class MeOut(BaseModel):
    """Minimal user profile returned to the frontend."""

    id: str = Field(..., description="User UUID as a string.")
    email: str = Field(..., description="User email.")
    role: str = Field(..., description="'superuser' or 'user'.")
    is_active: bool = Field(..., description="False = soft-deleted.")
    must_change_password: bool = Field(
        ..., description="True until the user completes a successful password change."
    )
    last_login_at: datetime | None = Field(
        None, description="Server time of the most recent successful login."
    )
    created_at: datetime = Field(..., description="Account creation time.")

    model_config = ConfigDict(from_attributes=True)


class ChangePasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(
        ...,
        min_length=12,
        max_length=200,
        description="New password. Min length 12 — no composition rules (ADR-0002).",
    )


class ChangePasswordOut(BaseModel):
    ok: bool = True


@router.get("", response_model=MeOut)
async def me(user: Annotated[User, Depends(current_user)]) -> MeOut:
    return MeOut(
        id=str(user.id),
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/change-password", response_model=ChangePasswordOut)
async def change_password(
    request: Request,
    payload: ChangePasswordIn,
    user: Annotated[User, Depends(current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ChangePasswordOut:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_CURRENT_PASSWORD",
                "message": "Current password is incorrect.",
            },
        )

    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "PASSWORD_UNCHANGED",
                "message": "New password must differ from the current one.",
            },
        )

    user.password_hash = hash_password(payload.new_password)
    # must_change_password is cleared ONLY here — on a fully-successful change.
    # See ADR-0002 and the persistence regression test.
    user.must_change_password = False

    await write_audit(
        session,
        event_type=AuditEventType.PASSWORD_CHANGED.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    return ChangePasswordOut()
