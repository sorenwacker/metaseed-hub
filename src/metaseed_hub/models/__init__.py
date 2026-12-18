"""SQLAlchemy models for metaseed-hub.

A package split by aggregate; every name is re-exported here so call sites and
Alembic keep importing ``from metaseed_hub.models import X``. Importing this
module imports every model module, which is what lets SQLAlchemy resolve the
string-name relationships and Alembic autogenerate see the full schema.
"""

from metaseed_hub.sharing import Role

from .base import Base, _enum_values
from .collaborations import (
    CollaborationConsent,
    DatasetCollaborationGrant,
    GroupMembership,
    SpecCollaborationGrant,
    SpecDraftCollaborationGrant,
)
from .comments import (
    Comment,
    CommentReaction,
    ReactionType,
    ThreadComment,
    ThreadCommentReaction,
)
from .datasets import Dataset, DatasetEvent, DatasetMember, DatasetVersion
from .identity import Tenant, User, UserFeature
from .import_jobs import ImportJob
from .mixins import SoftDeleteMixin, TimestampMixin
from .notifications import Notification
from .operations import ApiToken, ErrorEvent, McpToolCalls, SeekConnection
from .releases import DatasetRelease
from .specs import (
    Spec,
    SpecDraft,
    SpecDraftMember,
    SpecMember,
    SpecStatus,
)

__all__ = [
    "Role",
    "ApiToken",
    "Base",
    "CollaborationConsent",
    "Comment",
    "CommentReaction",
    "Dataset",
    "DatasetCollaborationGrant",
    "DatasetEvent",
    "DatasetMember",
    "DatasetRelease",
    "DatasetVersion",
    "ErrorEvent",
    "GroupMembership",
    "ImportJob",
    "McpToolCalls",
    "Notification",
    "ReactionType",
    "SeekConnection",
    "SoftDeleteMixin",
    "Spec",
    "SpecCollaborationGrant",
    "ThreadComment",
    "ThreadCommentReaction",
    "SpecDraft",
    "SpecDraftCollaborationGrant",
    "SpecDraftMember",
    "SpecMember",
    "SpecStatus",
    "Tenant",
    "TimestampMixin",
    "User",
    "UserFeature",
    "_enum_values",
]
