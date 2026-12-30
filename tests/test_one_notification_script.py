"""The hub draws notifications with metaseed's script and no copy of its own.

``hub.js`` had ``showToast`` and an ``htmx:afterSwap`` timer, the draft
editor's save result a timer, and the Explorer a ``showNotification`` that wrote
the server's error text into the page as markup; each removed an error after
three or five seconds, where metaseed keeps it until it is closed. See
docs/developer/architecture.md.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed.ui_assets import STATIC_DIR as METASEED_STATIC

UI = Path("src/metaseed_hub/ui")
_VENDORED = {"htmx.min.js", "vis-network.min.js"}
_DEFINITION = re.compile(
    r"function\s+(showNotification|showToast|armNotifications?)\b"
    r"|\b(showNotification|showToast|armNotifications?)\s*=\s*(function|\()"
)
# Every timer that removed an element in the hub removed a notification.
_TIMED_REMOVAL = re.compile(r"setTimeout\((?:(?!setTimeout).){0,300}?\.remove\(\)", re.S)


def _sources() -> list[Path]:
    scripts = [p for p in (UI / "static" / "js").glob("*.js") if p.name not in _VENDORED]
    return sorted(scripts) + sorted((UI / "templates").rglob("*.html"))


def test_the_hub_defines_no_notification_function() -> None:
    defined = [p.name for p in _sources() if _DEFINITION.search(p.read_text())]

    assert defined == []


def test_the_hub_removes_no_notification_on_a_timer_of_its_own() -> None:
    timed = [p.name for p in _sources() if _TIMED_REMOVAL.search(p.read_text())]

    assert timed == []


def test_every_page_loads_metaseed_s_notification_script() -> None:
    base = (UI / "templates" / "base.html").read_text()

    assert 'id="notification-container"' in base
    assert "/static/js/notifications.js" in base
    assert (METASEED_STATIC / "js" / "notifications.js").is_file(), (
        "the installed metaseed does not ship the script base.html loads"
    )
