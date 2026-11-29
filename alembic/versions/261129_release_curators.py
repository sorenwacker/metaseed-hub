"""Releases name their curators apart from their creators.

A release of an imported dataset is cited by the source's creators; whoever
prepared it in the hub is its curator, not an author of the data.

Revision ID: 261129_release_curators
Revises: 261128_release_comments
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "261129_release_curators"
down_revision: str | None = "261128_release_comments"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "dataset_releases",
        sa.Column("curators", postgresql.JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("dataset_releases", "curators")
