"""The draft editor is metaseed's, mounted on the draft table (#395).

The hub had its own entity, field, rule and profile-metadata routes and
partials, copied from metaseed and drifted from it. It now mounts
``metaseed.web.spec_editor`` at ``/spec-builder/{draft_id}`` with
``DraftTableStore``. The gates fail when an editing route or partial comes back
in the hub; the requests below go through the hub's own app, so they check the
store, the role gate and what reaches the draft row.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from metaseed.specs.schema import EntityDefSpec, ProfileSpec
from metaseed.ui_assets import TEMPLATES_DIR as METASEED_TEMPLATES
from metaseed.web.spec_editor import create_spec_editor_router
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Mount

from metaseed_hub.models import Role, SpecDraft, SpecDraftMember, Tenant, User
from metaseed_hub.ui.app import TEMPLATES_DIR as HUB_TEMPLATES
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.spec_builder.routes import create_spec_builder_router
from metaseed_hub.ui.spec_builder.state import state_from_stored, stored_state
from tests.conftest import app_templates
from tests.factories import make_spec_draft, make_tenant, make_user

_DRAFT = "/spec-builder/{draft_id}"


def _routes(router: Any) -> set[tuple[str, str]]:
    return {
        (route.path, method)
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }


def test_the_hub_registers_no_route_the_library_editor_serves() -> None:
    library = _routes(create_spec_editor_router(app_templates(), object(), prefix=_DRAFT))  # type: ignore[arg-type]
    hub_router = create_spec_builder_router(app_templates())
    hub_own = {
        (route.path, method)
        for route in hub_router.routes
        if isinstance(route, APIRoute) and route.endpoint.__module__.startswith("metaseed_hub")
        for method in route.methods
    }

    assert sorted(hub_own & library) == []


def test_the_library_editor_is_mounted_under_the_draft() -> None:
    library = _routes(create_spec_editor_router(app_templates(), object(), prefix=_DRAFT))  # type: ignore[arg-type]

    assert library <= _routes(create_spec_builder_router(app_templates()))


def test_the_hub_ships_no_partial_of_the_library_s_name() -> None:
    def names(root: Any) -> set[str]:
        return {p.name for p in (root / "spec_builder" / "partials").glob("*.html")}

    assert sorted(names(HUB_TEMPLATES) & names(METASEED_TEMPLATES)) == []


def _spec() -> ProfileSpec:
    return ProfileSpec(
        name="test-draft",
        version="0.1",
        root_entity="Study",
        entities={"Study": EntityDefSpec(description="root", fields=[])},
    )


async def _account(session: AsyncSession, label: str) -> tuple[str, User, Tenant]:
    """A signed-in account of its own: its sub, user and tenant."""
    sub = f"{label}-{uuid4().hex[:6]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.flush()
    return sub, user, tenant


async def _shared_draft(session: AsyncSession) -> tuple[str, str, str]:
    """A draft, its owner's sub and a viewer's sub."""
    owner_sub, owner, tenant = await _account(session, "owner")
    viewer_sub, viewer, _tenant = await _account(session, "viewer")
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name="test-draft",
        spec_data=stored_state(state_from_stored({"spec": _spec().model_dump(mode="json")})),
    )
    session.add(draft)
    await session.flush()
    session.add(SpecDraftMember(spec_draft_id=draft.id, user_id=viewer.id, role=Role.VIEWER))
    await session.commit()
    return draft.id, owner_sub, viewer_sub


@contextmanager
def _signed_in(sub: str) -> Iterator[TestClient]:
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
        client = TestClient(app, headers={"Origin": "http://testserver"})
        yield client


async def _stored(session: AsyncSession, draft_id: str) -> dict[str, Any]:
    session.expire_all()
    row = (await session.execute(select(SpecDraft).where(SpecDraft.id == draft_id))).scalar_one()
    return dict(row.spec_data)


async def test_an_editor_s_entity_reaches_the_draft_row(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with _signed_in(owner) as client:
        response = client.post(f"/hub/spec-builder/{draft_id}/entity", data={"name": "Sample"})

    assert response.status_code == 200
    assert "Sample" in (await _stored(session, draft_id))["spec"]["entities"]


async def test_a_viewer_reads_and_changes_nothing(session: AsyncSession, app_db) -> None:
    draft_id, _owner, viewer = await _shared_draft(session)
    before = await _stored(session, draft_id)

    with _signed_in(viewer) as client:
        read = client.get(f"/hub/spec-builder/{draft_id}/entity/Study")
        refused = client.post(f"/hub/spec-builder/{draft_id}/entity", data={"name": "Sample"})

    assert read.status_code == 200
    assert refused.status_code == 403
    assert await _stored(session, draft_id) == before


async def test_notes_are_kept_with_the_draft(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with _signed_in(owner) as client:
        client.post(f"/hub/spec-builder/{draft_id}/notes", data={"notes": "Test notes"})
        panel = client.get(f"/hub/spec-builder/{draft_id}/notes")

    assert state_from_stored(await _stored(session, draft_id)).notes == "Test notes"
    assert "Test notes" in panel.text


async def test_a_name_outside_lowercase_hyphen_form_is_refused(
    session: AsyncSession, app_db
) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with _signed_in(owner) as client:
        client.post(
            f"/hub/spec-builder/{draft_id}/profile-metadata",
            data={"name": "Test Draft", "version": "0.1", "root_entity": "Study"},
        )

    assert (await _stored(session, draft_id))["spec"]["name"] == "test-draft"


async def test_the_page_offers_the_notes(session: AsyncSession, app_db) -> None:
    draft_id, owner, _viewer = await _shared_draft(session)

    with _signed_in(owner) as client:
        page = client.get(f"/hub/spec-builder/{draft_id}")

    assert page.status_code == 200
    assert f'hx-get="/hub/spec-builder/{draft_id}/notes"' in page.text


def test_a_stored_state_keeps_its_notes_and_template() -> None:
    state = state_from_stored(
        {"spec": _spec().model_dump(mode="json"), "template_source": ["miappe", "1.1"]}
    )
    state.notes = "Test notes"

    again = state_from_stored(stored_state(state))

    assert again.notes == "Test notes"
    assert again.template_source == ("miappe", "1.1")
    assert again.spec == state.spec
