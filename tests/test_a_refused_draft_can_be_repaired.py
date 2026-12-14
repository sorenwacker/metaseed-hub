"""A draft that a newer metaseed refuses opens on a repair page (metaseed #540).

metaseed 0.69.0 began refusing a ``list`` field with a pattern and no item
type. A draft stored before then failed validation on every load: the editor,
its checks and the datasets built on it answered with a server error, and the
author could not open the draft to fix it.
"""

from __future__ import annotations

import copy
from typing import Any
from unittest.mock import Mock

import pytest
import yaml
from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException

from metaseed_hub.models import SpecDraft
from metaseed_hub.ui.helpers import get_or_create_csrf_token
from metaseed_hub.ui.spec_builder.routes.draft_routes import register_draft_routes
from metaseed_hub.ui.spec_builder.state import StoredSpecError, dict_to_spec
from tests.conftest import app_templates
from tests.factories import make_spec_draft
from tests.test_spec_versioning import _account, _request, _spec, _stored


def _endpoint(path_suffix: str, method: str) -> Any:
    templates = app_templates()
    for name in ("get_repo_stars", "get_metaseed_stars", "is_admin"):
        templates.env.globals[name] = lambda *_: None
    router = APIRouter()
    register_draft_routes(router, templates)
    for route in router.routes:
        if route.path.endswith(path_suffix) and method in route.methods:  # type: ignore[attr-defined]
            return route.endpoint  # type: ignore[attr-defined]
    raise AssertionError(f"no route {method} ...{path_suffix}")


def _form_post() -> tuple[Request, str]:
    """A form post whose CSRF cookie matches the token the form carries."""
    issuer = Mock()
    issuer.cookies, issuer.headers = {}, {}
    token = get_or_create_csrf_token(issuer)
    cookie = f"metaseed_csrf_token={token}".encode()
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/",
        "query_string": b"",
        "headers": [(b"cookie", cookie)],
    }
    return Request(scope), token


def _refused() -> dict[str, Any]:
    """A stored draft whose ``agents`` list has a pattern and no item type."""
    stored = _stored(_spec("1.0"))
    stored = copy.deepcopy(stored)
    stored["spec"]["entities"]["Sample"]["fields"].append(
        {"name": "agents", "type": "list", "constraints": {"pattern": "^[a-z]+$"}}
    )
    return stored


async def _draft(session: AsyncSession, slug: str):
    tenant, user = await _account(session, slug)
    row = make_spec_draft(
        tenant=tenant, user=user, name="cinema", version="1.0", spec_data=_refused()
    )
    session.add(row)
    await session.commit()
    return tenant, user, row


def test_the_refusal_names_the_entity_and_field() -> None:
    with pytest.raises(StoredSpecError) as caught:
        dict_to_spec(_refused()["spec"])

    (problem,) = caught.value.problems
    assert "Sample.agents" in problem
    assert "pattern" in problem


async def test_the_draft_opens_on_a_repair_page(session: AsyncSession) -> None:
    tenant, user, row = await _draft(session, "refused-draft-open")

    response = await _endpoint("/{draft_id}", "GET")(
        _request("GET"), row.id, session, (user.id, tenant.id)
    )

    body = response.body.decode()
    assert response.status_code == 200
    assert 'data-testid="spec-repair"' in body
    assert "Sample.agents" in body
    assert "agents" in body and "^[a-z]+$" in body
    assert 'data-testid="spec-repair-save"' in body


