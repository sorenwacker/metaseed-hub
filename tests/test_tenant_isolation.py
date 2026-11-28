"""Tenant- and scope-isolation tests for comment and member routes.

These cover the 2026-06-20 review findings where a record (comment, reaction,
member) was resolved by id without confirming it belonged to the dataset/draft
named in the URL or to the caller's tenant:

- M4: ``delete_dataset_comment`` must scope the comment to the URL dataset.
- M5: ``react_to_comment`` must scope the comment to the URL dataset.
- M10: ``delete_spec_comment`` must enforce ``require_draft_access`` and scope
  the comment to the URL draft.

M12 scoped the ``add_spec_member`` invitee lookup to the caller's tenant, which
broke sharing outright: every account has its own tenant, so no invitee is ever
in the caller's. The ambiguity M12 guarded against is now prevented by
``uq_users_email`` instead, and the lookup is covered by
``tests/test_cross_account_sharing.py``.

The 2026-06-22 follow-ups extend the same theme:

- H4: ``get_dataset_state_for_mutation`` (backing all table mutations) must reject
  a dataset the caller has no access to, not just a missing one.
- H6: ``require_dataset_owner`` must deny a VIEWER member owner-only operations.
- M8: ``react_to_spec_comment`` must scope the comment to the URL draft.

They exercise the real route handlers against a database session, so they need
Postgres (``make up``); without it they error in the shared session fixture like
the rest of the database-backed suite.
"""

from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.models import (
    Comment,
    CommentReaction,
    DatasetMember,
    Role,
    Tenant,
    ThreadComment,
    ThreadCommentReaction,
    User,
)
from metaseed_hub.ui import dependencies as deps_module
from metaseed_hub.ui.dependencies import require_dataset_owner, tenant_slug_for
from metaseed_hub.ui.helpers import CSRF_TOKEN_COOKIE, get_or_create_csrf_token
from metaseed_hub.ui.routes.dataset import comments as comments_module
from metaseed_hub.ui.spec_builder.routes.comment_routes import register_comment_routes
from tests.factories import make_dataset, make_spec_draft, make_tenant, make_user


# A 43-character token (base64 of 32 bytes) that matches in cookie and header.
def _signed_csrf() -> str:
    """Mint a signed CSRF token as the application issues it."""
    request = Mock()
    request.cookies = {}
    return get_or_create_csrf_token(request)


_CSRF = _signed_csrf()


def _csrf_request() -> Mock:
    """A request mock carrying a matching CSRF cookie and header."""
    request = Mock()
    request.cookies = {CSRF_TOKEN_COOKIE: _CSRF}
    request.headers = {"X-CSRF-Token": _CSRF}
    return request


async def _caller_with_tenant(session: AsyncSession) -> tuple[TokenUser, User]:
    """Persist a tenant and its user, returning the token and the User row.

    The tenant slug is derived from the subject so ``get_tenant_for_user`` resolves it.
    """
    sub = "caller01-isolation"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    db_user = make_user(tenant=tenant, keycloak_id=sub, email="caller@example.com")
    session.add(db_user)
    await session.commit()
    token = TokenUser(sub=sub, email="caller@example.com", name="Caller", roles=[])
    return token, db_user


# --- M4 / M5: dataset comment routes ----------------------------------------


