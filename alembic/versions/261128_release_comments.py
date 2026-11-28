"""Comments on dataset releases, in the thread table specifications use.

Revision ID: 261128_release_comments
Revises: 261128_dataset_releases
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "261128_release_comments"
down_revision: str | None = "261128_dataset_releases"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "spec_comments",
        sa.Column(
            "dataset_release_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("dataset_releases.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_spec_comments_dataset_release_id", "spec_comments", ["dataset_release_id"])
    op.drop_constraint("ck_spec_comments_one_subject", "spec_comments", type_="check")
    op.create_check_constraint(
        "ck_spec_comments_one_subject",
        "spec_comments",
        "num_nonnulls(spec_draft_id, spec_id, dataset_release_id) = 1",
    )


def downgrade() -> None:
    op.execute("DELETE FROM spec_comments WHERE dataset_release_id IS NOT NULL")
    op.drop_constraint("ck_spec_comments_one_subject", "spec_comments", type_="check")
    op.create_check_constraint(
        "ck_spec_comments_one_subject", "spec_comments", "num_nonnulls(spec_draft_id, spec_id) = 1"
    )
    op.drop_index("ix_spec_comments_dataset_release_id", table_name="spec_comments")
    op.drop_column("spec_comments", "dataset_release_id")
