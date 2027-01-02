"""Every dataset records where it came from, and the overview shows it.

A release of an imported dataset keeps the source's terms, which needs the
dataset to know its source. See docs/datasets/publishing.md, *Imported datasets*.
"""

from __future__ import annotations

import datetime as dt
import json
from io import BytesIO
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import UploadFile
from fastapi.testclient import TestClient
from metaseed import MetaseedClient
from metaseed.provenance import INSDC_POLICY, Creator, ImportOrigin
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.main import create_app
from metaseed_hub.models import Dataset, Tenant
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.helpers import CSRF_TOKEN_COOKIE, get_or_create_csrf_token
from metaseed_hub.ui.routes.dataset.crud import (
    dataset_create,
    dataset_import,
    dataset_import_source,
    dataset_load_example,
)
from metaseed_hub.ui.services.repository_import import import_record
from tests.factories import make_dataset, make_tenant, make_user

_CSRF = get_or_create_csrf_token(Mock(cookies={}))
_RETRIEVED = dt.datetime(2026, 11, 28, 9, 30, tzinfo=dt.UTC)
_ENA = ImportOrigin(
    repository="ENA",
    identifier="PRJEB1234",
    record_url="https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
    license=INSDC_POLICY,
    retrieved_at=_RETRIEVED,
    creators=(Creator("Example Sequencing Centre"),),
)


def _request() -> Mock:
    request = Mock()
    request.state.features = {"ena", "pride", "brapi", "metabolights", "seek", "dcat"}
    request.cookies = {CSRF_TOKEN_COOKIE: _CSRF}
    request.headers = {"X-CSRF-Token": _CSRF}
    return request


def _ena_import(accession: str, **_kw: object) -> MetaseedClient:
    client = MetaseedClient("ena", "1.0")
    client.create_entity("Study", {"alias": accession, "title": "Soil cores"}, skip_validation=True)
    client.origin = _ENA
    return client


def _plugin_import(accession: str, **_kw: object) -> MetaseedClient:
    """An importer from outside metaseed that sets no origin."""
    client = MetaseedClient("ena", "1.0")
    client.create_entity("Study", {"alias": accession, "title": "Soil cores"}, skip_validation=True)
    return client


async def _caller(session: AsyncSession) -> tuple[Tenant, TokenUser]:
    sub = f"origin-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org"))
    await session.commit()
    return tenant, TokenUser(sub=sub, email=f"{sub}@example.org", name="O", roles=[])


async def _named(session: AsyncSession, name: str) -> Dataset:
    return (await session.execute(select(Dataset).where(Dataset.name == name))).scalar_one()


class TestRepositoryImports:
    async def test_an_import_stores_the_origin_the_importer_reports(self, session) -> None:
        tenant, token = await _caller(session)
        with patch("metaseed.ena.import_accession", _ena_import):
            outcome = await import_record(session, tenant.id, "ena", "PRJEB1234", token)

        assert outcome.dataset.origin == {"kind": "repository", **_ENA.to_dict()}

    async def test_an_importer_that_reports_none_still_records_the_identifier(
        self, session
    ) -> None:
        tenant, token = await _caller(session)
        with patch("metaseed.ena.import_accession", _plugin_import):
            outcome = await import_record(session, tenant.id, "ena", "PRJEB1234", token)

        origin = outcome.dataset.origin
        assert origin["kind"] == "repository"
        assert origin["identifier"] == "PRJEB1234"
        assert origin["license"] is None

    async def test_filling_an_empty_dataset_from_a_repository_records_it(self, session) -> None:
        tenant, token = await _caller(session)
        dataset = make_dataset(tenant=tenant, profile="ena", version="1.0")
        session.add(dataset)
        await session.commit()

        with patch("metaseed.ena.import_accession", _ena_import):
            response = await dataset_import_source(
                _request(), dataset.id, session, token, value="PRJEB1234"
            )

        assert response.status_code == 200
        await session.refresh(dataset)
        assert dataset.origin == {"kind": "repository", **_ENA.to_dict()}


class TestOtherOrigins:
    async def test_an_empty_dataset_says_so(self, session) -> None:
        _tenant, token = await _caller(session)
        await dataset_create(
            _request(),
            session,
            token,
            name="test-empty",
            profile="miappe",
            version="1.1",
            csrf_token=_CSRF,
        )

        assert (await _named(session, "test-empty")).origin == {"kind": "empty"}

    async def test_a_dataset_created_with_the_example_names_it(self, session) -> None:
        _tenant, token = await _caller(session)
        await dataset_create(
            _request(),
            session,
            token,
            name="test-example",
            profile="miappe",
            version="1.1",
            csrf_token=_CSRF,
            load_example="true",
        )

        assert (await _named(session, "test-example")).origin == {
            "kind": "example",
            "profile": "miappe",
            "version": "1.1",
        }

    async def test_loading_the_example_into_an_empty_dataset_records_it(self, session) -> None:
        tenant, token = await _caller(session)
        dataset = make_dataset(tenant=tenant, profile="miappe", version="1.1")
        session.add(dataset)
        await session.commit()

        await dataset_load_example(_request(), dataset.id, session, token)

        await session.refresh(dataset)
        assert dataset.origin == {"kind": "example", "profile": "miappe", "version": "1.1"}

    async def test_a_file_import_names_the_file(self, session) -> None:
        _tenant, token = await _caller(session)
        client = MetaseedClient("miappe", "1.1")
        client.create_entity("Investigation", {"title": "From a file"}, skip_validation=True)
        upload = UploadFile(
            file=BytesIO(json.dumps(client.serialize()).encode()), filename="trial.json"
        )

        await dataset_import(
            _request(), session, token, file=upload, name="test-file", csrf_token=_CSRF
        )

        assert (await _named(session, "test-file")).origin == {
            "kind": "file",
            "file_name": "trial.json",
        }


class TestTheOverviewShowsIt:
    def _overview(self, dataset_id: str, token: TokenUser) -> str:
        with patch(
            "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
            AsyncMock(return_value=token),
        ):
            response = TestClient(create_app()).get(f"/hub/datasets/{dataset_id}")
        assert response.status_code == 200
        html = response.text
        start = html.index('data-testid="dataset-origin"')
        return html[start : html.index("</dl>", start)]

    async def test_an_imported_dataset_names_its_record_and_license(self, session, app_db) -> None:
        tenant, token = await _caller(session)
        dataset = make_dataset(tenant=tenant, profile="ena", version="1.0")
        dataset.origin = {"kind": "repository", **_ENA.to_dict()}
        session.add(dataset)
        await session.commit()

        origin = self._overview(dataset.id, token)

        assert "ENA" in origin
        assert 'href="https://www.ebi.ac.uk/ena/browser/view/PRJEB1234"' in origin
        assert ">PRJEB1234</a>" in origin
        assert f'href="{INSDC_POLICY}"' in origin
        assert "Example Sequencing Centre" in origin
        assert "2026-11-28" in origin

    async def test_a_file_import_names_the_file(self, session, app_db) -> None:
        tenant, token = await _caller(session)
        dataset = make_dataset(tenant=tenant)
        dataset.origin = {"kind": "file", "file_name": "trial.json"}
        session.add(dataset)
        await session.commit()

        assert "trial.json" in self._overview(dataset.id, token)
