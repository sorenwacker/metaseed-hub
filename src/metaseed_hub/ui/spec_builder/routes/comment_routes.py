"""Comment and reaction routes for spec drafts and published specifications.

The handlers are shared with dataset releases; see
:mod:`metaseed_hub.ui.comment_threads`.
"""

from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from metaseed_hub.models import ThreadComment
from metaseed_hub.notifications import comment_posted
from metaseed_hub.sharing import resource_for
from metaseed_hub.ui.comment_threads import (
    Thread,
    add_comment,
    delete_comment,
    react_to_comment,
    thread_html,
)
from metaseed_hub.ui.spec_builder.access import require_draft_access, require_visible_spec

from ._common import SessionDep, UserContextDep

__all__ = ["register_comment_routes"]


async def _draft_thread(
    session: AsyncSession, draft_id: str, user_id: str, templates: Jinja2Templates
) -> Thread:
    await require_draft_access(session, draft_id, user_id)

    async def notify(session: AsyncSession, actor_id: str, parent_author_id: str | None) -> None:
        await comment_posted(
            session,
            resource_for("draft"),
            draft_id,
            actor_id=actor_id,
            parent_author_id=parent_author_id,
        )

    return Thread(
        ThreadComment.spec_draft_id, draft_id, f"/hub/spec-builder/{draft_id}", notify, templates
    )


async def _spec_thread(
    session: AsyncSession, spec_id: str, user_id: str, templates: Jinja2Templates
) -> Thread:
    spec = await require_visible_spec(session, spec_id, user_id)
    publisher_id = spec.created_by_id

    async def notify(session: AsyncSession, actor_id: str, parent_author_id: str | None) -> None:
        await comment_posted(
            session,
            resource_for("spec"),
            spec_id,
            actor_id=actor_id,
            parent_author_id=parent_author_id,
            publisher_id=publisher_id,
        )

    return Thread(
        ThreadComment.spec_id, spec_id, f"/hub/spec-builder/spec/{spec_id}", notify, templates
    )


def register_comment_routes(router: APIRouter, templates: Jinja2Templates) -> None:
    """Register comment and reaction routes for drafts and published specifications."""

    @router.get("/{draft_id}/comments", response_class=HTMLResponse)
    async def get_spec_comments(
        request: Request, draft_id: str, session: SessionDep, user_ctx: UserContextDep
    ) -> Response:
        """Get all comments for a spec draft."""
        user_id, _ = user_ctx
        thread = await _draft_thread(session, draft_id, user_id, templates)
        return await thread_html(request, thread, session, user_id)

    @router.post("/{draft_id}/comments", response_class=HTMLResponse)
    async def add_spec_comment(
        request: Request,
        draft_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        content: str = Form(...),
        parent_id: str | None = Form(None),
    ) -> Response:
        """Add a comment to a spec draft."""
        user_id, _ = user_ctx
        thread = await _draft_thread(session, draft_id, user_id, templates)
        return await add_comment(request, thread, session, user_id, content, parent_id)

    @router.delete("/{draft_id}/comments/{comment_id}", response_class=HTMLResponse)
    async def delete_spec_comment(
        request: Request,
        draft_id: str,
        comment_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Delete a spec comment (only by owner)."""
        user_id, _ = user_ctx
        thread = await _draft_thread(session, draft_id, user_id, templates)
        return await delete_comment(request, thread, session, user_id, comment_id)

    @router.post("/{draft_id}/comments/{comment_id}/react", response_class=HTMLResponse)
    async def react_to_spec_comment(
        request: Request,
        draft_id: str,
        comment_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        reaction: str = Form(...),
    ) -> Response:
        """Add or toggle a reaction on a spec comment."""
        user_id, _ = user_ctx
        thread = await _draft_thread(session, draft_id, user_id, templates)
        return await react_to_comment(request, thread, session, user_id, comment_id, reaction)

    @router.get("/spec/{spec_id}/comments", response_class=HTMLResponse)
    async def get_published_spec_comments(
        request: Request, spec_id: str, session: SessionDep, user_ctx: UserContextDep
    ) -> Response:
        """Get all comments on a published specification."""
        user_id, _ = user_ctx
        thread = await _spec_thread(session, spec_id, user_id, templates)
        return await thread_html(request, thread, session, user_id)

    @router.post("/spec/{spec_id}/comments", response_class=HTMLResponse)
    async def add_published_spec_comment(
        request: Request,
        spec_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        content: str = Form(...),
        parent_id: str | None = Form(None),
    ) -> Response:
        """Add a comment to a published specification."""
        user_id, _ = user_ctx
        thread = await _spec_thread(session, spec_id, user_id, templates)
        return await add_comment(request, thread, session, user_id, content, parent_id)

    @router.delete("/spec/{spec_id}/comments/{comment_id}", response_class=HTMLResponse)
    async def delete_published_spec_comment(
        request: Request,
        spec_id: str,
        comment_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
    ) -> Response:
        """Delete a comment on a published specification (only by its author)."""
        user_id, _ = user_ctx
        thread = await _spec_thread(session, spec_id, user_id, templates)
        return await delete_comment(request, thread, session, user_id, comment_id)

    @router.post("/spec/{spec_id}/comments/{comment_id}/react", response_class=HTMLResponse)
    async def react_to_published_spec_comment(
        request: Request,
        spec_id: str,
        comment_id: str,
        session: SessionDep,
        user_ctx: UserContextDep,
        reaction: str = Form(...),
    ) -> Response:
        """Add or toggle a reaction on a comment on a published specification."""
        user_id, _ = user_ctx
        thread = await _spec_thread(session, spec_id, user_id, templates)
        return await react_to_comment(request, thread, session, user_id, comment_id, reaction)
