"""What a release page offers beyond its record: newer releases, changes, exports, graph.

See docs/datasets/publishing.md, *Viewing a release*.
"""

from __future__ import annotations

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


class TestPageLayout:
    async def test_management_is_folded_at_the_foot_of_the_sidebar(self, session, app_db) -> None:
        owner, _dataset, _first, second = await _two_releases(session)

        html = get_page(f"/hub/releases/{second.id}", owner.token).text
        sidebar = html[html.index('<aside class="dataset-sidebar"') : html.index("</aside>")]
        manage = sidebar.index('data-testid="manage-release"')
        assert sidebar.index('data-testid="release-export"') < manage
        opening = sidebar.rindex("<", 0, manage)
        assert sidebar[opening:manage].startswith("<details")
        assert " open" not in sidebar[opening : sidebar.index(">", manage)]

    async def test_the_content_is_in_tabs_beside_the_sidebar(self, session, app_db) -> None:
        owner, _dataset, _first, second = await _two_releases(session)

        html = get_page(f"/hub/releases/{second.id}", owner.token).text
        main = html[html.index('<main class="dataset-editor"') :]
        for panel in ("release", "entities", "changes", "comments"):
            assert f'data-tab="{panel}"' in main
            assert f'id="panel-{panel}"' in main
        assert 'data-testid="release-record"' in main

    async def test_the_empty_unpublish_reason_does_not_render_as_an_error(
        self, session, app_db
    ) -> None:
        # hub.css marks a required field invalid unless its placeholder shows;
        # without one, the empty reason is red before anyone has typed.
        owner, _dataset, _first, second = await _two_releases(session)

        html = get_page(f"/hub/releases/{second.id}", owner.token).text
        field = html[html.index('id="unpublish-reason"') :]
        assert "placeholder=" in field[: field.index(">")]


class TestNoDcatRecord:
    # A catalogue record is for harvesters, which cannot sign in; a zip of one
    # behind the sign-in is a record nobody can harvest. docs/datasets/publishing.md
    ALL_FEATURES = {"ena", "pride", "brapi", "metabolights", "seek", "dcat"}

    def test_the_release_page_does_not_offer_it(self) -> None:
        from metaseed_hub.ui.routes.releases import release_export_options

        keys = {o["key"] for o in release_export_options("ena", self.ALL_FEATURES)}
        assert keys == {"ena"}

    async def test_the_export_route_refuses_it(self) -> None:
        from unittest.mock import Mock

        import pytest
        from fastapi import HTTPException

        from metaseed_hub.ui.routes.releases import release_export_adapter

        request = Mock()
        request.state.features = set(self.ALL_FEATURES)
        with pytest.raises(HTTPException) as refused:
            await release_export_adapter(request, "any", "dcat", Mock(), Mock())
        assert refused.value.status_code == 404
