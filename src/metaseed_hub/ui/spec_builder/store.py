"""The draft table as the store of metaseed's Spec Builder editor (#395).

metaseed's editor (``metaseed.web.spec_editor``, metaseed ADR 010) asks its
host for the draft a request edits and hands each edit back. The hub answers
from its draft table, with the same loader, role gate and writer its own
routes use, so an edit made in the editor is held to the revision check, the
name check and the not-saved check like any other.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.database import get_session

from .access import get_user_context, load_state_for_draft, require_edit_role, save_state_to_draft

if TYPE_CHECKING:
    from metaseed.session.spec_builder import SpecBuilderState

    from metaseed_hub.models import SpecDraft


#: Where metaseed's editor is mounted, the draft's page beside it: the router
#: and the page ask ``editor_url`` with this one prefix.
EDITOR_PREFIX = "/spec-builder/{draft_id}"


async def bind_session(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> None:
    """Give the editor's request its database session, for the store to use.

    A router dependency, so the session lives for the whole request: the store
    reads the draft and writes it back on the same session, and so under the
    row lock ``save_state_to_draft`` takes.
    """
    request.state.db_session = session


def _session(request: Request) -> AsyncSession:
    session: AsyncSession = request.state.db_session
    return session


class DraftTableStore:
    """metaseed's ``DraftStore`` over the hub's ``SpecDraft`` rows.

    The draft is the one the path's ``draft_id`` names. A reader needs any role
    on it; anything but a read needs the editor or owner role, so a viewer sees
    every panel and changes nothing.
    """

    async def open(self, request: Request, *, for_edit: bool) -> SpecBuilderState:
        """The draft's state, from the cache while the row has not moved.

        Raises:
            AuthRequiredError: Without a usable session.
            HTTPException: 404 for an unknown draft, 403 for one the account may
                not open, or may not change when ``for_edit``.
        """
        session = _session(request)
        user_id, _tenant_id = await get_user_context(request, session)
        state, draft = await load_state_for_draft(session, request.path_params["draft_id"], user_id)
        if for_edit:
            await require_edit_role(session, draft, user_id)
        request.state.spec_draft = draft
        return state

    async def commit(self, request: Request, state: SpecBuilderState) -> None:
        """Store the edited state in the draft row it was read from.

        Raises:
            DraftConflictError: If the row moved since the state was read.
            SpecNotSavedError: If the specification would not load again.
        """
        draft: SpecDraft = request.state.spec_draft
        await save_state_to_draft(_session(request), state, draft)
