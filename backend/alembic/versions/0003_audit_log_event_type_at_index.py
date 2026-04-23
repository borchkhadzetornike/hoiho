"""composite index audit_log(event_type, at)

Revision ID: 0003_audit_idx
Revises: 0002_clusters
Create Date: 2026-04-23 13:00:00.000000

Slice 4 reads ``audit_log`` filtered by ``event_type IN ('query_executed',
'query_rejected', 'query_failed')`` and ordered by ``at DESC``. Without a
composite index the planner does a heap scan + sort once the table grows
past a few thousand rows. The single-column ``ix_audit_log_event_type``
and ``ix_audit_log_at`` from migration 0001 don't help — Postgres can use
one or the other but not both for this shape of query.

Adding ``(event_type, at DESC)`` keeps history queries on a small index
range scan even at high audit-log volumes.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_audit_idx"
down_revision: str | Sequence[str] | None = "0002_clusters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_audit_log_event_type_at",
        "audit_log",
        ["event_type", "at"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_log_event_type_at", table_name="audit_log")
