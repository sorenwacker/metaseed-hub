"""Counting MCP tool calls for the admin dashboard (docs/administration.md, MCP use).

Every tool call enters through :meth:`CountingFastMCP.call_tool`, and every tool
resolves its caller through ``_caller``, which reports the accepted caller with
:func:`note_caller`. When the call ends, the tool's count for the day is raised
by one and the caller's last-call time is set. A call whose credential was
refused reports no caller and is not counted. Nothing about the call beyond the
tool's name is stored.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ContentBlock
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.database import db
from metaseed_hub.models import McpToolCalls, User

logger = logging.getLogger(__name__)


@dataclass
class _ToolCall:
    """The tool call in progress, and the user its credential was accepted for."""

    tool: str
    user_id: str | None = None


_current_call: ContextVar[_ToolCall | None] = ContextVar("mcp_tool_call", default=None)


def note_caller(user_id: str) -> None:
    """Record that the call in progress acts as ``user_id``; outside a call, nothing."""
    call = _current_call.get()
    if call is not None:
        call.user_id = user_id


async def record_tool_call(session: AsyncSession, *, tool: str, user_id: str, at: datetime) -> None:
    """Count one call of ``tool`` on ``at``'s UTC date and set the user's last call.

    Args:
        session: Database session; committed here.
        tool: The tool's name.
        user_id: The user the call acted as.
        at: When the call ended, timezone-aware.
    """
    day = at.astimezone(UTC).date()
    await session.execute(
        insert(McpToolCalls)
        .values(day=day, tool=tool, calls=1)
        .on_conflict_do_update(
            index_elements=[McpToolCalls.day, McpToolCalls.tool],
            set_={"calls": McpToolCalls.calls + 1},
        )
    )
    await session.execute(update(User).where(User.id == user_id).values(last_mcp_call_at=at))
    await session.commit()


class CountingFastMCP(FastMCP):
    """A FastMCP server that counts each tool call whose credential was accepted."""

    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> Sequence[ContentBlock] | dict[str, Any]:
        """Run the tool, then count the call if a caller was accepted."""
        call = _ToolCall(tool=name)
        token = _current_call.set(call)
        try:
            return await super().call_tool(name, arguments)
        finally:
            _current_call.reset(token)
            if call.user_id is not None:
                await _record(call.tool, call.user_id)


async def _record(tool: str, user_id: str) -> None:
    """Count a finished call; a failure to count is logged, not raised.

    The tool has already run and its answer is on its way: failing the call
    because the count could not be written would report as failed something that
    happened.
    """
    try:
        async with db.session_factory() as session:
            await record_tool_call(session, tool=tool, user_id=user_id, at=datetime.now(UTC))
    except SQLAlchemyError:
        logger.exception("mcp: could not count a call of %s", tool)
