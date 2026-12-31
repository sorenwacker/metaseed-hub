"""The sharing routes, one set for every shared thing.

There were two nearly identical routers — one for datasets, one for
specification drafts — and none at all for published specifications, which is
why handing one to a colleague meant editing the database directly. The rules
live in :mod:`metaseed_hub.sharing`; these routes are the thin part: resolve
who is asking, call the rule, render the list again.

Every endpoint answers with the members list as HTML, so one panel template
serves all three kinds and htmx swaps it in place.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from metaseed_hub.auth import TokenUser
from metaseed_hub.collaborations import (
    NotInCollaborationError,
    collaborations_of,
    grant_label,
    people_in,
    short_name,
)
from metaseed_hub.sharing import (
    Role,
    SharedResource,
    SharingError,
    add_grant,
    add_member,
    grants_of,
    may_see_members,
    members_of,
    remove_grant,
    remove_member,
    resource_for,
    role_of,
    set_grant_role,
    set_role,
)
from metaseed_hub.ui.dependencies import DbSession, require_user
from metaseed_hub.ui.helpers.csrf import validate_csrf_token
from metaseed_hub.ui.render import render_template

router = APIRouter(prefix="/sharing", tags=["sharing"])

CurrentUser = Annotated[TokenUser, Depends(require_user)]


def _check_csrf(request: Request, form_token: str | None) -> None:
    """Refuse a change that carries no proof it came from our own page.

    Sharing is a state change driven by a form post; without this, another site
    could add itself to a colleague's dataset by pointing a form at this URL.
    The routes these replaced each carried this check, and dropping it in the
    move would have been a silent regression.
    """
    if not validate_csrf_token(request, form_token):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def _resource_or_404(kind: str) -> SharedResource:
    try:
        return resource_for(kind)
    except KeyError:
        # The kind comes from the URL; an unknown one is a wrong address, not a
        # server fault.
        raise HTTPException(status_code=404, detail="No such thing to share") from None


async def _viewer(session: DbSession, user: TokenUser) -> str:
    """The asking person's user id."""
    from metaseed_hub.ui.dependencies import ensure_tenant_and_user

    _tenant, db_user = await ensure_tenant_and_user(session, user)
    return str(db_user.id)


async def _seen_or_404(
    session: DbSession, resource: SharedResource, resource_id: str, user: TokenUser
) -> str:
    """The viewer's id, once they are allowed to see this resource's members.

    404 rather than 403: a stranger learns nothing about what exists.
    """
    viewer_id = await _viewer(session, user)
    if not await may_see_members(session, resource, resource_id, user_id=viewer_id):
        raise HTTPException(status_code=404, detail="Not found")
    return viewer_id


def access_summary(others: int, collaborations: list[str]) -> str:
    """What the Share button says: who has access besides the viewer.

    Args:
        others: People other than the viewer with a membership.
        collaborations: Short names of the collaborations granted access.

    Returns:
        ``Private`` when nobody else has access, otherwise the count of other
        people and the collaboration names, joined by `` · ``.
    """
    parts = []
    if others:
        parts.append(f"{others} {'person' if others == 1 else 'people'}")
    parts.extend(collaborations)
    return " · ".join(parts) or "Private"


async def _panel(
    request: Request,
    session: DbSession,
    resource: SharedResource,
    resource_id: str,
    viewer_id: str,
    *,
    error: str | None = None,
) -> HTMLResponse:
    """The members list as the asking person may see and act on it."""
    members = await members_of(session, resource, resource_id)
    grants = await grants_of(session, resource, resource_id)
    collaborations = await collaborations_of(session, viewer_id)
    suggestions: dict[str, str] = {}
    for collaboration in collaborations:
        for person in await people_in(session, collaboration.urn, viewer_id=viewer_id):
            if str(person.id) != str(viewer_id):
                suggestions[person.email] = person.display_name or person.email
    return render_template(  # type: ignore[return-value]
        request,
        "partials/members_panel.html",
        {
            "members": members,
            # The URN without its prefix keys a row; the name is what a person reads.
            "grants": [(grant, short_name(grant.urn), grant_label(grant.urn)) for grant in grants],
            "collaborations": collaborations,
            "people_suggestions": sorted(suggestions.items()),
            "access": access_summary(
                sum(1 for m in members if str(m.user_id) != str(viewer_id)),
                [grant_label(grant.urn) for grant in grants],
            ),
            "kind": resource.kind,
            "resource_id": resource_id,
            "viewer_id": viewer_id,
            "viewer_is_owner": await role_of(session, resource, resource_id, viewer_id)
            is Role.OWNER,
            "roles": list(Role),
            "grant_roles": [Role.EDITOR, Role.VIEWER],
            "error": error,
        },
    )


