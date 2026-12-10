"""Stored specifications the installed metaseed refuses (metaseed #540).

A rule added to the specification format applies to every stored draft and
published specification. Their pages now say so instead of failing, which
also keeps them out of the error list, so admins read the whole set here:
after a metaseed upgrade it is what the new rules made unusable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from metaseed_hub.models import Spec, SpecDraft
from metaseed_hub.ui.spec_builder.state import StoredSpecError, dict_to_spec
from metaseed_hub.ui.spec_builder.versioning import SpecVersionError


@dataclass(frozen=True)
class RefusedSpecification:
    """One stored specification that does not load, and why."""

    kind: str
    name: str
    version: str
    owner_email: str | None
    problems: tuple[str, ...]
    repair_url: str | None


def _problems(spec_data: dict[str, Any] | None) -> tuple[str, ...]:
    stored = (spec_data or {}).get("spec")
    if not stored:
        return ()
    try:
        dict_to_spec(stored)
    except StoredSpecError as error:
        return tuple(error.problems)
    except SpecVersionError as error:
        return (str(error),)
    return ()


async def refused_specifications(session: AsyncSession) -> list[RefusedSpecification]:
    """Every stored draft and published specification the running metaseed refuses.

    Args:
        session: Database session.

    Returns:
        The refused ones, drafts first, each with its owner, its problems and,
        for a draft, its Repair page.
    """
    refused: list[RefusedSpecification] = []
    drafts = await session.execute(select(SpecDraft).options(selectinload(SpecDraft.user)))
    for draft in drafts.scalars():
        problems = _problems(draft.spec_data)
        if problems:
            refused.append(
                RefusedSpecification(
                    kind="draft",
                    name=draft.name,
                    version=draft.version,
                    owner_email=draft.user.email if draft.user else None,
                    problems=problems,
                    repair_url=f"/hub/spec-builder/{draft.id}",
                )
            )
    specs = await session.execute(
        select(Spec).options(selectinload(Spec.created_by)).where(Spec.deleted_at.is_(None))
    )
    for spec in specs.scalars():
        problems = _problems(spec.spec_data)
        if problems:
            refused.append(
                RefusedSpecification(
                    kind="published",
                    name=spec.name,
                    version=spec.version,
                    owner_email=spec.created_by.email if spec.created_by else None,
                    problems=problems,
                    repair_url=None,
                )
            )
    return refused
