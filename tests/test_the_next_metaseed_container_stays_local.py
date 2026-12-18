"""`make next` serves the hub on this machine only, from an image without secrets.

docs/developer/contributing.md, *Testing against the next metaseed*, says the
port is published on the host's 127.0.0.1 only, since the development
SECRET_KEY is public, and that the image holds no `.env`. These tests hold the
Makefile and the build context to that.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _next_recipe() -> str:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    match = re.search(r"^next:.*\n((?:\t.*\n|.*\\\n)+)", text, re.MULTILINE)
    assert match, "the Makefile has no `next` target"
    return match[1]


def test_the_port_is_published_on_the_host_s_localhost_only() -> None:
    recipe = _next_recipe()
    published = re.findall(r"(?:-p|--publish)[ =](\S+)", recipe)

    assert published == ["127.0.0.1:7001:7001"]
    assert "--network host" not in recipe and "--net=host" not in recipe


def test_the_build_context_holds_no_env_file() -> None:
    """An allowlist: everything is left out but what the image needs."""
    lines = [
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]

    assert lines[0] == "*"
    assert not [line for line in lines[1:] if line.startswith("!") and ".env" in line]
