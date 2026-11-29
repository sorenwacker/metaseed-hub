"""What a release page offers beyond its record: newer releases, changes, exports, DCAT, graph.

See docs/datasets/publishing.md, *Viewing a release* and *Catalogue record*.
"""

from __future__ import annotations

import json
import re
from io import BytesIO

import yaml
from openpyxl import load_workbook

from tests.release_helpers import (
    dataset_of,
    get_page,
    person,
    post_form,
    publish_release,
    set_title,
)


async def _two_releases(session):
    owner = await person(session)
    dataset = await dataset_of(session, owner)
    first = await publish_release(session, dataset, owner)
    await set_title(session, dataset, owner, "Sand cores")
    second = await publish_release(session, dataset, owner)
    return owner, dataset, first, second


def _jsonld(html: str) -> dict:
    match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert match, "the release page embeds no DCAT record"
    return json.loads(match.group(1))


class TestNewerReleases:
    async def test_an_older_release_points_to_the_newer_one(self, session, app_db) -> None:
        owner, _dataset, first, second = await _two_releases(session)

        older = get_page(f"/hub/releases/{first.id}", owner.token).text
        newer = get_page(f"/hub/releases/{second.id}", owner.token).text

        notice = older[older.index('data-testid="newer-release"') :]
        assert f'href="/hub/releases/{second.id}"' in notice[:400]
        assert 'data-testid="newer-release"' not in newer


class TestChangesSincePrevious:
    async def test_the_second_release_lists_what_changed(self, session, app_db) -> None:
        owner, _dataset, first, second = await _two_releases(session)

        html = get_page(f"/hub/releases/{second.id}", owner.token).text
        changes = html[html.index('data-testid="release-changes"') :]
        assert "Changes since release 1" in changes
        assert "Sand cores" in changes[:3000]
        assert (
            'data-testid="release-changes"'
            not in get_page(f"/hub/releases/{first.id}", owner.token).text
        )


class TestExports:
    async def test_the_yaml_names_the_release_and_reads_back(self, session, app_db) -> None:
        owner, dataset, first, _second = await _two_releases(session)

        response = get_page(f"/hub/releases/{first.id}/export/yaml", owner.token)

        assert response.status_code == 200
        head = response.text.split("\n\n", 1)[0]
        assert head.startswith("#")
        assert f"# Dataset: {dataset.name}" in head
        assert "# Release: 1" in head
        assert f"# Content hash: {first.content_hash}" in head
        assert "# License: CC-BY-4.0" in head
        assert f"/hub/releases/{first.id}" in head
        document = yaml.safe_load(response.text)
        assert any(e.get("title") == "Soil cores" for e in document["entities"])

    async def test_the_workbook_starts_with_a_release_sheet(self, session, app_db) -> None:
        owner, _dataset, first, _second = await _two_releases(session)

        response = get_page(f"/hub/releases/{first.id}/export", owner.token)

        workbook = load_workbook(BytesIO(response.content))
        assert workbook.sheetnames[0] == "Release"
        cells = {
            row[0]: row[1] for row in workbook["Release"].iter_rows(values_only=True) if row[0]
        }
        assert cells["Release"] == 1
        assert cells["Content hash"] == first.content_hash
        assert cells["License"] == "CC-BY-4.0"

    async def test_the_canonical_json_hashes_to_the_content_hash(self, session, app_db) -> None:
        import hashlib

        owner, _dataset, first, _second = await _two_releases(session)

        response = get_page(f"/hub/releases/{first.id}/export/canonical.json", owner.token)

        assert response.status_code == 200
        assert "sha256:" + hashlib.sha256(response.content).hexdigest() == first.content_hash

    async def test_a_withdrawn_release_has_no_exports(self, session, app_db) -> None:
        owner, _dataset, first, _second = await _two_releases(session)
        post_form(f"/hub/releases/{first.id}/unpublish", owner.token, {"reason": "Wrong"})

        assert get_page(f"/hub/releases/{first.id}/export/yaml", owner.token).status_code == 404


class TestTheCatalogueRecord:
    async def test_it_describes_the_release_and_the_one_before(self, session, app_db) -> None:
        owner, _dataset, first, second = await _two_releases(session)

        record = json.dumps(_jsonld(get_page(f"/hub/releases/{second.id}", owner.token).text))

        assert "http://purl.org/dc/terms/license" in record or "dct:license" in record
        assert "spdx.org/licenses/CC-BY-4.0" in record
        assert f"/hub/releases/{first.id}" in record  # dcat:previousVersion
        assert "Ada Example" in record  # dct:creator: in the hub, the curators
        assert second.content_hash.removeprefix("sha256:") in record  # spdx:checksum
        assert "http://purl.org/adms/status/Completed" in record

    async def test_a_withdrawn_release_says_so_in_its_record(self, session, app_db) -> None:
        owner, _dataset, first, _second = await _two_releases(session)
        post_form(f"/hub/releases/{first.id}/unpublish", owner.token, {"reason": "Wrong"})

        record = json.dumps(_jsonld(get_page(f"/hub/releases/{first.id}", owner.token).text))

        assert "http://purl.org/adms/status/Withdrawn" in record


class TestTheGraph:
    async def test_a_release_has_its_own_graph(self, session, app_db) -> None:
        owner, _dataset, first, _second = await _two_releases(session)

        page = get_page(f"/hub/releases/{first.id}/graph", owner.token)
        data = get_page(f"/hub/releases/{first.id}/api/graph", owner.token)

        assert page.status_code == 200
        assert f"/hub/releases/{first.id}/api/graph" in page.text
        assert data.status_code == 200
        assert data.json()["nodes"]
        release_page = get_page(f"/hub/releases/{first.id}", owner.token).text
        assert f'href="/hub/releases/{first.id}/graph"' in release_page
        assert f'href="/hub/releases/{first.id}/export/yaml"' in release_page


class TestCuratorsInTheRecord:
    async def test_an_imported_release_names_its_curators_as_contributors(
        self, session, app_db
    ) -> None:
        owner = await person(session)
        origin = {
            "kind": "repository",
            "repository": "ENA",
            "identifier": "PRJEB1234",
            "record_url": "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234",
            "license": "https://www.insdc.org/policy/",
            "retrieved_at": "2026-11-28T09:30:00+00:00",
            "creators": [{"name": "Example Sequencing Centre", "orcid": ""}],
        }
        dataset = await dataset_of(session, owner, origin=origin)
        release = await publish_release(session, dataset, owner)

        text = json.dumps(_jsonld(get_page(f"/hub/releases/{release.id}", owner.token).text))

        assert "http://purl.org/dc/terms/contributor" in text or "dct:contributor" in text
        assert "Example Sequencing Centre" in text and "Ada Example" in text
