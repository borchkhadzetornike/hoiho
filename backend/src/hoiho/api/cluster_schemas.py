"""Pydantic schemas for the cluster API.

Split from ``hoiho.api.clusters`` so callers (including the invariant
tests) can import the response models without pulling in handler wiring —
which would transitively import the SQLAlchemy async engine, a problem at
test-collection time before the Postgres testcontainer has come up.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from hoiho.db.models import Cluster


class ClusterOut(BaseModel):
    """Public cluster representation.

    **Invariant**: this model must *never* include the read-only password in
    any form — not plaintext, not ciphertext. See
    ``tests/test_clusters_invariants.py`` for the pin.
    """

    id: str
    name: str
    tier: str
    ro_url: str
    ro_user: str
    notes: str | None
    is_active: bool
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_row(cls, row: Cluster) -> "ClusterOut":
        return cls(
            id=str(row.id),
            name=row.name,
            tier=row.tier,
            ro_url=row.ro_url,
            ro_user=row.ro_user,
            notes=row.notes,
            is_active=row.is_active,
            created_by=str(row.created_by),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


class ClusterListOut(BaseModel):
    clusters: list[ClusterOut]


class CheckOut(BaseModel):
    ok: bool
    detail: str


class TestConnectionOut(BaseModel):
    ok: bool
    tcp: CheckOut
    auth: CheckOut
    grants: CheckOut


class ClusterCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    tier: str = Field(..., description="One of dev / staging / prod / other.")
    ro_url: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="scheme://host[:port], e.g. http://clickhouse-prod:8123",
    )
    ro_user: str = Field(..., min_length=1, max_length=80)
    ro_password: str = Field(..., min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=500)


class ClusterUpdateIn(BaseModel):
    """Partial update. Any field omitted is left unchanged; pass ``ro_password``
    to rotate the credential."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    tier: str | None = None
    ro_url: str | None = Field(default=None, min_length=1, max_length=512)
    ro_user: str | None = Field(default=None, min_length=1, max_length=80)
    ro_password: str | None = Field(default=None, min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
