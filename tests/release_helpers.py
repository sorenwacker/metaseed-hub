"""Helpers shared by the dataset release tests.

A signed-in person, a dataset that validates, a publication, and a browser
client, so the release tests in several modules build them one way.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Mount

from metaseed_hub.auth import TokenUser
from metaseed_hub.collaborations import record_memberships
from metaseed_hub.main import create_app
from metaseed_hub.models import Dataset, DatasetRelease, User
from metaseed_hub.releases import publish
from metaseed_hub.repositories.datasets import create_dataset
from metaseed_hub.ui.dependencies import get_current_user_from_cookie, tenant_slug_for
from metaseed_hub.ui.helpers import CSRF_TOKEN_COOKIE, get_or_create_csrf_token
from metaseed_hub.ui.helpers.dataset_state import (
    ensure_dataset_facade_for_write,
    save_dataset_state,
)
from tests.conftest import enable_every_feature
from tests.factories import make_tenant, make_user

CROPXR = "urn:mace:surf.nl:sram:group:example:cropxr"
OTHER = "urn:mace:surf.nl:sram:group:example:other"
INSDC = "https://www.insdc.org/policy/"
ME = [{"name": "Ada Example", "orcid": ""}]


class Person:
    def __init__(self, user: User, token: TokenUser) -> None:
        self.user = user
        self.token = token
        self.id = user.id
        self.tenant_id = user.tenant_id


async def person(session: AsyncSession, groups: list[str] | None = None) -> Person:
    sub = f"rel-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.flush()
    await enable_every_feature(session, user.id)
    if groups:
        await record_memberships(session, user.id, groups)
    await session.commit()
    return Person(user, TokenUser(sub=sub, email=user.email, name="P", roles=[]))


async def dataset_of(
    session: AsyncSession,
    owner: Person,
    *,
    title: str = "Soil cores",
    entities: bool = True,
    origin: dict[str, Any] | None = None,
    spec_id: str | None = None,
    spec_draft_id: str | None = None,
) -> Dataset:
    dataset = await create_dataset(
        session,
        tenant_id=owner.tenant_id,
        name=f"test-{uuid4().hex[:6]}",
        profile="ena",
        version="1.0",
        creator_id=owner.id,
        origin=origin or {"kind": "empty"},
        spec_id=spec_id,
        spec_draft_id=spec_draft_id,
    )
    await session.commit()
    if entities:
        await set_title(session, dataset, owner, title)
    return dataset


async def set_title(session: AsyncSession, dataset: Dataset, owner: Person, title: str) -> None:
    state = await ensure_dataset_facade_for_write(dataset, session)
    for node in list(state.nodes_by_id.values()):
        state.delete_node(node.id)
    state.add_node(
        "Study",
        {"alias": "study-1", "title": title, "description": "Cores from a field."},
        skip_validation=True,
    )
    await save_dataset_state(session, dataset, state, owner.token)
    await session.commit()


async def publish_release(
    session: AsyncSession, dataset: Dataset, owner: Person, **kw: Any
) -> DatasetRelease:
    options: dict[str, Any] = {
        "audience_urn": None,
        "curators": ME,
        "license_choice": "CC-BY-4.0",
        "note": None,
        "personal_data_checked": True,
    }
    options.update(kw)
    release = await publish(session, dataset, actor_id=owner.id, **options)
    await session.commit()
    return release


CSRF = get_or_create_csrf_token(Mock(cookies={}))


def client_for(token: TokenUser) -> TestClient:
    """A browser signed in as ``token``, holding a valid CSRF cookie."""
    app = create_app()
    hub = next(r.app for r in app.routes if isinstance(r, Mount) and r.path == "/hub")
    hub.dependency_overrides[get_current_user_from_cookie] = lambda: token
    client = TestClient(app)
    client.cookies.set(CSRF_TOKEN_COOKIE, CSRF)
    return client


def get_page(path: str, token: TokenUser) -> Any:
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        return client_for(token).get(path)


def post_form(path: str, token: TokenUser, data: dict[str, Any]) -> Any:
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        return client_for(token).post(path, data=data, headers={"X-CSRF-Token": CSRF})


def delete_path(path: str, token: TokenUser) -> Any:
    """An htmx DELETE from a browser signed in as ``token``."""
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        return client_for(token).delete(path, headers={"X-CSRF-Token": CSRF})
