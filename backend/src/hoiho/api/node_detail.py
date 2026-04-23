"""Cluster overview (L2) + per-node detail (L3) endpoints.

Same panel-isolation pattern as `/fleet`: every panel is fetched
concurrently with `asyncio.gather(..., return_exceptions=True)`. A failed
panel becomes ``{panel}: null, {panel}_error: "..."``; the endpoint
itself always returns 200. The healthy panels render; the broken ones
show a per-panel error in the UI without taking down the page.

ADR-0008 compliance: every signal goes through `system.*`. No SHOW.

Multi-replica routing note (v1 limitation, journal-flagged): we query
the cluster's configured `ro_url` endpoint. On a multi-replica setup
that endpoint is one replica; per-node L3 data ("merges on host X") is
what the *connected* replica reports. To truly route a query to a
non-local replica we'd need `remote()` or per-host clients — out of v1
scope. The host URL parameter is validated against `system.clusters`
membership so users can only navigate to hosts the cluster actually
knows; the data they see is what the connected replica can answer.
"""

from __future__ import annotations

import asyncio
import re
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
from hoiho.config import get_settings
from hoiho.db.models import User

router = APIRouter(prefix="/clusters", tags=["overview"])


# ---------- shared helpers ----------


def _timeout_secs() -> float:
    # Slightly more generous than the 2s fleet timeout — overview/L3
    # queries are richer and may legitimately take a beat. Clamped to
    # `fleet_cluster_timeout_secs * 5` (matches the schema endpoint).
    return float(get_settings().fleet_cluster_timeout_secs) * 5


async def _ensure_cluster_active(session: AsyncSession, cluster_id: UUID) -> Any:
    cluster = await _require_cluster(session, cluster_id)
    if not cluster.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CLUSTER_INACTIVE",
                "message": "This cluster is soft-deleted; reactivate it first.",
            },
        )
    return cluster


def _scrub(message: str) -> str:
    return " ".join(message.split())[:300]


async def _query_or_error(client: Any, sql: str) -> tuple[Any, str | None]:
    """Run a hoiho-internal SELECT. Returns (result, None) on success,
    (None, error_message) on failure. Single-call panel isolation primitive.
    """
    try:
        return (await client.query(sql), None)
    except Exception as exc:  # noqa: BLE001
        return (None, _scrub(str(exc)))


# ============================================================================
# L2 — cluster overview
# ============================================================================


class NodeRow(BaseModel):
    cluster: str
    shard_num: int
    replica_num: int
    host_name: str
    host_address: str
    port: int
    is_local: bool


class ReplicationSummary(BaseModel):
    readonly_replicas: int = 0
    queue_size: int = 0
    queue_max_num_tries: int = 0
    stuck_mutations: int = 0


class ProcessRow(BaseModel):
    query_id: str
    user: str
    elapsed_sec: float
    initial_query_id: str | None = None
    address: str | None = None
    query: str = Field(..., description="Truncated to 200 chars to bound payload size.")


class ResourcesSummary(BaseModel):
    uptime_secs: int | None = None
    memory_resident_bytes: int | None = None
    load_1min: float | None = None
    disk_total_bytes: int | None = None
    disk_available_bytes: int | None = None
    queries_running: int | None = None


class OverviewOut(BaseModel):
    cluster_id: str
    cluster_name: str
    nodes: list[NodeRow] | None = None
    nodes_error: str | None = None
    replication: ReplicationSummary | None = None
    replication_error: str | None = None
    processes: list[ProcessRow] | None = None
    processes_error: str | None = None
    resources: ResourcesSummary | None = None
    resources_error: str | None = None


