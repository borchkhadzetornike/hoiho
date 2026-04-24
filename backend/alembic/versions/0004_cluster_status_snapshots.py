"""add cluster_status_snapshots

Revision ID: 0004_snapshots
Revises: 0003_audit_idx
Create Date: 2026-04-24 16:40:00.000000

Rolling per-cluster status. One row per cluster, upserted on every
``/fleet`` request. Used by the fleet aggregator to detect healthy →
degraded → down transitions and emit a ``cluster_status_changed`` audit
event — the snapshot is *state*, audit_log is the *log*.

``pending_status`` implements the two-probe flap mitigation: a single
blip-down must not emit a transition. See docs/journal.md entry "Fleet
improvement pass — Group 3".

FK uses ON DELETE CASCADE so a hard-delete of a cluster (not the v1 path,
but a safety net) wipes the snapshot. Soft-delete (``is_active=False``)
is handled separately in the API layer — the DELETE /clusters/{id}
handler clears this row explicitly so a re-registration under the same
name doesn't inherit stale state.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_snapshots"
down_revision: str | Sequence[str] | None = "0003_audit_idx"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cluster_status_snapshots",
        sa.Column(
            "cluster_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clusters.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("pending_status", sa.String(length=20), nullable=True),
        sa.Column(
            "last_updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    op.drop_table("cluster_status_snapshots")
