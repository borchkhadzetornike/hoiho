"""Behavior + privacy tests for GET /queries (audit_log projection).

Critical invariant under test: a regular user can NEVER see another user's
query history. The privacy filter is enforced at the API layer (the
SELECT filters on actor_user_id unless the caller is superuser); the
client cannot pass an actor_user_id query param to override.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.auth.audit import write_audit
from hoiho.auth.passwords import hash_password
from hoiho.crypto import encrypt
from hoiho.db.models import (
    AuditEventType,
    Cluster,
    ClusterTier,
    Role,
    User,
)


# ---------- helpers ----------


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def _seed_cluster(
    db_session: AsyncSession, owner: User, *, name: str = "h-cluster"
) -> Cluster:
    cluster = Cluster(
        name=name,
        tier=ClusterTier.DEV.value,
        ro_url="http://clickhouse:8123",
        ro_user="hoiho_ro",
        ro_password_ct=encrypt("hoiho_ro_password").encode("ascii"),
        is_active=True,
        created_by=owner.id,
    )
    db_session.add(cluster)
    await db_session.commit()
    return cluster


async def _seed_other_user(db_session: AsyncSession, *, email: str) -> User:
    user = User(
        id=uuid4(),
        email=email,
        password_hash=hash_password("plain-user-pw-1234"),
        role=Role.USER.value,
        is_active=True,
        must_change_password=False,
    )
    db_session.add(user)
    await db_session.commit()
    return user


async def _seed_query_audit(
    db_session: AsyncSession,
    *,
    actor: User,
    cluster_id: UUID | None,
    event: AuditEventType,
    query_id: str = "qid",
    sql: str = "SELECT 1",
    duration_ms: int | None = None,
    row_count: int | None = None,
    reason: str | None = None,
    error: str | None = None,
) -> None:
    detail: dict[str, object] = {
        "cluster_id": str(cluster_id) if cluster_id else None,
        "query_id": query_id,
        "sql": sql,
        "sql_truncated": False,
    }
    if duration_ms is not None:
        detail["duration_ms"] = duration_ms
    if row_count is not None:
        detail["row_count"] = row_count
    if reason is not None:
        detail["reason"] = reason
    if error is not None:
        detail["error"] = error
    await write_audit(
        db_session,
        event_type=event.value,
        actor_user_id=actor.id,
        detail=detail,
    )
    await db_session.commit()


# ---------- auth gate ----------


async def test_history_requires_authentication(client: AsyncClient) -> None:
    r = await client.get("/queries")
    assert r.status_code == 401


async def test_history_blocked_on_must_change_password(
    client: AsyncClient, user_must_change: User
) -> None:
    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.get("/queries")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PASSWORD_CHANGE_REQUIRED"


# ---------- happy path ----------


async def test_history_returns_caller_rows_with_metadata(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="h-1")
    await _seed_query_audit(
        db_session,
        actor=admin_user,
        cluster_id=cluster.id,
        event=AuditEventType.QUERY_EXECUTED,
        sql="SELECT count(*) FROM demo.events",
        duration_ms=12,
        row_count=1,
    )

    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/queries")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["limit"] == 50
    assert body["offset"] == 0
    [row] = body["queries"]
    assert row["status"] == "executed"
    assert row["sql"] == "SELECT count(*) FROM demo.events"
    assert row["duration_ms"] == 12
    assert row["row_count"] == 1
    assert row["actor_email"] == admin_user.email
    assert row["cluster_id"] == str(cluster.id)
    assert row["cluster_name"] == "h-1"


async def test_history_status_field_for_each_event_type(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="h-mix")
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="q1", duration_ms=5, row_count=2,
    )
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=cluster.id,
        event=AuditEventType.QUERY_REJECTED, query_id="q2",
        reason="top-level statement type Insert is not permitted",
    )
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=cluster.id,
        event=AuditEventType.QUERY_FAILED, query_id="q3",
        error="connection refused",
    )

    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/queries")
    statuses = {row["status"] for row in r.json()["queries"]}
    assert statuses == {"executed", "rejected", "failed"}


# ---------- privacy: regular user only sees own rows ----------


async def test_history_regular_user_does_not_see_other_users_queries(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """The headline privacy invariant: alice's history MUST NOT include bob's
    rows, no matter what query string she sends."""
    alice = await _seed_other_user(db_session, email="alice@example.test")
    bob = await _seed_other_user(db_session, email="bob@example.test")

    bob_cluster = await _seed_cluster(db_session, bob, name="bobs-cluster")
    await _seed_query_audit(
        db_session, actor=bob, cluster_id=bob_cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="bob-secret",
        sql="SELECT credit_card_number FROM customers WHERE id=42",
    )
    alice_cluster = await _seed_cluster(db_session, alice, name="alices-cluster")
    await _seed_query_audit(
        db_session, actor=alice, cluster_id=alice_cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="alice-1",
        sql="SELECT 1",
    )

    await _login(client, alice.email, "plain-user-pw-1234")
    r = await client.get("/queries")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    [only_row] = body["queries"]
    assert only_row["query_id"] == "alice-1"
    assert "credit_card_number" not in r.text, "bob's SQL leaked into alice's history"


async def test_history_regular_user_cannot_smuggle_actor_filter_via_query_string(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Even if a clever caller passes ``?actor_user_id=<bob>``, the API ignores
    it. We pin this by issuing the request with the param and asserting alice
    still sees only her own row."""
    alice = await _seed_other_user(db_session, email="alice2@example.test")
    bob = await _seed_other_user(db_session, email="bob2@example.test")
    bob_cluster = await _seed_cluster(db_session, bob, name="bob2-cluster")
    await _seed_query_audit(
        db_session, actor=bob, cluster_id=bob_cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="bob-2",
    )

    await _login(client, alice.email, "plain-user-pw-1234")
    r = await client.get("/queries", params={"actor_user_id": str(bob.id)})
    assert r.status_code == 200
    # The endpoint doesn't even *declare* an actor_user_id param — FastAPI
    # ignores extras silently. Net effect: alice sees her own (empty) history,
    # not bob's.
    assert r.json()["queries"] == []


