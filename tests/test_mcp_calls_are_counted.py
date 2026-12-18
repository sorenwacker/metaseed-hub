"""Every MCP tool call with an accepted credential is counted (docs/administration.md, MCP use).

The hub had no record of MCP use: it counts sign-ins and saves, and a hub token's
``last_used_at`` is shared with the REST API. These tests go through the server's
own ``call_tool``, the entry point every tool call takes, and check the per-day,
per-tool count and the caller's last-call time, including what must stay at zero.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.models import McpToolCalls
from tests.mcp_helpers import _calling_with, _user_with_token

pytestmark = pytest.mark.asyncio


async def _counts(session: AsyncSession) -> dict[str, int]:
    rows = await session.execute(select(McpToolCalls.tool, McpToolCalls.calls))
    return dict(rows.tuples().all())


async def test_an_accepted_call_is_counted_for_its_tool_and_its_caller(
    server, session: AsyncSession
) -> None:
    _, user, secret, _ = await _user_with_token(
        session, slug="counted", email="counted@example.org"
    )

    with _calling_with(secret):
        await server.call_tool("whoami", {})
        await server.call_tool("whoami", {})
        await server.call_tool("list_datasets", {})

    assert await _counts(session) == {"whoami": 2, "list_datasets": 1}
    day = (await session.execute(select(McpToolCalls.day).distinct())).scalars().all()
    assert day == [datetime.now(UTC).date()]
    await session.refresh(user)
    assert user.last_mcp_call_at is not None
    assert datetime.now(UTC) - user.last_mcp_call_at < timedelta(minutes=1)


async def test_a_refused_credential_counts_nothing(server, session: AsyncSession) -> None:
    _, user, _, _ = await _user_with_token(session, slug="refused", email="refused@example.org")

    for token in (None, "msh_not-a-token"):
        with _calling_with(token), pytest.raises(ToolError):
            await server.call_tool("whoami", {})

    assert await _counts(session) == {}
    await session.refresh(user)
    assert user.last_mcp_call_at is None


async def test_a_call_that_fails_after_its_credential_is_accepted_still_counts(
    server, session: AsyncSession
) -> None:
    _, _, secret, _ = await _user_with_token(session, slug="failing", email="failing@example.org")

    with _calling_with(secret), pytest.raises(ToolError):
        await server.call_tool("get_dataset", {"name": "test-absent"})

    assert await _counts(session) == {"get_dataset": 1}
