"""Tests for file-based dataset import routes.

Pins that importing a file in the export format ({"entities": [...]}, as
produced by MetaseedClient.serialize) round-trips, that untyped payloads
default to the profile's root entity type, and that parse and example-load
failures degrade to safe user-facing messages.
"""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
import yaml
from fastapi import UploadFile
from metaseed import MetaseedClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.models import Dataset
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.helpers import CSRF_TOKEN_COOKIE, get_or_create_csrf_token
from metaseed_hub.ui.helpers.dataset_state import ensure_dataset_facade
from metaseed_hub.ui.routes.dataset.crud import dataset_import, dataset_load_example
from metaseed_hub.ui.routes.dataset.editor import dataset_import_into_existing
from tests.factories import make_dataset, make_tenant, make_user

pytestmark = pytest.mark.asyncio

_CSRF = get_or_create_csrf_token(Mock(cookies={}))


def _csrf_request() -> Mock:
    request = Mock()
    request.cookies = {CSRF_TOKEN_COOKIE: _CSRF}
    request.headers = {"X-CSRF-Token": _CSRF}
    return request


def _upload(content: bytes, filename: str) -> UploadFile:
    return UploadFile(file=BytesIO(content), filename=filename)


async def _caller(session: AsyncSession) -> TokenUser:
    sub = f"importer-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id=sub))
    await session.commit()
    return TokenUser(sub=sub, email="i@example.org", name="I", roles=[])


async def _dataset_with_caller(session: AsyncSession) -> tuple[Dataset, TokenUser]:
    sub = f"importer-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id=sub))
    dataset = make_dataset(tenant=tenant, profile="miappe", version="1.1")
    session.add(dataset)
    await session.commit()
    return dataset, TokenUser(sub=sub, email="i@example.org", name="I", roles=[])


async def test_import_of_export_format_round_trips(session: AsyncSession) -> None:
    """A serialize()-format file previously created an empty dataset silently."""
    client = MetaseedClient("miappe", "1.1")
    inv = client.create_entity("Investigation", {"title": "Exported"}, skip_validation=True)
    client.create_entity("Study", {"title": "S1"}, parent_id=inv.id, skip_validation=True)
    payload = json.dumps(client.serialize()).encode()

    token = await _caller(session)
    name = f"roundtrip-{uuid4().hex[:6]}"
    response = await dataset_import(
        _csrf_request(),
        session,
        token,
        file=_upload(payload, "export.json"),
        name=name,
        csrf_token=_CSRF,
    )

    assert response.status_code == 303
    dataset = (await session.execute(select(Dataset).where(Dataset.name == name))).scalar_one()
    state = await ensure_dataset_facade(dataset, session)
    types = sorted(n.entity_type for n in state.nodes_by_id.values())
    assert types == ["Investigation", "Study"]


async def test_import_into_existing_defaults_untyped_to_root_entity(
    session: AsyncSession,
) -> None:
    """Payloads without a _type marker previously grouped under the profile
    name, which is never an entity type, and were silently dropped."""
    dataset, token = await _dataset_with_caller(session)
    payload = yaml.safe_dump({"entities": [{"title": "Untyped root"}]}).encode()

    response = await dataset_import_into_existing(
        _csrf_request(), dataset.id, session, token, file=_upload(payload, "import.yaml")
    )

    assert response.status_code == 200
    assert "imported 1" in response.body.decode().lower()
    await session.refresh(dataset)
    state = await ensure_dataset_facade(dataset, session)
    assert [n.entity_type for n in state.nodes_by_id.values()] == ["Investigation"]


async def test_import_of_a_top_level_list_is_not_silently_dropped(
    session: AsyncSession,
) -> None:
    """A file whose top level is a list of entities -- the natural shape of an
    entity export -- only matched the isinstance(data, dict) branch, so it
    imported nothing and still reported success."""
    dataset, token = await _dataset_with_caller(session)
    payload = yaml.safe_dump(
        [
            {"_type": "Investigation", "title": "First"},
            {"_type": "Investigation", "title": "Second"},
        ]
    ).encode()
    response = await dataset_import_into_existing(
        _csrf_request(), dataset.id, session, token, file=_upload(payload, "list.yaml")
    )
    assert response.status_code == 200
    assert "imported 2" in response.body.decode().lower()
    await session.refresh(dataset)
    state = await ensure_dataset_facade(dataset, session)
    assert len(state.nodes_by_id) == 2


