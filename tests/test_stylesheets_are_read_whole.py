"""Tests read a stylesheet through its imports, never one file (#434).

``hub.css`` and the library's ``style.css`` hold only ``@import`` rules. A
test that opened either found no rule, and one that checked a rule is absent
passed whatever the parts said. ``tests/stylesheets.py`` and metaseed's
``stylesheet_text`` read the parts; this fails on a test that names the file
as a path to open. A URL the browser requests (``/hub-static/css/hub.css``) is
not a path and is not matched.
"""

from __future__ import annotations

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
OPENS_A_STYLESHEET = re.compile(
    r'(?<!hub-)static/css/hub\.css|/ "hub\.css"|"css" / "hub\.css"'
    r'|(?<!/)css/style\.css"|/ "style\.css"'
)
READERS = {"stylesheets.py", Path(__file__).name}


def test_the_pattern_sees_a_direct_read_and_not_a_url() -> None:
    assert OPENS_A_STYLESHEET.search('Path("src/metaseed_hub/ui/static/css/hub.css")')
    assert OPENS_A_STYLESHEET.search('(STATIC_DIR / "css" / "hub.css").read_text()')
    assert OPENS_A_STYLESHEET.search('(LIBRARY_STATIC / "css/style.css").read_text()')
    assert not OPENS_A_STYLESHEET.search('client.get("/hub-static/css/hub.css")')
    assert not OPENS_A_STYLESHEET.search('client.get("/static/css/style.css")')


def test_no_test_opens_a_stylesheet_file_itself() -> None:
    offenders = sorted(
        path.name
        for path in TESTS.rglob("*.py")
        if path.name not in READERS and OPENS_A_STYLESHEET.search(path.read_text())
    )

    assert not offenders, f"read the stylesheet through tests/stylesheets.py: {offenders}"
