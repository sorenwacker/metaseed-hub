"""Forking copies a published specification only for those who may see it (#363).

The fork route selected the specification by id alone, so anyone signed in who
had the id of a specification published to a collaboration they are not in
received the whole document as their own draft. Every listing and reading path
applied ``visible_specs``; the fork did not.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates
from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import ProfileSpec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.collaborations import record_memberships
from metaseed_hub.models import SpecDraft, SpecStatus
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.spec_builder.routes.draft_routes import register_draft_routes
from metaseed_hub.ui.spec_builder.state import stored_state
from tests.factories import make_spec, make_tenant, make_user

pytestmark = pytest.mark.asyncio

CROPXR = "urn:mace:surf.nl:sram:group:tudelft:cropxr"
OTHER = "urn:mace:surf.nl:sram:group:tudelft:other:members"


def _fork() -> Any:
    router = APIRouter()
    register_draft_routes(router, Jinja2Templates(directory="src/metaseed_hub/ui/templates"))
    for route in router.routes:
        if route.path.endswith("/spec/{spec_id}/edit") and "POST" in route.methods:  # type: ignore[attr-defined]
            return route.endpoint  # type: ignore[attr-defined]
    raise AssertionError("no fork route")


async def _person(session: AsyncSession, slug: str, urns: list[str]):
    sub = f"{slug}-{uuid4().hex[:6]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.flush()
    await record_memberships(session, user.id, urns)
    await session.commit()
    return tenant, user


async def _spec(session: AsyncSession, tenant, author, *, audience: str | None, status=None):
    spec = make_spec(
        tenant=tenant,
        created_by=author,
        name="scoped",
        version="1.0",
        spec_data=stored_state(SpecBuilderState(spec=ProfileSpec(name="scoped", version="1.0"))),
    )
    spec.audience_urn = audience
    if status is not None:
        spec.status = status
    session.add(spec)
    await session.commit()
    return spec


async def _fork_as(session: AsyncSession, spec, tenant, user) -> Any:
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    return await _fork()(
        request=request, spec_id=spec.id, session=session, user_ctx=(user.id, tenant.id)
    )


async def _drafts_of(session: AsyncSession, user) -> list[str]:
    rows = await session.execute(select(SpecDraft.name).where(SpecDraft.user_id == user.id))
    return list(rows.scalars())


async def test_a_non_member_cannot_fork_a_collaboration_spec(session: AsyncSession) -> None:
    author_tenant, author = await _person(session, "author", [CROPXR])
    outsider_tenant, outsider = await _person(session, "outsider", [OTHER])
    spec = await _spec(session, author_tenant, author, audience=CROPXR)

    with pytest.raises(HTTPException) as refused:
        await _fork_as(session, spec, outsider_tenant, outsider)

    assert refused.value.status_code == 404
    assert await _drafts_of(session, outsider) == []


async def test_a_member_can_fork_a_collaboration_spec(session: AsyncSession) -> None:
    author_tenant, author = await _person(session, "author", [CROPXR])
    member_tenant, member = await _person(session, "member", [CROPXR])
    spec = await _spec(session, author_tenant, author, audience=CROPXR)

    response = await _fork_as(session, spec, member_tenant, member)

    assert response.status_code == 302
    assert await _drafts_of(session, member) == ["scoped"]


async def test_an_archived_spec_cannot_be_forked(session: AsyncSession) -> None:
    author_tenant, author = await _person(session, "author", [])
    other_tenant, other = await _person(session, "other", [])
    spec = await _spec(session, author_tenant, author, audience=None, status=SpecStatus.ARCHIVED)

    with pytest.raises(HTTPException) as refused:
        await _fork_as(session, spec, other_tenant, other)

    assert refused.value.status_code == 404
