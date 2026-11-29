"""Copying a release, changing its audience, unpublishing it, and deleting its dataset.

See docs/datasets/publishing.md: *Copying a release*, *Changing the audience*,
*Unpublishing* and *Deleting a dataset that has releases*.
"""

from __future__ import annotations

from sqlalchemy import select

from metaseed_hub.models import Dataset, DatasetEvent
from metaseed_hub.releases import visible_releases
from tests.release_helpers import (
    CROPXR,
    INSDC,
    dataset_of,
    delete_path,
    get_page,
    person,
    post_form,
    publish_release,
    set_title,
)

ORIGIN = {
    "kind": "repository",
    "repository": "ENA",
    "identifier": "PRJEB1234",
    "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
    "license": INSDC,
    "retrieved_at": "2026-11-28T09:30:00+00:00",
}


async def _events(session, dataset_id: str, kind: str) -> list[DatasetEvent]:
    return list(
        (
            await session.execute(
                select(DatasetEvent).where(
                    DatasetEvent.dataset_id == dataset_id, DatasetEvent.kind == kind
                )
            )
        )
        .scalars()
        .all()
    )


class TestCopying:
    async def test_a_copy_is_a_new_dataset_in_the_copiers_account(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        member = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner, origin=ORIGIN)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        response = post_form(
            f"/hub/releases/{release.id}/copy", member.token, {"name": "test-my-copy"}
        )

        assert response.status_code == 200, response.text
        copy = (
            await session.execute(select(Dataset).where(Dataset.name == "test-my-copy"))
        ).scalar_one()
        assert response.headers["HX-Redirect"] == f"/hub/datasets/{copy.id}"
        assert copy.tenant_id == member.tenant_id
        assert copy.profile == "ena" and copy.version == "1.0"
        assert "Soil cores" in str(copy.data)
        assert copy.origin == {
            "kind": "release",
            "release_id": release.id,
            "dataset_name": dataset.name,
            "release_number": 1,
            "content_hash": release.content_hash,
            "license": INSDC,
            "creators": release.creators,
        }
        created = await _events(session, copy.id, "created")
        assert created[0].detail["origin"]["kind"] == "release"

    async def test_a_release_of_the_copy_keeps_the_license_and_names_its_source(
        self, session, app_db
    ) -> None:
        owner = await person(session)
        reuser = await person(session)
        dataset = await dataset_of(session, owner, origin=ORIGIN)
        release = await publish_release(session, dataset, owner)
        post_form(f"/hub/releases/{release.id}/copy", reuser.token, {"name": "test-reused"})
        copy = (
            await session.execute(select(Dataset).where(Dataset.name == "test-reused"))
        ).scalar_one()
        await set_title(session, copy, reuser, "Soil cores, cleaned")

        second = await publish_release(
            session,
            copy,
            reuser,
            license_choice="CC0-1.0",
            curators=[{"name": "Reuser Example", "orcid": ""}],
        )

        assert second.license == INSDC
        assert second.creators == release.creators, "a copy is cited by the original's creators"
        assert second.curators == [{"name": "Reuser Example", "orcid": ""}]
        html = get_page(f"/hub/releases/{second.id}", reuser.token).text
        assert f"Derived from {dataset.name}, release 1 ({release.content_hash[:19]})" in html

    async def test_someone_outside_the_audience_cannot_copy(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        outsider = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        response = post_form(f"/hub/releases/{release.id}/copy", outsider.token, {"name": "test-x"})

        assert response.status_code == 404

    async def test_a_name_already_in_use_is_refused(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = post_form(
            f"/hub/releases/{release.id}/copy", owner.token, {"name": dataset.name}
        )

        assert response.status_code == 400
        assert "already have a dataset" in response.text


class TestChangingTheAudience:
    async def test_the_author_narrows_it_and_the_timeline_records_it(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = post_form(
            f"/hub/releases/{release.id}/audience", owner.token, {"audience_urn": CROPXR}
        )

        assert response.status_code == 200, response.text
        await session.refresh(release)
        assert release.audience_urn == CROPXR
        [event] = await _events(session, dataset.id, "audience_changed")
        assert event.detail == {
            "release_id": release.id,
            "release_number": 1,
            "from": None,
            "to": CROPXR,
        }

    async def test_widening_asks_for_the_personal_data_confirmation(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        refused = post_form(
            f"/hub/releases/{release.id}/audience", owner.token, {"audience_urn": ""}
        )
        widened = post_form(
            f"/hub/releases/{release.id}/audience",
            owner.token,
            {"audience_urn": "", "personal_data_checked": "on"},
        )

        assert refused.status_code == 400 and "personal data" in refused.text
        assert widened.status_code == 200
        await session.refresh(release)
        assert release.audience_urn is None

    async def test_someone_who_did_not_publish_it_cannot(self, session, app_db) -> None:
        owner = await person(session)
        stranger = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = post_form(
            f"/hub/releases/{release.id}/audience", stranger.token, {"audience_urn": CROPXR}
        )

        assert response.status_code == 403


class TestUnpublishing:
    async def test_a_reason_is_required(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = post_form(f"/hub/releases/{release.id}/unpublish", owner.token, {"reason": " "})

        assert response.status_code == 400
        await session.refresh(release)
        assert release.withdrawn_at is None

    async def test_a_withdrawn_release_leaves_the_list_and_its_page_says_why(
        self, session, app_db
    ) -> None:
        owner = await person(session)
        reader = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = post_form(
            f"/hub/releases/{release.id}/unpublish",
            owner.token,
            {"reason": "Contained a wrong sample label"},
        )

        assert response.status_code == 200, response.text
        assert release.id not in [r.id for r in await visible_releases(session, reader.id)]
        page = get_page(f"/hub/releases/{release.id}", reader.token)
        assert page.status_code == 200
        assert 'data-testid="release-withdrawn"' in page.text
        assert "Contained a wrong sample label" in page.text
        assert 'data-testid="release-citation"' in page.text
        assert "Soil cores" not in page.text, "a withdrawn release shows no data"
        assert len(await _events(session, dataset.id, "unpublished")) == 1

    async def test_the_same_content_can_be_published_again_under_the_next_number(
        self, session, app_db
    ) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)
        post_form(f"/hub/releases/{release.id}/unpublish", owner.token, {"reason": "Mistake"})

        again = await publish_release(session, dataset, owner)

        assert again.release_number == 2


class TestDeletingTheDataset:
    async def test_it_is_refused_while_a_release_is_published(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = delete_path(f"/hub/datasets/{dataset.id}", owner.token)

        assert "release 1" in response.headers.get("HX-Trigger", "")
        await session.refresh(dataset)
        assert dataset.deleted_at is None

        post_form(f"/hub/releases/{release.id}/unpublish", owner.token, {"reason": "Retiring"})
        delete_path(f"/hub/datasets/{dataset.id}", owner.token)
        await session.refresh(dataset)
        assert dataset.deleted_at is not None


class TestTheControls:
    async def test_the_release_page_offers_copy_and_the_author_manages_it(
        self, session, app_db
    ) -> None:
        owner = await person(session, [CROPXR])
        reader = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        for_owner = get_page(f"/hub/releases/{release.id}", owner.token).text
        for_reader = get_page(f"/hub/releases/{release.id}", reader.token).text

        assert 'data-testid="copy-release"' in for_reader
        assert 'data-testid="change-audience"' in for_owner
        assert 'data-testid="unpublish-release"' in for_owner
        assert 'data-testid="change-audience"' not in for_reader
        assert 'data-testid="unpublish-release"' not in for_reader

    async def test_the_published_list_offers_copy(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        html = get_page("/hub/", owner.token).text
        section = html[html.index('data-testid="published-datasets"') :]
        assert f'hx-post="/hub/releases/{release.id}/copy"' in section


class TestDeletingThroughOtherInterfaces:
    async def test_the_rest_api_refuses_it(self, session) -> None:
        import pytest
        from fastapi import HTTPException

        from metaseed_hub.api.datasets import delete_dataset

        owner = await person(session)
        dataset = await dataset_of(session, owner)
        await publish_release(session, dataset, owner)

        with pytest.raises(HTTPException) as refused:
            await delete_dataset(dataset.id, owner.token, session)

        assert refused.value.status_code == 409
        assert "release 1" in refused.value.detail

    async def test_the_mcp_tool_refuses_it(self, server, session) -> None:
        import pytest

        from metaseed_hub.tokens import issue_token
        from tests.mcp_helpers import _calling_with, _tool

        owner = await person(session)
        dataset = await dataset_of(session, owner)
        await publish_release(session, dataset, owner)
        secret, _token = await issue_token(session, owner.user, name="agent")

        delete = await _tool(server, "delete_dataset")
        with _calling_with(secret), pytest.raises(ValueError, match="release 1"):
            await delete(dataset.name)
