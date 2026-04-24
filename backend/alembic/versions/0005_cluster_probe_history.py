"""add cluster_probe_history

Revision ID: 0005_probe_history
Revises: 0004_snapshots
Create Date: 2026-04-24 16:41:00.000000

Rolling buffer of the last 30 probe observations per cluster. Feeds the
inline sparklines on the fleet view (probe latency + queue retries).

Cleanup is aggregator-owned, not trigger-based: the ``/fleet`` handler
inserts a row per probe and then deletes rows beyond the 30-most-recent
per cluster. Simpler reasoning, one fewer moving part, and the deletion
cost scales with the number of active clusters — not the size of the
table — because each cleanup only touches one cluster's tail.

NULL ``probe_ms``/``queue_retries_max`` means "probe failed" and the
sparkline renders a broken segment — gaps are information. Do not coalesce
to 0 here; 0 is a legitimate queue-retries reading.

FK uses CASCADE (same reasoning as 0004_snapshots); soft-delete cleanup
happens in the API layer.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_probe_history"
down_revision: str | Sequence[str] | None = "0004_snapshots"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cluster_probe_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "cluster_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clusters.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "probed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("probe_ms", sa.Integer(), nullable=True),
        sa.Column("queue_retries_max", sa.Integer(), nullable=True),
    )
    # Covers the "last N per cluster" read pattern and the per-cluster
    # tail-delete in the aggregator's cleanup step.
    op.create_index(
        "ix_cluster_probe_history_cluster_id_probed_at",
        "cluster_probe_history",
        ["cluster_id", sa.text("probed_at DESC")],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_cluster_probe_history_cluster_id_probed_at",
        table_name="cluster_probe_history",
    )
    op.drop_table("cluster_probe_history")
