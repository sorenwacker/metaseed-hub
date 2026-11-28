"""Recording what happened to a dataset without changing its content.

Each event names its kind, who caused it and when; ``detail`` holds what the
timeline needs to describe it. See docs/datasets/versions.md, *Events*.

Kinds and their ``detail``:

- ``created``: ``origin``, the dataset's origin as created
  (see :mod:`metaseed_hub.dataset_origin`).
- ``published``: ``release_id``, ``release_number`` and ``audience_urn``
  of the release (see :mod:`metaseed_hub.releases`).
- ``audience_changed``: ``release_id``, ``release_number``, ``from`` and ``to``.
- ``unpublished``: ``release_id``, ``release_number`` and ``reason``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from metaseed_hub.models import DatasetEvent

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def record_event(
    session: AsyncSession,
    dataset_id: str,
    kind: str,
    actor_id: str | None,
    detail: dict[str, Any],
) -> DatasetEvent:
    """Add an event to a dataset's timeline, without committing.

    Args:
        session: Database session; the caller commits.
        dataset_id: The dataset it happened to.
        kind: One of the kinds in this module's table.
        actor_id: The person who caused it, or None for a caller acting without one.
        detail: What the timeline shows about it.
    """
    event = DatasetEvent(dataset_id=dataset_id, kind=kind, actor_id=actor_id, detail=detail)
    session.add(event)
    await session.flush()
    return event


async def events_of(session: AsyncSession, dataset_id: str) -> list[DatasetEvent]:
    """A dataset's events, newest first, with the people who caused them loaded."""
    from sqlalchemy.orm import selectinload

    result = await session.execute(
        select(DatasetEvent)
        .where(DatasetEvent.dataset_id == dataset_id)
        .options(selectinload(DatasetEvent.actor))
        .order_by(DatasetEvent.created_at.desc())
    )
    return list(result.scalars().all())
