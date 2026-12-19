"""Every hub page loads metaseed's escape.js before the metaseed scripts it serves.

metaseed defines ``escapeHtml`` once, in ``static/js/escape.js`` (metaseed #722),
and its scripts call it without defining their own. A hub page that loads one
of them without escape.js first stops with ``escapeHtml is not defined``: no
graph, no lookup results, no explorer panel, no autocomplete (#396).

base.html loads escape.js in its head, before ``{% block head %}``, so it comes
first on every page that extends base.html; this holds that arrangement.
"""

from __future__ import annotations

import re

from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC_DIR

from metaseed_hub.ui.app import TEMPLATES_DIR

ESCAPE = "escape.js"
#: The hub serves metaseed's static files at /static and /hub/static; its own at /hub/hub-static.
_METASEED_SCRIPT = re.compile(r'<script src="(?:/hub)?/static/js/([\w.-]+\.js)')


def _metaseed_scripts(text: str) -> list[tuple[int, str]]:
    return [(match.start(), match[1]) for match in _METASEED_SCRIPT.finditer(text)]


def test_metaseed_ships_escape_js() -> None:
    assert (METASEED_STATIC_DIR / "js" / ESCAPE).is_file()


def test_base_loads_escape_js_before_every_metaseed_script() -> None:
    text = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8")
    scripts = _metaseed_scripts(text)
    escapes = [at for at, name in scripts if name == ESCAPE]

    assert escapes, "base.html does not load escape.js"
    assert escapes[0] < text.index("{% block head %}"), (
        "escape.js must come before the pages' head block"
    )
    assert all(escapes[0] <= at for at, _ in scripts)


def test_every_page_with_a_metaseed_script_extends_base() -> None:
    """A page outside base.html would load its metaseed scripts without escape.js."""
    outside = [
        str(path.relative_to(TEMPLATES_DIR))
        for path in TEMPLATES_DIR.rglob("*.html")
        if path.name != "base.html" or path.parent != TEMPLATES_DIR
        if _metaseed_scripts(text := path.read_text(encoding="utf-8"))
        and '{% extends "base.html" %}' not in text
        and ESCAPE not in text
    ]

    assert outside == []
