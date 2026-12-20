"""Validation runs every installed plugin's checks, whoever asks.

metaseed's ``validate()`` takes the host's adapter switch (``enabled=``) and
skips the checks of a plugin it reports off (metaseed #825). The hub has no
instance-wide switch; its per-user Integrations switches govern importing,
exporting and pushing. Fed to the validator, they would give collaborators,
an agent and the release check different reports on the same dataset, so the
hub passes none (docs/developer/architecture.md, "Validation").
"""

from __future__ import annotations

from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from metaseed import MetaseedClient
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.features import granted
from metaseed_hub.mcp import _validation_report
from metaseed_hub.ui.dependencies import tenant_slug_for
from metaseed_hub.ui.routes.dataset.editor import dataset_validate
from tests.factories import make_dataset, make_tenant, make_user
from tests.test_one_validation_report import _csrf_request

pytestmark = pytest.mark.asyncio

# What PRIDE's ProteomeXchange submission check says of a dataset with no submitter.
PX_FINDING = "missing required metadata field 'submitter_name'"


class _NoTermSource:
    """Term sources that never answer, so no CV check reaches the network."""

    def __getattr__(self, name: str):
        from metaseed.services.terms import TermSourceUnavailableError

        def unavailable(*_args, **_kwargs):
            raise TermSourceUnavailableError("test: no term source")

        return unavailable


async def _pride_dataset_of_a_person_with_every_integration_off(session: AsyncSession):
    sub = f"no-integrations-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    session.add(make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org"))
    client = MetaseedClient("pride", "2.0")
    client.create_entity("Dataset", {"title": "test-pride"}, skip_validation=True)
    dataset = make_dataset(
        tenant=tenant,
        profile="pride",
        version="2.0",
        name="test-pride",
        data=client.serialize(format="tree"),
    )
    session.add(dataset)
    await session.commit()
    return dataset, TokenUser(sub=sub, email=f"{sub}@example.org", name="V", roles=[])


@pytest.fixture(autouse=True)
def _offline_term_sources():
    with patch("metaseed.services.terms.get_term_source", return_value=_NoTermSource()):
        yield


async def test_the_panel_reports_pride_s_submission_rules(session: AsyncSession) -> None:
    dataset, user = await _pride_dataset_of_a_person_with_every_integration_off(session)
    request = _csrf_request()
    request.state = Mock(features=frozenset())
    assert "pride" not in granted(request)

    html = (await dataset_validate(request, dataset.id, session, user)).body.decode()

    # The page escapes the quotes; the field and the rule's wording are enough.
    assert "missing required metadata field" in html and "submitter_name" in html


async def test_the_mcp_report_reports_them_too(session: AsyncSession) -> None:
    dataset, _user = await _pride_dataset_of_a_person_with_every_integration_off(session)

    report = await _validation_report(session, dataset)

    assert PX_FINDING in {issue["message"] for issue in report["issues"]}
