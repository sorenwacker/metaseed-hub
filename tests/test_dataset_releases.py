"""Publishing a dataset as a release, and who can see it.

See docs/datasets/publishing.md: *Publishing*, *License*, *What a release
records*, *Who can see it*, *Finding releases* and *Viewing a release*.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from metaseed_hub.models import DatasetEvent, DatasetRelease, Spec
from metaseed_hub.releases import (
    PublicationRefusedError,
    content_hash,
    visible_releases,
)
from metaseed_hub.ui.helpers.dataset_state import (
    ensure_dataset_facade_for_write,
    save_dataset_state,
)
from tests.release_helpers import (
    CROPXR,
    INSDC,
    ME,
    OTHER,
    dataset_of,
    get_page,
    person,
    post_form,
    publish_release,
    set_title,
)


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
        owner = await person(session)
        dataset = await dataset_of(session, owner)

        release = await publish_release(session, dataset, owner, note="First cut")

        assert release.release_number == 1
        assert release.data == dataset.data
        assert release.content_hash == content_hash(dataset.data)
        assert release.dataset_version_number == 1
        assert release.spec_name == "ena" and release.spec_version == "1.0"
        assert release.spec_data and release.spec_hash.startswith("sha256:")
        assert release.license == "CC-BY-4.0"
        assert release.creators == ME, "in the hub, the curators are the creators"
        assert release.curators == ME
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
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)
        frozen = dict(release.data)

        await set_title(session, dataset, owner, "Sand cores")
        await session.refresh(release)

        assert release.data == frozen

    async def test_the_next_release_is_numbered_after_it(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        await publish_release(session, dataset, owner)
        await set_title(session, dataset, owner, "Sand cores")

        assert (await publish_release(session, dataset, owner)).release_number == 2

    async def test_an_import_is_cited_by_its_source_and_curated_by_the_publisher(
        self, session
    ) -> None:
        owner = await person(session)
        centre = [{"name": "Example Sequencing Centre", "orcid": ""}]
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": None,
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
            "creators": centre,
        }
        dataset = await dataset_of(session, owner, origin=origin)

        release = await publish_release(session, dataset, owner)

        assert release.creators == centre
        assert release.curators == ME

    async def test_a_record_that_names_nobody_is_cited_by_its_repository(self, session) -> None:
        owner = await person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": None,
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
        }
        dataset = await dataset_of(session, owner, origin=origin)

        release = await publish_release(session, dataset, owner)

        assert release.creators == [{"name": "ENA", "orcid": ""}]

    async def test_an_import_keeps_the_license_its_origin_fixes(self, session) -> None:
        owner = await person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
        }
        dataset = await dataset_of(session, owner, origin=origin)

        release = await publish_release(session, dataset, owner, license_choice="CC0-1.0")

        assert release.license == INSDC
        assert release.origin == origin


class TestRefusals:
    async def _refused(self, session, dataset, owner, **kw) -> str:
        dataset_id = dataset.id
        with pytest.raises(PublicationRefusedError) as refused:
            await publish_release(session, dataset, owner, **kw)
        await session.rollback()
        count = await session.scalar(
            select(DatasetRelease.id).where(DatasetRelease.dataset_id == dataset_id).limit(1)
        )
        assert count is None, "a refused publication wrote a release"
        return str(refused.value)

    async def test_an_empty_dataset(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner, entities=False)
        assert "no entities" in await self._refused(session, dataset, owner)

    async def test_validation_errors(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        state = await ensure_dataset_facade_for_write(dataset, session)
        node = next(iter(state.nodes_by_id.values()))
        state.update_node(node.id, {"alias": "study-1"}, skip_validation=True)
        await save_dataset_state(session, dataset, state, owner.token)
        await session.commit()

        assert "Validate" in await self._refused(session, dataset, owner)

    async def test_a_draft_specification(self, session) -> None:
        from metaseed_hub.models import SpecDraft

        owner = await person(session)
        draft = SpecDraft(
            tenant_id=owner.tenant_id, user_id=owner.id, name="ena", version="1.0", spec_data={}
        )
        session.add(draft)
        await session.commit()
        dataset = await dataset_of(session, owner, entities=False, spec_draft_id=draft.id)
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
        owner = await person(session, [CROPXR])
        from metaseed.specs.loader import SpecLoader

        ena = SpecLoader(profile="ena").load_profile("1.0", "ena").model_dump(mode="json")
        spec = Spec(
            tenant_id=owner.tenant_id, name="ena", version="1.0", spec_data=ena, audience_urn=CROPXR
        )
        session.add(spec)
        await session.commit()
        dataset = await dataset_of(session, owner, spec_id=spec.id)

        message = await self._refused(session, dataset, owner, audience_urn=None)
        assert "cropxr" in message.lower()

    async def test_content_already_published(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        await publish_release(session, dataset, owner)

        assert "release 1" in (await self._refused_after_first(session, dataset, owner)).lower()

    async def _refused_after_first(self, session, dataset, owner) -> str:
        with pytest.raises(PublicationRefusedError) as refused:
            await publish_release(session, dataset, owner)
        await session.rollback()
        return str(refused.value)

    async def test_no_personal_data_confirmation(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        assert "personal data" in await self._refused(
            session, dataset, owner, personal_data_checked=False
        )

    async def test_no_curator(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        assert "curator" in await self._refused(
            session, dataset, owner, curators=[{"name": " ", "orcid": ""}]
        )

    async def test_a_license_nobody_can_resolve(self, session) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        assert "license" in await self._refused(
            session, dataset, owner, license_choice="free for academics"
        )

    async def test_a_collaboration_the_publisher_is_not_in(self, session) -> None:
        owner = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        assert "other" in (await self._refused(session, dataset, owner, audience_urn=OTHER)).lower()


class TestWhoSeesIt:
    async def test_a_collaboration_release_reaches_its_members_only(self, session, app_db) -> None:
        owner = await person(session, [CROPXR])
        member = await person(session, [CROPXR])
        outsider = await person(session, [OTHER])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        assert [r.id for r in await visible_releases(session, member.id)] == [release.id]
        assert await visible_releases(session, outsider.id) == []
        assert get_page(f"/hub/releases/{release.id}", member.token).status_code == 200
        assert get_page(f"/hub/releases/{release.id}", outsider.token).status_code == 404

    async def test_an_everyone_release_reaches_every_user(self, session) -> None:
        owner = await person(session)
        stranger = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        assert release.id in [r.id for r in await visible_releases(session, stranger.id)]

    async def test_the_datasets_page_lists_it_under_published_datasets(
        self, session, app_db
    ) -> None:
        owner = await person(session, [CROPXR])
        member = await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner, audience_urn=CROPXR)

        html = get_page("/hub/", member.token).text
        section = html[html.index('data-testid="published-datasets"') :]
        assert dataset.name in section
        assert f'href="/hub/releases/{release.id}"' in section
        assert "cropxr" in section


class TestThePublishControl:
    async def test_an_owner_sees_publish_with_the_audiences_and_their_size(
        self, session, app_db
    ) -> None:
        owner = await person(session, [CROPXR])
        await person(session, [CROPXR])
        dataset = await dataset_of(session, owner)

        html = get_page(f"/hub/datasets/{dataset.id}", owner.token).text

        dialog = html[html.index('data-testid="publish-dialog"') :]
        share_block = html[html.index('class="sidebar-share"') :]
        share_block = share_block[: share_block.index('class="sidebar-section sidebar-actions"')]
        assert 'data-testid="publish-button"' in share_block, "Publish sits beside Share"
        assert f'value="{CROPXR}"' in dialog
        assert "cropxr: 2 members" in dialog
        assert 'name="personal_data_checked"' in dialog
        assert 'value="Test User"' in dialog  # the publisher's own name, as the first curator
        assert "Curators" in dialog
        rows, template = dialog.split("<template", 1)
        assert rows.count('name="curator_name"') == 1, "one row to start, not a fixed number"
        assert 'name="curator_name"' in template, "rows are added from a template"
        assert 'data-testid="add-curator"' in dialog
        assert "data-move-curator-up" in template and "data-move-curator-down" in template

    async def test_an_import_shows_whom_it_is_cited_by(self, session, app_db) -> None:
        owner = await person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": None,
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
            "creators": [{"name": "Example Sequencing Centre", "orcid": ""}],
        }
        dataset = await dataset_of(session, owner, origin=origin)

        html = get_page(f"/hub/datasets/{dataset.id}", owner.token).text

        fixed = html[html.index('data-testid="publish-fixed-creators"') :][:400]
        assert "Example Sequencing Centre" in fixed

    async def test_every_curator_given_is_kept_in_order(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        names = [f"Curator {n} Example" for n in range(1, 8)]

        post_form(
            f"/hub/datasets/{dataset.id}/publish",
            owner.token,
            {
                "curator_name": names,
                "curator_orcid": [""] * len(names),
                "license_choice": "CC-BY-4.0",
                "personal_data_checked": "on",
            },
        )

        release = (
            await session.execute(
                select(DatasetRelease).where(DatasetRelease.dataset_id == dataset.id)
            )
        ).scalar_one()
        assert [c["name"] for c in release.curators] == names

    async def test_publishing_from_the_dialog_opens_the_release(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        response = post_form(
            f"/hub/datasets/{dataset.id}/publish",
            owner.token,
            {
                "audience_urn": "",
                "curator_name": ["Ada Example", ""],
                "curator_orcid": ["", ""],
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

        owner = await person(session)
        editor = await person(session)
        dataset = await dataset_of(session, owner)
        await add_member(
            session,
            resource_for("dataset"),
            dataset.id,
            actor_id=owner.id,
            email=editor.user.email,
            role=Role.EDITOR,
        )
        response = post_form(
            f"/hub/datasets/{dataset.id}/publish",
            editor.token,
            {"curator_name": "Ada", "license_choice": "CC-BY-4.0", "personal_data_checked": "on"},
        )

        assert response.status_code == 403


class TestTheReleasePage:
    async def test_it_shows_what_the_release_records_and_a_citation(self, session, app_db) -> None:
        owner = await person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
            "license": INSDC,
            "retrieved_at": "2026-11-28T09:30:00+00:00",
            "creators": [{"name": "Example Sequencing Centre", "orcid": ""}],
        }
        dataset = await dataset_of(session, owner, origin=origin)
        release = await publish_release(
            session,
            dataset,
            owner,
            curators=[
                {"name": "Ada Example", "orcid": "0000-0000-0000-0000"},
                {"name": "Ben Example", "orcid": ""},
            ],
        )

        html = get_page(f"/hub/releases/{release.id}", owner.token).text

        citation = html[html.index('data-testid="release-citation"') :]
        citation = citation[: citation.index("</")]
        year = release.created_at.strftime("%Y")
        short = release.content_hash[:19]
        expected = (
            f"Example Sequencing Centre ({year}). {dataset.name}, release 1 ({short}). "
            "Derived from ENA PRJEB1234. Curated by Ada Example, Ben Example. Metaseed Hub."
        )
        assert expected in citation, citation
        assert f'href="{INSDC}"' in html
        assert "https://orcid.org/0000-0000-0000-0000" in html
        assert "Soil cores" in html  # the entities, read-only
        assert 'data-testid="copy-citation"' in html
        assert 'data-testid="copy-release-link"' in html

    async def test_the_timeline_links_the_release(self, session, app_db) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        html = get_page(f"/hub/datasets/{dataset.id}/versions", owner.token).text

        assert "Published release 1" in html
        assert f'href="/hub/releases/{release.id}"' in html
        assert "Everyone" in html
