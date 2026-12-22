"""A specification leaves the hub as LinkML and comes back from it (261201).

The spec builder's **LinkML** button downloads the draft as a LinkML schema,
and everything that takes a specification -- **Import YAML**, the REST API's
push, the MCP ``spec_import_yaml`` tool -- reads that schema as well as the
hub's own YAML, through metaseed's one reader for both formats.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from metaseed.specs.linkml import to_linkml_yaml
from metaseed.specs.loader import SpecLoader
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.ui.spec_builder_helpers import parse_spec_from_yaml

TEMPLATES = Path(__file__).parent.parent / "src/metaseed_hub/ui/templates"


def _isa():
    return SpecLoader().load_profile("1.0", "isa")


def test_an_import_reads_a_linkml_schema_as_the_same_specification() -> None:
    spec = _isa()

    assert parse_spec_from_yaml(to_linkml_yaml(spec)) == spec


@pytest.mark.asyncio
async def test_the_linkml_download_is_the_draft_as_a_schema(
    session: AsyncSession, app_db: None
) -> None:
    from tests.signed_in import owned_draft, signed_in

    spec = _isa()
    draft_id, sub = await owned_draft(session, spec)

    with signed_in(sub) as client:
        response = client.get(f"/hub/spec-builder/{draft_id}/export/linkml")

    assert 'filename="isa.linkml.yaml"' in response.headers["content-disposition"]
    schema = yaml.safe_load(response.text)
    assert "classes" in schema and "entities" not in schema
    assert parse_spec_from_yaml(response.text) == spec


@pytest.mark.asyncio
async def test_the_builder_offers_the_linkml_download(session: AsyncSession, app_db: None) -> None:
    from tests.signed_in import owned_draft, signed_in

    draft_id, sub = await owned_draft(session, _isa())
    with signed_in(sub) as client:
        page = client.get(f"/hub/spec-builder/{draft_id}").text

    assert f'href="/hub/spec-builder/{draft_id}/export/linkml"' in page
