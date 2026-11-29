"""Dataset releases: frozen copies of a dataset published to an audience.

Revision ID: 261128_dataset_releases
Revises: 261128_dataset_events
Create Date: 2026-11-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "261128_dataset_releases"
down_revision: str | None = "261128_dataset_events"
branch_labels: str | None = None
depends_on: str | None = None

_UUID = postgresql.UUID(as_uuid=False)


def upgrade() -> None:
    op.create_table(
        "dataset_releases",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column(
            "dataset_id", _UUID, sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "tenant_id", _UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("release_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("profile", sa.String(100), nullable=False),
        sa.Column("version", sa.String(50), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash", sa.String(71), nullable=False),
        sa.Column("dataset_version_number", sa.Integer(), nullable=True),
        sa.Column("spec_name", sa.String(255), nullable=False),
        sa.Column("spec_version", sa.String(50), nullable=False),
        sa.Column("spec_hash", sa.String(71), nullable=False),
        sa.Column("spec_data", postgresql.JSONB(), nullable=False),
        sa.Column("origin", postgresql.JSONB(), nullable=True),
        sa.Column("audience_urn", sa.String(512), nullable=True),
        sa.Column("creators", postgresql.JSONB(), nullable=False),
        sa.Column("license", sa.String(512), nullable=False),
        sa.Column("release_note", sa.Text(), nullable=True),
        sa.Column(
            "created_by_id", _UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "withdrawn_by_id", _UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("withdrawal_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("dataset_id", "release_number", name="uq_dataset_releases_number"),
    )
    op.create_index("ix_dataset_releases_dataset_id", "dataset_releases", ["dataset_id"])
    op.create_index("ix_dataset_releases_audience_urn", "dataset_releases", ["audience_urn"])


def downgrade() -> None:
    op.drop_index("ix_dataset_releases_audience_urn", table_name="dataset_releases")
    op.drop_index("ix_dataset_releases_dataset_id", table_name="dataset_releases")
    op.drop_table("dataset_releases")
