"""Requests through the hub's own app, as a signed-in account.

For tests of what a route does end to end: the app is built by ``create_app``
and the account is the one the session cookie would name. The routes open their
own sessions from the app-wide database, so a test using these needs the
``app_db`` fixture.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import ProfileSpec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Mount

from metaseed_hub.models import SpecDraft, Tenant, User
from metaseed_hub.ui.dependencies import tenant_slug_for
from tests.factories import make_spec_draft, make_tenant, make_user


async def account(session: AsyncSession, label: str) -> tuple[str, User, Tenant]:
    """An account in a tenant of its own: the sub it signs in as, its user and tenant."""
    sub = f"{label}-{uuid4().hex[:6]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.flush()
    return sub, user, tenant


async def owned_draft(session: AsyncSession, spec: ProfileSpec) -> tuple[str, str]:
    """A stored draft of ``spec``: its id, and the sub its owner signs in as."""
    from metaseed_hub.ui.spec_builder.cache import state_cache
    from metaseed_hub.ui.spec_builder.state import stored_state

    sub, owner, tenant = await account(session, "owner")
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name=spec.name,
        spec_data=stored_state(SpecBuilderState(spec=spec)),
    )
    session.add(draft)
    await session.commit()
    state_cache.pop(draft.id, None)
    return draft.id, sub


@contextmanager
def signed_in(sub: str) -> Iterator[TestClient]:
    """A client of the whole app whose requests come from ``sub``."""
    from metaseed_hub.auth import TokenUser
    from metaseed_hub.main import create_app
    from metaseed_hub.ui.dependencies import get_current_user_from_cookie

    token = TokenUser(sub=sub, email=f"{sub}@example.org", name="Test", roles=[])
    app = create_app()
    hub = next(r.app for r in app.routes if isinstance(r, Mount) and r.path == "/hub")
    hub.dependency_overrides[get_current_user_from_cookie] = lambda: token
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        yield TestClient(app, headers={"Origin": "http://testserver"})


async def stored_spec_data(session: AsyncSession, draft_id: str) -> dict[str, Any]:
    """The draft row's ``spec_data`` as stored now, not as the session remembers it."""
    session.expire_all()
    row = (await session.execute(select(SpecDraft).where(SpecDraft.id == draft_id))).scalar_one()
    return dict(row.spec_data)
