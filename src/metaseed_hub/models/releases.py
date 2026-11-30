"""Dataset releases: frozen copies of a dataset published to an audience."""

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
from .mixins import TimestampMixin

if TYPE_CHECKING:
    from .datasets import Dataset
    from .identity import User


class DatasetRelease(TimestampMixin, Base):
    """A release: what a dataset held when it was published, and to whom.

    Immutable once written, except for its audience and its withdrawal. See
    docs/datasets/publishing.md, *What a release records*.
    """

    __tablename__ = "dataset_releases"
    __table_args__ = (
        UniqueConstraint("dataset_id", "release_number", name="uq_dataset_releases_number"),
        Index("ix_dataset_releases_dataset_id", "dataset_id"),
        Index("ix_dataset_releases_audience_urn", "audience_urn"),
        # The catalogue pages through public, live releases in publication order.
        Index(
            "ix_dataset_releases_catalogue",
            "created_at",
            "id",
            postgresql_where=text("audience_urn IS NULL AND withdrawn_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    dataset_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
    )
    #: The account the dataset lives in: whose release it is.
    tenant_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    release_number: Mapped[int] = mapped_column(nullable=False)
    #: The dataset's name when it was published.
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    profile: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    dataset_version_number: Mapped[int | None] = mapped_column(nullable=True)
    spec_name: Mapped[str] = mapped_column(String(255), nullable=False)
    spec_version: Mapped[str] = mapped_column(String(50), nullable=False)
    spec_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    #: The specification the release validated against, kept so the release
    #: reads the same after that specification changes or is withdrawn.
    spec_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    origin: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    #: NULL for every user of the hub, else a collaboration URN; read through
    #: metaseed_hub.audience like a specification's.
    audience_urn: Mapped[str | None] = mapped_column(String(512), nullable=True)
    #: Who is cited: the source's creators for an import or a copy, else the curators.
    creators: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False)
    #: Who prepared the release, named by the publisher.
    curators: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    #: An SPDX identifier or a terms URL.
    license: Mapped[str] = mapped_column(String(512), nullable=False)
    release_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: The part of the public record taken from the data -- ``description``,
    #: ``keywords`` and ``themes`` -- computed at publication; NULL for releases
    #: published before it was kept. See metaseed_hub.public_records.
    record: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_by_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    withdrawal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    dataset: Mapped["Dataset"] = relationship("Dataset")
    created_by: Mapped["User | None"] = relationship("User", foreign_keys=[created_by_id])
    withdrawn_by: Mapped["User | None"] = relationship("User", foreign_keys=[withdrawn_by_id])
