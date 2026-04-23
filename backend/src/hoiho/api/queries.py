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

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.clusters import _require_cluster
from hoiho.api.deps import (
    client_ip,
    get_session,
    require_password_change_done,
)
from hoiho.auth.audit import write_audit
from hoiho.clickhouse.executor import (
    DEFAULT_ROW_CAP,
    ExecutionError,
    QueryResult,
    execute_query,
)
from hoiho.clickhouse.parser import ReadOnlyViolation
from hoiho.config import get_settings
from hoiho.db.models import AuditEventType, User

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
        # Parser rejection — record the audit row and return 400 with the
        # validator's message. The message names the failing rule, never
        # the SQL fragment (parser invariant).
        await write_audit(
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
        )
        # Commit BEFORE raising HTTPException — get_session() rolls back on
        # any exception, including HTTPException, so the audit row would
        # otherwise vanish. Same gotcha as slice 2's LOGIN_FAILURE rate-limit
        # rows; pinned in journal 2026-04-22 ("slice 2 — auth spine").
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "READ_ONLY_VIOLATION", "message": str(exc)},
        ) from None
    except ExecutionError as exc:
        await write_audit(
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
        )
        await session.commit()  # See comment above on the rejection path.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "QUERY_FAILED", "message": str(exc)},
        ) from None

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
