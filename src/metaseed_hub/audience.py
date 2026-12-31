"""Who may see a published specification.

Publishing meant visible to every user of the hub, which left a working group
no way to release a specification to itself. A specification now carries an
audience: ``NULL`` for everyone, or a SRAM collaboration or group URN for its
members. Every surface that lists a published specification reads this one
rule, because a specification hidden on one page and offered by another is not
hidden at all.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import or_

from metaseed_hub.models import Spec

if TYPE_CHECKING:
    from collections.abc import Iterable

    from sqlalchemy.ext.asyncio import AsyncSession

#: The audience of a specification every user of the hub may see. Stored as
#: NULL: an absent restriction, rather than a URN standing for "all".
EVERYONE: str | None = None


def visible_to(urns: Iterable[str], column: Any = None) -> Any:
    """The condition selecting what ``urns`` may see.

    Args:
        urns: Every URN the person is entitled to, both their groups and the
            collaborations those sit in.
        column: The audience column to test; a specification's when omitted. A
            dataset release passes its own, under the same rule.

    Returns:
        A SQLAlchemy condition, for adding to a query over the column's table.
    """
    audience = Spec.audience_urn if column is None else column
    wanted = list(urns)
    if not wanted:
        return audience.is_(None)
    return or_(audience.is_(None), audience.in_(wanted))


async def visible_specs(session: AsyncSession, user_id: str | None) -> Any:
    """The condition selecting the specifications ``user_id`` may see.

    Reads the membership recorded at the person's last sign-in, so someone
    who has left a collaboration loses sight of its specifications once that
    record goes stale, without anyone acting.

    Args:
        session: Database session.
        user_id: The person asking, or ``None`` when nobody is signed in, who
            sees only what everyone sees.
    """
    if user_id is None:
        return visible_to(())
    from metaseed_hub.collaborations import entitled_urns_of

    return visible_to(await entitled_urns_of(session, user_id))


def audience_label(urn: str | None) -> str:
    """How an audience is named in the interface."""
    if urn is None:
        return "Everyone"
    from metaseed_hub.collaborations import grant_label

    return grant_label(urn)


async def audience_for_publisher(
    session: AsyncSession, user_id: str, chosen: str | None
) -> str | None:
    """The audience to store, once the publisher is known to be in it.

    Shared by specifications and dataset releases, so the two cannot disagree
    about what an empty choice means or who may address a collaboration.

    Args:
        session: Database session.
        user_id: The person publishing.
        chosen: What the form sent: a collaboration URN, or empty for everyone.

    Returns:
        The URN to store, or :data:`~metaseed_hub.audience.EVERYONE`.

    Raises:
        metaseed_hub.collaborations.NotInCollaborationError: If ``chosen`` is
            one of a collaboration's groups, which a release is never
            addressed to, or a collaboration the publisher's recorded
            membership does not put them in.
    """
    if not chosen:
        return EVERYONE
    from metaseed_hub.collaborations import (
        NotInCollaborationError,
        collaboration_urns_of,
        grant_label,
    )
    from metaseed_hub.entitlements import parse_group

    parsed = parse_group(chosen)
    if parsed is not None and parsed.group is not None:
        raise NotInCollaborationError(
            chosen,
            reason=(
                f"{grant_label(chosen)} is a group. A specification or a dataset "
                "release is published to a collaboration or to the whole hub; "
                "share it with a group instead."
            ),
        )
    if chosen not in await collaboration_urns_of(session, user_id):
        raise NotInCollaborationError(chosen)
    return chosen