@pytest.mark.asyncio
async def test_delete_comment_scoped_to_url_dataset(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A comment is only deleted through the dataset it belongs to."""
    monkeypatch.setattr(
        comments_module, "_get_comments_html", AsyncMock(return_value=Response("ok"))
    )
    token, db_user = await _caller_with_tenant(session)
    tenant = await session.get(Tenant, db_user.tenant_id)
    ds_a = make_dataset(tenant=tenant, name="ds-a")
    ds_b = make_dataset(tenant=tenant, name="ds-b")
    session.add_all([ds_a, ds_b])
    await session.flush()
    comment = Comment(dataset_id=ds_b.id, user_id=db_user.id, content="hi")
    session.add(comment)
    await session.commit()

    # Deleting via the wrong dataset must not remove the comment.
    await comments_module.delete_dataset_comment(
        request=_csrf_request(),
        dataset_id=ds_a.id,
        comment_id=comment.id,
        session=session,
        user=token,
    )
    assert await session.get(Comment, comment.id) is not None

    # Deleting via the owning dataset removes it.
    await comments_module.delete_dataset_comment(
        request=_csrf_request(),
        dataset_id=ds_b.id,
        comment_id=comment.id,
        session=session,
        user=token,
    )
    assert await session.get(Comment, comment.id) is None


@pytest.mark.asyncio
async def test_react_to_comment_scoped_to_url_dataset(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reacting through a foreign dataset is rejected and creates no reaction."""
    monkeypatch.setattr(
        comments_module, "_get_comments_html", AsyncMock(return_value=Response("ok"))
    )
    token, db_user = await _caller_with_tenant(session)
    tenant = await session.get(Tenant, db_user.tenant_id)
    ds_a = make_dataset(tenant=tenant, name="ds-a")
    ds_b = make_dataset(tenant=tenant, name="ds-b")
    session.add_all([ds_a, ds_b])
    await session.flush()
    comment = Comment(dataset_id=ds_b.id, user_id=db_user.id, content="hi")
    session.add(comment)
    await session.commit()

    response = await comments_module.react_to_comment(
        request=_csrf_request(),
        dataset_id=ds_a.id,
        comment_id=comment.id,
        session=session,
        user=token,
        reaction="like",
    )

    assert response.status_code == 404
    result = await session.execute(
        select(CommentReaction).where(CommentReaction.comment_id == comment.id)
    )
    assert result.first() is None


# --- M10 / M12: spec builder routes ------------------------------------------


def _templates() -> Jinja2Templates:
    """A templates object whose rendering is stubbed out for unit isolation."""
    from pathlib import Path

    templates = Jinja2Templates(
        directory=str(Path(__file__).parent.parent / "src/metaseed_hub/ui/templates")
    )
    templates.TemplateResponse = lambda *args, **kwargs: Response("ok")  # type: ignore[method-assign]
    return templates


def _endpoint(register: object, method: str, path_contains: str) -> object:
    """Build a router via ``register`` and return the matching endpoint."""
    router = APIRouter()
    register(router, _templates())  # type: ignore[operator]
    for route in router.routes:
        if path_contains in getattr(route, "path", "") and method in getattr(
            route, "methods", set()
        ):
            return route.endpoint  # type: ignore[attr-defined]
    raise AssertionError(f"no {method} route matching {path_contains!r}")


@pytest.mark.asyncio
async def test_delete_spec_comment_denies_without_draft_access(
    session: AsyncSession,
) -> None:
    """A user who cannot access the draft cannot delete its comments."""
    owner_tenant = make_tenant(slug="ownersp1")
    session.add(owner_tenant)
    await session.flush()
    owner = make_user(tenant=owner_tenant)
    session.add(owner)
    await session.flush()
    draft = make_spec_draft(tenant=owner_tenant, user=owner)
    session.add(draft)
    await session.flush()
    comment = ThreadComment(spec_draft_id=draft.id, user_id=owner.id, content="hi")
    session.add(comment)
    intruder_tenant = make_tenant(slug="intruder")
    session.add(intruder_tenant)
    await session.flush()
    intruder = make_user(tenant=intruder_tenant)
    session.add(intruder)
    await session.commit()

    delete_spec_comment = _endpoint(register_comment_routes, "DELETE", "/comments/")

    with pytest.raises(HTTPException) as exc_info:
        await delete_spec_comment(  # type: ignore[operator]
            request=Mock(),
            draft_id=draft.id,
            comment_id=comment.id,
            session=session,
            user_ctx=(intruder.id, intruder_tenant.id),
        )
    assert exc_info.value.status_code == 403
    assert await session.get(ThreadComment, comment.id) is not None


@pytest.mark.asyncio
async def test_delete_spec_comment_scoped_to_url_draft(session: AsyncSession) -> None:
    """The draft owner cannot delete a comment that lives in another draft."""
    tenant = make_tenant(slug="ownersp2")
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant)
    session.add(owner)
    await session.flush()
    draft_a = make_spec_draft(tenant=tenant, user=owner, name="A")
    draft_b = make_spec_draft(tenant=tenant, user=owner, name="B")
    session.add_all([draft_a, draft_b])
    await session.flush()
    comment = ThreadComment(spec_draft_id=draft_b.id, user_id=owner.id, content="hi")
    session.add(comment)
    await session.commit()

    delete_spec_comment = _endpoint(register_comment_routes, "DELETE", "/comments/")

    await delete_spec_comment(  # type: ignore[operator]
        request=Mock(),
        draft_id=draft_a.id,
        comment_id=comment.id,
        session=session,
        user_ctx=(owner.id, tenant.id),
    )
    assert await session.get(ThreadComment, comment.id) is not None


