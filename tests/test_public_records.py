"""A release published to Everyone has a public DCAT record; the hub has a paged catalogue.

See docs/datasets/publishing.md, *Public record* and *The catalogue* (#307).
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, RDF

from metaseed_hub.main import create_app
from tests.release_helpers import (
    CROPXR,
    dataset_of,
    get_page,
    person,
    post_form,
    publish_release,
)

HYDRA = Namespace("http://www.w3.org/ns/hydra/core#")
ADMS = Namespace("http://www.w3.org/ns/adms#")
RESTRICTED = URIRef("http://publications.europa.eu/resource/authority/access-right/RESTRICTED")
TURTLE = {"Accept": "text/turtle"}
JSONLD = {"Accept": "application/ld+json"}


@pytest.fixture
async def app_db(session):
    """The app's database without a connection pool.

    A TestClient used without ``with`` runs each request on its own event loop.
    With the shared pooled engine, a second request from a visitor who is not
    signed in failed here with "attached to a different loop" (signed-in
    requests did not). Without a pool every request opens its connection on
    its own loop; production runs one loop and keeps its pool.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from metaseed_hub.database import db
    from tests.conftest import _test_database_url

    db._engine = create_async_engine(_test_database_url(), poolclass=NullPool)
    db._session_factory = async_sessionmaker(db._engine, expire_on_commit=False)
    yield
    await db.disconnect()


def anonymous() -> TestClient:
    """A browser that is not signed in."""
    return TestClient(create_app())


def graph_of(text: str, fmt: str = "turtle") -> Graph:
    return Graph().parse(data=text, format=fmt)


def link_of(release: Any) -> URIRef:
    return URIRef(f"http://testserver/hub/releases/{release.id}")


@pytest.fixture
def publisher(monkeypatch):
    from metaseed_hub.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "publisher_name", "Example Institute")
    monkeypatch.setattr(settings, "publisher_url", "https://institute.example.org")
    monkeypatch.setattr(settings, "contact_email", "data@institute.example.org")
    return settings


