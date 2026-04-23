"""L2 cluster-overview + L3 node-detail tests.

Live-CH integration tests verify the happy-path shape. The panel-isolation
invariant (one panel failing doesn't tank the page) relies on the same
``asyncio.gather(return_exceptions=True)`` pattern already covered in
``test_fleet.py`` and the per-panel try/except in the helpers; we don't
duplicate the concurrency test here.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.crypto import encrypt
from hoiho.db.models import Cluster, ClusterTier, User

_CH_URL = os.environ.get("HOIHO_TEST_CH_URL")
skip_without_ch = pytest.mark.skipif(
    _CH_URL is None,
    reason="Set HOIHO_TEST_CH_URL to a live ClickHouse for node-detail tests.",
)


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def _seed_cluster(
    db_session: AsyncSession,
    owner: User,
    *,
    name: str = "n-test",
    is_active: bool = True,
    ro_url: str | None = None,
) -> Cluster:
    cluster = Cluster(
        name=name,
        tier=ClusterTier.DEV.value,
        ro_url=ro_url or _CH_URL or "http://clickhouse:8123",
        ro_user="hoiho_ro",
        ro_password_ct=encrypt("hoiho_ro_password").encode("ascii"),
        is_active=is_active,
        created_by=owner.id,
    )
    db_session.add(cluster)
    await db_session.commit()
    return cluster


# ---------- auth / preconditions ----------


async def test_overview_requires_authentication(client: AsyncClient) -> None:
    r = await client.get(f"/clusters/{uuid4()}/overview")
    assert r.status_code == 401


async def test_overview_blocked_on_must_change_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{uuid4()}/overview")
    assert r.status_code == 403


async def test_overview_unknown_cluster_returns_404(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{uuid4()}/overview")
    assert r.status_code == 404


async def test_overview_inactive_cluster_returns_409(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="n-inactive", is_active=False)
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/overview")
    assert r.status_code == 409


# ---------- L3 hostname validation (no live CH needed) ----------


@pytest.mark.parametrize(
    "bad_host",
    [
        "-leading-dash",
        "with space",
        "with;semi",
        "x" * 300,
        "x$y",
        "quote\"inside",
    ],
)
async def test_node_detail_rejects_invalid_hostname(
    client: AsyncClient, admin_user: User, db_session: AsyncSession, bad_host: str
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="n-host-valid")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    from urllib.parse import quote

    r = await client.get(f"/clusters/{cluster.id}/nodes/{quote(bad_host)}")
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "INVALID_HOSTNAME"


# ---------- L2 overview — live ----------


@skip_without_ch
async def test_overview_happy_path_all_four_panels(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="n-ov-live")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/overview")
    assert r.status_code == 200, r.text
    body = r.json()

    # Every panel returned a value, no panel_error.
    assert body["nodes"] is not None and body["nodes_error"] is None
    assert body["replication"] is not None and body["replication_error"] is None
    assert body["processes"] is not None and body["processes_error"] is None
    assert body["resources"] is not None and body["resources_error"] is None

    # Nodes — at least one row (the local server is always in system.clusters).
    assert len(body["nodes"]) >= 1
    row = body["nodes"][0]
    assert set(row.keys()) == {
        "cluster", "shard_num", "replica_num", "host_name",
        "host_address", "port", "is_local",
    }

    # Replication clean on a fresh standalone CH.
    repl = body["replication"]
    assert repl["readonly_replicas"] == 0
    assert repl["stuck_mutations"] == 0

    # Processes is a list; might have the meta-query itself in flight, but
    # we filtered those out — typically empty on a quiet server.
    assert isinstance(body["processes"], list)

    # Resources — at least uptime should be present on a live CH.
    res = body["resources"]
    assert res["uptime_secs"] is not None
    assert res["uptime_secs"] >= 0


@skip_without_ch
async def test_overview_dead_cluster_returns_panels_with_errors(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    """Unreachable cluster → endpoint still 200, every panel gets the same
    scrubbed error. Mirrors fleet's never-raise-from-the-endpoint contract."""
    cluster = await _seed_cluster(
        db_session, admin_user, name="n-ov-dead", ro_url="http://host.invalid:8123",
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/overview")
    assert r.status_code == 200
    body = r.json()
    assert body["nodes"] is None
    assert body["replication"] is None
    assert body["processes"] is None
    assert body["resources"] is None
    assert body["nodes_error"]
    # All four errors should be the same (single open_readonly_client failure).
    assert body["replication_error"] == body["nodes_error"]


# ---------- L3 node detail — live ----------


@skip_without_ch
async def test_node_detail_happy_path_for_local_host(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="n-nd-live")
    await _login(client, admin_user.email, "correct-horse-battery-1")

    # Get the node host via overview so we don't hardcode anything.
    ov = await client.get(f"/clusters/{cluster.id}/overview")
    assert ov.status_code == 200
    nodes = ov.json()["nodes"]
    assert nodes, "overview returned no nodes"
    host = nodes[0]["host_name"]

    r = await client.get(f"/clusters/{cluster.id}/nodes/{host}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["host"] == host
    assert body["is_local_replica"] is True  # single-server CH is always local

    # Every panel returned a value.
    for panel in ("merges", "replication_queue", "recent_errors", "metrics"):
        err = f"{panel}_error"
        assert body[err] is None, f"{panel} error: {body[err]}"
        assert body[panel] is not None, f"{panel} was null"

    # Metrics carry at least uptime.
    assert body["metrics"]["uptime_secs"] is not None


@skip_without_ch
async def test_node_detail_unknown_host_returns_404(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="n-nd-unknown")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    # Valid hostname shape, but not in system.clusters.
    r = await client.get(f"/clusters/{cluster.id}/nodes/not-a-real-host")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "NODE_NOT_FOUND"


@skip_without_ch
async def test_node_detail_unreachable_cluster_returns_502(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(
        db_session, admin_user, name="n-nd-dead", ro_url="http://host.invalid:8123",
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/nodes/anything")
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "NODE_FETCH_FAILED"