# --- 2026-06-22 follow-ups: H4 / H6 / M8 ------------------------------------


@pytest.mark.asyncio
async def test_get_dataset_state_for_mutation_denies_cross_tenant(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The table-mutation dependency rejects a dataset the caller cannot access."""
    token, db_user = await _caller_with_tenant(session)
    other_tenant = make_tenant(slug="othermut")
    session.add(other_tenant)
    await session.flush()
    dataset = make_dataset(tenant=other_tenant, name="foreign")
    session.add(dataset)
    await session.commit()

    monkeypatch.setattr(deps_module, "get_current_user_from_cookie", AsyncMock(return_value=token))
    monkeypatch.setattr(deps_module, "validate_csrf_token", lambda request: True)

    with pytest.raises(HTTPException) as exc_info:
        await deps_module.get_dataset_state_for_mutation(
            request=_csrf_request(), dataset_id=dataset.id, session=session
        )
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_require_dataset_owner_denies_viewer_member(session: AsyncSession) -> None:
    """A VIEWER member is denied owner-only operations; the tenant owner is allowed."""
    owner_tenant = make_tenant(slug=tenant_slug_for("ownerds1-kc"))
    viewer_tenant = make_tenant(slug=tenant_slug_for("viewerd1-kc"))
    session.add_all([owner_tenant, viewer_tenant])
    await session.flush()
    owner = make_user(tenant=owner_tenant, keycloak_id="ownerds1-kc")
    viewer = make_user(tenant=viewer_tenant, keycloak_id="viewerd1-kc")
    session.add_all([owner, viewer])
    await session.flush()
    dataset = make_dataset(tenant=owner_tenant, name="shared")
    session.add(dataset)
    await session.flush()
    session.add(DatasetMember(dataset_id=dataset.id, user_id=viewer.id, role=Role.VIEWER))
    await session.commit()

    viewer_token = TokenUser(sub="viewerd1-kc", email=viewer.email, name="V", roles=[])
    with pytest.raises(HTTPException) as exc_info:
        await require_dataset_owner(dataset.id, session, viewer_token)
    assert exc_info.value.status_code == 403

    owner_token = TokenUser(sub="ownerds1-kc", email=owner.email, name="O", roles=[])
    got = await require_dataset_owner(dataset.id, session, owner_token)
    assert got.id == dataset.id


@pytest.mark.asyncio
async def test_react_to_spec_comment_scoped_to_url_draft(session: AsyncSession) -> None:
    """Reacting through a foreign draft is rejected and creates no reaction."""
    tenant = make_tenant(slug="reactdr1")
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant)
    session.add(owner)
    await session.flush()
    draft_a = make_spec_draft(tenant=tenant, user=owner, name="A")
    draft_b = make_spec_draft(tenant=tenant, user=owner, name="B")
    session.add_all([draft_a, draft_b])
    await session.flush()
    comment = ThreadComment(spec_draft_id=draft_b.id, user_id=owner.id, content="hi")
    session.add(comment)
    await session.commit()

    react = _endpoint(register_comment_routes, "POST", "/react")
    response = await react(  # type: ignore[operator]
        request=Mock(),
        draft_id=draft_a.id,
        comment_id=comment.id,
        session=session,
        user_ctx=(owner.id, tenant.id),
        reaction="like",
    )

    assert response.status_code == 404
    result = await session.execute(
        select(ThreadCommentReaction).where(ThreadCommentReaction.comment_id == comment.id)
    )
    assert result.first() is None
