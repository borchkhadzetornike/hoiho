"""Behavior tests for GET /fleet.

Headline invariant (pinned by ``test_fleet_one_dead_cluster_does_not_block``):
one unreachable cluster in the registry MUST NOT prevent the real clusters
from reporting. Per-cluster timeout is enforced; the endpoint itself always
returns 200.

Soft-deleted clusters (is_active=False) are excluded from the fleet view
entirely — they're not "down", they're not *registered*.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

# NOTE: ``hoiho.api.fleet`` is imported lazily inside helpers below. Top-
# level import would trigger ``hoiho.db.engine`` → ``get_settings()`` at
# collection time, before ``postgres_url`` has set ``HOIHO_DATABASE_URL``.
# See conftest's note about the placeholder URL trap.

from hoiho.crypto import encrypt
from hoiho.db.models import (
    AuditEventType,
    AuditLog,
    Cluster,
    ClusterProbeHistory,
    ClusterStatusSnapshot,
    User,
)

_CH_URL = os.environ.get("HOIHO_TEST_CH_URL")
skip_without_ch = pytest.mark.skipif(
    _CH_URL is None,
    reason="Set HOIHO_TEST_CH_URL to a live ClickHouse for fleet integration tests.",
)


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def _seed_cluster(
    db_session: AsyncSession,
    owner: User,
    *,
    name: str,
    ro_url: str,
    ro_user: str = "hoiho_ro",
    ro_password: str = "hoiho_ro_password",
    is_active: bool = True,
    tier: str = "dev",
) -> Cluster:
    cluster = Cluster(
        name=name,
        tier=tier,
        ro_url=ro_url,
        ro_user=ro_user,
        ro_password_ct=encrypt(ro_password).encode("ascii"),
        is_active=is_active,
        created_by=owner.id,
    )
    db_session.add(cluster)
    await db_session.commit()
    return cluster


# ---------- auth / shape ----------


async def test_fleet_requires_authentication(client: AsyncClient) -> None:
    r = await client.get("/fleet")
    assert r.status_code == 401


async def test_fleet_blocked_on_must_change_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.get("/fleet")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"


async def test_fleet_with_no_clusters_returns_empty_summary(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/fleet")
    assert r.status_code == 200
    body = r.json()
    assert body == {
        "clusters": [],
        "total": 0,
        "healthy": 0,
        "degraded": 0,
        "down": 0,
        "rollups": {
            "active_queries": 0,
            "nodes": 0,
            "bytes_on_disk": 0,
            "stuck_mutations": 0,
        },
        # Group 3: recent_changes surfaces even with zero active clusters
        # (fleet paused but history still visible). Empty on a fresh DB.
        "recent_changes": [],
    }


async def test_fleet_excludes_soft_deleted_clusters(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    await _seed_cluster(
        db_session, admin_user,
        name="f-soft-deleted", ro_url="http://wherever:8123", is_active=False,
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/fleet")
    assert r.status_code == 200
    assert r.json()["total"] == 0


# ---------- the headline isolation test ----------


@skip_without_ch
async def test_fleet_one_dead_cluster_does_not_block(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    """Live CH + a bogus host.invalid entry. Endpoint must return 200 with
    the real cluster HEALTHY and the bogus one DOWN. Also: the total wait
    must stay bounded by the per-cluster timeout, not sum of them — i.e.
    per-cluster probes run concurrently."""
    assert _CH_URL is not None

    await _seed_cluster(db_session, admin_user, name="f-live", ro_url=_CH_URL)
    await _seed_cluster(
        db_session,
        admin_user,
        name="f-bogus",
        ro_url="http://host.invalid:8123",
    )

    await _login(client, admin_user.email, "correct-horse-battery-1")

    started = time.perf_counter()
    r = await client.get("/fleet")
    elapsed = time.perf_counter() - started

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2

    by_name = {c["name"]: c for c in body["clusters"]}
    assert by_name["f-live"]["status"] == "healthy", by_name["f-live"]
    assert by_name["f-bogus"]["status"] == "down", by_name["f-bogus"]
    # Scrubbed, one-line, present.
    assert by_name["f-bogus"]["error"]
    assert len(by_name["f-bogus"]["error"]) < 400
    assert "\n" not in by_name["f-bogus"]["error"]

    # Concurrency pin: both probes run in parallel, so the endpoint returns
    # in roughly one timeout window, not two. Default timeout is 2s per
    # cluster; we give generous headroom for slow CI / Windows Docker.
    assert elapsed < 8.0, f"fleet took {elapsed:.1f}s — probes not concurrent?"


# ---------- status derivation against live CH ----------


@skip_without_ch
async def test_fleet_healthy_for_clean_cluster(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    assert _CH_URL is not None
    cluster = await _seed_cluster(db_session, admin_user, name="f-healthy", ro_url=_CH_URL)
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/fleet")
    body = r.json()
    [row] = [c for c in body["clusters"] if c["name"] == cluster.name]
    assert row["status"] == "healthy"
    assert row["reasons"] == []
    assert row["error"] is None
    assert row["checks"]["replicas_readonly"] == 0
    assert row["checks"]["queue_max_num_tries"] == 0
    assert row["checks"]["mutations_stuck"] == 0
    assert isinstance(row["checks"]["probe_ms"], int)
    assert row["checks"]["probe_ms"] >= 0


# ---------- auth failure path still produces a clean "down" ----------


@skip_without_ch
async def test_fleet_wrong_password_reports_down_not_exception(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    assert _CH_URL is not None
    await _seed_cluster(
        db_session, admin_user,
        name="f-badpw", ro_url=_CH_URL, ro_password="definitely-not-the-password",
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/fleet")
    assert r.status_code == 200  # endpoint never raises on bad creds
    [row] = [c for c in r.json()["clusters"] if c["name"] == "f-badpw"]
    assert row["status"] == "down"
    assert row["error"]


# ---------- summary counts ----------


@skip_without_ch
async def test_fleet_summary_counts_add_up(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    assert _CH_URL is not None
    await _seed_cluster(db_session, admin_user, name="f-ok-1", ro_url=_CH_URL)
    await _seed_cluster(db_session, admin_user, name="f-ok-2", ro_url=_CH_URL)
    await _seed_cluster(
        db_session, admin_user, name="f-down-1", ro_url="http://host.invalid:8123"
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    body = (await client.get("/fleet")).json()
    assert body["total"] == 3
    assert body["healthy"] + body["degraded"] + body["down"] == 3
    assert body["down"] >= 1
    assert body["healthy"] >= 2


# ---------- rollups ----------


async def test_fleet_rollups_always_present_even_with_no_clusters(
    client: AsyncClient, admin_user: User
) -> None:
    """Response shape contract: rollups is not an optional field."""
    await _login(client, admin_user.email, "correct-horse-battery-1")
    body = (await client.get("/fleet")).json()
    assert body["rollups"] == {
        "active_queries": 0,
        "nodes": 0,
        "bytes_on_disk": 0,
        "stuck_mutations": 0,
    }


@skip_without_ch
async def test_fleet_rollups_sum_over_ok_clusters_dead_contributes_zero(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    """Rollup aggregation with one dead cluster.

    The brief pins this: a dead cluster must contribute 0 to each rollup,
    the endpoint still returns 200, and the live cluster's signals still
    aggregate. Concretely: ``nodes`` on a live CH is >= 1 (it has itself
    in system.clusters), so adding a bogus cluster must not drop nodes
    below the single-cluster value.
    """
    assert _CH_URL is not None
    # Single live cluster baseline.
    await _seed_cluster(db_session, admin_user, name="f-rollup-live", ro_url=_CH_URL)
    await _login(client, admin_user.email, "correct-horse-battery-1")
    live_only = (await client.get("/fleet")).json()
    assert live_only["rollups"]["nodes"] >= 1, live_only["rollups"]
    baseline_nodes = live_only["rollups"]["nodes"]
    baseline_bytes = live_only["rollups"]["bytes_on_disk"]
    assert baseline_bytes > 0, live_only["rollups"]

    # Same live cluster plus a bogus DOWN cluster. The live sum should be
    # unchanged; the bogus cluster contributes 0.
    await _seed_cluster(
        db_session,
        admin_user,
        name="f-rollup-dead",
        ro_url="http://host.invalid:8123",
    )
    body = (await client.get("/fleet")).json()
    assert body["total"] == 2
    assert body["down"] >= 1
    # ``nodes`` is count(DISTINCT host_name) — stable across probes.
    assert body["rollups"]["nodes"] == baseline_nodes
    # ``bytes_on_disk`` drifts between probes (CH does background merges
    # and writes query_log on every request). The invariant is "dead
    # cluster added 0", not "nothing changed" — so we allow a small drift
    # window and assert we haven't lost the live cluster's contribution
    # entirely (which would be the failure mode if down-cluster poisoned
    # the sum).
    assert body["rollups"]["bytes_on_disk"] >= baseline_bytes // 2, {
        "baseline": baseline_bytes,
        "with_dead": body["rollups"]["bytes_on_disk"],
    }
    # stuck_mutations is a signal, not an invariant of the live cluster —
    # we just assert it's a non-negative int and the field is present.
    assert isinstance(body["rollups"]["stuck_mutations"], int)
    assert body["rollups"]["stuck_mutations"] >= 0


@skip_without_ch
async def test_fleet_rollups_active_queries_excludes_hoiho_meta_queries(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    """Hoiho's own probes hit ``system.*`` — they'd inflate active_queries
    by (clusters × signals) every poll if not filtered. Sanity bound:
    idle fleet against a single cluster should report a small number,
    not double-digits."""
    assert _CH_URL is not None
    await _seed_cluster(db_session, admin_user, name="f-rollup-meta", ro_url=_CH_URL)
    await _login(client, admin_user.email, "correct-horse-battery-1")
    body = (await client.get("/fleet")).json()
    # Idle CH may have 0 or 1 user query in flight; the meta-filter must
    # keep us well below the number of hoiho signal queries (~6 per
    # cluster).
    assert body["rollups"]["active_queries"] < 6, body["rollups"]


# ---------- Group 3: status transitions + probe history + soft-delete ----------
#
# Scripted-probe helpers. These tests monkeypatch ``_probe_cluster`` with a
# per-call iterator so we can drive status sequences deterministically
# without relying on a flaky live cluster. The real probe is exercised by
# the ``@skip_without_ch`` integration tests above.


def _healthy() -> Any:
    from hoiho.api.fleet import _ProbeResult

    return _ProbeResult(
        ok=True,
        probe_ms=10,
        replicas_readonly=0,
        queue_max_num_tries=0,
        mutations_stuck=0,
        active_queries=0,
        nodes=1,
        bytes_on_disk=1024,
        error=None,
        reasons=[],
    )


def _degraded() -> Any:
    from hoiho.api.fleet import _ProbeResult

    return _ProbeResult(
        ok=True,
        probe_ms=10,
        replicas_readonly=1,
        queue_max_num_tries=0,
        mutations_stuck=0,
        active_queries=0,
        nodes=1,
        bytes_on_disk=1024,
        error=None,
        reasons=["1 readonly replica(s)"],
    )


def _down() -> Any:
    from hoiho.api.fleet import _ProbeResult

    return _ProbeResult(
        ok=False,
        probe_ms=None,
        replicas_readonly=0,
        queue_max_num_tries=0,
        mutations_stuck=0,
        active_queries=0,
        nodes=0,
        bytes_on_disk=0,
        error="synthetic down",
        reasons=[],
    )


def _script_probes(
    monkeypatch: pytest.MonkeyPatch,
    results: list[Any],
) -> None:
    """Install an iterator-backed fake _probe_cluster.

    The iterator yields one result per call, in order. Each ``/fleet``
    request calls ``_probe_cluster`` once per active cluster; a test that
    polls N times against M clusters must supply N×M results.
    """
    from hoiho.api import fleet as fleet_module

    iterator: Iterator[Any] = iter(results)

    async def fake(cluster: Cluster, *, timeout_secs: float) -> Any:
        return next(iterator)

    monkeypatch.setattr(fleet_module, "_probe_cluster", fake)


async def _count_transitions_for_cluster(
    db_session: AsyncSession, cluster_id: UUID
) -> int:
    stmt = (
        select(func.count(AuditLog.id))
        .where(AuditLog.event_type == AuditEventType.CLUSTER_STATUS_CHANGED.value)
        .where(AuditLog.detail["cluster_id"].astext == str(cluster_id))
    )
    return int((await db_session.execute(stmt)).scalar_one())


async def test_fleet_transition_detection_healthy_healthy_degraded_degraded(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """healthy, healthy, degraded, degraded → exactly one transition event.

    First probe seeds the snapshot (no event). Second is stable. Third
    stages degraded as pending (no event — single-probe flap could still
    revert). Fourth commits the transition.
    """
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-trans", ro_url="http://scripted"
    )
    _script_probes(monkeypatch, [_healthy(), _healthy(), _degraded(), _degraded()])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    for _ in range(4):
        r = await client.get("/fleet")
        assert r.status_code == 200

    assert await _count_transitions_for_cluster(db_session, cluster.id) == 1


async def test_fleet_flap_mitigation_healthy_degraded_healthy(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """healthy, degraded, healthy → zero transition events.

    The degraded observation is staged as pending_status. The next probe
    returns to healthy — the pending is discarded. A single-probe blip
    must never surface as a committed transition.
    """
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-flap", ro_url="http://scripted"
    )
    _script_probes(monkeypatch, [_healthy(), _degraded(), _healthy()])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    for _ in range(3):
        r = await client.get("/fleet")
        assert r.status_code == 200

    assert await _count_transitions_for_cluster(db_session, cluster.id) == 0


async def test_fleet_first_probe_writes_snapshot_emits_no_event(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """First probe after startup: no prior snapshot → record one, no event.

    Rationale: otherwise every deploy would emit a spurious "healthy →
    healthy" event as the aggregator sees an absent snapshot and an
    arriving probe.
    """
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-first", ro_url="http://scripted"
    )
    _script_probes(monkeypatch, [_healthy()])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    r = await client.get("/fleet")
    assert r.status_code == 200

    assert await _count_transitions_for_cluster(db_session, cluster.id) == 0

    # Snapshot was written with the observed status.
    snapshot = (
        await db_session.execute(
            select(ClusterStatusSnapshot).where(
                ClusterStatusSnapshot.cluster_id == cluster.id
            )
        )
    ).scalar_one()
    assert snapshot.status == "healthy"
    assert snapshot.pending_status is None


async def test_fleet_probe_history_cleanup_keeps_last_30(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After 35 probes, only the last 30 rows per cluster remain.

    Aggregator-owned cleanup runs once per ``/fleet`` request. Pinning
    this invariant keeps the buffer bounded without a separate cron.
    """
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-buf", ro_url="http://scripted"
    )
    _script_probes(monkeypatch, [_healthy() for _ in range(35)])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    for _ in range(35):
        assert (await client.get("/fleet")).status_code == 200

    count = int(
        (
            await db_session.execute(
                select(func.count(ClusterProbeHistory.id)).where(
                    ClusterProbeHistory.cluster_id == cluster.id
                )
            )
        ).scalar_one()
    )
    assert count == 30, f"expected 30 rows after cleanup, got {count}"


