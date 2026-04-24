"""/clusters CRUD + /clusters/{id}/test-connection.

Authorization model
-------------------
- Read endpoints (``GET /clusters``, ``GET /clusters/{id}``) — any
  authenticated user whose ``must_change_password`` is cleared.
- Write endpoints (``POST``, ``PATCH``, ``DELETE``) — superuser only.
- ``POST /clusters/{id}/test-connection`` — superuser only; it probes a
  credential, which is a write-adjacent operation from a trust standpoint.

The read-only password lives as a Fernet ciphertext in ``clusters.ro_password_ct``.
``ClusterOut`` deliberately has no ``ro_password`` / ``ro_password_ct`` field
— see the invariant test ``test_cluster_out_never_leaks_password``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.cluster_schemas import (
    CheckOut,
    ClusterCreateIn,
    ClusterListOut,
    ClusterOut,
    ClusterUpdateIn,
    TestConnectionOut,
)
from hoiho.api.deps import (
    client_ip,
    get_session,
    require_password_change_done,
    require_superuser,
)
from hoiho.auth.audit import write_audit
from hoiho.clickhouse.probe import ProbeResult, run_probe
from hoiho.config import get_settings
from hoiho.crypto import CryptoError, decrypt, encrypt
from hoiho.db.models import (
    AuditEventType,
    Cluster,
    ClusterProbeHistory,
    ClusterStatusSnapshot,
    ClusterTier,
    User,
)

router = APIRouter(prefix="/clusters", tags=["clusters"])

_ALLOWED_TIERS = frozenset(t.value for t in ClusterTier)


# ---------- handlers ----------


@router.get("", response_model=ClusterListOut)
async def list_clusters(
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterListOut:
    rows = (
        (await session.execute(select(Cluster).order_by(Cluster.created_at.desc())))
        .scalars()
        .all()
    )
    return ClusterListOut(clusters=[ClusterOut.from_row(r) for r in rows])


@router.post("", response_model=ClusterOut, status_code=status.HTTP_201_CREATED)
async def create_cluster(
    payload: ClusterCreateIn,
    request: Request,
    user: Annotated[User, Depends(require_superuser)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterOut:
    _validate_tier(payload.tier)
    ciphertext = _encrypt_password(payload.ro_password)

    cluster = Cluster(
        name=payload.name,
        tier=payload.tier,
        ro_url=payload.ro_url,
        ro_user=payload.ro_user,
        ro_password_ct=ciphertext,
        notes=payload.notes,
        created_by=user.id,
    )
    session.add(cluster)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CLUSTER_NAME_TAKEN",
                "message": "A cluster with that name already exists.",
            },
        ) from exc

    await write_audit(
        session,
        event_type=AuditEventType.CLUSTER_CREATED.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        detail={"cluster_id": str(cluster.id), "cluster_name": cluster.name},
    )
    return ClusterOut.from_row(cluster)


@router.get("/{cluster_id}", response_model=ClusterOut)
async def get_cluster(
    cluster_id: UUID,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterOut:
    cluster = await _require_cluster(session, cluster_id)
    return ClusterOut.from_row(cluster)


@router.patch("/{cluster_id}", response_model=ClusterOut)
async def update_cluster(
    cluster_id: UUID,
    payload: ClusterUpdateIn,
    request: Request,
    user: Annotated[User, Depends(require_superuser)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterOut:
    cluster = await _require_cluster(session, cluster_id)
    changed: list[str] = []

    if payload.name is not None and payload.name != cluster.name:
        cluster.name = payload.name
        changed.append("name")
    if payload.tier is not None and payload.tier != cluster.tier:
        _validate_tier(payload.tier)
        cluster.tier = payload.tier
        changed.append("tier")
    if payload.ro_url is not None and payload.ro_url != cluster.ro_url:
        cluster.ro_url = payload.ro_url
        changed.append("ro_url")
    if payload.ro_user is not None and payload.ro_user != cluster.ro_user:
        cluster.ro_user = payload.ro_user
        changed.append("ro_user")
    if payload.ro_password is not None:
        cluster.ro_password_ct = _encrypt_password(payload.ro_password)
        changed.append("ro_password")
    if payload.notes is not None and payload.notes != cluster.notes:
        cluster.notes = payload.notes
        changed.append("notes")
    if payload.is_active is not None and payload.is_active != cluster.is_active:
        cluster.is_active = payload.is_active
        changed.append("is_active")

    # Set updated_at in Python rather than relying on the column's
    # ``onupdate=func.now()``. The server-side default forces SQLA to refresh
    # the attribute after the UPDATE, and that implicit refresh interacts
    # badly with pending pending-audit-INSERT autoflush in async mode
    # (``MissingGreenlet``). Explicit is both more debuggable and faster.
    cluster.updated_at = datetime.now(timezone.utc)

    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CLUSTER_NAME_TAKEN",
                "message": "A cluster with that name already exists.",
            },
        ) from exc

    # Snapshot the response before write_audit adds a pending INSERT —
    # accessing cluster.* afterwards could trigger a refresh that auto-flushes
    # the pending audit row in the wrong order.
    out = ClusterOut.from_row(cluster)
    await write_audit(
        session,
        event_type=AuditEventType.CLUSTER_UPDATED.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        detail={
            "cluster_id": str(cluster.id),
            "cluster_name": cluster.name,
            # Don't record the new password value — only *which* fields changed.
            "changed_fields": changed,
        },
    )
    return out


@router.delete("/{cluster_id}", response_model=ClusterOut)
async def delete_cluster(
    cluster_id: UUID,
    request: Request,
    user: Annotated[User, Depends(require_superuser)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterOut:
    """Soft-delete: flips ``is_active`` to False. Audit-log FK RESTRICT would
    block a hard DELETE anyway; this keeps history honest.

    Fleet-state cleanup (Group 3 of the fleet-pass, added by Tornike):
    removes this cluster's rows from ``cluster_status_snapshots`` and
    ``cluster_probe_history``. A re-registration under the same name
    therefore starts with a clean slate — no phantom "healthy → healthy"
    transition on the first probe, no lingering sparkline from a past
    life. ``audit_log`` rows stay untouched (that's the historical record).
    """
    cluster = await _require_cluster(session, cluster_id)
    cluster.is_active = False
    cluster.updated_at = datetime.now(timezone.utc)
    # Wipe rolling fleet state for this cluster. Ordered before flush so
    # the DELETE and the is_active UPDATE land in one transaction.
    await session.execute(
        delete(ClusterStatusSnapshot).where(
            ClusterStatusSnapshot.cluster_id == cluster.id
        )
    )
    await session.execute(
        delete(ClusterProbeHistory).where(
            ClusterProbeHistory.cluster_id == cluster.id
        )
    )
    # Capture the response data BEFORE write_audit adds anything pending.
    # This avoids an implicit refresh that would fight autoflush ordering.
    await session.flush()
    out = ClusterOut.from_row(cluster)
    await write_audit(
        session,
        event_type=AuditEventType.CLUSTER_DELETED.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        detail={"cluster_id": str(cluster.id), "cluster_name": cluster.name},
    )
    return out


@router.post("/{cluster_id}/test-connection", response_model=TestConnectionOut)
async def test_connection(
    cluster_id: UUID,
    request: Request,
    user: Annotated[User, Depends(require_superuser)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TestConnectionOut:
    """Run the three-check probe using the stored credential."""
    cluster = await _require_cluster(session, cluster_id)
    try:
        ro_password = decrypt(cluster.ro_password_ct.decode("ascii"))
    except CryptoError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "CRYPTO_ERROR", "message": str(exc)},
        ) from None

    timeout = float(get_settings().fleet_cluster_timeout_secs)
    probe: ProbeResult = await run_probe(
        ro_url=cluster.ro_url,
        ro_user=cluster.ro_user,
        ro_password=ro_password,
        timeout_secs=timeout,
    )

    await write_audit(
        session,
        event_type=AuditEventType.CLUSTER_TEST_CONNECTION.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        detail={
            "cluster_id": str(cluster.id),
            "cluster_name": cluster.name,
            "ok": probe.ok,
            # Verdict per check — useful in audit diffs when an operator is
            # chasing "why does this cluster alternate between OK and failing".
            "tcp_ok": probe.tcp.ok,
            "auth_ok": probe.auth.ok,
            "grants_ok": probe.grants.ok,
        },
    )

    return TestConnectionOut(
        ok=probe.ok,
        tcp=CheckOut(ok=probe.tcp.ok, detail=probe.tcp.detail),
        auth=CheckOut(ok=probe.auth.ok, detail=probe.auth.detail),
        grants=CheckOut(ok=probe.grants.ok, detail=probe.grants.detail),
    )


# ---------- helpers ----------


async def _require_cluster(session: AsyncSession, cluster_id: UUID) -> Cluster:
    cluster = (
        await session.execute(select(Cluster).where(Cluster.id == cluster_id))
    ).scalar_one_or_none()
    if cluster is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CLUSTER_NOT_FOUND", "message": "Cluster not found."},
        )
    return cluster


def _validate_tier(tier: str) -> None:
    if tier not in _ALLOWED_TIERS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_TIER",
                "message": f"tier must be one of {sorted(_ALLOWED_TIERS)}.",
            },
        )


def _encrypt_password(plaintext: str) -> bytes:
    """Encrypt + return ASCII-encoded token ready for BYTEA storage."""
    try:
        return encrypt(plaintext).encode("ascii")
    except CryptoError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "CRYPTO_ERROR", "message": str(exc)},
        ) from None
