"""Who uses the hub: tenants and users."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    # Only for annotations: the real links are resolved by name through
    # SQLAlchemy's registry, so no module imports another at runtime and
    # there is nothing to form a cycle.
    from .comments import Comment, CommentReaction, ThreadComment, ThreadCommentReaction
    from .datasets import Dataset, DatasetMember
    from .operations import ApiToken
    from .specs import Spec, SpecDraft, SpecMember

from .mixins import SoftDeleteMixin, TimestampMixin


class Tenant(TimestampMixin, SoftDeleteMixin, Base):
    """Multi-tenant organization."""

    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    # Relationships
    users: Mapped[list["User"]] = relationship("User", back_populates="tenant")
    datasets: Mapped[list["Dataset"]] = relationship("Dataset", back_populates="tenant")
    specs: Mapped[list["Spec"]] = relationship("Spec", back_populates="tenant")
    spec_drafts: Mapped[list["SpecDraft"]] = relationship("SpecDraft", back_populates="tenant")


class User(TimestampMixin, SoftDeleteMixin, Base):
    """Application user linked to Keycloak."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "keycloak_id", name="uq_users_tenant_keycloak_id"),
        # Global, not per-tenant: sharing resolves an invitee by email across
        # tenants (every account has its own), so an address must identify
        # exactly one account for that lookup to be unambiguous. Addresses are
        # stored lowercased, which is what makes this constraint case-folding.
        UniqueConstraint("email", name="uq_users_email"),
        Index("ix_users_tenant_id", "tenant_id"),
    )

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    keycloak_id: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    tenant_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Written when the sign-in flow completes, not on every request, so this is
    # a last sign-in and not a last-seen. Null for users who registered before
    # the column existed and have not signed in since.
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # When this person last called an MCP tool with an accepted credential
    # (metaseed_hub.mcp._usage). Null means no call since the hub began
    # recording them.
    last_mcp_call_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # When the hub last read this person's group membership from their identity
    # provider. Null means never, which is not the same as "they are in
    # nothing": a session older than the feature had no reading taken, and
    # telling that person their provider reported none would be false.
    memberships_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="users")
    # passive_deletes: the child FKs are ON DELETE CASCADE, so let the database
    # remove these rows on user deletion rather than the ORM nulling their FKs
    # (which fails for membership/reaction tables where user_id is part of the
    # primary key). This is what makes account deletion possible.
    dataset_memberships: Mapped[list["DatasetMember"]] = relationship(
        "DatasetMember", back_populates="user", passive_deletes=True
    )
    spec_memberships: Mapped[list["SpecMember"]] = relationship(
        "SpecMember", back_populates="user", passive_deletes=True
    )
    comments: Mapped[list["Comment"]] = relationship(
        "Comment", back_populates="user", passive_deletes=True
    )
    comment_reactions: Mapped[list["CommentReaction"]] = relationship(
        "CommentReaction", back_populates="user", passive_deletes=True
    )
    thread_comments: Mapped[list["ThreadComment"]] = relationship(
        "ThreadComment", back_populates="user", passive_deletes=True
    )
    thread_comment_reactions: Mapped[list["ThreadCommentReaction"]] = relationship(
        "ThreadCommentReaction", back_populates="user", passive_deletes=True
    )
    api_tokens: Mapped[list["ApiToken"]] = relationship(
        "ApiToken", back_populates="user", passive_deletes=True
    )


class UserFeature(Base):
    """A repository integration a user switched on for themselves.

    A row means on; no row means off. Removed with the user by the foreign key,
    so account deletion needs no step of its own.
    See docs/administration.md, *Repository integrations*.
    """

    __tablename__ = "user_features"

    user_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    feature: Mapped[str] = mapped_column(String(50), primary_key=True)
