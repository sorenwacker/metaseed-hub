"""Hub pages load scripts from the hub, each stamped with the release version."""

from __future__ import annotations

import re
from pathlib import Path

_TEMPLATES = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub" / "ui" / "templates"


def test_no_hub_template_loads_a_cdn_script() -> None:
    """Hub templates self-host JS, not reintroduce a supply-chain CDN origin."""
    pages = list(_TEMPLATES.rglob("*.html"))
    assert pages
    offenders = [
        p.relative_to(_TEMPLATES).as_posix()
        for p in pages
        if "unpkg.com" in p.read_text() or "cdn.jsdelivr" in p.read_text()
    ]
    assert not offenders, f"templates load an external CDN: {offenders}"


def test_no_static_asset_is_versioned_by_hand() -> None:
    """Every asset carries the release version, so an upgrade reaches the browser.

    The explorer scripts come from the metaseed package and were pinned as
    ?v=3 and ?v=4 by hand; metaseed 0.62.0 changed them and a cached browser
    would have kept drawing the old comparison.
    """
    pinned = [
        f"{page.relative_to(_TEMPLATES)}: {match.group(0)}"
        for page in _TEMPLATES.rglob("*.html")
        for match in re.finditer(r"\.(?:js|css)\?v=\d+", page.read_text(encoding="utf-8"))
    ]
    assert not pinned, pinned