@router.get("/{cluster_id}/overview", response_model=OverviewOut)
async def cluster_overview(
    cluster_id: UUID,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OverviewOut:
    cluster = await _ensure_cluster_active(session, cluster_id)
    timeout = _timeout_secs()

    try:
        client = await open_readonly_client(cluster, timeout_secs=timeout)
    except ExecutionError as exc:
        # Cluster unreachable → every panel is None with the same error.
        msg = _scrub(str(exc))
        return OverviewOut(
            cluster_id=str(cluster.id),
            cluster_name=cluster.name,
            nodes_error=msg,
            replication_error=msg,
            processes_error=msg,
            resources_error=msg,
        )

    try:
        # Fan out the four panels concurrently. Each helper returns
        # (value, error|None); we never raise out of this gather.
        nodes_r, repl_r, procs_r, res_r = await asyncio.gather(
            _panel_nodes(client),
            _panel_replication(client),
            _panel_processes(client),
            _panel_resources(client),
        )
    finally:
        await safe_close(client)

    return OverviewOut(
        cluster_id=str(cluster.id),
        cluster_name=cluster.name,
        nodes=nodes_r[0],
        nodes_error=nodes_r[1],
        replication=repl_r[0],
        replication_error=repl_r[1],
        processes=procs_r[0],
        processes_error=procs_r[1],
        resources=res_r[0],
        resources_error=res_r[1],
    )


async def _panel_nodes(client: Any) -> tuple[list[NodeRow] | None, str | None]:
    sql = """
        SELECT cluster, shard_num, replica_num,
               host_name, host_address, port, is_local
        FROM system.clusters
        ORDER BY cluster, shard_num, replica_num
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    return [
        NodeRow(
            cluster=r[0],
            shard_num=int(r[1]),
            replica_num=int(r[2]),
            host_name=r[3],
            host_address=r[4],
            port=int(r[5]),
            is_local=bool(r[6]),
        )
        for r in res.result_rows
    ], None


async def _panel_replication(
    client: Any,
) -> tuple[ReplicationSummary | None, str | None]:
    # Independent reads inside the panel: any one failure → just that
    # signal counted as 0, panel still returns. Mirrors fleet's per-signal
    # handling.
    ro, _ = await _query_or_error(
        client, "SELECT count() FROM system.replicas WHERE is_readonly = 1"
    )
    qsize, _ = await _query_or_error(
        client, "SELECT count() FROM system.replication_queue"
    )
    qmax, _ = await _query_or_error(
        client,
        "SELECT coalesce(max(num_tries), 0) FROM system.replication_queue",
    )
    stuck, _ = await _query_or_error(
        client,
        (
            "SELECT count() FROM system.mutations WHERE is_done = 0 "
            "AND create_time < now() - INTERVAL 15 MINUTE"
        ),
    )
    return ReplicationSummary(
        readonly_replicas=_scalar_int(ro),
        queue_size=_scalar_int(qsize),
        queue_max_num_tries=_scalar_int(qmax),
        stuck_mutations=_scalar_int(stuck),
    ), None


async def _panel_processes(
    client: Any,
) -> tuple[list[ProcessRow] | None, str | None]:
    sql = """
        SELECT query_id, user, elapsed,
               initial_query_id, toString(address) AS address,
               substring(query, 1, 200) AS query_short
        FROM system.processes
        WHERE query NOT LIKE '%FROM system.processes%'
          AND query NOT LIKE '%FROM system.clusters%'
          AND query NOT LIKE '%FROM system.replicas%'
          AND query NOT LIKE '%FROM system.replication_queue%'
          AND query NOT LIKE '%FROM system.mutations%'
          AND query NOT LIKE '%FROM system.asynchronous_metrics%'
          AND query NOT LIKE '%FROM system.metrics%'
        ORDER BY elapsed DESC
        LIMIT 50
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    return [
        ProcessRow(
            query_id=r[0],
            user=r[1],
            elapsed_sec=float(r[2]),
            initial_query_id=r[3] or None,
            address=r[4] or None,
            query=r[5],
        )
        for r in res.result_rows
    ], None


async def _panel_resources(
    client: Any,
) -> tuple[ResourcesSummary | None, str | None]:
    metrics_sql = """
        SELECT metric, value
        FROM system.asynchronous_metrics
        WHERE metric IN (
            'Uptime',
            'MemoryResident',
            'LoadAverage1',
            'FilesystemMainPathTotalBytes',
            'FilesystemMainPathAvailableBytes'
        )
    """
    am_res, am_err = await _query_or_error(client, metrics_sql)
    qrun_res, _ = await _query_or_error(
        client, "SELECT value FROM system.metrics WHERE metric = 'Query'"
    )

    if am_err is not None and qrun_res is None:
        return None, am_err

    metrics_by_name: dict[str, float] = {}
    if am_res is not None:
        for r in am_res.result_rows:
            metrics_by_name[str(r[0])] = float(r[1])

    return ResourcesSummary(
        uptime_secs=_int_or_none(metrics_by_name.get("Uptime")),
        memory_resident_bytes=_int_or_none(metrics_by_name.get("MemoryResident")),
        load_1min=metrics_by_name.get("LoadAverage1"),
        disk_total_bytes=_int_or_none(
            metrics_by_name.get("FilesystemMainPathTotalBytes")
        ),
        disk_available_bytes=_int_or_none(
            metrics_by_name.get("FilesystemMainPathAvailableBytes")
        ),
        queries_running=_scalar_int(qrun_res) if qrun_res is not None else None,
    ), None


# ============================================================================
# L3 — node detail
# ============================================================================


# Hostname allow-list, RFC-1123-ish: alphanumeric, dashes, dots, underscores.
# Capped at 254 to avoid pathological URLs. Less strict than
# validate_identifier (which forbids dots and dashes).
_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,253}$")


