"""Each version on a New Dataset card offers its own example, or none.

The Standards tab offered one version dropdown marked *(latest)* and a With
Example button for whichever version was chosen, shown when the latest version
had an example. The cards are now drawn from metaseed's standard_choices and
its version_choices macro: the latest version first, the rest under Older
versions, each with its own Create and, when it ships one, With Example. See
docs/developer/architecture.md, *Integration with metaseed*.
"""

from __future__ import annotations

import re
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from metaseed import examples

from metaseed_hub.auth import TokenUser
from metaseed_hub.main import create_app

_TOKEN = TokenUser(sub="kc-1", email="u@example.org", name="U", roles=[])


def _card(page: str, profile: str) -> str:
    start = page.index(f'data-profile="{profile}"')
    end = page.find('class="standard-card"', start)
    return page[start : end if end != -1 else len(page)]


async def test_each_version_offers_its_own_example(app_db, monkeypatch) -> None:
    # Every shipped version has an example, so the latest one's is hidden: the
    # page offered With Example for an older version only because the latest
    # had one.
    real = examples.example_exists
    monkeypatch.setattr(
        examples,
        "example_exists",
        lambda profile, version: real(profile, version) and (profile, version) != ("miappe", "1.2"),
    )
    with patch(
        "metaseed_hub.ui.dependencies.get_current_user_from_cookie",
        AsyncMock(return_value=_TOKEN),
    ):
        page = TestClient(create_app()).get("/hub/datasets/new").text
    card = _card(page, "miappe")
    latest, older = card.split('<details class="profile-older-versions">')

    assert re.search(r'data-testid="create-miappe-v1\.2"[^>]*>\s*Create v1\.2\s*<', latest)
    assert 'data-testid="example-miappe-v1.2"' not in card
    assert 'data-testid="create-miappe-v1.1"' in older
    assert 'data-testid="example-miappe-v1.1"' in older
    assert "(latest)" not in card
