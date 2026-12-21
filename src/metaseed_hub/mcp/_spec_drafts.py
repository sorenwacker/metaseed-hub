"""The caller's draft table, as the store metaseed's Spec Builder MCP tools edit.

metaseed defines the tools once and a host registers them with a store
(metaseed ADR 011). This one keeps the drafts where the web editor keeps them,
in ``SpecDraft`` rows of the caller's own account, and saves every edit the way
a browser save is saved, so an agent and a browser cannot overwrite each other.
"""

from __future__ import annotations

import copy
import logging
from typing import TYPE_CHECKING, Any

from metaseed.agent.mcp.spec_drafts import DraftEntry
from metaseed.specs.builder import SpecBuilder
from sqlalchemy import func, select

from metaseed_hub.models import SpecDraft

if TYPE_CHECKING:
    from datetime import datetime

    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import ProfileSpec
    from sqlalchemy.ext.asyncio import AsyncSession

    from metaseed_hub.mcp._contracts import ProfileSpecResolver
    from metaseed_hub.models import User

logger = logging.getLogger("metaseed_hub")


class DraftTableSpecStore:
    """One caller's drafts, for the length of one tool call.

    Args:
        session: The call's database session.
        user: The user the call's token names.
        profile_spec: Resolves a profile name and version as the caller may
            see it, built-in first, then published.
    """

    def __init__(
        self, session: AsyncSession, user: User, profile_spec: ProfileSpecResolver
    ) -> None:
        self._session = session
        self._user = user
        self._profile_spec = profile_spec
        # What ``open`` read, by address, for ``commit`` to save against.
        self._opened: dict[str, tuple[SpecDraft, SpecBuilderState, datetime]] = {}

    def _own(self) -> list[Any]:
        return [SpecDraft.tenant_id == self._user.tenant_id, SpecDraft.user_id == self._user.id]

    async def _row(self, draft: str) -> SpecDraft:
        """The caller's draft by name, or by ``name@version`` when the name is not enough."""
        name, _, version = draft.rpartition("@") if "@" in draft else (draft, "", "")
        conditions = [*self._own(), SpecDraft.name == name]
        if version:
            conditions.append(SpecDraft.version == version)
        result = await self._session.execute(
            select(SpecDraft).where(*conditions).order_by(SpecDraft.version)
        )
        rows = list(result.scalars().all())
        if not rows:
            raise ValueError(f"No specification draft named {name!r} in your account")
        if len(rows) > 1:
            versions = ", ".join(row.version for row in rows)
            raise ValueError(
                f"You hold several drafts named {name!r}: versions {versions}. "
                f"Name one as {name}@<version>."
            )
        return rows[0]

    async def _address(self, row: SpecDraft) -> str:
        """``name``, or ``name@version`` while the caller holds the name twice."""
        held = await self._session.scalar(
            select(func.count())
            .select_from(SpecDraft)
            .where(*self._own(), SpecDraft.name == row.name)
        )
        return f"{row.name}@{row.version}" if held and held > 1 else row.name

    async def create(
        self,
        name: str,
        spec: ProfileSpec,
        *,
        template_source: tuple[str, str] | None = None,
    ) -> str:
        """Store ``spec`` as a new draft; refuse a name and version the caller holds."""
        from metaseed_hub.ui.spec_builder.access import create_new_draft

        taken = await self._session.scalar(
            select(SpecDraft.id).where(
                *self._own(), SpecDraft.name == name, SpecDraft.version == spec.version
            )
        )
        if taken is not None:
            raise ValueError(f"A draft named {name!r} at version {spec.version} already exists")
        row = await create_new_draft(
            self._session,
            user_id=self._user.id,
            tenant_id=self._user.tenant_id,
            name=name,
            spec=spec,
            template_source=template_source,
        )
        logger.info("mcp: %s created spec draft %r", self._user.email, name)
        return await self._address(row)

    async def open(self, draft: str) -> SpecBuilder:
        """A builder over a copy of the draft, and the revision it was read at."""
        from metaseed_hub.ui.spec_builder.access import state_of

        row = await self._row(draft)
        state = state_of(row)
        if state.spec is None:
            raise ValueError(f"Draft {row.name!r} holds no specification to edit")
        self._opened[draft] = (row, state, row.updated_at)
        return SpecBuilder.from_spec(copy.deepcopy(state.spec))

    async def commit(self, draft: str, builder: SpecBuilder) -> str:
        """Save the edit the way a browser save is saved, against the revision read.

        Raises:
            ValueError: If the draft changed since it was read, or the edited
                specification would not load again.
        """
        from metaseed_hub.ui.spec_builder.access import DraftConflictError, save_state_to_draft
        from metaseed_hub.ui.spec_builder.state import SpecNotSavedError

        row, state, revision = self._opened.pop(draft)
        state.spec = builder.spec
        try:
            await save_state_to_draft(self._session, state, row, expected_revision=revision)
        except DraftConflictError as exc:
            raise ValueError(
                f"Draft {row.name!r} changed since this call read it, so the edit was not "
                "saved. Repeat it on the current draft."
            ) from exc
        except SpecNotSavedError as exc:
            raise ValueError(str(exc)) from exc
        return await self._address(row)

    async def delete(self, draft: str) -> None:
        """Remove the draft, unless datasets are built on it."""
        from metaseed_hub.ui.spec_builder.access import delete_draft

        dependents = await delete_draft(self._session, await self._row(draft))
        if dependents:
            raise ValueError(
                f"{len(dependents)} dataset(s) are built on {draft!r} "
                f"({', '.join(dependents)}); delete or move them first"
            )
        logger.info("mcp: %s deleted spec draft %r", self._user.email, draft)

    async def drafts(self) -> list[DraftEntry]:
        """The caller's drafts, most recently changed first."""
        result = await self._session.execute(
            select(SpecDraft).where(*self._own()).order_by(SpecDraft.updated_at.desc())
        )
        rows = list(result.scalars().all())
        held: dict[str, int] = {}
        for row in rows:
            held[row.name] = held.get(row.name, 0) + 1
        return [
            DraftEntry(
                name=row.name,
                version=row.version,
                address=f"{row.name}@{row.version}" if held[row.name] > 1 else row.name,
            )
            for row in rows
        ]

    async def profile(self, profile: str, version: str) -> ProfileSpec:
        """A built-in or published profile the caller may see."""
        spec: ProfileSpec = await self._profile_spec(
            self._session,
            profile,
            version,
            prefer_tenant=self._user.tenant_id,
            for_user_id=self._user.id,
        )
        return spec