def _validate_hostname(host: str) -> None:
    if not _HOSTNAME_RE.match(host):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_HOSTNAME",
                "message": "Hostname must be ASCII alphanumeric + . _ - and ≤254 chars.",
            },
        )


class MergeRow(BaseModel):
    database: str
    table: str
    elapsed_sec: float
    progress: float
    num_parts: int | None = None
    bytes_read_uncompressed: int | None = None


class ReplicationQueueRow(BaseModel):
    type: str
    database: str | None = None
    table: str | None = None
    num_tries: int
    last_attempt_time: str | None = None
    last_exception: str | None = None


class ErrorRow(BaseModel):
    name: str
    code: int
    value: int
    last_error_time: str | None = None
    last_error_message: str | None = None
    remote: bool = False


class NodeMetrics(BaseModel):
    uptime_secs: int | None = None
    memory_resident_bytes: int | None = None
    load_1min: float | None = None
    disk_total_bytes: int | None = None
    disk_available_bytes: int | None = None


class NodeDetailOut(BaseModel):
    cluster_id: str
    cluster_name: str
    host: str = Field(..., description="Validated against system.clusters membership.")
    is_local_replica: bool = Field(
        ...,
        description=(
            "True iff the connected server *is* the requested host. False means "
            "the requested host is in the cluster topology but the connected "
            "replica is a different one — the data shown is the connected "
            "replica's, not the requested host's."
        ),
    )
    merges: list[MergeRow] | None = None
    merges_error: str | None = None
    replication_queue: list[ReplicationQueueRow] | None = None
    replication_queue_error: str | None = None
    recent_errors: list[ErrorRow] | None = None
    recent_errors_error: str | None = None
    metrics: NodeMetrics | None = None
    metrics_error: str | None = None


@router.get("/{cluster_id}/nodes/{host}", response_model=NodeDetailOut)
async def node_detail(
    cluster_id: UUID,
    host: str,
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> NodeDetailOut:
    _validate_hostname(host)
    cluster = await _ensure_cluster_active(session, cluster_id)
    timeout = _timeout_secs()

    try:
        client = await open_readonly_client(cluster, timeout_secs=timeout)
    except ExecutionError as exc:
        # Cluster unreachable → 502; we have no node data to show.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "NODE_FETCH_FAILED", "message": _scrub(str(exc))},
        ) from None

    try:
        # First validate the host exists in this cluster's topology and find
        # whether the connected replica IS that host.
        nodes_res, _ = await _query_or_error(
            client,
            "SELECT host_name, is_local FROM system.clusters",
        )
        if nodes_res is None:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "code": "NODE_FETCH_FAILED",
                    "message": "Could not read system.clusters to validate host.",
                },
            )
        topo = {str(r[0]): bool(r[1]) for r in nodes_res.result_rows}
        if host not in topo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "NODE_NOT_FOUND",
                    "message": f"Host {host!r} is not in this cluster's topology.",
                },
            )
        is_local = topo[host]

        # Fan out the four detail panels.
        merges_r, queue_r, errors_r, metrics_r = await asyncio.gather(
            _panel_merges(client),
            _panel_replication_queue(client),
            _panel_recent_errors(client),
            _panel_node_metrics(client),
        )
    finally:
        await safe_close(client)

    return NodeDetailOut(
        cluster_id=str(cluster.id),
        cluster_name=cluster.name,
        host=host,
        is_local_replica=is_local,
        merges=merges_r[0],
        merges_error=merges_r[1],
        replication_queue=queue_r[0],
        replication_queue_error=queue_r[1],
        recent_errors=errors_r[0],
        recent_errors_error=errors_r[1],
        metrics=metrics_r[0],
        metrics_error=metrics_r[1],
    )


