"""Read-only tools for a dataset's members, comments, versions and releases.

They return what :mod:`metaseed_hub.dataset_history` reports, the same as the
REST routes, for datasets in the caller's own account. None of them writes:
sharing, publishing and commenting are done in the web interface.

The registrar takes the shared helpers as arguments rather than importing them
from the package, so the package can import this module without a cycle.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from metaseed_hub import dataset_history

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from mcp.server.fastmcp import FastMCP
    from sqlalchemy.ext.asyncio import AsyncSession

    from metaseed_hub.models import Dataset, User

    Caller = Callable[[], AbstractAsyncContextManager[tuple[AsyncSession, User]]]
    OwnedDataset = Callable[[AsyncSession, User, str], Awaitable[Dataset]]


def register_history_tools(mcp: FastMCP, *, caller: Caller, owned_dataset: OwnedDataset) -> None:
    """Register the five read-only history tools.

    Args:
        mcp: The server to register on.
        caller: Resolves the calling user and a session for one call.
        owned_dataset: Finds a dataset by name in the caller's account.
    """

    @mcp.tool()
    async def list_dataset_members(name: str) -> str:
        """Who has access to a dataset: people with their role, and collaboration grants.

        Args:
            name: The dataset's name in the caller's account.
        """
        async with caller() as (session, user):
            dataset = await owned_dataset(session, user, name)
            return json.dumps(await dataset_history.members(session, dataset.id))

    @mcp.tool()
    async def list_dataset_comments(name: str) -> str:
        """A dataset's comments, oldest first; a reply carries its parent's id.

        Args:
            name: The dataset's name in the caller's account.
        """
        async with caller() as (session, user):
            dataset = await owned_dataset(session, user, name)
            return json.dumps(await dataset_history.comments(session, dataset.id))

    @mcp.tool()
    async def list_dataset_versions(name: str) -> str:
        """A dataset's versions, newest first, without their contents.

        Args:
            name: The dataset's name in the caller's account.
        """
        async with caller() as (session, user):
            dataset = await owned_dataset(session, user, name)
            return json.dumps(await dataset_history.versions(session, dataset.id))

    @mcp.tool()
    async def get_dataset_version(name: str, number: int) -> str:
        """One version of a dataset, with its stored contents under ``data``.

        Args:
            name: The dataset's name in the caller's account.
            number: A version number from list_dataset_versions.
        """
        async with caller() as (session, user):
            dataset = await owned_dataset(session, user, name)
            try:
                found = await dataset_history.version(session, dataset.id, number)
            except dataset_history.NoSuchVersionError as missing:
                raise ValueError(str(missing)) from missing
            return json.dumps(found)

    @mcp.tool()
    async def list_dataset_releases(name: str) -> str:
        """A dataset's releases, newest first, withdrawn ones included.

        Args:
            name: The dataset's name in the caller's account.
        """
        async with caller() as (session, user):
            dataset = await owned_dataset(session, user, name)
            return json.dumps(await dataset_history.releases(session, dataset.id))
