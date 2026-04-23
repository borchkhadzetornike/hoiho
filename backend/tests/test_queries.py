"""Behavior tests for POST /clusters/{id}/query.

Covers:

- Happy path against the live ClickHouse from compose (skipped when
  ``HOIHO_TEST_CH_URL`` isn't set).
- Parser rejection (INSERT) returns 400 with READ_ONLY_VIOLATION + writes
  a query_rejected audit row.
- Inactive cluster returns 409 with CLUSTER_INACTIVE.
- Unknown cluster returns 404.
- Auth gate: unauthenticated returns 401.
- must_change_password gate: returns 403 PASSWORD_CHANGE_REQUIRED.
- Audit row for a successful run carries query_id, row_count, duration_ms,
  and the truncated SQL — never anything that looks like a credential.

The parser-level tests live in tests/test_parser.py; this file is the
end-to-end-via-HTTP coverage.
"""

from __future__ import annotations

import os

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.crypto import encrypt
from hoiho.db.models import AuditEventType, AuditLog, Cluster, ClusterTier, User

_CH_URL = os.environ.get("HOIHO_TEST_CH_URL")
skip_without_ch = pytest.mark.skipif(
    _CH_URL is None,
    reason="Set HOIHO_TEST_CH_URL to a live ClickHouse for end-to-end tests.",
)


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def _seed_cluster(
    db_session: AsyncSession,
    admin_user: User,
    *,
    name: str = "test-ro",
    ro_url: str | None = None,
    ro_user: str = "hoiho_ro",
    ro_password: str = "hoiho_ro_password",
    is_active: bool = True,
) -> Cluster:
    """Insert a Cluster row directly so tests don't all depend on the live CH
    from POST /clusters."""
    cluster = Cluster(
        name=name,
        tier=ClusterTier.DEV.value,
        ro_url=ro_url or _CH_URL or "http://clickhouse:8123",
        ro_user=ro_user,
        ro_password_ct=encrypt(ro_password).encode("ascii"),
        is_active=is_active,
        created_by=admin_user.id,
    )
    db_session.add(cluster)
    await db_session.commit()
    return cluster


# ---------- auth / preconditions ----------


async def test_query_requires_authentication(client: AsyncClient) -> None:
    r = await client.post(
        "/clusters/00000000-0000-0000-0000-000000000000/query",
        json={"sql": "SELECT 1"},
    )
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_SESSION"


async def test_query_blocked_on_must_change_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters/00000000-0000-0000-0000-000000000000/query",
        json={"sql": "SELECT 1"},
    )
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"


async def test_query_unknown_cluster_returns_404(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters/00000000-0000-0000-0000-000000000000/query",
        json={"sql": "SELECT 1"},
    )
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "CLUSTER_NOT_FOUND"


async def test_query_inactive_cluster_returns_409(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
) -> None:
    cluster = await _seed_cluster(
        db_session, admin_user, name="inactive-ro", is_active=False
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        f"/clusters/{cluster.id}/query",
        json={"sql": "SELECT 1"},
    )
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "CLUSTER_INACTIVE"


# ---------- parser rejection ----------


@pytest.mark.parametrize(
    "bad_sql",
    [
        "INSERT INTO t VALUES (1)",
        "DROP TABLE t",
        "SELECT 1; DROP TABLE t",
        "SELECT 1 SETTINGS readonly=0",
        "SHOW TABLES",
    ],
)
async def test_query_parser_rejection_returns_400(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
    bad_sql: str,
) -> None:
    cluster = await _seed_cluster(
        db_session, admin_user, name=f"rej-{abs(hash(bad_sql)) % 10_000}"
    )
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        f"/clusters/{cluster.id}/query",
        json={"sql": bad_sql},
    )
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == "READ_ONLY_VIOLATION"


# ---------- live happy path ----------


@skip_without_ch
async def test_query_happy_path_returns_rows_and_audits(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="live-ro")
    await _login(client, admin_user.email, "correct-horse-battery-1")

    r = await client.post(
        f"/clusters/{cluster.id}/query",
        json={"sql": "SELECT 1 AS one, 'two' AS two"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["row_count"] == 1
    assert body["truncated"] is False
    assert body["columns"] == [
        {"name": "one", "type": "UInt8"},
        {"name": "two", "type": "String"},
    ]
    assert body["rows"] == [[1, "two"]]
    assert body["duration_ms"] >= 0
    assert isinstance(body["query_id"], str)


@skip_without_ch
async def test_query_audit_row_carries_query_id_and_no_credential(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="audit-ro")
    await _login(client, admin_user.email, "correct-horse-battery-1")

    r = await client.post(
        f"/clusters/{cluster.id}/query",
        json={"sql": "SELECT count(*) FROM demo.events"},
    )
    assert r.status_code == 200

    # Fresh session — admin_user fixture's session is committed already.
    from sqlalchemy.ext.asyncio import AsyncSession as _S, async_sessionmaker

    maker = async_sessionmaker(db_session.bind, expire_on_commit=False, class_=_S)
    async with maker() as fresh:
        rows = (
            await fresh.execute(
                select(AuditLog).where(
                    AuditLog.event_type == AuditEventType.QUERY_EXECUTED.value
                )
            )
        ).scalars().all()
    assert len(rows) == 1
    detail = rows[0].detail or {}
    assert detail.get("cluster_id") == str(cluster.id)
    assert detail.get("query_id") == r.json()["query_id"]
    assert detail.get("row_count") == 1
    assert "sql" in detail
    # No password material smuggled into audit.
    assert "hoiho_ro_password" not in str(detail)


@skip_without_ch
async def test_query_rejected_writes_audit_with_reason(
    client: AsyncClient,
    admin_user: User,
    db_session: AsyncSession,
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="rej-audit-ro")
    await _login(client, admin_user.email, "correct-horse-battery-1")

    r = await client.post(
        f"/clusters/{cluster.id}/query",
        json={"sql": "INSERT INTO t VALUES (1)"},
    )
    assert r.status_code == 400

    from sqlalchemy.ext.asyncio import AsyncSession as _S, async_sessionmaker

    maker = async_sessionmaker(db_session.bind, expire_on_commit=False, class_=_S)
    async with maker() as fresh:
        rows = (
            await fresh.execute(
                select(AuditLog).where(
                    AuditLog.event_type == AuditEventType.QUERY_REJECTED.value
                )
            )
        ).scalars().all()
    assert len(rows) == 1
    detail = rows[0].detail or {}
    assert detail.get("reason"), "rejected audit row missing reason"
    # The reason names a rule, not the SQL — same invariant the parser pins.
    assert "INSERT" not in detail.get("reason", "") or "Insert" in detail.get("reason", "")
