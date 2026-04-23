"""Schema-browser endpoints — read cluster metadata from ``system.*`` tables.

ADR-0008 compliance: every "tell me about the cluster" path goes through
the ``system.*`` tables, never through ``SHOW`` / ``EXPLAIN`` (which
sqlglot's CH dialect parses as ``Command`` and our parser rejects).

- ``GET /clusters/{id}/databases`` → ``system.databases``
- ``GET /clusters/{id}/databases/{db}/tables`` → ``system.tables``
- ``GET /clusters/{id}/databases/{db}/tables/{table}`` →
  ``system.tables`` + ``system.columns`` + ``create_table_query``.

Identifier safety
-----------------
The database / table names come from URL path components (user input).
Every one is validated via :func:`hoiho.clickhouse.parser.validate_identifier`
before being *considered* — even the lookup value we bind through
parameter-binding goes through the validator first. Parameter binding
protects the *value* slot at the driver boundary; ``validate_identifier``
also protects against a URL that contains something ClickHouse would
interpret weirdly (dots, quotes, null bytes, etc.).

No audit row per metadata call. ``system.*`` reads aren't
security-interesting — the ClickHouse ``query_log`` on the cluster
captures them anyway if the operator wants server-side attribution.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.clusters import _require_cluster
from hoiho.api.deps import get_session, require_password_change_done
from hoiho.clickhouse.executor import (
    ExecutionError,
    open_readonly_client,
    safe_close,
)
from hoiho.clickhouse.parser import ReadOnlyViolation, validate_identifier
from hoiho.config import get_settings
from hoiho.db.models import User

router = APIRouter(prefix="/clusters", tags=["schema"])


# ---------- response models ----------


class DatabaseOut(BaseModel):
    name: str
    engine: str
    uuid: str | None = None


class DatabasesOut(BaseModel):
    databases: list[DatabaseOut]


class TableSummaryOut(BaseModel):
    name: str
    engine: str
    total_rows: int | None = None
    total_bytes: int | None = None
    comment: str | None = None


class TablesOut(BaseModel):
    database: str
    tables: list[TableSummaryOut]


class ColumnOut(BaseModel):
    name: str
    type: str
    default_kind: str | None = None
    default_expression: str | None = None
    comment: str | None = None
    is_in_primary_key: bool = False
    is_in_partition_key: bool = False
    is_in_sorting_key: bool = False


class TableDetailOut(BaseModel):
    database: str
    name: str
    engine: str
    comment: str | None = None
    create_table_query: str = Field(
        ..., description="DDL as reported by ClickHouse (system.tables.create_table_query)."
    )
    total_rows: int | None = None
    total_bytes: int | None = None
    columns: list[ColumnOut]


# ---------- helpers ----------


def _validate_path_identifier(name: str, *, what: str) -> None:
    """Wrap ``validate_identifier`` with an HTTP-friendly 400 on rejection.

    The parser's ReadOnlyViolation is the right signal — we just lift it
    into an HTTP response with the same "names a rule, not the SQL" property.
    """
    try:
        validate_identifier(name)
    except ReadOnlyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_IDENTIFIER",
                "message": f"Invalid {what} name: {exc}",
            },
        ) from None


def _timeout_secs() -> float:
    return float(get_settings().fleet_cluster_timeout_secs) * 5  # schema reads can be slower than probes


async def _ensure_cluster_active(session: AsyncSession, cluster_id: UUID) -> Any:
    cluster = await _require_cluster(session, cluster_id)
    if not cluster.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CLUSTER_INACTIVE",
                "message": "This cluster is soft-deleted; reactivate it before browsing.",
            },
        )
    return cluster


async def _query(
    client: Any, sql: str, parameters: dict[str, Any] | None = None
) -> Any:
    """Run a hoiho-internal system.* SELECT and re-raise failures as ExecutionError.

    We don't route these through ``validate_select`` because the SQL is
    hoiho-authored (no user-substituted fragments — only parameter-bound
    values). The parser is the gate for user SQL; bypassing it here is
    deliberate and bounded.
    """
    try:
        return await client.query(sql, parameters=parameters or {})
    except Exception as exc:  # noqa: BLE001
        raise ExecutionError(str(exc)[:300]) from None


# ---------- routes ----------


@router.get("/{cluster_id}/databases", response_model=DatabasesOut)
async def list_databases(
    cluster_id: UUID,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DatabasesOut:
    cluster = await _ensure_cluster_active(session, cluster_id)
    client = await open_readonly_client(cluster, timeout_secs=_timeout_secs())
    try:
        # Hide internal-only databases that have no read value for a console.
        r = await _query(
            client,
            """
            SELECT name, engine, toString(uuid) AS uuid
            FROM system.databases
            WHERE name NOT IN ('INFORMATION_SCHEMA', 'information_schema')
            ORDER BY name
            """,
        )
    except ExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "SCHEMA_READ_FAILED", "message": str(exc)},
        ) from None
    finally:
        await safe_close(client)

    return DatabasesOut(
        databases=[
            DatabaseOut(name=row[0], engine=row[1], uuid=row[2] or None)
            for row in r.result_rows
        ]
    )


@router.get("/{cluster_id}/databases/{db}/tables", response_model=TablesOut)
async def list_tables(
    cluster_id: UUID,
    db: str,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TablesOut:
    _validate_path_identifier(db, what="database")
    cluster = await _ensure_cluster_active(session, cluster_id)
    client = await open_readonly_client(cluster, timeout_secs=_timeout_secs())
    try:
        r = await _query(
            client,
            """
            SELECT name, engine, total_rows, total_bytes, comment
            FROM system.tables
            WHERE database = {db:String}
            ORDER BY name
            """,
            {"db": db},
        )
    except ExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "SCHEMA_READ_FAILED", "message": str(exc)},
        ) from None
    finally:
        await safe_close(client)

    return TablesOut(
        database=db,
        tables=[
            TableSummaryOut(
                name=row[0],
                engine=row[1],
                total_rows=row[2],
                total_bytes=row[3],
                comment=row[4] or None,
            )
            for row in r.result_rows
        ],
    )


@router.get(
    "/{cluster_id}/databases/{db}/tables/{table}",
    response_model=TableDetailOut,
)
async def get_table(
    cluster_id: UUID,
    db: str,
    table: str,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TableDetailOut:
    _validate_path_identifier(db, what="database")
    _validate_path_identifier(table, what="table")

    cluster = await _ensure_cluster_active(session, cluster_id)
    client = await open_readonly_client(cluster, timeout_secs=_timeout_secs())
    try:
        table_rows = await _query(
            client,
            """
            SELECT engine, comment, create_table_query, total_rows, total_bytes
            FROM system.tables
            WHERE database = {db:String} AND name = {t:String}
            LIMIT 1
            """,
            {"db": db, "t": table},
        )
        if not table_rows.result_rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "TABLE_NOT_FOUND",
                    "message": f"Table {db}.{table} does not exist on this cluster.",
                },
            )
        row = table_rows.result_rows[0]
        engine, comment, create_sql, total_rows, total_bytes = row

        col_rows = await _query(
            client,
            """
            SELECT
                name,
                type,
                default_kind,
                default_expression,
                comment,
                is_in_primary_key,
                is_in_partition_key,
                is_in_sorting_key
            FROM system.columns
            WHERE database = {db:String} AND table = {t:String}
            ORDER BY position
            """,
            {"db": db, "t": table},
        )
    except HTTPException:
        raise
    except ExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "SCHEMA_READ_FAILED", "message": str(exc)},
        ) from None
    finally:
        await safe_close(client)

    columns = [
        ColumnOut(
            name=c[0],
            type=c[1],
            default_kind=(c[2] or None) if isinstance(c[2], str) else None,
            default_expression=(c[3] or None) if isinstance(c[3], str) else None,
            comment=(c[4] or None) if isinstance(c[4], str) else None,
            is_in_primary_key=bool(c[5]),
            is_in_partition_key=bool(c[6]),
            is_in_sorting_key=bool(c[7]),
        )
        for c in col_rows.result_rows
    ]

    return TableDetailOut(
        database=db,
        name=table,
        engine=engine,
        comment=comment or None,
        create_table_query=create_sql,
        total_rows=total_rows,
        total_bytes=total_bytes,
        columns=columns,
    )
