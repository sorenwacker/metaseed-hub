"""Publishing a dataset as a release, and who can see it.

See docs/datasets/publishing.md: *Publishing*, *License*, *What a release
records*, *Who can see it*, *Finding releases* and *Viewing a release*.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.routing import Mount

from metaseed_hub.auth import TokenUser
from metaseed_hub.collaborations import record_memberships
from metaseed_hub.main import create_app
from metaseed_hub.models import Dataset, DatasetEvent, DatasetRelease, Spec, User
from metaseed_hub.releases import PublicationRefusedError, content_hash, publish, visible_releases
from metaseed_hub.repositories.datasets import create_dataset
from metaseed_hub.ui.dependencies import get_current_user_from_cookie, tenant_slug_for
from metaseed_hub.ui.helpers import CSRF_TOKEN_COOKIE, get_or_create_csrf_token
from metaseed_hub.ui.helpers.dataset_state import (
    ensure_dataset_facade_for_write,
    save_dataset_state,
)
from tests.conftest import enable_every_feature
from tests.factories import make_tenant, make_user

CROPXR = "urn:mace:surf.nl:sram:group:example:cropxr"
OTHER = "urn:mace:surf.nl:sram:group:example:other"
INSDC = "https://www.insdc.org/policy/"
ME = [{"name": "Ada Example", "orcid": ""}]


class Person:
    def __init__(self, user: User, token: TokenUser) -> None:
        self.user = user
        self.token = token
        self.id = user.id
        self.tenant_id = user.tenant_id


async def _person(session: AsyncSession, groups: list[str] | None = None) -> Person:
    sub = f"rel-{uuid4().hex[:8]}"
    tenant = make_tenant(slug=tenant_slug_for(sub))
    session.add(tenant)
    await session.flush()
    user = make_user(tenant=tenant, keycloak_id=sub, email=f"{sub}@example.org")
    session.add(user)
    await session.flush()
    await enable_every_feature(session, user.id)
    if groups:
        await record_memberships(session, user.id, groups)
    await session.commit()
    return Person(user, TokenUser(sub=sub, email=user.email, name="P", roles=[]))


async def _dataset(
    session: AsyncSession,
    owner: Person,
    *,
    title: str = "Soil cores",
    entities: bool = True,
    origin: dict[str, Any] | None = None,
    spec_id: str | None = None,
    spec_draft_id: str | None = None,
) -> Dataset:
    dataset = await create_dataset(
        session,
        tenant_id=owner.tenant_id,
        name=f"test-{uuid4().hex[:6]}",
        profile="ena",
        version="1.0",
        creator_id=owner.id,
        origin=origin or {"kind": "empty"},
        spec_id=spec_id,
        spec_draft_id=spec_draft_id,
    )
    await session.commit()
    if entities:
        await _set_title(session, dataset, owner, title)
    return dataset


async def _set_title(session: AsyncSession, dataset: Dataset, owner: Person, title: str) -> None:
    state = await ensure_dataset_facade_for_write(dataset, session)
    for node in list(state.nodes_by_id.values()):
        state.delete_node(node.id)
    state.add_node(
        "Study",
        {"alias": "study-1", "title": title, "description": "Cores from a field."},
        skip_validation=True,
    )
    await save_dataset_state(session, dataset, state, owner.token)
    await session.commit()


async def _publish(
    session: AsyncSession, dataset: Dataset, owner: Person, **kw: Any
) -> DatasetRelease:
    options: dict[str, Any] = {
        "audience_urn": None,
        "creators": ME,
        "license_choice": "CC-BY-4.0",
        "note": None,
        "personal_data_checked": True,
    }
    options.update(kw)
    release = await publish(session, dataset, actor_id=owner.id, **options)
    await session.commit()
    return release


_CSRF = get_or_create_csrf_token(Mock(cookies={}))


def _client(token: TokenUser) -> TestClient:
    """A browser signed in as ``token``, holding a valid CSRF cookie."""
    app = create_app()
    hub = next(r.app for r in app.routes if isinstance(r, Mount) and r.path == "/hub")
    hub.dependency_overrides[get_current_user_from_cookie] = lambda: token
    client = TestClient(app)
    client.cookies.set(CSRF_TOKEN_COOKIE, _CSRF)
    return client


def _get(path: str, token: TokenUser) -> Any:
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        return _client(token).get(path)


def _post(path: str, token: TokenUser, data: dict[str, Any]) -> Any:
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=token),
    ):
        return _client(token).post(path, data=data, headers={"X-CSRF-Token": _CSRF})


class TestTheContentHash:
    def _tree(self, node_id: str, title: str) -> dict[str, Any]:
        return {
            "profile": "ena",
            "version": "1.0",
            "tree": [
                {
                    "id": node_id,
                    "entity_type": "Study",
                    "label": node_id,
                    "data": {"alias": "study-1", "title": title},
                    "parent_field": None,
                    "children": [],
                }
            ],
        }

    def test_internal_identifiers_do_not_change_it(self) -> None:
        assert content_hash(self._tree("a1b2c3d4", "Soil")) == content_hash(
            self._tree("ffff0000", "Soil")
        )

    def test_a_changed_value_does(self) -> None:
        assert content_hash(self._tree("a1b2c3d4", "Soil")) != content_hash(
            self._tree("a1b2c3d4", "Sand")
        )

    def test_it_is_a_sha256_digest(self) -> None:
        digest = content_hash(self._tree("a1b2c3d4", "Soil"))
        assert digest.startswith("sha256:") and len(digest) == 71


class TestPublishing:
    async def test_a_release_freezes_the_dataset_and_records_it(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)

        release = await _publish(session, dataset, owner, note="First cut")

        assert release.release_number == 1
        assert release.data == dataset.data
        assert release.content_hash == content_hash(dataset.data)
        assert release.dataset_version_number == 1
        assert release.spec_name == "ena" and release.spec_version == "1.0"
        assert release.spec_data and release.spec_hash.startswith("sha256:")
        assert release.license == "CC-BY-4.0"
        assert release.creators == ME
        assert release.audience_urn is None
        assert release.created_by_id == owner.id
        assert release.release_note == "First cut"
        events = (
            (
                await session.execute(
                    select(DatasetEvent).where(
                        DatasetEvent.dataset_id == dataset.id, DatasetEvent.kind == "published"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert [e.detail["release_id"] for e in events] == [release.id]

    async def test_later_edits_do_not_reach_it(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        release = await _publish(session, dataset, owner)
        frozen = dict(release.data)

        await _set_title(session, dataset, owner, "Sand cores")
        await session.refresh(release)

        assert release.data == frozen

    async def test_the_next_release_is_numbered_after_it(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        await _publish(session, dataset, owner)
        await _set_title(session, dataset, owner, "Sand cores")

        assert (await _publish(session, dataset, owner)).release_number == 2

    async def test_an_import_keeps_the_license_its_origin_fixes(self, session) -> None:
        owner = await _person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
        }
        dataset = await _dataset(session, owner, origin=origin)

        release = await _publish(session, dataset, owner, license_choice="CC0-1.0")

        assert release.license == INSDC
        assert release.origin == origin


class TestRefusals:
    async def _refused(self, session, dataset, owner, **kw) -> str:
        dataset_id = dataset.id
        with pytest.raises(PublicationRefusedError) as refused:
            await _publish(session, dataset, owner, **kw)
        await session.rollback()
        count = await session.scalar(
            select(DatasetRelease.id).where(DatasetRelease.dataset_id == dataset_id).limit(1)
        )
        assert count is None, "a refused publication wrote a release"
        return str(refused.value)

    async def test_an_empty_dataset(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner, entities=False)
        assert "no entities" in await self._refused(session, dataset, owner)

    async def test_validation_errors(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        state = await ensure_dataset_facade_for_write(dataset, session)
        node = next(iter(state.nodes_by_id.values()))
        state.update_node(node.id, {"alias": "study-1"}, skip_validation=True)
        await save_dataset_state(session, dataset, state, owner.token)
        await session.commit()

        assert "Validate" in await self._refused(session, dataset, owner)

    async def test_a_draft_specification(self, session) -> None:
        from metaseed_hub.models import SpecDraft

        owner = await _person(session)
        draft = SpecDraft(
            tenant_id=owner.tenant_id, user_id=owner.id, name="ena", version="1.0", spec_data={}
        )
        session.add(draft)
        await session.commit()
        dataset = await _dataset(session, owner, entities=False, spec_draft_id=draft.id)
        dataset.data = {
            "profile": "ena",
            "version": "1.0",
            "tree": [
                {
                    "id": "x",
                    "entity_type": "Study",
                    "label": "x",
                    "data": {"alias": "a", "title": "t", "description": "d"},
                    "parent_field": None,
                    "children": [],
                }
            ],
        }
        await session.commit()

        assert "draft" in await self._refused(session, dataset, owner)

    async def test_a_specification_its_audience_cannot_see(self, session) -> None:
        owner = await _person(session, [CROPXR])
        from metaseed.specs.loader import SpecLoader

        ena = SpecLoader(profile="ena").load_profile("1.0", "ena").model_dump(mode="json")
        spec = Spec(
            tenant_id=owner.tenant_id, name="ena", version="1.0", spec_data=ena, audience_urn=CROPXR
        )
        session.add(spec)
        await session.commit()
        dataset = await _dataset(session, owner, spec_id=spec.id)

        message = await self._refused(session, dataset, owner, audience_urn=None)
        assert "cropxr" in message.lower()

    async def test_content_already_published(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        await _publish(session, dataset, owner)

        assert "release 1" in (await self._refused_after_first(session, dataset, owner)).lower()

    async def _refused_after_first(self, session, dataset, owner) -> str:
        with pytest.raises(PublicationRefusedError) as refused:
            await _publish(session, dataset, owner)
        await session.rollback()
        return str(refused.value)

    async def test_no_personal_data_confirmation(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        assert "personal data" in await self._refused(
            session, dataset, owner, personal_data_checked=False
        )

    async def test_no_creator(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        assert "creator" in await self._refused(
            session, dataset, owner, creators=[{"name": " ", "orcid": ""}]
        )

    async def test_a_license_nobody_can_resolve(self, session) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        assert "license" in await self._refused(
            session, dataset, owner, license_choice="free for academics"
        )

    async def test_a_collaboration_the_publisher_is_not_in(self, session) -> None:
        owner = await _person(session, [CROPXR])
        dataset = await _dataset(session, owner)
        assert "other" in (await self._refused(session, dataset, owner, audience_urn=OTHER)).lower()


class TestWhoSeesIt:
    async def test_a_collaboration_release_reaches_its_members_only(self, session, app_db) -> None:
        owner = await _person(session, [CROPXR])
        member = await _person(session, [CROPXR])
        outsider = await _person(session, [OTHER])
        dataset = await _dataset(session, owner)
        release = await _publish(session, dataset, owner, audience_urn=CROPXR)

        assert [r.id for r in await visible_releases(session, member.id)] == [release.id]
        assert await visible_releases(session, outsider.id) == []
        assert _get(f"/hub/releases/{release.id}", member.token).status_code == 200
        assert _get(f"/hub/releases/{release.id}", outsider.token).status_code == 404

    async def test_an_everyone_release_reaches_every_user(self, session) -> None:
        owner = await _person(session)
        stranger = await _person(session)
        dataset = await _dataset(session, owner)
        release = await _publish(session, dataset, owner)

        assert release.id in [r.id for r in await visible_releases(session, stranger.id)]

    async def test_the_datasets_page_lists_it_under_published_datasets(
        self, session, app_db
    ) -> None:
        owner = await _person(session, [CROPXR])
        member = await _person(session, [CROPXR])
        dataset = await _dataset(session, owner)
        release = await _publish(session, dataset, owner, audience_urn=CROPXR)

        html = _get("/hub/", member.token).text
        section = html[html.index('data-testid="published-datasets"') :]
        assert dataset.name in section
        assert f'href="/hub/releases/{release.id}"' in section
        assert "cropxr" in section


class TestThePublishControl:
    async def test_an_owner_sees_publish_with_the_audiences_and_their_size(
        self, session, app_db
    ) -> None:
        owner = await _person(session, [CROPXR])
        await _person(session, [CROPXR])
        dataset = await _dataset(session, owner)

        html = _get(f"/hub/datasets/{dataset.id}", owner.token).text

        dialog = html[html.index('data-testid="publish-dialog"') :]
        assert f'value="{CROPXR}"' in dialog
        assert "cropxr: 2 members" in dialog
        assert 'name="personal_data_checked"' in dialog
        assert 'value="Test User"' in dialog  # the publisher's own name, as the first creator
        assert 'name="creator_name"' in dialog

    async def test_publishing_from_the_dialog_opens_the_release(self, session, app_db) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        response = _post(
            f"/hub/datasets/{dataset.id}/publish",
            owner.token,
            {
                "audience_urn": "",
                "creator_name": ["Ada Example", ""],
                "creator_orcid": ["", ""],
                "license_choice": "CC-BY-4.0",
                "release_note": "",
                "personal_data_checked": "on",
            },
        )

        assert response.status_code == 200, response.text
        release = (
            await session.execute(
                select(DatasetRelease).where(DatasetRelease.dataset_id == dataset.id)
            )
        ).scalar_one()
        assert response.headers["HX-Redirect"] == f"/hub/releases/{release.id}"

    async def test_an_editor_cannot_publish(self, session, app_db) -> None:
        from metaseed_hub.sharing import Role, add_member, resource_for

        owner = await _person(session)
        editor = await _person(session)
        dataset = await _dataset(session, owner)
        await add_member(
            session,
            resource_for("dataset"),
            dataset.id,
            actor_id=owner.id,
            email=editor.user.email,
            role=Role.EDITOR,
        )
        response = _post(
            f"/hub/datasets/{dataset.id}/publish",
            editor.token,
            {"creator_name": "Ada", "license_choice": "CC-BY-4.0", "personal_data_checked": "on"},
        )

        assert response.status_code == 403


class TestTheReleasePage:
    async def test_it_shows_what_the_release_records_and_a_citation(self, session, app_db) -> None:
        owner = await _person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
        }
        dataset = await _dataset(session, owner, origin=origin)
        release = await _publish(
            session,
            dataset,
            owner,
            creators=[
                {"name": "Ada Example", "orcid": "0000-0000-0000-0000"},
                {"name": "Ben Example", "orcid": ""},
            ],
        )

        html = _get(f"/hub/releases/{release.id}", owner.token).text

        citation = html[html.index('data-testid="release-citation"') :]
        citation = citation[: citation.index("</")]
        year = release.created_at.strftime("%Y")
        short = release.content_hash[:19]
        expected = (
            f"Ada Example, Ben Example ({year}). {dataset.name}, release 1 ({short}). Metaseed Hub."
        )
        assert expected in citation
        assert "Derived from ENA PRJEB1234" in citation
        assert f'href="{INSDC}"' in html
        assert "https://orcid.org/0000-0000-0000-0000" in html
        assert "Soil cores" in html  # the entities, read-only
        assert 'data-testid="copy-citation"' in html
        assert 'data-testid="copy-release-link"' in html

    async def test_the_timeline_links_the_release(self, session, app_db) -> None:
        owner = await _person(session)
        dataset = await _dataset(session, owner)
        release = await _publish(session, dataset, owner)

        html = _get(f"/hub/datasets/{dataset.id}/versions", owner.token).text

        assert "Published release 1" in html
        assert f'href="/hub/releases/{release.id}"' in html
        assert "Everyone" in html
