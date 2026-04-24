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
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.api.deps import get_session, require_password_change_done
from hoiho.auth.audit import write_audit
from hoiho.clickhouse.executor import (
    ExecutionError,
    open_readonly_client,
    safe_close,
)
from hoiho.config import get_settings
from hoiho.db.models import (
    AuditEventType,
    AuditLog,
    Cluster,
    ClusterProbeHistory,
    ClusterStatusSnapshot,
    User,
)

router = APIRouter(prefix="/fleet", tags=["fleet"])


# ---------- thresholds (pinned in journal) ----------

_QUEUE_MAX_TRIES_THRESHOLD = 10
_STUCK_MUTATION_MINUTES = 15
# Sparkline buffer depth. Pinned in the brief ("last 30 probe values per
# cluster"). Changing this is a UX decision, not a code tweak — bump only
# with an explicit journal entry.
_PROBE_HISTORY_LIMIT = 30
# Number of recent cluster_status_changed events to surface on /fleet.
_RECENT_CHANGES_LIMIT = 10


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
    probe_ms_history: list[int | None] = Field(
        default_factory=list,
        description=(
            f"Last {_PROBE_HISTORY_LIMIT} probe_ms values for the sparkline, "
            "oldest-first. null = failed probe — rendered as a broken segment."
        ),
    )
    queue_retries_history: list[int | None] = Field(
        default_factory=list,
        description=(
            f"Last {_PROBE_HISTORY_LIMIT} max(num_tries) values for the sparkline, "
            "oldest-first. null = failed probe."
        ),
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


class FleetRecentChange(BaseModel):
    """One committed cluster_status_changed event.

    Sourced from ``audit_log`` filtered by ``event_type='cluster_status_changed'``.
    The frontend uses ``cluster_id`` as the overview link target and ``from_status``/
    ``to_status`` to render the transition arrow.
    """

    at: datetime
    cluster_id: str
    cluster_name: str
    from_status: FleetStatus
    to_status: FleetStatus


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
    recent_changes: list[FleetRecentChange] = Field(
        default_factory=list,
        description=(
            f"Last {_RECENT_CHANGES_LIMIT} cluster status transitions, newest-first. "
            "Sourced from audit_log. Empty on a fresh install."
        ),
    )


# ---------- route ----------


@router.get("", response_model=FleetOut)
async def fleet(
    _user: Annotated[User, Depends(require_password_change_done)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FleetOut:
    """Return status for every active cluster. Never blocks, never raises.

    Side effects (Group 3 of the fleet improvement pass):
    - Upserts ``cluster_status_snapshots`` with current status + pending flap buffer.
    - Emits ``CLUSTER_STATUS_CHANGED`` audit events on committed transitions
      (two-probe gate — see ``_resolve_transition``).
    - Inserts one ``cluster_probe_history`` row per cluster per request;
      trims to the most recent :data:`_PROBE_HISTORY_LIMIT` per cluster.

    These writes all share the request session; ``get_session``'s commit
    runs on normal return.
    """
    active_clusters = (
        (await session.execute(select(Cluster).where(Cluster.is_active).order_by(Cluster.name)))
        .scalars()
        .all()
    )

    if not active_clusters:
        # No active clusters — still surface recent_changes from audit_log
        # so operators revisiting a paused environment see the historical
        # record rather than an empty dashboard.
        return FleetOut(
            clusters=[],
            total=0,
            healthy=0,
            degraded=0,
            down=0,
            recent_changes=await _load_recent_changes(session),
        )

    timeout = float(get_settings().fleet_cluster_timeout_secs)

    # Fire one coroutine per cluster, gather with return_exceptions so one
    # dead cluster doesn't poison the others. Each coroutine has its own
    # outer asyncio.wait_for wrapping the entire probe; even if the driver
    # misses its internal timeout, we stop waiting at ``timeout`` seconds.
    results = await asyncio.gather(
        *(_probe_cluster(c, timeout_secs=timeout) for c in active_clusters),
        return_exceptions=True,
    )

    # Normalize any leaked exception into a synthetic down _ProbeResult so
    # the rest of this handler operates on a single shape. Defensive —
    # _probe_cluster already catches everything.
    pairs: list[tuple[Cluster, _ProbeResult]] = []
    for cluster, r in zip(active_clusters, results, strict=True):
        if isinstance(r, BaseException):
            pairs.append(
                (
                    cluster,
                    _synthetic_down_result(f"internal error: {type(r).__name__}"),
                )
            )
        else:
            pairs.append((cluster, r))

    # ---- Group 3: persist status + history, emit transitions ----
    await _persist_state_and_emit_transitions(session, pairs)

    # With inserts flushed, trim each cluster's probe_history tail to the
    # rolling limit. Cheap: per-cluster DELETE with an exclusion subquery,
    # not a table-wide scan.
    await _cleanup_probe_history(session, [c.id for c, _ in pairs])

    # Batch-load the last N rows per cluster in one query (window function).
    histories = await _load_recent_histories(session, [c.id for c, _ in pairs])

    # Build the response rows with sparklines attached.
    clusters_out: list[FleetClusterOut] = []
    rollups = FleetRollups()
    for cluster, result in pairs:
        history = histories.get(cluster.id, [])
        clusters_out.append(_to_out(cluster, result, history))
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
        recent_changes=await _load_recent_changes(session),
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


def _to_out(
    cluster: Cluster,
    result: _ProbeResult,
    history: list[ClusterProbeHistory],
) -> FleetClusterOut:
    """Render a cluster's probe + persisted history into the response shape.

    ``history`` is ordered oldest → newest (the sparkline reads left →
    right). A cluster with no persisted history yet (e.g. this is the
    very first probe after registration) gets empty sparkline arrays —
    the frontend treats empty as "nothing to draw yet", distinct from
    all-null (probe has failed 30 times in a row).
    """
    probe_ms_history = [h.probe_ms for h in history]
    queue_retries_history = [h.queue_retries_max for h in history]
    if not result.ok:
        return _down_row(
            cluster,
            result.error or "probe failed",
            probe_ms_history=probe_ms_history,
            queue_retries_history=queue_retries_history,
        )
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
        probe_ms_history=probe_ms_history,
        queue_retries_history=queue_retries_history,
    )


def _down_row(
    cluster: Cluster,
    error: str,
    *,
    probe_ms_history: list[int | None] | None = None,
    queue_retries_history: list[int | None] | None = None,
) -> FleetClusterOut:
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
        probe_ms_history=probe_ms_history or [],
        queue_retries_history=queue_retries_history or [],
    )


def _scrub(message: str) -> str:
    return " ".join(message.split())[:300]


def _synthetic_down_result(error: str) -> _ProbeResult:
    """Convert a bubbled-up asyncio.gather exception into a down result."""
    return _ProbeResult(
        ok=False,
        probe_ms=None,
        replicas_readonly=0,
        queue_max_num_tries=0,
        mutations_stuck=0,
        active_queries=0,
        nodes=0,
        bytes_on_disk=0,
        error=error,
        reasons=[],
    )


def _derive_status(result: _ProbeResult) -> FleetStatus:
    if not result.ok:
        return "down"
    return "degraded" if result.reasons else "healthy"


# ---------- Group 3: state persistence + transition detection ----------


async def _persist_state_and_emit_transitions(
    session: AsyncSession,
    pairs: list[tuple[Cluster, _ProbeResult]],
) -> None:
    """Upsert snapshots, emit CLUSTER_STATUS_CHANGED events, insert probe history.

    Transition rules (pinned in Group 3 of the fleet-pass brief):

    - First probe after startup (no snapshot row): insert snapshot, no event.
    - current == snapshot.status: stable. Clear any stale pending_status.
    - current != snapshot.status:
        * pending_status == current: second consecutive observation of the
          new status — commit the transition (emit event, update status,
          clear pending).
        * otherwise: stage current as pending. No event yet.

    This is the two-probe flap mitigation: a single blip-down between two
    healthy probes emits zero events.
    """
    cluster_ids = [c.id for c, _ in pairs]
    existing = (
        await session.execute(
            select(ClusterStatusSnapshot).where(
                ClusterStatusSnapshot.cluster_id.in_(cluster_ids)
            )
        )
    ).scalars().all()
    snapshots_by_id: dict[UUID, ClusterStatusSnapshot] = {
        s.cluster_id: s for s in existing
    }

    for cluster, result in pairs:
        current = _derive_status(result)
        snapshot = snapshots_by_id.get(cluster.id)

        if snapshot is None:
            # First-probe rule — record the snapshot, no transition event.
            session.add(
                ClusterStatusSnapshot(
                    cluster_id=cluster.id,
                    status=current,
                    pending_status=None,
                )
            )
        elif current == snapshot.status:
            # Stable. Reset any abortive pending transition.
            if snapshot.pending_status is not None:
                snapshot.pending_status = None
        else:
            # Differs from the committed status. Apply the two-probe gate.
            if snapshot.pending_status == current:
                # Second consecutive observation — commit the transition.
                previous_status = snapshot.status
                snapshot.status = current
                snapshot.pending_status = None
                await write_audit(
                    session,
                    event_type=AuditEventType.CLUSTER_STATUS_CHANGED.value,
                    # Transitions are system-emitted, not user-driven — no
                    # actor. IP / user-agent are meaningless here.
                    actor_user_id=None,
                    detail={
                        "cluster_id": str(cluster.id),
                        "cluster_name": cluster.name,
                        "from_status": previous_status,
                        "to_status": current,
                    },
                )
            else:
                snapshot.pending_status = current

        # Probe history: one row per cluster per request. probe_ms is
        # already None on a failed probe; queue_retries_max is None only
        # when the probe itself failed (otherwise it's the last known
        # reading — 0 is a legitimate value, do not coerce).
        session.add(
            ClusterProbeHistory(
                cluster_id=cluster.id,
                probe_ms=result.probe_ms,
                queue_retries_max=(
                    result.queue_max_num_tries if result.ok else None
                ),
            )
        )

    # Flush so the history inserts are present for the cleanup step that
    # follows in the same request.
    await session.flush()


async def _cleanup_probe_history(
    session: AsyncSession, cluster_ids: list[UUID]
) -> None:
    """Trim each cluster's probe_history to the :data:`_PROBE_HISTORY_LIMIT`
    most recent rows. Runs once per ``/fleet`` request — not on a timer.

    The subquery selects ids to keep (newest-first, limited); the outer
    DELETE removes everything else for this cluster. Uses the
    ``(cluster_id, probed_at DESC)`` index from migration 0005 so both the
    SELECT and DELETE stay on a narrow index range scan.
    """
    for cluster_id in cluster_ids:
        keep_ids_subq = (
            select(ClusterProbeHistory.id)
            .where(ClusterProbeHistory.cluster_id == cluster_id)
            .order_by(ClusterProbeHistory.probed_at.desc())
            .limit(_PROBE_HISTORY_LIMIT)
            .scalar_subquery()
        )
        await session.execute(
            delete(ClusterProbeHistory).where(
                ClusterProbeHistory.cluster_id == cluster_id,
                ClusterProbeHistory.id.notin_(keep_ids_subq),
            )
        )


async def _load_recent_histories(
    session: AsyncSession, cluster_ids: list[UUID]
) -> dict[UUID, list[ClusterProbeHistory]]:
    """Return the last N probe_history rows per cluster, ordered oldest-first.

    After ``_cleanup_probe_history`` we know every cluster has at most
    :data:`_PROBE_HISTORY_LIMIT` rows, so a simple ``IN (...)`` select
    plus group-by-cluster in Python is sufficient. The
    ``(cluster_id, probed_at DESC)`` index makes the read cheap.
    """
    if not cluster_ids:
        return {}
    rows = (
        await session.execute(
            select(ClusterProbeHistory)
            .where(ClusterProbeHistory.cluster_id.in_(cluster_ids))
            .order_by(
                ClusterProbeHistory.cluster_id,
                ClusterProbeHistory.probed_at.asc(),
            )
        )
    ).scalars().all()
    out: dict[UUID, list[ClusterProbeHistory]] = {cid: [] for cid in cluster_ids}
    for row in rows:
        out[row.cluster_id].append(row)
    return out


async def _load_recent_changes(session: AsyncSession) -> list[FleetRecentChange]:
    """Read the last :data:`_RECENT_CHANGES_LIMIT` CLUSTER_STATUS_CHANGED
    audit events, newest-first.

    Reuses the existing ``audit_log`` store (no new events table). The
    ``(event_type, at)`` composite index from migration 0003 keeps this
    on an index range scan. If the ``detail`` shape is ever malformed
    (shouldn't happen — we wrote it ourselves in this endpoint) the row
    is silently skipped rather than blowing up the whole response.
    """
    rows = (
        await session.execute(
            select(AuditLog)
            .where(AuditLog.event_type == AuditEventType.CLUSTER_STATUS_CHANGED.value)
            .order_by(AuditLog.at.desc())
            .limit(_RECENT_CHANGES_LIMIT)
        )
    ).scalars().all()
    out: list[FleetRecentChange] = []
    for row in rows:
        detail = row.detail or {}
        cluster_id = detail.get("cluster_id")
        cluster_name = detail.get("cluster_name")
        from_status = detail.get("from_status")
        to_status = detail.get("to_status")
        if not (cluster_id and cluster_name and from_status and to_status):
            continue
        try:
            out.append(
                FleetRecentChange(
                    at=row.at,
                    cluster_id=cluster_id,
                    cluster_name=cluster_name,
                    from_status=from_status,
                    to_status=to_status,
                )
            )
        except ValueError:
            # Status no longer matches the Literal — skip defensively.
            continue
    return out
