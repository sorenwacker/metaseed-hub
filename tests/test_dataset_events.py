"""The timeline records what happened to a dataset without changing its content.

See docs/datasets/versions.md, *Events*.
"""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from metaseed_hub.auth import TokenUser
from metaseed_hub.dataset_events import record_event
from metaseed_hub.models import DatasetEvent, DatasetVersion, Tenant, User
from metaseed_hub.repositories.datasets import create_dataset
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.render import init_templates
from metaseed_hub.ui.routes.dataset.versions import get_dataset_versions
from tests.conftest import app_templates
from tests.factories import make_tenant, make_user


@pytest.fixture(autouse=True)
def _templates() -> None:
    """The routes render the way the running app does."""
    init_templates(app_templates())


_ORIGIN = {
    "kind": "repository",
    "repository": "ENA",
    "identifier": "PRJEB1234",
    "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
    "license": "https://www.insdc.org/policy/",
    "retrieved_at": "2026-11-28T09:30:00+00:00",
}


async def _owner(session: AsyncSession) -> tuple[Tenant, User, TokenUser]:
    sub = f"events-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.commit()
    return tenant, user, TokenUser(sub=sub, email=user.email, name="E", roles=[])


async def _timeline(
    session: AsyncSession, dataset_id: str, token: TokenUser, named: bool = False
) -> str:
    request = Request(
        {"type": "http", "method": "GET", "path": "/", "query_string": b"", "headers": []}
    )
    response = await get_dataset_versions(request, dataset_id, session, token, named=named)
    return response.body.decode()


async def test_creating_a_dataset_records_who_created_it_and_from_what(session) -> None:
    tenant, user, _token = await _owner(session)

    dataset = await create_dataset(
        session,
        tenant_id=tenant.id,
        name="test-created",
        profile="ena",
        version="1.0",
        creator_id=user.id,
        origin=_ORIGIN,
    )
    await session.commit()

    events = (
        (await session.execute(select(DatasetEvent).where(DatasetEvent.dataset_id == dataset.id)))
        .scalars()
        .all()
    )
    assert [(e.kind, e.actor_id, e.detail) for e in events] == [
        ("created", user.id, {"origin": _ORIGIN})
    ]


async def test_a_dataset_with_no_saves_shows_its_creation(session) -> None:
    tenant, user, token = await _owner(session)
    dataset = await create_dataset(
        session,
        tenant_id=tenant.id,
        name="test-unsaved",
        profile="ena",
        version="1.0",
        creator_id=user.id,
        origin=_ORIGIN,
    )
    await session.commit()

    html = await _timeline(session, dataset.id, token)

    assert 'data-testid="timeline-event"' in html
    assert "Created" in html
    assert "Imported from ENA" in html
    assert ">PRJEB1234</a>" in html


async def test_events_and_sessions_are_in_time_order(session) -> None:
    tenant, user, token = await _owner(session)
    dataset = await create_dataset(
        session,
        tenant_id=tenant.id,
        name="test-ordered",
        profile="ena",
        version="1.0",
        creator_id=user.id,
        origin={"kind": "empty"},
    )
    created = (
        await session.execute(select(DatasetEvent).where(DatasetEvent.dataset_id == dataset.id))
    ).scalar_one()
    created.created_at = dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.UTC)
    session.add(
        DatasetVersion(
            dataset_id=dataset.id,
            version_number=1,
            data={},
            created_by_id=user.id,
            created_at=dt.datetime(2026, 11, 2, 9, 0, tzinfo=dt.UTC),
        )
    )
    later = await record_event(session, dataset.id, "created", user.id, {"origin": {"kind": "api"}})
    later.created_at = dt.datetime(2026, 11, 3, 9, 0, tzinfo=dt.UTC)
    await session.commit()

    html = await _timeline(session, dataset.id, token)

    newest_event = html.index("Created through the REST API or by an agent")
    session_row = html.index('data-testid="timeline-session"')
    oldest_event = html.index("Created empty")
    assert newest_event < session_row < oldest_event


async def test_named_only_leaves_events_out(session) -> None:
    tenant, user, token = await _owner(session)
    dataset = await create_dataset(
        session,
        tenant_id=tenant.id,
        name="test-named",
        profile="ena",
        version="1.0",
        creator_id=user.id,
        origin={"kind": "empty"},
    )
    await session.commit()

    assert 'data-testid="timeline-event"' not in await _timeline(
        session, dataset.id, token, named=True
    )
