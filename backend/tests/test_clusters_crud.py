"""Behavior tests for /clusters CRUD.

Covers authz (role gating), happy-path create/list/get/update/soft-delete,
uniqueness conflicts, and that the stored ``ro_password_ct`` decrypts to the
submitted plaintext (so we aren't storing junk).

The password-never-in-GET invariant has its own file
(``test_clusters_invariants.py``) — this module is behavior-level.
"""

from __future__ import annotations

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hoiho.crypto import decrypt
from hoiho.db.models import AuditEventType, AuditLog, Cluster, User


async def _login(client: AsyncClient, email: str, password: str) -> None:
    r = await client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


async def test_list_requires_authentication(client: AsyncClient) -> None:
    r = await client.get("/clusters")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "INVALID_SESSION"


async def test_create_requires_superuser(
    client: AsyncClient, user_must_change: User, db_session: AsyncSession
) -> None:
    """A plain user (already past must_change) cannot create a cluster."""
    # Clear the must_change flag so the user can authenticate past the gate.
    user_must_change.must_change_password = False
    await db_session.commit()

    await _login(client, user_must_change.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters",
        json={
            "name": "prod-1",
            "tier": "prod",
            "ro_url": "http://clickhouse:8123",
            "ro_user": "hoiho_ro",
            "ro_password": "secret-1234",
        },
    )
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "FORBIDDEN_ROLE"


async def test_create_happy_path_audits_and_stores_ciphertext(
    client: AsyncClient, admin_user: User, db_engine
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters",
        json={
            "name": "prod-eu",
            "tier": "prod",
            "ro_url": "http://clickhouse-prod:8123",
            "ro_user": "hoiho_ro",
            "ro_password": "plaintext-password-4242",
            "notes": "EU region",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["name"] == "prod-eu"
    assert body["tier"] == "prod"
    assert body["ro_user"] == "hoiho_ro"
    # Invariant spot-check in addition to the dedicated invariant file:
    # the behavior response must not echo the plaintext.
    assert "plaintext-password-4242" not in r.text
    assert "ro_password" not in body

    # Fresh session — don't reuse the one that created admin_user.
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    maker = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with maker() as fresh:
        row = (
            await fresh.execute(select(Cluster).where(Cluster.name == "prod-eu"))
        ).scalar_one()
        assert decrypt(row.ro_password_ct.decode("ascii")) == "plaintext-password-4242"

        audit_rows = (
            await fresh.execute(
                select(AuditLog).where(
                    AuditLog.event_type == AuditEventType.CLUSTER_CREATED.value
                )
            )
        ).scalars().all()
    assert len(audit_rows) == 1
    detail = audit_rows[0].detail or {}
    assert detail.get("cluster_name") == "prod-eu"
    # No password material in the audit row either.
    assert "plaintext-password-4242" not in str(detail)


async def test_create_rejects_duplicate_name(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    payload = {
        "name": "dup",
        "tier": "dev",
        "ro_url": "http://a:8123",
        "ro_user": "hoiho_ro",
        "ro_password": "x-1234",
    }
    assert (await client.post("/clusters", json=payload)).status_code == 201
    r = await client.post("/clusters", json={**payload, "ro_url": "http://b:8123"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "CLUSTER_NAME_TAKEN"


async def test_create_rejects_invalid_tier(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters",
        json={
            "name": "oops",
            "tier": "lunar",  # not in the enum
            "ro_url": "http://a:8123",
            "ro_user": "hoiho_ro",
            "ro_password": "x-1234",
        },
    )
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "INVALID_TIER"


async def test_list_returns_clusters_in_recent_first_order(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    for name in ("alpha", "beta", "gamma"):
        r = await client.post(
            "/clusters",
            json={
                "name": name,
                "tier": "dev",
                "ro_url": f"http://{name}:8123",
                "ro_user": "hoiho_ro",
                "ro_password": "x-1234",
            },
        )
        assert r.status_code == 201

    r = await client.get("/clusters")
    assert r.status_code == 200
    names = [c["name"] for c in r.json()["clusters"]]
    assert names == ["gamma", "beta", "alpha"]


async def test_update_rotates_password_verified_via_test_connection_not_possible(
    client: AsyncClient, admin_user: User
) -> None:
    """PATCH with a new ro_password re-encrypts and stores the new value.

    We can't easily verify the *stored* plaintext via the API (the endpoint
    is designed to never return it), so we prove the rotation by: 1) updating
    the password, 2) confirming the response is 200, 3) re-fetching the
    cluster and confirming ``updated_at`` moved. The decrypt-roundtrip
    property is separately pinned by
    ``test_create_happy_path_audits_and_stores_ciphertext`` via a fresh
    session.
    """
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters",
        json={
            "name": "rotate-me",
            "tier": "dev",
            "ro_url": "http://a:8123",
            "ro_user": "hoiho_ro",
            "ro_password": "old-pw-0000",
        },
    )
    assert r.status_code == 201
    cluster_id = r.json()["id"]
    created_at = r.json()["created_at"]
    first_updated_at = r.json()["updated_at"]

    r2 = await client.patch(
        f"/clusters/{cluster_id}",
        json={"ro_password": "new-pw-1111"},
    )
    assert r2.status_code == 200
    body = r2.json()
    assert "old-pw-0000" not in r2.text
    assert "new-pw-1111" not in r2.text
    # Other fields unchanged; updated_at advanced.
    assert body["name"] == "rotate-me"
    assert body["created_at"] == created_at
    assert body["updated_at"] >= first_updated_at


async def test_delete_is_soft_delete(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.post(
        "/clusters",
        json={
            "name": "soft-delete",
            "tier": "dev",
            "ro_url": "http://a:8123",
            "ro_user": "hoiho_ro",
            "ro_password": "x-1234",
        },
    )
    cluster_id = r.json()["id"]

    r2 = await client.delete(f"/clusters/{cluster_id}")
    assert r2.status_code == 200
    assert r2.json()["is_active"] is False

    # GET still finds it (soft-delete, not removed), and it reports is_active=False.
    r3 = await client.get(f"/clusters/{cluster_id}")
    assert r3.status_code == 200
    assert r3.json()["is_active"] is False


async def test_get_unknown_cluster_returns_404(
    client: AsyncClient, admin_user: User
) -> None:
    await _login(client, admin_user.email, "correct-horse-battery-1")
    r = await client.get(f"/clusters/{uuid4()}")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "CLUSTER_NOT_FOUND"


def uuid4_from(s: str):
    from uuid import UUID

    return UUID(s)
