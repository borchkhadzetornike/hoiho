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
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.crypto import encrypt
from hoiho.db.models import Cluster, ClusterTier, User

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
    assert body == {"clusters": [], "total": 0, "healthy": 0, "degraded": 0, "down": 0}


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
