"""Datasets record where they came from.

A release of an imported dataset keeps the source's terms, so the dataset has
to know its source: a repository record with its license, a file, a profile
example, a copied release, or nothing. Existing rows keep NULL: where they came
from was not recorded.

Revision ID: 261128_dataset_origin
Revises: 261127_version_timeline
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "261128_dataset_origin"
down_revision: str | None = "261127_version_timeline"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("datasets", sa.Column("origin", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("datasets", "origin")
