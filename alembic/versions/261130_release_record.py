"""The public part of a release's DCAT record, kept with the release.

Revision ID: 261130_release_record
Revises: 261129_release_curators
Create Date: 2026-11-30

A release cannot change, so the part of its public record taken from its data
(description, keywords, themes) is computed when it is published and kept, and a
catalogue page reads it without opening any release's data. NULL for releases
published before this revision; their record is computed when read. The partial
index serves the catalogue's keyset paging over public, live releases.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "261130_release_record"
down_revision: str | None = "261129_release_curators"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("dataset_releases", sa.Column("record", JSONB(), nullable=True))
    op.create_index(
        "ix_dataset_releases_catalogue",
        "dataset_releases",
        ["created_at", "id"],
        postgresql_where=sa.text("audience_urn IS NULL AND withdrawn_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_dataset_releases_catalogue", table_name="dataset_releases")
    op.drop_column("dataset_releases", "record")
