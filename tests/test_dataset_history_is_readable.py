"""A dataset's members, comments, versions and releases are readable over REST and MCP.

Before, the API and the MCP endpoint returned a dataset's entities only, so a
script replacing a dataset could not tell what the replacement would lose. See
docs/developer/api.md, *Reading a dataset's history and sharing*, and the
matching section of docs/mcp.md.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from metaseed_hub.api import api_router
from metaseed_hub.auth import TokenUser, get_current_user
from metaseed_hub.database import get_session
from metaseed_hub.models import Comment, CommentReaction, Dataset, DatasetVersion
from metaseed_hub.models.comments import ReactionType
from metaseed_hub.sharing import Role, add_grant, add_member, resource_for
from metaseed_hub.tokens import issue_token
from tests.mcp_helpers import _calling_with, _tool
from tests.release_helpers import CROPXR, Person, dataset_of, person, publish_release, set_title

pytestmark = pytest.mark.asyncio

DOCS = Path(__file__).resolve().parents[1] / "docs"
HISTORY_PATHS = ("members", "comments", "versions", "releases")


@dataclass
class Shared:
    owner: Person
    colleague: Person
    stranger: Person
    dataset: Dataset
    first_comment_id: str


async def _shared_dataset(session: AsyncSession) -> Shared:
    """A dataset with a member, a grant, a comment thread, versions and a release."""
    owner = await person(session, groups=[CROPXR])
    colleague = await person(session)
    stranger = await person(session)
    dataset = await dataset_of(session, owner, title="Soil cores")
    await set_title(session, dataset, owner, "Soil cores, revised")

    resource = resource_for("dataset")
    await add_member(
        session,
        resource,
        dataset.id,
        actor_id=owner.id,
        email=colleague.user.email,
        role=Role.EDITOR,
    )
    await add_grant(session, resource, dataset.id, actor_id=owner.id, urn=CROPXR, role=Role.VIEWER)

    asked = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    first = Comment(
        dataset_id=dataset.id, user_id=colleague.id, content="Which field?", created_at=asked
    )
    session.add(first)
    await session.flush()
    session.add(
        Comment(
            dataset_id=dataset.id,
            user_id=owner.id,
            parent_id=first.id,
            content="North plot.",
            created_at=asked + timedelta(minutes=5),
        )
    )
    session.add(CommentReaction(comment_id=first.id, user_id=owner.id, reaction=ReactionType.LIKE))

    newest = (
        (
            await session.execute(
                select(DatasetVersion)
                .where(DatasetVersion.dataset_id == dataset.id)
                .order_by(DatasetVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )
    assert newest is not None
    newest.name = "Before release"
    newest.note = "Checked by the curator"
    await session.commit()

    await publish_release(session, dataset, owner)
    return Shared(owner, colleague, stranger, dataset, first.id)


def _client(session: AsyncSession, user: TokenUser) -> AsyncClient:
    app = FastAPI()
    app.include_router(api_router, prefix="/api")

    async def _session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


# --- REST ---------------------------------------------------------------


async def test_rest_lists_members_and_grants(session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    async with _client(session, shared.owner.token) as client:
        response = await client.get(f"/api/datasets/{shared.dataset.id}/members")

    assert response.status_code == 200
    body = response.json()
    roles = {m["email"]: m["role"] for m in body["members"]}
    assert roles[shared.colleague.user.email] == "editor"
    assert all("display_name" in m for m in body["members"])
    assert body["grants"] == [{"urn": CROPXR, "role": "viewer"}]


async def test_rest_lists_comment_threads(session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    async with _client(session, shared.owner.token) as client:
        response = await client.get(f"/api/datasets/{shared.dataset.id}/comments")

    assert response.status_code == 200
    comments = response.json()
    assert [c["content"] for c in comments] == ["Which field?", "North plot."]
    first, reply = comments
    assert first["parent_id"] is None
    assert reply["parent_id"] == shared.first_comment_id
    assert first["author_email"] == shared.colleague.user.email
    assert (first["likes"], first["dislikes"]) == (1, 0)


async def test_rest_lists_versions_without_contents(session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    async with _client(session, shared.owner.token) as client:
        response = await client.get(f"/api/datasets/{shared.dataset.id}/versions")

    assert response.status_code == 200
    versions = response.json()
    numbers = [v["number"] for v in versions]
    assert len(numbers) >= 2
    assert numbers == sorted(numbers, reverse=True)
    assert all("data" not in v for v in versions)
    named = [v for v in versions if v["name"] == "Before release"]
    assert named and named[0]["note"] == "Checked by the curator"


async def test_rest_returns_one_version_with_contents(session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    async with _client(session, shared.owner.token) as client:
        listed = (await client.get(f"/api/datasets/{shared.dataset.id}/versions")).json()
        number = listed[0]["number"]
        one = await client.get(f"/api/datasets/{shared.dataset.id}/versions/{number}")
        missing = await client.get(f"/api/datasets/{shared.dataset.id}/versions/9999")

    assert one.status_code == 200
    assert one.json()["number"] == number
    assert isinstance(one.json()["data"], dict)
    assert missing.status_code == 404


async def test_rest_lists_releases(session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    async with _client(session, shared.owner.token) as client:
        response = await client.get(f"/api/datasets/{shared.dataset.id}/releases")

    assert response.status_code == 200
    (release,) = response.json()
    assert release["number"] == 1
    assert release["audience"] is None
    assert release["license"] == "CC-BY-4.0"
    assert release["content_hash"]
    assert release["withdrawn_at"] is None


@pytest.mark.parametrize("path", ["members", "comments", "versions", "versions/1", "releases"])
async def test_rest_hides_the_dataset_from_a_stranger(session: AsyncSession, path: str) -> None:
    shared = await _shared_dataset(session)
    url = f"/api/datasets/{shared.dataset.id}/{path}"
    async with _client(session, shared.owner.token) as client:
        assert (await client.get(url)).status_code == 200
    async with _client(session, shared.stranger.token) as client:
        response = await client.get(url)

    assert response.status_code == 404


async def test_the_history_routes_are_read_only() -> None:
    """Sharing, publishing and commenting stay in the web interface.

    A route under /api/datasets/{id}/ for any of these four must answer GET
    only; adding a write here is a decision, not an extension.
    """
    seen = set()
    for route in api_router.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/datasets/{"):
            continue
        tail = route.path.split("/")[3:]
        if tail and tail[0] in HISTORY_PATHS:
            seen.add(tail[0])
            assert route.methods == {"GET"}, f"{route.path} accepts {route.methods}"
    assert seen == set(HISTORY_PATHS)


# --- MCP ----------------------------------------------------------------


async def _token(session: AsyncSession, who: Person) -> str:
    secret, _token_row = await issue_token(session, who.user, name="agent")
    return secret


async def test_mcp_tools_report_the_same(server, session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    secret = await _token(session, shared.owner)
    name = shared.dataset.name

    with _calling_with(secret):
        members = json.loads(await (await _tool(server, "list_dataset_members"))(name=name))
        comments = json.loads(await (await _tool(server, "list_dataset_comments"))(name=name))
        versions = json.loads(await (await _tool(server, "list_dataset_versions"))(name=name))
        version = json.loads(
            await (await _tool(server, "get_dataset_version"))(
                name=name, number=versions[0]["number"]
            )
        )
        releases = json.loads(await (await _tool(server, "list_dataset_releases"))(name=name))

    assert shared.colleague.user.email in {m["email"] for m in members["members"]}
    assert members["grants"] == [{"urn": CROPXR, "role": "viewer"}]
    assert [c["content"] for c in comments] == ["Which field?", "North plot."]
    assert all("data" not in v for v in versions)
    assert isinstance(version["data"], dict)
    assert [r["number"] for r in releases] == [1]


async def test_mcp_tools_reach_only_the_callers_account(server, session: AsyncSession) -> None:
    shared = await _shared_dataset(session)
    secret = await _token(session, shared.colleague)

    tool = await _tool(server, "list_dataset_comments")
    with _calling_with(secret), pytest.raises(ValueError, match="No dataset named"):
        await tool(name=shared.dataset.name)


async def test_every_documented_mcp_tool_is_registered_and_every_tool_documented(server) -> None:
    """The tool tables in docs/mcp.md are the agent-facing reference; keep them true."""
    documented = set(re.findall(r"^\| `([a-z_]+)` \|", (DOCS / "mcp.md").read_text(), re.M))
    registered = {t.name for t in await server.list_tools()}
    assert documented == registered, (
        f"undocumented: {sorted(registered - documented)}; "
        f"not registered: {sorted(documented - registered)}"
    )
