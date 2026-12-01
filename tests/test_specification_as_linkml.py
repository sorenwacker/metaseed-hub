"""A specification leaves the hub as LinkML and comes back from it (261201).

The spec builder's **LinkML** button downloads the draft as a LinkML schema,
and everything that takes a specification -- **Import YAML**, the REST API's
push, the MCP ``spec_import_yaml`` tool -- reads that schema as well as the
hub's own YAML, through metaseed's one reader for both formats.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest
import yaml
from fastapi import APIRouter
from fastapi.templating import Jinja2Templates
from metaseed.specs.linkml import to_linkml_yaml
from metaseed.specs.loader import SpecLoader

from metaseed_hub.ui.spec_builder_helpers import parse_spec_from_yaml

TEMPLATES = Path(__file__).parent.parent / "src/metaseed_hub/ui/templates"


def _isa():
    return SpecLoader().load_profile("1.0", "isa")


def test_an_import_reads_a_linkml_schema_as_the_same_specification() -> None:
    spec = _isa()

    assert parse_spec_from_yaml(to_linkml_yaml(spec)) == spec


@pytest.mark.asyncio
async def test_the_linkml_download_is_the_draft_as_a_schema() -> None:
    from metaseed_hub.ui.spec_builder.routes.draft_routes import register_draft_routes

    spec = _isa()
    state = Mock(spec=["spec"])
    state.spec = spec
    request = Mock()
    request.cookies = {"metaseed_session": "a-session"}
    router = APIRouter()
    register_draft_routes(router, Jinja2Templates(directory=str(TEMPLATES)))
    route = next(r for r in router.routes if getattr(r, "path", "").endswith("/export/linkml"))

    with (
        patch(
            "metaseed_hub.ui.spec_builder.access.get_user_context",
            new_callable=AsyncMock,
            return_value=("user-id", "tenant-id"),
        ),
        patch(
            "metaseed_hub.ui.spec_builder.access.load_state_for_draft",
            new_callable=AsyncMock,
            return_value=(state, Mock(id="draft-id")),
        ),
    ):
        response = await route.endpoint(request=request, draft_id="draft-id", session=AsyncMock())

    body = "".join([chunk async for chunk in response.body_iterator])
    assert 'filename="isa.linkml.yaml"' in response.headers["content-disposition"]
    schema = yaml.safe_load(body)
    assert "classes" in schema and "entities" not in schema
    assert parse_spec_from_yaml(body) == spec


def test_the_builder_offers_the_linkml_download() -> None:
    builder = (TEMPLATES / "spec_builder/base.html").read_text(encoding="utf-8")

    assert 'href="/hub/spec-builder/{{ draft_id }}/export/linkml"' in builder