async def test_saving_the_repaired_yaml_stores_it(session: AsyncSession) -> None:
    tenant, user, row = await _draft(session, "refused-draft-save")
    repaired = copy.deepcopy(_refused()["spec"])
    repaired["entities"]["Sample"]["fields"][-1]["items"] = "string"

    request, token = _form_post()
    response = await _endpoint("/{draft_id}/repair", "POST")(
        request,
        row.id,
        session,
        (user.id, tenant.id),
        spec_yaml=yaml.safe_dump(repaired),
        csrf_token=token,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith(f"/spec-builder/{row.id}")
    stored = (await session.execute(select(SpecDraft).where(SpecDraft.id == row.id))).scalar_one()
    await session.refresh(stored)
    spec = dict_to_spec(stored.spec_data["spec"])
    assert spec.entities["Sample"].fields[-1].items == "string"


async def test_yaml_that_still_fails_is_not_stored(session: AsyncSession) -> None:
    tenant, user, row = await _draft(session, "refused-draft-still")

    request, token = _form_post()
    response = await _endpoint("/{draft_id}/repair", "POST")(
        request,
        row.id,
        session,
        (user.id, tenant.id),
        spec_yaml=yaml.safe_dump(_refused()["spec"]),
        csrf_token=token,
    )

    assert response.status_code == 400
    assert "Sample.agents" in response.body.decode()
    stored = (await session.execute(select(SpecDraft).where(SpecDraft.id == row.id))).scalar_one()
    assert stored.spec_data == _refused()


async def test_someone_who_may_not_edit_cannot_save(session: AsyncSession) -> None:
    tenant, _owner, row = await _draft(session, "refused-draft-owner")
    _other_tenant, other = await _account(session, "refused-draft-other")

    with pytest.raises(HTTPException) as caught:
        request, token = _form_post()
        await _endpoint("/{draft_id}/repair", "POST")(
            request, row.id, session, (other.id, tenant.id), spec_yaml="name: x", csrf_token=token
        )

    assert getattr(caught.value, "status_code", None) in (403, 404)


async def test_a_post_without_the_csrf_token_is_refused(session: AsyncSession) -> None:
    tenant, user, row = await _draft(session, "refused-draft-csrf")
    request, _token = _form_post()

    with pytest.raises(HTTPException) as caught:
        await _endpoint("/{draft_id}/repair", "POST")(
            request, row.id, session, (user.id, tenant.id), spec_yaml="name: x", csrf_token=None
        )

    assert getattr(caught.value, "status_code", None) == 403


async def test_a_dataset_on_the_draft_names_the_problem_and_the_repair(
    session: AsyncSession,
) -> None:
    from metaseed_hub.ui.helpers.dataset_state import ensure_dataset_facade
    from metaseed_hub.ui.services.exceptions import DatasetDataLoadError
    from tests.factories import make_dataset

    tenant, _user, row = await _draft(session, "refused-draft-dataset")
    dataset = make_dataset(tenant=tenant, profile="cinema", version="1.0")
    dataset.spec_draft_id = row.id
    session.add(dataset)
    await session.commit()

    with pytest.raises(DatasetDataLoadError) as caught:
        await ensure_dataset_facade(dataset, session, require_client=True)

    assert "Sample.agents" in caught.value.user_message
    assert caught.value.repair_url == f"/hub/spec-builder/{row.id}"


def test_the_dataset_refusal_offers_the_repair_button() -> None:
    from metaseed_hub.ui.services.exceptions import (
        DatasetDataLoadError,
        handle_dataset_data_load_error,
    )

    response = handle_dataset_data_load_error(
        _request("GET"),
        DatasetDataLoadError(
            "technical",
            user_message="Its <specification> is refused.",
            repair_url="/hub/spec-builder/x",
        ),
    )

    body = response.body.decode()
    assert response.status_code == 409
    assert "Its &lt;specification&gt; is refused." in body
    assert 'href="/hub/spec-builder/x"' in body and "Repair the specification" in body


def test_another_page_reading_the_draft_names_the_problem_and_the_repair() -> None:
    from metaseed_hub.ui.spec_builder.state import handle_stored_spec_error

    with pytest.raises(StoredSpecError) as caught:
        dict_to_spec(_refused()["spec"])
    caught.value.repair_url = "/hub/spec-builder/x"

    response = handle_stored_spec_error(_request("GET"), caught.value)

    body = response.body.decode()
    assert response.status_code == 400
    assert "Sample.agents" in body
    assert 'href="/hub/spec-builder/x"' in body


async def test_admins_see_every_stored_specification_that_is_refused(
    session: AsyncSession,
) -> None:
    from metaseed_hub.ui.spec_builder.refused import refused_specifications
    from tests.factories import make_spec

    tenant, user, row = await _draft(session, "refused-draft-admin")
    published = make_spec(
        tenant=tenant, created_by=user, name="cinema-pub", version="1.0", spec_data=_refused()
    )
    fine = make_spec(
        tenant=tenant,
        created_by=user,
        name="cinema-ok",
        version="1.0",
        spec_data=_stored(_spec("1.0")),
    )
    session.add_all([published, fine])
    await session.commit()

    refused = await refused_specifications(session)

    by_name = {r.name: r for r in refused}
    assert set(by_name) == {"cinema", "cinema-pub"}
    assert by_name["cinema"].repair_url == f"/hub/spec-builder/{row.id}"
    assert by_name["cinema-pub"].repair_url is None
    assert any("Sample.agents" in p for p in by_name["cinema"].problems)
    assert by_name["cinema"].owner_email == user.email


async def test_the_admin_dashboard_lists_them(session: AsyncSession) -> None:
    from metaseed_hub.auth import TokenUser
    from metaseed_hub.ui.app import create_hub_app
    from metaseed_hub.ui.routes.admin import admin_dashboard

    create_hub_app()
    _tenant, _user, row = await _draft(session, "refused-draft-dashboard")
    request = Mock()
    request.url.path = "/hub/admin/"
    request.headers, request.cookies = {}, {}

    response = await admin_dashboard(
        request=request,
        session=session,
        user=TokenUser(sub="admin-kc", email="a@example.org", name="A", roles=["admin"]),
    )

    section = response.body.decode().split('data-testid="admin-refused-specs"')[1][:3000]
    assert "Sample.agents" in section
    assert f'href="/hub/spec-builder/{row.id}"' in section