@router.get("/{kind}/{resource_id}/members", response_class=HTMLResponse)
async def list_members(
    request: Request, kind: str, resource_id: str, session: DbSession, user: CurrentUser
) -> HTMLResponse:
    """Who has access, and the controls for changing that."""
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    return await _panel(request, session, resource, resource_id, viewer_id)


@router.post("/{kind}/{resource_id}/members", response_class=HTMLResponse)
async def add(
    request: Request,
    kind: str,
    resource_id: str,
    session: DbSession,
    user: CurrentUser,
    email: str = Form(...),
    role: str = Form(Role.VIEWER.value),
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Give someone access by the address on their profile."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await add_member(
            session,
            resource,
            resource_id,
            actor_id=viewer_id,
            email=email,
            role=_role_or_refuse(role),
        )
    except SharingError as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


@router.patch("/{kind}/{resource_id}/members/{member_id}", response_class=HTMLResponse)
async def change_role(
    request: Request,
    kind: str,
    resource_id: str,
    member_id: str,
    session: DbSession,
    user: CurrentUser,
    role: str = Form(...),
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Change what one member may do."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await set_role(
            session,
            resource,
            resource_id,
            actor_id=viewer_id,
            user_id=member_id,
            role=_role_or_refuse(role),
        )
    except SharingError as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


@router.delete("/{kind}/{resource_id}/members/{member_id}", response_class=HTMLResponse)
async def remove(
    request: Request,
    kind: str,
    resource_id: str,
    member_id: str,
    session: DbSession,
    user: CurrentUser,
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Take away access — or leave, when removing yourself."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await remove_member(session, resource, resource_id, actor_id=viewer_id, user_id=member_id)
    except SharingError as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


@router.post("/{kind}/{resource_id}/collaborations", response_class=HTMLResponse)
async def grant(
    request: Request,
    kind: str,
    resource_id: str,
    session: DbSession,
    user: CurrentUser,
    urn: str = Form(...),
    role: str = Form(Role.VIEWER.value),
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Give everyone in a collaboration, or one of its groups, a role."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await add_grant(
            session,
            resource,
            resource_id,
            actor_id=viewer_id,
            urn=urn,
            role=_role_or_refuse(role),
        )
    except (SharingError, NotInCollaborationError) as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


@router.patch("/{kind}/{resource_id}/collaborations/{grant_id}", response_class=HTMLResponse)
async def change_grant(
    request: Request,
    kind: str,
    resource_id: str,
    grant_id: str,
    session: DbSession,
    user: CurrentUser,
    role: str = Form(...),
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Change what one collaboration may do."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await set_grant_role(
            session,
            resource,
            resource_id,
            actor_id=viewer_id,
            grant_id=grant_id,
            role=_role_or_refuse(role),
        )
    except SharingError as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


@router.delete("/{kind}/{resource_id}/collaborations/{grant_id}", response_class=HTMLResponse)
async def revoke_grant(
    request: Request,
    kind: str,
    resource_id: str,
    grant_id: str,
    session: DbSession,
    user: CurrentUser,
    csrf_token: str | None = Form(None),
) -> HTMLResponse:
    """Take a collaboration's access away."""
    _check_csrf(request, csrf_token)
    resource = _resource_or_404(kind)
    viewer_id = await _seen_or_404(session, resource, resource_id, user)
    error = None
    try:
        await remove_grant(session, resource, resource_id, actor_id=viewer_id, grant_id=grant_id)
    except SharingError as exc:
        error = str(exc)
    return await _panel(request, session, resource, resource_id, viewer_id, error=error)


def _role_or_refuse(role: str) -> Role:
    """``role`` as a :class:`Role`, refusing anything else.

    The value arrives from a form, so it is whatever the browser sent.
    """
    try:
        return Role(role)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"No such role: {role}") from None
