"""The test session does not read the checkout's .env (#365, #348).

The settings read ``.env`` from the working directory. A developer's or a
deployment's values there changed what the tests saw: an ``ADMIN_ROLE`` naming
a real group failed three admin-notification tests locally that CI, which has
no ``.env``, passed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from metaseed_hub.config import get_settings


def test_a_dotenv_in_the_working_directory_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text("ADMIN_ROLE=urn:example:group:from-dotenv\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ADMIN_ROLE", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().admin_role != "urn:example:group:from-dotenv"
    finally:
        get_settings.cache_clear()