class TestTheRecord:
    async def test_it_describes_the_release_and_nothing_of_its_data(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner, title="Soil cores")
        release = await publish_release(session, dataset, owner)

        response = anonymous().get(f"/hub/releases/{release.id}", headers=TURTLE)

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/turtle")
        graph = graph_of(response.text)
        node = link_of(release)
        assert (node, RDF.type, DCAT.Dataset) in graph
        assert (node, DCTERMS.title, Literal(f"{dataset.name}, release 1")) in graph
        assert (node, DCAT.version, Literal("Release 1")) in graph
        assert (node, DCTERMS.description, Literal("Cores from a field.")) in graph
        assert (node, DCTERMS.license, URIRef("https://spdx.org/licenses/CC-BY-4.0.html")) in graph
        assert (node, DCTERMS.accessRights, RESTRICTED) in graph
        assert (node, DCTERMS.issued, None) in graph
        assert (node, DCTERMS.modified, None) in graph
        assert list(graph.objects(node, DCTERMS.creator)), "the release's creators are named"
        publisher_node = graph.value(node, DCTERMS.publisher)
        assert "Example Institute" in {str(o) for o in graph.objects(publisher_node, None)}
        # The title the dataset's own fields give is not repeated as a field value,
        # and nothing beyond the record's properties leaks out of the data.
        assert "Soil cores" not in response.text
        assert "study-1" not in response.text

    async def test_the_contact_is_the_operator_never_a_person_in_the_data(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        text = anonymous().get(f"/hub/releases/{release.id}", headers=TURTLE).text

        assert "data@institute.example.org" in text
        assert owner.user.email not in text

    async def test_it_is_served_as_json_ld_too(self, session, app_db, publisher) -> None:
        owner = await person(session)
        release = await publish_release(session, await dataset_of(session, owner), owner)

        response = anonymous().get(f"/hub/releases/{release.id}", headers=JSONLD)

        assert response.headers["content-type"].startswith("application/ld+json")
        assert (link_of(release), RDF.type, DCAT.Dataset) in graph_of(response.text, "json-ld")

    async def test_the_previous_version_is_the_last_public_release_before_it(
        self, session, app_db, publisher
    ) -> None:
        from tests.release_helpers import set_title

        owner = await person(session, groups=[CROPXR])
        dataset = await dataset_of(session, owner)
        first = await publish_release(session, dataset, owner)
        await set_title(session, dataset, owner, "Second")
        await publish_release(session, dataset, owner, audience_urn=CROPXR)
        await set_title(session, dataset, owner, "Third")
        third = await publish_release(session, dataset, owner)

        graph = graph_of(anonymous().get(f"/hub/releases/{third.id}", headers=TURTLE).text)

        assert (link_of(third), DCAT.previousVersion, link_of(first)) in graph

    async def test_a_copy_names_the_release_it_was_copied_from(
        self, session, app_db, publisher
    ) -> None:
        from metaseed_hub.models import Dataset

        owner = await person(session)
        original = await publish_release(session, await dataset_of(session, owner), owner)
        post_form(f"/hub/releases/{original.id}/copy", owner.token, {"name": "test-the-copy"})
        from sqlalchemy import select

        copy = (
            await session.execute(select(Dataset).where(Dataset.name == "test-the-copy"))
        ).scalar_one()
        derived = await publish_release(session, copy, owner)

        graph = graph_of(anonymous().get(f"/hub/releases/{derived.id}", headers=TURTLE).text)

        assert (link_of(derived), DCTERMS.source, link_of(original)) in graph

    async def test_an_unpublished_release_keeps_its_record_marked_withdrawn(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session)
        release = await publish_release(session, await dataset_of(session, owner), owner)
        post_form(f"/hub/releases/{release.id}/unpublish", owner.token, {"reason": "Wrong site"})

        response = anonymous().get(f"/hub/releases/{release.id}", headers=TURTLE)

        assert response.status_code == 200
        status = URIRef("http://purl.org/adms/status/Withdrawn")
        assert (link_of(release), ADMS.status, status) in graph_of(response.text)

    async def test_it_is_computed_when_published_and_kept(self, session, app_db) -> None:
        owner = await person(session)
        release = await publish_release(session, await dataset_of(session, owner), owner)

        assert release.record == {
            "description": "Cores from a field.",
            "keywords": [],
            "themes": [],
        }


class TestACollaborationRelease:
    async def test_it_has_no_record_and_asks_a_stranger_to_sign_in(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session, groups=[CROPXR])
        release = await publish_release(
            session, await dataset_of(session, owner), owner, audience_urn=CROPXR
        )

        as_data = anonymous().get(
            f"/hub/releases/{release.id}", headers=TURTLE, follow_redirects=False
        )
        as_page = anonymous().get(f"/hub/releases/{release.id}", follow_redirects=False)

        assert as_data.status_code in (302, 303, 401)
        assert as_page.status_code in (302, 303)
        assert "Link" not in as_page.headers


class TestThePublicPage:
    async def test_a_stranger_sees_the_record_not_the_data(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)
        release = await publish_release(session, dataset, owner)

        response = anonymous().get(f"/hub/releases/{release.id}")

        assert response.status_code == 200
        html = response.text
        assert 'data-testid="public-record"' in html
        assert f"{dataset.name}, release 1" in html
        assert "Sign in to see the data" in html
        assert 'type="application/ld+json"' in html
        assert "Soil cores" not in html

    async def test_a_signed_in_reader_gets_the_full_release_page(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session)
        release = await publish_release(session, await dataset_of(session, owner), owner)

        html = get_page(f"/hub/releases/{release.id}", owner.token).text

        assert 'data-testid="public-record"' not in html
        assert "Soil cores" in html
        assert 'type="application/ld+json"' in html

    async def test_every_response_signposts_the_record(self, session, app_db, publisher) -> None:
        owner = await person(session)
        release = await publish_release(session, await dataset_of(session, owner), owner)

        links = anonymous().get(f"/hub/releases/{release.id}").headers["link"]

        assert 'rel="describedby"; type="text/turtle"' in links
        assert 'rel="describedby"; type="application/ld+json"' in links
        assert '<https://spdx.org/licenses/CC-BY-4.0.html>; rel="license"' in links
        assert f'<http://testserver/hub/releases/{release.id}>; rel="cite-as"' in links

    async def test_the_release_page_offers_the_record_as_files(
        self, session, app_db, publisher
    ) -> None:
        owner = await person(session, groups=[CROPXR])
        public = await publish_release(session, await dataset_of(session, owner), owner)
        private = await publish_release(
            session, await dataset_of(session, owner), owner, audience_urn=CROPXR
        )

        html = get_page(f"/hub/releases/{public.id}", owner.token).text
        assert f"/hub/releases/{public.id}/record.ttl" in html
        assert f"/hub/releases/{public.id}/record.jsonld" in html
        assert "/record.ttl" not in get_page(f"/hub/releases/{private.id}", owner.token).text

        file = anonymous().get(f"/hub/releases/{public.id}/record.ttl")
        assert file.status_code == 200
        assert "attachment" in file.headers["content-disposition"]
        assert (link_of(public), RDF.type, DCAT.Dataset) in graph_of(file.text)


class TestTheCatalogue:
    async def test_it_lists_public_live_releases_only(self, session, app_db, publisher) -> None:
        owner = await person(session, groups=[CROPXR])
        public = await publish_release(session, await dataset_of(session, owner), owner)
        private = await publish_release(
            session, await dataset_of(session, owner), owner, audience_urn=CROPXR
        )
        withdrawn = await publish_release(session, await dataset_of(session, owner), owner)
        post_form(f"/hub/releases/{withdrawn.id}/unpublish", owner.token, {"reason": "Wrong"})

        response = anonymous().get("/hub/catalog")

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/turtle")
        listed = set(graph_of(response.text).objects(None, DCAT.dataset))
        assert link_of(public) in listed
        assert link_of(private) not in listed
        assert link_of(withdrawn) not in listed

    async def test_it_is_paged_with_hydra_and_a_walk_sees_each_release_once(
        self, session, app_db, publisher, monkeypatch
    ) -> None:
        import metaseed_hub.public_records as public_records

        monkeypatch.setattr(public_records, "PAGE_SIZE", 2)
        owner = await person(session)
        releases = [
            await publish_release(session, await dataset_of(session, owner), owner)
            for _ in range(5)
        ]
        wanted = {link_of(r) for r in releases}

        client, url, seen, pages = anonymous(), "/hub/catalog", [], 0
        while url:
            graph = graph_of(client.get(url).text)
            pages += 1
            seen += list(graph.objects(None, DCAT.dataset))
            view = next(graph.subjects(RDF.type, HYDRA.PartialCollectionView))
            assert int(graph.value(view, HYDRA.totalItems)) >= 5
            assert graph.value(view, HYDRA.first) is not None
            nxt = graph.value(view, HYDRA.next)
            url = str(nxt).removeprefix("http://testserver") if nxt else None

        mine = [s for s in seen if s in wanted]
        assert sorted(mine) == sorted(wanted)
        assert len(mine) == len(set(mine))
        assert pages >= 3

    async def test_a_page_is_not_the_catalogue_itself(self, session, app_db, publisher) -> None:
        graph = graph_of(anonymous().get("/hub/catalog").text)

        catalog = next(graph.subjects(RDF.type, DCAT.Catalog))
        view = next(graph.subjects(RDF.type, HYDRA.PartialCollectionView))
        assert view != catalog
        assert (catalog, HYDRA.view, view) in graph

    async def test_it_is_served_as_json_ld_on_request(self, session, app_db, publisher) -> None:
        response = anonymous().get("/hub/catalog", headers=JSONLD)

        assert response.headers["content-type"].startswith("application/ld+json")
        assert next(graph_of(response.text, "json-ld").subjects(RDF.type, DCAT.Catalog))

    async def test_every_page_links_to_it(self, session, app_db) -> None:
        owner = await person(session)

        assert 'href="/hub/catalog"' in get_page("/hub/datasets", owner.token).text


class TestWorkingDatasetsHaveNoDcat:
    async def test_the_dataset_page_embeds_no_record_and_negotiates_none(
        self, session, app_db
    ) -> None:
        owner = await person(session)
        dataset = await dataset_of(session, owner)

        page = get_page(f"/hub/datasets/{dataset.id}", owner.token)

        assert 'type="application/ld+json"' not in page.text
        assert 'rel="describedby"' not in page.headers.get("link", "")

    def test_there_is_no_dcat_integration(self) -> None:
        from metaseed_hub.features import FEATURES

        assert "dcat" not in FEATURES