async def _panel_merges(client: Any) -> tuple[list[MergeRow] | None, str | None]:
    sql = """
        SELECT database, table, elapsed, progress,
               num_parts, bytes_read_uncompressed
        FROM system.merges
        ORDER BY elapsed DESC
        LIMIT 50
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    return [
        MergeRow(
            database=r[0],
            table=r[1],
            elapsed_sec=float(r[2]),
            progress=float(r[3]),
            num_parts=int(r[4]) if r[4] is not None else None,
            bytes_read_uncompressed=int(r[5]) if r[5] is not None else None,
        )
        for r in res.result_rows
    ], None


async def _panel_replication_queue(
    client: Any,
) -> tuple[list[ReplicationQueueRow] | None, str | None]:
    sql = """
        SELECT type, database, table, num_tries,
               toString(last_attempt_time) AS last_attempt_time,
               last_exception
        FROM system.replication_queue
        ORDER BY num_tries DESC, create_time DESC
        LIMIT 50
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    return [
        ReplicationQueueRow(
            type=r[0],
            database=r[1] or None,
            table=r[2] or None,
            num_tries=int(r[3]),
            last_attempt_time=r[4] or None,
            last_exception=(r[5] or None),
        )
        for r in res.result_rows
    ], None


async def _panel_recent_errors(
    client: Any,
) -> tuple[list[ErrorRow] | None, str | None]:
    sql = """
        SELECT name, code, value,
               toString(last_error_time) AS last_error_time,
               substring(last_error_message, 1, 300) AS last_error_message,
               remote
        FROM system.errors
        WHERE value > 0
        ORDER BY last_error_time DESC
        LIMIT 10
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    return [
        ErrorRow(
            name=r[0],
            code=int(r[1]),
            value=int(r[2]),
            last_error_time=r[3] or None,
            last_error_message=r[4] or None,
            remote=bool(r[5]),
        )
        for r in res.result_rows
    ], None


async def _panel_node_metrics(
    client: Any,
) -> tuple[NodeMetrics | None, str | None]:
    sql = """
        SELECT metric, value
        FROM system.asynchronous_metrics
        WHERE metric IN (
            'Uptime',
            'MemoryResident',
            'LoadAverage1',
            'FilesystemMainPathTotalBytes',
            'FilesystemMainPathAvailableBytes'
        )
    """
    res, err = await _query_or_error(client, sql)
    if err is not None:
        return None, err
    by_name = {str(r[0]): float(r[1]) for r in res.result_rows}
    return NodeMetrics(
        uptime_secs=_int_or_none(by_name.get("Uptime")),
        memory_resident_bytes=_int_or_none(by_name.get("MemoryResident")),
        load_1min=by_name.get("LoadAverage1"),
        disk_total_bytes=_int_or_none(by_name.get("FilesystemMainPathTotalBytes")),
        disk_available_bytes=_int_or_none(
            by_name.get("FilesystemMainPathAvailableBytes")
        ),
    ), None


# ---------- numeric helpers ----------


def _scalar_int(result: Any) -> int:
    if result is None:
        return 0
    rows = result.result_rows
    if not rows:
        return 0
    v = rows[0][0]
    return int(v) if v is not None else 0


def _int_or_none(v: Any) -> int | None:
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None
