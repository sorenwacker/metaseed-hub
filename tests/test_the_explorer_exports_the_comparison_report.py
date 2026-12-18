"""The hub's explorer downloads the comparison of two profiles, as the standalone app does (#408).

The hub compared profiles in its diagram but offered no download of the
comparison: its MD and CSV buttons documented the first profile only. The
report is metaseed's (``comparison_report``, metaseed #768), read through the
loader the explorer compares with, so the hub holds no second implementation.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_the_explorer_exports_the_model import _get

TEMPLATES = Path(__file__).resolve().parents[1] / "src" / "metaseed_hub" / "ui" / "templates"
PAIR = "miappe/1.1,miappe/1.2"


@pytest.mark.asyncio
async def test_two_versions_report_as_markdown_csv_and_html(session) -> None:
    markdown, csv, html = await _get(
        session,
        f"/hub/explore/report/markdown/{PAIR}",
        f"/hub/explore/report/csv/{PAIR}",
        f"/hub/explore/report/html/{PAIR}",
    )

    assert markdown.status_code == 200
    assert "## Version bump" in markdown.text
    assert "## Breaking changes (" in markdown.text
    assert (
        markdown.headers["content-disposition"]
        == 'attachment; filename="miappe-1.1-vs-miappe-1.2.md"'
    )
    header, *rows = csv.text.strip().splitlines()
    assert header == "target,kind,compatibility,attribute,old,new"
    assert any(",breaking," in row for row in rows)
    assert "<h2>Version bump</h2>" in html.text
    assert html.headers["content-type"].startswith("text/html")


@pytest.mark.asyncio
async def test_one_profile_is_not_a_comparison(session) -> None:
    (response,) = await _get(session, "/hub/explore/report/markdown/miappe/1.2")

    assert response.status_code == 400
    assert "two profiles" in response.text


@pytest.mark.asyncio
async def test_a_profile_the_caller_cannot_open_is_not_found(session) -> None:
    (response,) = await _get(session, "/hub/explore/report/markdown/miappe/1.2,no-such-profile/9.9")

    assert response.status_code == 404
    # A fixed sentence: the loader's exception text stays in the log.
    assert response.text == "A profile in this comparison does not exist, or you may not open it."


def test_the_explorer_offers_it_while_comparing() -> None:
    explore = (TEMPLATES / "explore" / "index.html").read_text(encoding="utf-8")

    for fmt in ("markdown", "csv", "html"):
        assert f"exportReport('{fmt}')" in explore
    assert "exploreUrl('report', format, currentProfiles)" in explore


def test_the_explorer_encodes_the_profiles_it_puts_in_a_url() -> None:
    """A profile name reaches the address bar only URL-encoded, never as markup or a scheme."""
    explore = (TEMPLATES / "explore" / "index.html").read_text(encoding="utf-8")
    builder = explore[explore.index("function exploreUrl") :]
    builder = builder[: builder.index("\n}\n")]

    assert "encodeURIComponent(format)" in builder
    assert ".map(encodeURIComponent)" in builder
    assert "location.href = `" not in explore
