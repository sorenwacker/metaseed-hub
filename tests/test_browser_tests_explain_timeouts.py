"""A browser test waits for a created record's page with ``wait_for_created``.

The waits for the page a create redirects to time out on CI now and then, with
no server error and a green rerun (#203). Written by hand, as each test once
did, such a wait fails with a bare ``TimeoutException`` that says nothing about
the cause. ``tests/selenium_waits.wait_for_created`` reports where the browser
was, the page's notifications and console, and the database sessions waiting
on a lock. This gate keeps a new test from writing the wait by hand.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

TESTS = Path(__file__).parent

#: A hand-written wait for a created record's page: the address leaving ``/new``.
_HAND_WRITTEN = re.compile(r"""["']/new["'] not in \w+\.current_url""")


@pytest.mark.parametrize(
    "module", sorted(TESTS.glob("test_selenium*.py")), ids=lambda path: path.name
)
def test_a_created_record_s_page_is_awaited_with_wait_for_created(module: Path) -> None:
    lines = [
        number
        for number, line in enumerate(module.read_text().splitlines(), 1)
        if _HAND_WRITTEN.search(line)
    ]
    assert not lines, (
        f"{module.name} waits for a created record's page by hand at lines {lines}; "
        "use wait_for_created from tests/selenium_waits.py, which says why it timed out"
    )


#: Chrome options built by hand, which leave the network log off.
_OWN_OPTIONS = re.compile(r"\bOptions\(\)")


@pytest.mark.parametrize(
    "module", sorted(TESTS.glob("test_selenium*.py")), ids=lambda path: path.name
)
def test_a_browser_is_started_with_its_network_log_on(module: Path) -> None:
    """``wait_for_created`` reads what the browser sent from Chrome's network log,
    which only ``browser_options()`` turns on."""
    lines = [
        number
        for number, line in enumerate(module.read_text().splitlines(), 1)
        if _OWN_OPTIONS.search(line)
    ]
    assert not lines, (
        f"{module.name} builds Chrome options by hand at lines {lines}; use browser_options "
        "from tests/selenium_waits.py, so a stalled create can say what the browser sent"
    )