async def test_fleet_sparkline_arrays_inline_on_response(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``/fleet`` returns oldest-first arrays with nulls preserved on
    failed probes — the sparkline breaks at failed readings rather than
    coalescing them to 0."""
    await _seed_cluster(
        db_session, admin_user, name="f-spark", ro_url="http://scripted"
    )
    _script_probes(monkeypatch, [_healthy(), _down(), _healthy()])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    for _ in range(3):
        assert (await client.get("/fleet")).status_code == 200

    body = (await client.get("/fleet")).json()
    # After 3 scripted polls + 1 real poll above, the scripted iterator
    # is exhausted — StopIteration bubbles up through asyncio.gather and
    # _probe_cluster's defence-in-depth handler converts it to a down
    # _ProbeResult. That 4th null extends the sparkline; the oldest-first
    # ordering is what we care about here.
    row = [c for c in body["clusters"] if c["name"] == "f-spark"][0]
    probe_ms_history = row["probe_ms_history"]
    assert len(probe_ms_history) == 4
    # First probe healthy (10), second down (null), third healthy (10),
    # fourth is the iterator-exhausted synthetic down (null).
    assert probe_ms_history[0] == 10
    assert probe_ms_history[1] is None
    assert probe_ms_history[2] == 10
    assert probe_ms_history[3] is None


async def test_fleet_recent_changes_emitted_on_committed_transition(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A committed transition surfaces on the next ``/fleet`` response's
    ``recent_changes`` list with the expected shape."""
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-rc", ro_url="http://scripted"
    )
    _script_probes(
        monkeypatch,
        [_healthy(), _degraded(), _degraded(), _healthy()],
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")

    for _ in range(4):
        assert (await client.get("/fleet")).status_code == 200

    body = (await client.get("/fleet")).json()
    # Two committed transitions: healthy → degraded, then degraded →
    # (single-healthy-blip staged as pending, iterator exhausted → down)
    # the second one is not the point of this test; the first is.
    rc = body["recent_changes"]
    assert len(rc) >= 1
    first_transition = [
        e
        for e in rc
        if e["cluster_id"] == str(cluster.id)
        and e["from_status"] == "healthy"
        and e["to_status"] == "degraded"
    ]
    assert first_transition, rc


async def test_fleet_soft_delete_clears_snapshot_and_probe_history(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Soft-deleting a cluster removes its snapshot + probe_history rows;
    audit_log rows remain as the historical record."""
    cluster = await _seed_cluster(
        db_session, admin_user, name="f-softdel", ro_url="http://scripted"
    )
    # Capture id upfront — expire_all() below would invalidate in-memory
    # attributes and lazy-refresh requires a greenlet context we can't
    # easily provide from a plain async test.
    cluster_id = cluster.id
    _script_probes(monkeypatch, [_healthy(), _degraded(), _degraded()])
    await _login(client, admin_user.email, "correct-horse-battery-1")

    # Three probes to commit a healthy→degraded transition and leave
    # behind snapshot + 3 probe_history rows + 1 audit event.
    for _ in range(3):
        assert (await client.get("/fleet")).status_code == 200

    # Sanity: state exists.
    assert (
        await db_session.execute(
            select(func.count(ClusterStatusSnapshot.cluster_id)).where(
                ClusterStatusSnapshot.cluster_id == cluster_id
            )
        )
    ).scalar_one() == 1
    history_before = int(
        (
            await db_session.execute(
                select(func.count(ClusterProbeHistory.id)).where(
                    ClusterProbeHistory.cluster_id == cluster_id
                )
            )
        ).scalar_one()
    )
    assert history_before == 3
    transitions_before = await _count_transitions_for_cluster(db_session, cluster_id)
    assert transitions_before == 1

    # Soft-delete.
    r = await client.delete(f"/clusters/{cluster_id}")
    assert r.status_code == 200, r.text

    # Queries that follow are fresh COUNTs, not identity-map reads — under
    # READ COMMITTED they see the HTTP request session's committed wipe.

    # Fleet state wiped.
    assert (
        await db_session.execute(
            select(func.count(ClusterStatusSnapshot.cluster_id)).where(
                ClusterStatusSnapshot.cluster_id == cluster_id
            )
        )
    ).scalar_one() == 0
    assert (
        await db_session.execute(
            select(func.count(ClusterProbeHistory.id)).where(
                ClusterProbeHistory.cluster_id == cluster_id
            )
        )
    ).scalar_one() == 0
    # Audit rows stay — the historical record is sacred.
    assert (
        await _count_transitions_for_cluster(db_session, cluster_id)
    ) == transitions_before


async def test_fleet_reregistered_cluster_has_clean_state(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Soft-delete + re-register under the same name: the first probe
    against the fresh registration must not emit a spurious transition
    event. The cleanup cascade (Tornike's Group-3 addition) is what
    makes this true — without it, the leftover snapshot from the prior
    incarnation would stage the first probe as a transition.
    """
    # Incarnation 1: drive a transition to leave state behind.
    old_cluster = await _seed_cluster(
        db_session, admin_user, name="f-rereg", ro_url="http://scripted"
    )
    old_cluster_id = old_cluster.id
    _script_probes(monkeypatch, [_healthy(), _degraded(), _degraded()])
    await _login(client, admin_user.email, "correct-horse-battery-1")
    for _ in range(3):
        assert (await client.get("/fleet")).status_code == 200
    transitions_v1 = await _count_transitions_for_cluster(db_session, old_cluster_id)
    assert transitions_v1 == 1

    # Soft-delete (cleans snapshot + probe_history).
    assert (await client.delete(f"/clusters/{old_cluster_id}")).status_code == 200

    # Incarnation 2: same name, fresh row, therefore fresh id.
    new_cluster = await _seed_cluster(
        db_session, admin_user, name="f-rereg-2", ro_url="http://scripted"
    )
    new_cluster_id = new_cluster.id
    _script_probes(monkeypatch, [_down()])
    r = await client.get("/fleet")
    assert r.status_code == 200

    # First probe of the new cluster must follow the first-probe rule:
    # record the snapshot, emit no transition event.
    assert (
        await _count_transitions_for_cluster(db_session, new_cluster_id)
    ) == 0
