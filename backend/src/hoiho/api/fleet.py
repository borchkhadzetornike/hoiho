"""GET /fleet — cross-cluster status overview.

Concurrent per-cluster probe with a hard per-cluster timeout
(``HOIHO_FLEET_CLUSTER_TIMEOUT_SECS``, default 2s). One slow or dead
cluster must never block the dashboard. Exceptions become ``down`` status
with a scrubbed error message; the endpoint itself always returns 200 with
one row per active cluster.

Status taxonomy is pinned in ``docs/journal.md`` under "slice 7 status
taxonomy". Briefly:

- ``healthy``  — probe ok and every signal clean
- ``degraded`` — probe ok but at least one signal off
- ``down``     — probe failed (timeout / conn refused / auth / TLS / CH error)

Signals (all read from ``system.*``):

- readonly replicas count (``system.replicas`` where is_readonly=1)
- replication-queue max num_tries (``system.replication_queue``)
- stuck mutation count (``system.mutations`` where is_done=0 and older than 15min)

The ``stale`` status is client-side only (time-since-last-poll) and never
surfaces here.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.deps import get_session, require_password_change_done
from hoiho.clickhouse.executor import (
    ExecutionError,
    open_readonly_client,
    safe_close,
)
from hoiho.config import get_settings
from hoiho.db.models import Cluster, User

router = APIRouter(prefix="/fleet", tags=["fleet"])


# ---------- thresholds (pinned in journal) ----------

_QUEUE_MAX_TRIES_THRESHOLD = 10
_STUCK_MUTATION_MINUTES = 15


# ---------- meta-query filter ----------
#
# Fleet rollups sum ``system.processes`` row counts across clusters, but
# hoiho's own probes sit in that table too (every signal query IS a
# ``system.*`` read). Counting them would inflate "active queries" by the
# number of clusters times the number of signals every poll. Mirror the
# slice-8 node-detail panel filter so counts exclude meta-queries.
_META_QUERY_FILTER = " AND ".join(
    f"query NOT LIKE '%FROM {table}%'"
    for table in (
        "system.processes",
        "system.clusters",
        "system.replicas",
        "system.replication_queue",
        "system.mutations",
        "system.parts",
        "system.asynchronous_metrics",
        "system.metrics",
    )
)


# ---------- response models ----------


FleetStatus = Literal["healthy", "degraded", "down"]


class FleetChecks(BaseModel):
    replicas_readonly: int = Field(
        0, description="Count of rows in system.replicas with is_readonly=1."
    )
    queue_max_num_tries: int = Field(
        0, description="max(num_tries) across system.replication_queue; 0 if queue empty."
    )
    mutations_stuck: int = Field(
        0,
        description=(
            "Count of system.mutations with is_done=0 AND create_time older than "
            f"{_STUCK_MUTATION_MINUTES} min."
        ),
    )
    probe_ms: int | None = Field(
        None, description="Wall-clock ms for the SELECT 1 probe; null if probe failed."
    )


class FleetClusterOut(BaseModel):
    id: str
    name: str
    tier: str
    ro_url: str
    status: FleetStatus
    checks: FleetChecks
    error: str | None = Field(
        None, description="One-line scrubbed driver/setup message when status=down."
    )
    reasons: list[str] = Field(
        default_factory=list,
        description="When status=degraded, the specific signals that tripped.",
    )
    checked_at: datetime = Field(
        ..., description="Server timestamp of this fetch (for UI 'Xs ago' display)."
    )


class FleetRollups(BaseModel):
    """Fleet-wide operational sums across clusters whose probe succeeded.

    Clusters in ``down`` contribute 0 to each metric — the signal is
    unavailable, not negative. Per-signal failure inside a successful
    probe also contributes 0 (mirrors the slice-7 fleet-probe rule).
    """

    active_queries: int = Field(0, description="Sum of non-meta system.processes rows.")
    nodes: int = Field(
        0,
        description=(
            "Sum of distinct host_name in system.clusters across OK-probe clusters. "
            "Replicas in the same shard count separately."
        ),
    )
    bytes_on_disk: int = Field(
        0, description="Sum of system.parts.bytes_on_disk where active=1."
    )
    stuck_mutations: int = Field(
        0,
        description=(
            "Sum of mutations_stuck across OK-probe clusters "
            f"(is_done=0 AND create_time older than {_STUCK_MUTATION_MINUTES} min)."
        ),
    )


class FleetOut(BaseModel):
    clusters: list[FleetClusterOut]
    total: int
    healthy: int
    degraded: int
    down: int
    rollups: FleetRollups = Field(
        default_factory=FleetRollups,
        description="Fleet-wide sums across clusters that responded to probe.",
    )


# ---------- route ----------


@router.get("", response_model=FleetOut)
async def fleet(
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FleetOut:
    """Return status for every active cluster. Never blocks, never raises."""
    active_clusters = (
        (await session.execute(select(Cluster).where(Cluster.is_active).order_by(Cluster.name)))
        .scalars()
        .all()
    )

    if not active_clusters:
        return FleetOut(clusters=[], total=0, healthy=0, degraded=0, down=0)

    timeout = float(get_settings().fleet_cluster_timeout_secs)

    # Fire one coroutine per cluster, gather with return_exceptions so one
    # dead cluster doesn't poison the others. Each coroutine has its own
    # outer asyncio.wait_for wrapping the entire probe; even if the driver
    # misses its internal timeout, we stop waiting at ``timeout`` seconds.
    results = await asyncio.gather(
        *(_probe_cluster(c, timeout_secs=timeout) for c in active_clusters),
        return_exceptions=True,
    )

    clusters_out: list[FleetClusterOut] = []
    # Rollups accumulate across clusters whose probe succeeded. Down or
    # exception-raising clusters contribute 0 — per slice-7 "failed signal
    # counts as 0, not 'unknown'" rule.
    rollups = FleetRollups()
    for cluster, result in zip(active_clusters, results, strict=True):
        if isinstance(result, BaseException):
            # Defensive — should not happen because _probe_cluster catches
            # everything internally. If it does, treat it as down with a
            # scrubbed message so the endpoint still returns 200.
            clusters_out.append(
                _down_row(cluster, f"internal error: {type(result).__name__}")
            )
            continue
        clusters_out.append(_to_out(cluster, result))
        if result.ok:
            rollups = FleetRollups(
                active_queries=rollups.active_queries + result.active_queries,
                nodes=rollups.nodes + result.nodes,
                bytes_on_disk=rollups.bytes_on_disk + result.bytes_on_disk,
                stuck_mutations=rollups.stuck_mutations + result.mutations_stuck,
            )

    by_status = {"healthy": 0, "degraded": 0, "down": 0}
    for c in clusters_out:
        by_status[c.status] += 1
    return FleetOut(
        clusters=clusters_out,
        total=len(clusters_out),
        healthy=by_status["healthy"],
        degraded=by_status["degraded"],
        down=by_status["down"],
        rollups=rollups,
    )


# ---------- per-cluster probe ----------


@dataclass(frozen=True, slots=True)
class _ProbeResult:
    ok: bool
    probe_ms: int | None
    replicas_readonly: int
    queue_max_num_tries: int
    mutations_stuck: int
    # Rollup-only signals. Not surfaced per-cluster in the response — they
    # contribute to the fleet-wide summary tile. On ``ok=False`` these are
    # zero and the cluster simply doesn't contribute to the sums.
    active_queries: int
    nodes: int
    bytes_on_disk: int
    error: str | None
    reasons: list[str]


async def _probe_cluster(cluster: Cluster, *, timeout_secs: float) -> _ProbeResult:
    """Run the probe with a hard outer timeout; never raise."""
    try:
        return await asyncio.wait_for(
            _probe_cluster_inner(cluster, timeout_secs=timeout_secs),
            timeout=timeout_secs + 0.5,  # small slack above the inner driver timeout
        )
    except asyncio.TimeoutError:
        return _ProbeResult(
            ok=False,
            probe_ms=None,
            replicas_readonly=0,
            queue_max_num_tries=0,
            mutations_stuck=0,
            active_queries=0,
            nodes=0,
            bytes_on_disk=0,
            error=f"probe exceeded {timeout_secs}s.",
            reasons=[],
        )
    except Exception as exc:  # noqa: BLE001 — defence-in-depth
        return _ProbeResult(
            ok=False,
            probe_ms=None,
            replicas_readonly=0,
            queue_max_num_tries=0,
            mutations_stuck=0,
            active_queries=0,
            nodes=0,
            bytes_on_disk=0,
            error=f"{type(exc).__name__}: {_scrub(str(exc))}",
            reasons=[],
        )


async def _probe_cluster_inner(cluster: Cluster, *, timeout_secs: float) -> _ProbeResult:
    try:
        client = await open_readonly_client(cluster, timeout_secs=timeout_secs)
    except ExecutionError as exc:
        return _ProbeResult(
            ok=False,
            probe_ms=None,
            replicas_readonly=0,
            queue_max_num_tries=0,
            mutations_stuck=0,
            active_queries=0,
            nodes=0,
            bytes_on_disk=0,
            error=_scrub(str(exc)),
            reasons=[],
        )

    try:
        started = perf_counter()
        await client.query("SELECT 1")
        probe_ms = int((perf_counter() - started) * 1000)
    except Exception as exc:  # noqa: BLE001
        await safe_close(client)
        return _ProbeResult(
            ok=False,
            probe_ms=None,
            replicas_readonly=0,
            queue_max_num_tries=0,
            mutations_stuck=0,
            active_queries=0,
            nodes=0,
            bytes_on_disk=0,
            error=_scrub(str(exc)),
            reasons=[],
        )

    # At this point probe is OK. Run per-cluster signal queries concurrently
    # against this same client. On individual failure, the signal defaults
    # to 0 and (for status signals) a reason is added — we don't escalate
    # to ``down`` because the probe itself succeeded. The last three are
    # rollup-only signals: they feed fleet-wide sums, not per-cluster
    # status.
    try:
        (
            ro,
            queue,
            stuck,
            active_queries,
            nodes,
            bytes_on_disk,
        ) = await asyncio.gather(
            _query_scalar_or_zero(
                client,
                "SELECT count() FROM system.replicas WHERE is_readonly = 1",
            ),
            _query_scalar_or_zero(
                client,
                "SELECT coalesce(max(num_tries), 0) FROM system.replication_queue",
            ),
            _query_scalar_or_zero(
                client,
                (
                    "SELECT count() FROM system.mutations WHERE is_done = 0 "
                    f"AND create_time < now() - INTERVAL {_STUCK_MUTATION_MINUTES} MINUTE"
                ),
            ),
            _query_scalar_or_zero(
                client,
                f"SELECT count() FROM system.processes WHERE {_META_QUERY_FILTER}",
            ),
            _query_scalar_or_zero(
                client,
                "SELECT count(DISTINCT host_name) FROM system.clusters",
            ),
            _query_scalar_or_zero(
                client,
                "SELECT coalesce(sum(bytes_on_disk), 0) FROM system.parts WHERE active = 1",
            ),
        )
    finally:
        await safe_close(client)

    reasons: list[str] = []
    if ro > 0:
        reasons.append(f"{ro} readonly replica(s)")
    if queue >= _QUEUE_MAX_TRIES_THRESHOLD:
        reasons.append(f"replication queue max_num_tries={queue}")
    if stuck > 0:
        reasons.append(f"{stuck} mutation(s) stuck > {_STUCK_MUTATION_MINUTES} min")

    return _ProbeResult(
        ok=True,
        probe_ms=probe_ms,
        replicas_readonly=ro,
        queue_max_num_tries=queue,
        mutations_stuck=stuck,
        active_queries=active_queries,
        nodes=nodes,
        bytes_on_disk=bytes_on_disk,
        error=None,
        reasons=reasons,
    )


async def _query_scalar_or_zero(client: Any, sql: str) -> int:
    """Run ``sql``, return its single scalar as int. On any error, return 0.

    The signal queries are best-effort: system.replicas doesn't exist if the
    CH instance has never seen a replicated table, system.replication_queue
    is empty on fresh clusters, etc. A per-query failure shouldn't flip a
    cluster to ``down`` — it just means that particular signal is
    unavailable. Individual failures here don't surface to the caller; the
    net effect is "signal counted as 0".
    """
    try:
        r = await client.query(sql)
        rows = r.result_rows
        if not rows:
            return 0
        value = rows[0][0]
        return int(value) if value is not None else 0
    except Exception:  # noqa: BLE001
        return 0


# ---------- helpers ----------


def _to_out(cluster: Cluster, result: _ProbeResult) -> FleetClusterOut:
    if not result.ok:
        return _down_row(cluster, result.error or "probe failed")
    status: FleetStatus = "degraded" if result.reasons else "healthy"
    return FleetClusterOut(
        id=str(cluster.id),
        name=cluster.name,
        tier=cluster.tier,
        ro_url=cluster.ro_url,
        status=status,
        checks=FleetChecks(
            replicas_readonly=result.replicas_readonly,
            queue_max_num_tries=result.queue_max_num_tries,
            mutations_stuck=result.mutations_stuck,
            probe_ms=result.probe_ms,
        ),
        error=None,
        reasons=result.reasons,
        checked_at=datetime.now(timezone.utc),
    )


def _down_row(cluster: Cluster, error: str) -> FleetClusterOut:
    return FleetClusterOut(
        id=str(cluster.id),
        name=cluster.name,
        tier=cluster.tier,
        ro_url=cluster.ro_url,
        status="down",
        checks=FleetChecks(),
        error=error,
        reasons=[],
        checked_at=datetime.now(timezone.utc),
    )


def _scrub(message: str) -> str:
    return " ".join(message.split())[:300]
