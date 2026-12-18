"""The admin dashboard shows the MCP use figures (docs/administration.md, MCP use).

A count nobody can see answers nothing, so the page must render the section and
each user's last call in the User Directory.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.auth import TokenUser
from metaseed_hub.models import McpToolCalls
from tests.factories import make_tenant, make_user

pytestmark = pytest.mark.asyncio


async def test_the_dashboard_shows_mcp_use(session: AsyncSession) -> None:
    from metaseed_hub.ui.app import create_hub_app
    from metaseed_hub.ui.routes.admin import admin_dashboard

    # Building the app registers the template environment the renderer uses.
    create_hub_app()
    tenant = make_tenant(slug="mcpuser")
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, email="agent-user@example.org")
    user.last_mcp_call_at = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
    session.add(user)
    session.add(McpToolCalls(day=datetime.now(UTC).date(), tool="validate_dataset", calls=7))
    await session.commit()

    request = Mock()
    request.url.path = "/hub/admin/"
    request.headers = {}
    request.cookies = {}
    response = await admin_dashboard(
        request=request,
        session=session,
        user=TokenUser(sub="admin-kc", email="a@example.org", name="A", roles=["admin"]),
    )

    body = response.body.decode()
    assert 'data-testid="admin-mcp-use"' in body
    assert "validate_dataset" in body
    assert "Last MCP call" in body
    assert "2026-12-17 09:30" in body