async def test_parse_error_is_escaped(session: AsyncSession) -> None:
    """Parse exceptions embed file excerpts, so their text must be escaped."""
    dataset, token = await _dataset_with_caller(session)
    payload = yaml.safe_dump({"entities": [{"title": "x"}]}).encode()

    with patch(
        "metaseed_hub.ui.routes.dataset.editor.group_entities_by_type",
        side_effect=ValueError("<script>alert(1)</script>"),
    ):
        response = await dataset_import_into_existing(
            _csrf_request(), dataset.id, session, token, file=_upload(payload, "bad.yaml")
        )

    assert response.status_code == 400
    body = response.body.decode()
    assert "<script>" not in body
    assert "&lt;script&gt;" in body


async def test_load_example_failure_returns_no_traceback(session: AsyncSession) -> None:
    """The traceback previously ended up in the browser, paths and all."""
    dataset, token = await _dataset_with_caller(session)

    with patch(
        "metaseed_hub.ui.routes.dataset.crud.add_entity_node",
        side_effect=RuntimeError("boom at /internal/path.py"),
    ):
        response = await dataset_load_example(_csrf_request(), dataset.id, session, token)

    assert response.status_code == 500
    body = response.body.decode()
    assert "Traceback" not in body
    assert "/internal/path.py" not in body
    assert "Could not load the example dataset" in body


async def test_entities_that_cannot_be_loaded_are_refused_not_an_empty_dataset(
    session: AsyncSession,
) -> None:
    """The entity-loading block ended in ``except Exception: logger.warning``
    and a 303 to the dataset, so a file naming a profile version that does
    not exist produced an empty dataset with no message."""
    payload = json.dumps(
        {"profile": "miappe", "version": "9.9", "entities": [{"_type": "Investigation"}]}
    ).encode()
    token = await _caller(session)
    name = f"unloadable-{uuid4().hex[:6]}"

    response = await dataset_import(
        _csrf_request(),
        session,
        token,
        file=_upload(payload, "export.json"),
        name=name,
        csrf_token=_CSRF,
    )

    assert response.status_code == 302
    assert "error=import_entities_failed" in response.headers["location"]
    rows = (await session.execute(select(Dataset).where(Dataset.name == name))).scalars()
    assert list(rows) == [], "no empty dataset in its place"