# ---------- superuser sees all ----------


async def test_history_superuser_sees_everyone(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    other = await _seed_other_user(db_session, email="other@example.test")
    cluster = await _seed_cluster(db_session, admin_user, name="su-shared")
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="admin-q",
    )
    await _seed_query_audit(
        db_session, actor=other, cluster_id=cluster.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="other-q",
    )

    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/queries")
    assert r.status_code == 200
    qids = {row["query_id"] for row in r.json()["queries"]}
    assert qids == {"admin-q", "other-q"}


# ---------- pagination ----------


async def test_history_pagination_with_limit_and_offset(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    cluster = await _seed_cluster(db_session, admin_user, name="h-page")
    for i in range(5):
        await _seed_query_audit(
            db_session, actor=admin_user, cluster_id=cluster.id,
            event=AuditEventType.QUERY_EXECUTED, query_id=f"q{i}",
        )

    await _login(client, admin_user.email, "correct-horse-battery-1")

    page1 = (await client.get("/queries", params={"limit": 2, "offset": 0})).json()
    assert page1["total"] == 5
    assert len(page1["queries"]) == 2

    page2 = (await client.get("/queries", params={"limit": 2, "offset": 2})).json()
    assert len(page2["queries"]) == 2

    # Pages must not overlap.
    p1_ids = {r["id"] for r in page1["queries"]}
    p2_ids = {r["id"] for r in page2["queries"]}
    assert p1_ids.isdisjoint(p2_ids)


@pytest.mark.parametrize("bad", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
async def test_history_pagination_rejects_out_of_range(
    client: AsyncClient, admin_user: User, bad: dict[str, int]
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/queries", params=bad)
    assert r.status_code == 422


# ---------- cluster filter ----------


async def test_history_cluster_filter(
    client: AsyncClient, admin_user: User, db_session: AsyncSession
) -> None:
    a = await _seed_cluster(db_session, admin_user, name="cf-a")
    b = await _seed_cluster(db_session, admin_user, name="cf-b")
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=a.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="qa",
    )
    await _seed_query_audit(
        db_session, actor=admin_user, cluster_id=b.id,
        event=AuditEventType.QUERY_EXECUTED, query_id="qb",
    )

    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get("/queries", params={"cluster_id": str(a.id)})
    assert r.status_code == 200
    qids = [row["query_id"] for row in r.json()["queries"]]
    assert qids == ["qa"]
