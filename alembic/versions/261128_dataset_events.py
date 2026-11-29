"""Dataset events: what happened to a dataset without changing its content.

The timeline shows them among the editing sessions: a dataset's creation with
its origin, and the publishing, audience changes and withdrawal of its
releases. Existing datasets have no events: nothing was recorded for them.

Revision ID: 261128_dataset_events
Revises: 261128_dataset_origin
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "261128_dataset_events"
down_revision: str | None = "261128_dataset_origin"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "dataset_events",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "dataset_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("datasets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("detail", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_dataset_events_dataset_id", "dataset_events", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_dataset_events_dataset_id", table_name="dataset_events")
    op.drop_table("dataset_events")
