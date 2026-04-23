"""Behavior tests for schema-browser endpoints.

Two layers:

- Pure-unit tests (no live ClickHouse) — auth gates, identifier
  validation, 404 on unknown cluster, 409 on inactive cluster. These run
  always.
- Integration tests against the compose ClickHouse — happy paths for
  databases / tables / table detail. Skipped without HOIHO_TEST_CH_URL.

Identifier validation invariant: the API rejects malformed db/table
identifiers with HTTP 400 INVALID_IDENTIFIER, *before* anything reaches
the cluster. Pinned for the obvious injection shapes plus a couple of
more subtle ones (dot, dash, leading digit).
"""

from __future__ import annotations

import os
from urllib.parse import quote
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.crypto import encrypt
from hoiho.db.models import Cluster, ClusterTier, User

_CH_URL = os.environ.get("HOIHO_TEST_CH_URL")
skip_without_ch = pytest.mark.skipif(
    _CH_URL is None,
    reason="Set HOIHO_TEST_CH_URL to a live ClickHouse for schema integration tests.",
)


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def _seed_cluster(
    db_session: AsyncSession,
    owner: User,
    *,
    name: str = "schema-test",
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


# ---------- auth + preconditions ----------


async def test_databases_requires_authentication(client: AsyncClient) -> None:
    r = await client.get(f"/clusters/{uuid4()}/databases")
    assert r.status_code == 401


async def test_databases_blocked_on_must_change_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{uuid4()}/databases")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"


async def test_databases_unknown_cluster_returns_404(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{uuid4()}/databases")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "CLUSTER_NOT_FOUND"


async def test_databases_inactive_cluster_returns_409(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(
        db_session, admin_user, name="schema-inactive", is_active=False
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/databases")
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "CLUSTER_INACTIVE"


# ---------- identifier validation (no live CH needed) ----------


@pytest.mark.parametrize(
    "bad_db",
    [
        "1bad",  # leading digit
        "with-dash",
        "with space",
        "x;DROP TABLE y",
        "`backticked`",
        "ab.cd",  # dot would split into two identifiers; caller's job to split
        "x" * 65,  # over length cap
    ],
)
async def test_tables_rejects_invalid_database_identifier(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    bad_db: str,
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-invalid")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/databases/{quote(bad_db)}/tables")
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == "INVALID_IDENTIFIER"
    assert "database" in r.json()["detail"]["message"].lower()


async def test_table_detail_rejects_invalid_table_identifier(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-invalid-2")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(
        f"/clusters/{cluster.id}/databases/demo/tables/{quote('1bad')}"
    )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "INVALID_IDENTIFIER"
    assert "table" in r.json()["detail"]["message"].lower()


# ---------- live integration ----------


@skip_without_ch
async def test_databases_lists_demo_against_live_clickhouse(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-live-1")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/databases")
    assert r.status_code == 200, r.text
    body = r.json()
    names = {d["name"] for d in body["databases"]}
    # docker/clickhouse-init/init.sql creates demo and runs against default;
    # system always exists. INFORMATION_SCHEMA is filtered out.
    assert "demo" in names
    assert "system" in names
    assert "information_schema" not in names
    assert "INFORMATION_SCHEMA" not in names


@skip_without_ch
async def test_tables_lists_demo_events_against_live_clickhouse(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-live-2")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/databases/demo/tables")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["database"] == "demo"
    names = {t["name"] for t in body["tables"]}
    assert "events" in names
    events = next(t for t in body["tables"] if t["name"] == "events")
    assert "MergeTree" in events["engine"]
    assert events["total_rows"] == 1000


@skip_without_ch
async def test_table_detail_returns_columns_and_create_query(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-live-3")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{cluster.id}/databases/demo/tables/events")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["database"] == "demo"
    assert body["name"] == "events"
    assert "MergeTree" in body["engine"]
    assert "CREATE TABLE" in body["create_table_query"]
    assert "events" in body["create_table_query"]
    assert body["total_rows"] == 1000

    col_names = {c["name"] for c in body["columns"]}
    assert col_names == {"id", "ts", "user_id", "kind"}
    # init.sql: ORDER BY (ts, id) → both should be in sorting key
    sorted_cols = {c["name"] for c in body["columns"] if c["is_in_sorting_key"]}
    assert sorted_cols == {"id", "ts"}


@skip_without_ch
async def test_table_detail_unknown_table_returns_404(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="schema-live-4")
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(
        f"/clusters/{cluster.id}/databases/demo/tables/does_not_exist"
    )
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "TABLE_NOT_FOUND"
