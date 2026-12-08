"""Read-only reports of what a dataset holds beyond its entities.

Its members and collaboration grants, its comments, its versions and its
releases, as plain dictionaries. The REST API and the MCP endpoint both return
these, so the two report the same thing; each caller decides who may read the
dataset before asking. Nothing here writes: sharing, publishing and commenting
are done in the web interface. See docs/developer/api.md, *Reading a dataset's
history and sharing*.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from metaseed_hub.models import Comment, DatasetRelease, DatasetVersion
from metaseed_hub.models.comments import ReactionType
from metaseed_hub.sharing import grants_of, members_of, resource_for


class NoSuchVersionError(LookupError):
    """The dataset has no version with the requested number."""


def _when(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _author(user: Any) -> dict[str, str | None]:
    if user is None:
        return {"author": None, "author_email": None}
    return {"author": user.display_name or user.email, "author_email": user.email}


async def members(session: AsyncSession, dataset_id: str) -> dict[str, list[dict[str, Any]]]:
    """Who has access to a dataset: people with their role, and collaboration grants.

    Args:
        session: Database session.
        dataset_id: The dataset.

    Returns:
        ``members`` (display name, email, role, since) and ``grants`` (URN, role).
    """
    resource = resource_for("dataset")
    people = await members_of(session, resource, dataset_id)
    grants = await grants_of(session, resource, dataset_id)
    return {
        "members": [
            {
                "display_name": m.user.display_name,
                "email": m.user.email,
                "role": m.role.value,
                "since": _when(m.created_at),
            }
            for m in people
        ],
        "grants": [{"urn": g.urn, "role": g.role.value} for g in grants],
    }


async def comments(session: AsyncSession, dataset_id: str) -> list[dict[str, Any]]:
    """A dataset's comments, oldest first, replies carrying their parent's id.

    Args:
        session: Database session.
        dataset_id: The dataset.

    Returns:
        One entry per comment, with its author and reaction counts.
    """
    result = await session.execute(
        select(Comment)
        .where(Comment.dataset_id == dataset_id)
        .options(selectinload(Comment.user), selectinload(Comment.reactions))
        .order_by(Comment.created_at, Comment.id)
    )
    return [
        {
            "id": c.id,
            "parent_id": c.parent_id,
            **_author(c.user),
            "content": c.content,
            "created_at": _when(c.created_at),
            "likes": sum(r.reaction is ReactionType.LIKE for r in c.reactions),
            "dislikes": sum(r.reaction is ReactionType.DISLIKE for r in c.reactions),
        }
        for c in result.scalars().all()
    ]


def _version_entry(version: DatasetVersion) -> dict[str, Any]:
    return {
        "number": version.version_number,
        "created_at": _when(version.created_at),
        **_author(version.created_by),
        "name": version.name,
        "note": version.note,
        "spec_name": version.spec_name,
        "spec_version": version.spec_version,
    }


async def versions(session: AsyncSession, dataset_id: str) -> list[dict[str, Any]]:
    """A dataset's versions, newest first, without their contents.

    Args:
        session: Database session.
        dataset_id: The dataset.

    Returns:
        One entry per version.
    """
    result = await session.execute(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .options(selectinload(DatasetVersion.created_by))
        .order_by(DatasetVersion.version_number.desc())
    )
    return [_version_entry(v) for v in result.scalars().all()]


async def version(session: AsyncSession, dataset_id: str, number: int) -> dict[str, Any]:
    """One version of a dataset, with its stored contents under ``data``.

    Args:
        session: Database session.
        dataset_id: The dataset.
        number: The version number.

    Returns:
        The version's entry, as :func:`versions` gives it, plus ``data``.

    Raises:
        NoSuchVersionError: When the dataset has no version of that number.
    """
    result = await session.execute(
        select(DatasetVersion)
        .where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.version_number == number,
        )
        .options(selectinload(DatasetVersion.created_by))
    )
    found = result.scalar_one_or_none()
    if found is None:
        raise NoSuchVersionError(f"The dataset has no version {number}")
    return {**_version_entry(found), "data": found.data}


async def releases(session: AsyncSession, dataset_id: str) -> list[dict[str, Any]]:
    """A dataset's releases, newest first, withdrawn ones included.

    Args:
        session: Database session.
        dataset_id: The dataset.

    Returns:
        One entry per release; ``audience`` is null for every user of the hub.
    """
    result = await session.execute(
        select(DatasetRelease)
        .where(DatasetRelease.dataset_id == dataset_id)
        .order_by(DatasetRelease.release_number.desc())
    )
    return [
        {
            "number": r.release_number,
            "name": r.name,
            "profile": r.profile,
            "version": r.version,
            "audience": r.audience_urn,
            "content_hash": r.content_hash,
            "dataset_version": r.dataset_version_number,
            "license": r.license,
            "published_at": _when(r.created_at),
            "withdrawn_at": _when(r.withdrawn_at),
            "withdrawal_reason": r.withdrawal_reason,
        }
        for r in result.scalars().all()
    ]