async def test_example_data_that_cannot_be_loaded_is_refused_not_an_empty_dataset(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same swallowed block sat under 'Create with example'."""
    from metaseed_hub.ui.routes.dataset import crud

    def _broken(*args: object, **kwargs: object) -> object:
        raise RuntimeError("example does not fit the profile")

    monkeypatch.setattr(crud, "add_entity_node", _broken)
    token = await _caller(session)
    name = f"broken-example-{uuid4().hex[:6]}"

    response = await crud.dataset_create(
        _csrf_request(),
        session,
        token,
        name=name,
        profile="miappe",
        version="1.1",
        csrf_token=_CSRF,
        load_example="true",
    )

    assert response.status_code == 302
    assert "error=example_failed" in response.headers["location"]
    rows = (await session.execute(select(Dataset).where(Dataset.name == name))).scalars()
    assert list(rows) == [], "no empty dataset in its place"


async def test_a_file_imported_against_a_draft_binds_the_dataset_to_it(
    session: AsyncSession,
) -> None:
    """The Import File tab offers ``draft:<name>`` choices like the New tab,
    but the import route took the value verbatim: a dataset with the literal
    profile ``draft:foo``, no draft binding, and (the load failing) no
    entities."""
    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, FieldType, ProfileSpec

    from metaseed_hub.ui.spec_builder.state import stored_state
    from tests.factories import make_spec_draft

    sub = f"importer-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant, keycloak_id=sub)
    session.add(owner)
    await session.flush()
    spec = ProfileSpec(
        name="mydraft",
        version="1.0",
        root_entity="Investigation",
        entities={
            "Investigation": EntityDefSpec(
                description="root", fields=[FieldSpec(name="title", type=FieldType.STRING)]
            )
        },
    )
    draft = make_spec_draft(
        tenant=tenant,
        user=owner,
        name="mydraft",
        version="1.0",
        spec_data=stored_state(SpecBuilderState(spec=spec)),
    )
    session.add(draft)
    await session.commit()
    token = TokenUser(sub=sub, email="i@example.org", name="I", roles=[])
    payload = json.dumps({"entities": [{"_type": "Investigation", "title": "On a draft"}]}).encode()
    name = f"on-draft-{uuid4().hex[:6]}"

    response = await dataset_import(
        _csrf_request(),
        session,
        token,
        file=_upload(payload, "export.json"),
        name=name,
        profile="draft:mydraft",
        version="1.0",
        csrf_token=_CSRF,
    )

    assert response.status_code == 303, response.headers.get("location")
    dataset = (await session.execute(select(Dataset).where(Dataset.name == name))).scalar_one()
    assert dataset.spec_draft_id == draft.id
    assert dataset.profile == "mydraft"
    state = await ensure_dataset_facade(dataset, session)
    assert [n.entity_type for n in state.nodes_by_id.values()] == ["Investigation"]


async def test_a_workbook_imported_against_a_draft_reads_its_sheets(
    session: AsyncSession,
) -> None:
    """The workbook was read against a profile loaded by name before the
    choice was resolved; a draft's name loads nothing, so every sheet was
    unknown and the import said the workbook came from another profile."""
    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, FieldType, ProfileSpec
    from metaseed.workbook.export import build_workbook_from_facade

    from metaseed_hub.ui.spec_builder.state import stored_state
    from tests.factories import make_spec_draft

    sub = f"importer-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant, keycloak_id=sub)
    session.add(owner)
    await session.flush()
    spec = ProfileSpec(
        name="wbdraft",
        version="1.0",
        root_entity="Project",
        entities={
            "Project": EntityDefSpec(
                description="root",
                fields=[
                    FieldSpec(name="unique_id", type=FieldType.STRING, example="P-1"),
                    FieldSpec(name="title", type=FieldType.STRING, example="T"),
                ],
            )
        },
    )
    session.add(
        make_spec_draft(
            tenant=tenant,
            user=owner,
            name="wbdraft",
            version="1.0",
            spec_data=stored_state(SpecBuilderState(spec=spec)),
        )
    )
    await session.commit()
    client = MetaseedClient.from_spec(spec)
    client.create_entity("Project", {"unique_id": "P-1", "title": "From Excel"})
    raw = BytesIO()
    build_workbook_from_facade(client.facade).save(raw)
    name = f"wb-draft-{uuid4().hex[:6]}"

    response = await dataset_import(
        _csrf_request(),
        session,
        TokenUser(sub=sub, email="i@example.org", name="I", roles=[]),
        file=_upload(raw.getvalue(), "export.xlsx"),
        name=name,
        profile="draft:wbdraft",
        version="1.0",
        csrf_token=_CSRF,
    )

    assert response.status_code == 303, response.headers.get("location")
    dataset = (await session.execute(select(Dataset).where(Dataset.name == name))).scalar_one()
    state = await ensure_dataset_facade(dataset, session)
    assert [n.entity_type for n in state.nodes_by_id.values()] == ["Project"]


async def test_a_workbook_imports_into_a_dataset_of_a_published_spec(
    session: AsyncSession,
) -> None:
    """A dataset of a published spec, exported to Excel and imported back."""
    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, FieldType, ProfileSpec
    from metaseed.workbook.export import build_workbook_from_facade

    from metaseed_hub.ui.spec_builder.state import stored_state
    from tests.factories import make_spec

    sub = f"importer-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    owner = make_user(tenant=tenant, keycloak_id=sub)
    session.add(owner)
    await session.flush()
    spec = ProfileSpec(
        name="wbpub",
        version="1.0",
        root_entity="Project",
        entities={
            "Project": EntityDefSpec(
                description="root",
                fields=[
                    FieldSpec(name="unique_id", type=FieldType.STRING, example="P-1"),
                    FieldSpec(name="title", type=FieldType.STRING, example="T"),
                ],
            )
        },
    )
    published = make_spec(
        tenant=tenant,
        created_by=owner,
        name="wbpub",
        version="1.0",
        spec_data=stored_state(SpecBuilderState(spec=spec)),
    )
    session.add(published)
    await session.flush()
    dataset = make_dataset(tenant=tenant, profile="wbpub", version="1.0")
    dataset.spec_id = published.id
    session.add(dataset)
    await session.commit()
    client = MetaseedClient.from_spec(spec)
    client.create_entity("Project", {"unique_id": "P-1", "title": "From Excel"})
    raw = BytesIO()
    build_workbook_from_facade(client.facade).save(raw)

    response = await dataset_import_into_existing(
        _csrf_request(),
        dataset.id,
        session,
        TokenUser(sub=sub, email="i@example.org", name="I", roles=[]),
        file=_upload(raw.getvalue(), "export.xlsx"),
    )

    assert response.status_code == 200, response.body.decode()
    assert "imported 1" in response.body.decode().lower()
