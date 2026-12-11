"""``spec_export`` over MCP: a specification as Markdown or an Excel workbook.

The documentation is metaseed's library exporter, the one the spec builder and
the explorer download, so these assert the hub's part: which specifications a
caller may export (their own drafts, and profiles they can see) and the shape of
the result. See docs/mcp.md, *Building a specification*.
"""

from __future__ import annotations

import base64
import io
import json

import pytest
from metaseed.specs.documentation import profile_markdown
from metaseed.specs.loader import SpecLoader
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession

from tests.mcp_helpers import _calling_with, _drafting, _tool


async def _built(server, session: AsyncSession, *, slug: str, name: str) -> str:
    secret = await _drafting(server, session, slug=slug, name=name)
    add_entity = await _tool(server, "spec_add_entity")
    add_field = await _tool(server, "spec_add_field")
    with _calling_with(secret):
        await add_entity(name, "Study", "One study")
        await add_field(name, "Study", "title", "string", description="Its title.")
    return secret


class TestSpecExport:
    async def test_a_draft_exports_as_markdown(self, server, session: AsyncSession) -> None:
        secret = await _built(server, session, slug="export01", name="Exported")
        export = await _tool(server, "spec_export")

        with _calling_with(secret):
            result = json.loads(await export("markdown", draft="Exported"))

        assert result["filename"] == "Exported-1.0.md"
        assert result["media_type"] == "text/markdown"
        assert result["encoding"] == "utf-8"
        assert "Study" in result["content"] and "Its title." in result["content"]

    async def test_a_draft_exports_as_a_workbook(self, server, session: AsyncSession) -> None:
        secret = await _built(server, session, slug="export02", name="Workbook")
        export = await _tool(server, "spec_export")

        with _calling_with(secret):
            result = json.loads(await export("xlsx", draft="Workbook"))

        assert result["filename"] == "Workbook-1.0.xlsx"
        assert result["encoding"] == "base64"
        book = load_workbook(io.BytesIO(base64.b64decode(result["content"])))
        assert book.sheetnames == ["Entities", "Fields", "Rules"]

    async def test_a_built_in_profile_exports_as_the_library_writes_it(
        self, server, session: AsyncSession
    ) -> None:
        secret = await _drafting(server, session, slug="export03", name="Anything")
        export = await _tool(server, "spec_export")

        with _calling_with(secret):
            result = json.loads(await export("markdown", profile="miappe", version="1.2"))

        assert result["content"] == profile_markdown(SpecLoader().load_profile("1.2", "miappe"))

    async def test_another_users_draft_is_not_exported(self, server, session: AsyncSession) -> None:
        await _built(server, session, slug="export04", name="Private")
        stranger = await _drafting(server, session, slug="export05", name="Own")
        export = await _tool(server, "spec_export")

        with _calling_with(stranger), pytest.raises(ValueError):
            await export("markdown", draft="Private")

    async def test_a_draft_and_a_profile_together_are_refused(
        self, server, session: AsyncSession
    ) -> None:
        secret = await _built(server, session, slug="export06", name="Both")
        export = await _tool(server, "spec_export")

        with _calling_with(secret), pytest.raises(ValueError, match="either"):
            await export("markdown", draft="Both", profile="miappe", version="1.2")

    async def test_an_unknown_format_is_refused(self, server, session: AsyncSession) -> None:
        secret = await _built(server, session, slug="export07", name="Format")
        export = await _tool(server, "spec_export")

        with _calling_with(secret), pytest.raises(ValueError, match="markdown"):
            await export("pdf", draft="Format")
