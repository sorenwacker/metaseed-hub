"""Comment threads on specification drafts, published specifications and dataset releases.

The threads work the same way and differ in three things: the column a
comment names its subject by, who may take part, and who is told. A
:class:`Thread` carries those, and one set of handlers serves every subject.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.responses import Response

from metaseed_hub.models import ReactionType, ThreadComment, ThreadCommentReaction
from metaseed_hub.ui.render import refusal

#: Tells whoever should hear of a new comment: (session, actor_id, parent_author_id).
Notifier = Callable[[AsyncSession, str, str | None], Awaitable[None]]


def is_comment_id(value: str) -> bool:
    """Whether `value` could name a comment.

    ThreadComment ids are UUID-typed columns, so a malformed value raises a
    DBAPIError on Postgres rather than matching nothing. Checking the syntax
    first turns that 500 into the 404 it always was.

    Args:
        value: A client-supplied comment id.

    Returns:
        True when the value parses as a UUID.
    """
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class Thread:
    """One subject's comments.

    Attributes:
        column: The ThreadComment column naming the subject.
        subject_id: The draft, specification or release.
        url: Where the thread's routes live, for the template's buttons.
        notify: Tells whoever should hear of a new comment.
        templates: Renders the thread; injected by whoever composes the routes.
    """

    column: Any
    subject_id: str
    url: str
    notify: Notifier
    templates: Jinja2Templates

    def owns(self, comment_id: str) -> Any:
        """The condition selecting ``comment_id`` within this thread only."""
        return (ThreadComment.id == comment_id) & (self.column == self.subject_id)


async def thread_html(
    request: Request, thread: Thread, session: AsyncSession, user_id: str
) -> Response:
    """Render the comments list partial of one thread.

    Args:
        request: FastAPI request
        thread: Whose comments
        session: Database session
        user_id: Database User.id (not keycloak_id)
    """
    # The whole thread in one query, then assembled here, as the dataset
    # panel does. Eager loading stopped one level down while the template
    # recurses without bound and reads ``replies`` on every reply, so a
    # reply to a reply was a lazy load on the AsyncSession: MissingGreenlet,
    # a 500 from every route that returns this panel.
    result = await session.execute(
        select(ThreadComment)
        .where(thread.column == thread.subject_id)
        .options(selectinload(ThreadComment.user), selectinload(ThreadComment.reactions))
        .order_by(ThreadComment.created_at.desc())
    )
    every = list(result.scalars().all())
    children: dict[str, list[ThreadComment]] = {}
    for comment in every:
        if comment.parent_id:
            children.setdefault(str(comment.parent_id), []).append(comment)
    for comment in every:
        # Set on the loaded instances, so the template never triggers a
        # load at any depth.
        comment.__dict__["replies"] = children.get(str(comment.id), [])
    comments = [c for c in every if c.parent_id is None]

    return thread.templates.TemplateResponse(
        request,
        "partials/spec_comments_list.html",
        {
            "comments": comments,
            "comments_url": thread.url,
            "current_user_id": user_id,
        },
    )


def comment_text(content: str) -> str | None:
    """The text a comment is stored with, or None when it holds nothing.

    A textarea's ``required`` accepts a comment of spaces, which stripped to an
    empty comment with an author and no text. Dataset comments and the threads
    are two implementations over two tables; both take the text from here.

    Args:
        content: The comment as posted.

    Returns:
        The text without surrounding whitespace, or None when none is left.
    """
    return content.strip() or None


def no_text() -> HTMLResponse:
    """The refusal of a comment that holds nothing but whitespace."""
    return refusal("A comment needs text.", 400)


def _parent_not_found() -> HTMLResponse:
    return refusal("Parent comment not found", 404)


async def add_comment(
    request: Request,
    thread: Thread,
    session: AsyncSession,
    user_id: str,
    content: str,
    parent_id: str | None,
) -> Response:
    """Post a comment, or a reply to one in the same thread, and tell who should hear."""
    text = comment_text(content)
    if text is None:
        return no_text()
    # Only accept parent_id if it names a comment in THIS thread, so a
    # client-supplied parent cannot link a reply across subjects, or from a
    # release into a private draft.
    resolved_parent_id: str | None = None
    parent_author_id: str | None = None
    if parent_id:
        if not is_comment_id(parent_id):
            return refusal("Parent comment not found", 404)
        parent = (
            await session.execute(select(ThreadComment).where(thread.owns(parent_id)))
        ).scalar_one_or_none()
        if parent is None:
            # Deleted between load and submit, or never in this thread: a
            # 404 as the dataset route answers, not a new root comment
            # posted in its place with a 200.
            return refusal("Parent comment not found", 404)
        resolved_parent_id = parent.id
        parent_author_id = parent.user_id

    comment = ThreadComment(user_id=user_id, parent_id=resolved_parent_id, content=text)
    setattr(comment, thread.column.key, thread.subject_id)
    session.add(comment)
    await thread.notify(session, user_id, parent_author_id)
    await session.commit()

    return await thread_html(request, thread, session, user_id)


async def delete_comment(
    request: Request, thread: Thread, session: AsyncSession, user_id: str, comment_id: str
) -> Response:
    """Delete a comment through its own thread, and only by its author."""
    if not is_comment_id(comment_id):
        return refusal("Comment not found", 404)

    comment = (
        await session.execute(select(ThreadComment).where(thread.owns(comment_id)))
    ).scalar_one_or_none()
    if comment and comment.user_id == user_id:
        await session.delete(comment)
        await session.commit()

    return await thread_html(request, thread, session, user_id)


async def react_to_comment(
    request: Request,
    thread: Thread,
    session: AsyncSession,
    user_id: str,
    comment_id: str,
    reaction: str,
) -> Response:
    """Add, change or take back a reaction on a comment in this thread."""
    # The reaction is a client-controlled string; an unrecognized value
    # must be a validation error, not an unhandled ValueError (500).
    try:
        reaction_type = ReactionType(reaction)
    except ValueError:
        return refusal("Invalid reaction", 400)

    if not is_comment_id(comment_id):
        return refusal("Comment not found", 404)

    # Confirm the comment belongs to this thread before reacting. Without
    # this someone in one thread could toggle a reaction on another's
    # comment by supplying its comment_id.
    if (
        await session.execute(select(ThreadComment).where(thread.owns(comment_id)))
    ).scalar_one_or_none() is None:
        return refusal("Comment not found", 404)

    existing = (
        await session.execute(
            select(ThreadCommentReaction).where(
                ThreadCommentReaction.comment_id == comment_id,
                ThreadCommentReaction.user_id == user_id,
            )
        )
    ).scalar_one_or_none()

    if existing:
        if existing.reaction == reaction_type:
            # Toggle off - remove reaction
            await session.delete(existing)
        else:
            # Change reaction type
            existing.reaction = reaction_type
    else:
        session.add(
            ThreadCommentReaction(comment_id=comment_id, user_id=user_id, reaction=reaction_type)
        )

    await session.commit()

    return await thread_html(request, thread, session, user_id)
