"""POST /clusters/{id}/query — run a read-only SELECT against a registered cluster.

Authorization: any authenticated user past ``must_change_password``. The
parser + grants two-layer guarantee means we don't gate this on superuser —
a regular user can only ever issue reads, regardless of their role.

Audit: every dispatch writes a ``query_executed`` audit row carrying the
``query_id`` (UUID we generate; ClickHouse echoes it back in
``system.query_log`` so post-hoc cost/perf analysis is keyed correctly),
the cluster id, duration, row count, truncated flag, and the first 2000
chars of the SQL. We deliberately store *some* SQL in audit because
forensics is the whole reason audit exists; 2000 chars is enough for any
human-written ad-hoc query and not enough to be a DoS-via-audit-blob.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.clusters import _require_cluster
from hoiho.api.deps import (
    client_ip,
    get_session,
    require_password_change_done,
)
from hoiho.auth.audit import audit_and_raise, write_audit
from hoiho.clickhouse.executor import (
    DEFAULT_ROW_CAP,
    ExecutionError,
    QueryResult,
    execute_query,
)
from hoiho.clickhouse.parser import ReadOnlyViolation
from hoiho.config import get_settings
from hoiho.db.models import AuditEventType, AuditLog, Cluster, Role, User

router = APIRouter(prefix="/clusters", tags=["queries"])

# Cap on SQL bytes recorded into the audit_log row. Plenty for human
# ad-hoc; small enough that pathological inputs can't blow up audit.
_AUDIT_SQL_MAX = 2000


class QueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sql: str = Field(..., min_length=1, max_length=10_000)


class ColumnOut(BaseModel):
    name: str
    type: str


class QueryOut(BaseModel):
    columns: list[ColumnOut]
    rows: list[list[object]]
    row_count: int
    duration_ms: int
    query_id: str
    truncated: bool


@router.post("/{cluster_id}/query", response_model=QueryOut)
async def run_query(
    cluster_id: UUID,
    payload: QueryIn,
    request: Request,
    user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> QueryOut:
    cluster = await _require_cluster(session, cluster_id)
    if not cluster.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CLUSTER_INACTIVE",
                "message": "This cluster is soft-deleted; reactivate it before querying.",
            },
        )

    timeout = float(get_settings().max_query_runtime)
    query_id = uuid4()

    audit_sql = payload.sql[:_AUDIT_SQL_MAX]
    audit_sql_truncated = len(payload.sql) > _AUDIT_SQL_MAX

    try:
        result: QueryResult = await execute_query(
            cluster,
            payload.sql,
            query_id=query_id,
            timeout_secs=timeout,
            row_cap=DEFAULT_ROW_CAP,
        )
    except ReadOnlyViolation as exc:
        # Parser rejection — audit + 400. The message names the failing rule,
        # never the SQL fragment (parser invariant).
        await audit_and_raise(
            session,
            event_type=AuditEventType.QUERY_REJECTED.value,
            actor_user_id=user.id,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            detail={
                "cluster_id": str(cluster.id),
                "query_id": str(query_id),
                "sql": audit_sql,
                "sql_truncated": audit_sql_truncated,
                "reason": str(exc),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
            code="READ_ONLY_VIOLATION",
            message=str(exc),
        )
    except ExecutionError as exc:
        await audit_and_raise(
            session,
            event_type=AuditEventType.QUERY_FAILED.value,
            actor_user_id=user.id,
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            detail={
                "cluster_id": str(cluster.id),
                "query_id": str(query_id),
                "sql": audit_sql,
                "sql_truncated": audit_sql_truncated,
                "error": str(exc),
            },
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="QUERY_FAILED",
            message=str(exc),
        )

    await write_audit(
        session,
        event_type=AuditEventType.QUERY_EXECUTED.value,
        actor_user_id=user.id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        detail={
            "cluster_id": str(cluster.id),
            "query_id": result.query_id,
            "sql": audit_sql,
            "sql_truncated": audit_sql_truncated,
            "row_count": result.row_count,
            "duration_ms": result.duration_ms,
            "truncated": result.truncated,
        },
    )

    return QueryOut(
        columns=[ColumnOut(name=c.name, type=c.type) for c in result.columns],
        rows=result.rows,
        row_count=result.row_count,
        duration_ms=result.duration_ms,
        query_id=result.query_id,
        truncated=result.truncated,
    )


# ---------- GET /queries — projection over audit_log ----------

# Slice 4: read history off audit_log directly. The audit log already carries
# every field history needs (sql, query_id, cluster_id, row_count, duration,
# error/reason). Two sources of truth would drift; one source + an index
# (Alembic 0003) is enough at hoiho's scale. See journal entry "slice 4".
#
# Privacy default: regular users see only their own queries. Superusers see
# everyone's. Filter at the API layer; never trust the client to pass
# `actor_user_id`. Documented as the v1 default — a future "shared queries"
# feature is the right place to relax this, not a query-string param.

_QUERY_EVENT_TYPES = (
    AuditEventType.QUERY_EXECUTED.value,
    AuditEventType.QUERY_REJECTED.value,
    AuditEventType.QUERY_FAILED.value,
)

_STATUS_BY_EVENT: dict[str, Literal["executed", "rejected", "failed"]] = {
    AuditEventType.QUERY_EXECUTED.value: "executed",
    AuditEventType.QUERY_REJECTED.value: "rejected",
    AuditEventType.QUERY_FAILED.value: "failed",
}


class QueryRunOut(BaseModel):
    id: str = Field(..., description="audit_log row id (stable; use as React key).")
    at: datetime
    actor_user_id: str
    actor_email: str | None = Field(
        None,
        description="User email at the time of read; null if the user has been hard-deleted.",
    )
    cluster_id: str | None = None
    cluster_name: str | None = None
    query_id: str | None = None
    sql: str | None = Field(
        None, description="First 2000 chars of the SQL that was submitted."
    )
    sql_truncated: bool = False
    status: Literal["executed", "rejected", "failed"]
    duration_ms: int | None = None
    row_count: int | None = None
    truncated: bool | None = Field(
        None, description="Whether the row count was capped at the executor row_cap."
    )
    error: str | None = Field(None, description="Driver error message — failed only.")
    reason: str | None = Field(None, description="Parser rejection reason — rejected only.")


class QueryRunsOut(BaseModel):
    queries: list[QueryRunOut]
    total: int = Field(..., description="Filter-respecting total — for pagination UI.")
    limit: int
    offset: int


# Standalone router because /queries doesn't share a prefix with /clusters.
history_router = APIRouter(prefix="/queries", tags=["queries"])


@history_router.get("", response_model=QueryRunsOut)
async def list_queries(
    user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
    cluster_id: Annotated[
        UUID | None,
        Query(description="Optional — restrict to one cluster."),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> QueryRunsOut:
    """List query history (projection over audit_log).

    Regular users see only rows where ``actor_user_id == self``. Superusers
    see all rows. The filter is applied server-side; the client cannot
    request another user's history.
    """
    is_superuser = user.role == Role.SUPERUSER.value

    # Pull AuditLog + actor email together so we don't N+1 over users. We
    # don't try to join Clusters via JSONB->>'cluster_id' — that needs a
    # UUID cast that varies by driver and obscures the query — instead we
    # collect the cluster_ids out of the result page and resolve names in
    # one extra small lookup below.
    base = (
        select(AuditLog, User.email)
        .join(User, User.id == AuditLog.actor_user_id, isouter=True)
        .where(AuditLog.event_type.in_(_QUERY_EVENT_TYPES))
    )

    if not is_superuser:
        base = base.where(AuditLog.actor_user_id == user.id)
    if cluster_id is not None:
        base = base.where(AuditLog.detail["cluster_id"].astext == str(cluster_id))

    # Total — single COUNT(*) over the same predicate so the UI can paginate.
    from sqlalchemy import func as sa_func

    total_stmt = select(sa_func.count()).select_from(base.order_by(None).subquery())
    total = int((await session.execute(total_stmt)).scalar_one())

    rows_stmt = base.order_by(desc(AuditLog.at)).limit(limit).offset(offset)
    rows = (await session.execute(rows_stmt)).all()

    # Resolve cluster names in a second small query — cheaper than the JSONB
    # cast join above and keeps the SQL portable.
    cluster_ids: set[UUID] = set()
    for audit_row, _email in rows:
        cid = (audit_row.detail or {}).get("cluster_id")
        if cid:
            try:
                cluster_ids.add(UUID(cid))
            except (ValueError, TypeError):
                continue
    cluster_names: dict[str, str] = {}
    if cluster_ids:
        cluster_rows = (
            await session.execute(select(Cluster.id, Cluster.name).where(Cluster.id.in_(cluster_ids)))
        ).all()
        cluster_names = {str(cid): name for cid, name in cluster_rows}

    out: list[QueryRunOut] = []
    for audit_row, email in rows:
        detail = audit_row.detail or {}
        cid = detail.get("cluster_id")
        out.append(
            QueryRunOut(
                id=str(audit_row.id),
                at=audit_row.at,
                actor_user_id=str(audit_row.actor_user_id) if audit_row.actor_user_id else "",
                actor_email=email,
                cluster_id=cid,
                cluster_name=cluster_names.get(cid) if cid else None,
                query_id=detail.get("query_id"),
                sql=detail.get("sql"),
                sql_truncated=bool(detail.get("sql_truncated", False)),
                status=_STATUS_BY_EVENT[audit_row.event_type],
                duration_ms=detail.get("duration_ms"),
                row_count=detail.get("row_count"),
                truncated=detail.get("truncated"),
                error=detail.get("error"),
                reason=detail.get("reason"),
            )
        )

    return QueryRunsOut(queries=out, total=total, limit=limit, offset=offset)
