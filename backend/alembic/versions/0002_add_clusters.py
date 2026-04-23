"""add clusters

Revision ID: 0002_clusters
Revises: 0001_initial
Create Date: 2026-04-22 20:00:00.000000

Cluster registry for the read-only ClickHouse console. ``ro_password_ct``
is the Fernet ciphertext of the cluster's read-only password; the plaintext
never hits this table. FK ``created_by`` uses RESTRICT — same reasoning as
audit_log: soft-delete users, don't hard-delete.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_clusters"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "clusters",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("tier", sa.String(length=20), nullable=False),
        sa.Column("ro_url", sa.String(length=512), nullable=False),
        sa.Column("ro_user", sa.String(length=80), nullable=False),
        sa.Column("ro_password_ct", postgresql.BYTEA(), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("name", name="uq_clusters_name"),
    )
    op.create_index("ix_clusters_name", "clusters", ["name"])
    op.create_index("ix_clusters_created_by", "clusters", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_clusters_created_by", table_name="clusters")
    op.drop_index("ix_clusters_name", table_name="clusters")
    op.drop_table("clusters")
