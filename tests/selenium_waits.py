"""Waits for a page a create redirects to, which say why when it never comes.

Browser tests that create a record wait for the redirect to its page. On CI
these waits time out now and then, with no server error and a green rerun
(#203), and a bare ``TimeoutException`` says nothing about the cause. On a
timeout this reports where the browser is, any open alert, the page's
notifications, the browser console, the requests the page completed, and the
database sessions that are waiting on a lock or holding a transaction open,
taken at the moment of the stall.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from selenium.common.exceptions import NoAlertPresentException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

#: The page of one created record: ``/hub/datasets/<uuid>`` or ``/hub/spec-builder/<uuid>``.
_CREATED = {
    "dataset": re.compile(r"/hub/datasets/[0-9a-f-]{36}"),
    "spec": re.compile(r"/hub/spec-builder/[0-9a-f-]{36}"),
}

_SESSIONS = """
SELECT pid, state, wait_event_type, wait_event,
       round(extract(epoch FROM now() - xact_start)::numeric, 1) AS xact_seconds,
       pg_blocking_pids(pid) AS blocked_by, left(query, 200) AS query
FROM pg_stat_activity
WHERE datname = current_database() AND pid <> pg_backend_pid()
  AND (state <> 'idle' OR wait_event_type = 'Lock')
"""


def wait_for_created(driver: Any, kind: str, timeout: float = 45) -> str:
    """Wait for the browser to reach the page of the record it just created.

    Args:
        driver: The browser session.
        kind: ``"dataset"`` or ``"spec"``.
        timeout: Seconds to wait.

    Returns:
        The record's id, read from the address.

    Raises:
        AssertionError: When the page is not reached in time, with what the
            browser and the database showed at that moment.
    """
    pattern = _CREATED[kind]
    try:
        WebDriverWait(driver, timeout).until(lambda d: pattern.search(d.current_url))
    except TimeoutException:
        raise AssertionError(
            f"the created {kind}'s page was not reached in {timeout:g} s\n" + _diagnosis(driver)
        ) from None
    match = pattern.search(driver.current_url)
    assert match is not None, driver.current_url
    return match.group(0).rsplit("/", 1)[1]


def _diagnosis(driver: Any) -> str:
    """What the browser and the database show, each part reported even if another fails."""
    parts: list[str] = []
    try:
        parts.append(f"alert open: {driver.switch_to.alert.text!r}")
    except NoAlertPresentException:
        pass
    for label, read in (
        ("address", lambda: driver.current_url),
        ("notifications", lambda: driver.execute_script(_NOTIFICATIONS)),
        ("completed requests", lambda: driver.execute_script(_REQUESTS)),
        ("console", lambda: [e["message"][:300] for e in driver.get_log("browser")]),
        ("database sessions", _database_sessions),
    ):
        try:
            parts.append(f"{label}: {json.dumps(read(), default=str, indent=1)}")
        # A diagnosis that fails on one part still reports the others.
        except Exception as exc:  # noqa: BLE001
            parts.append(f"{label}: could not be read ({type(exc).__name__}: {exc})")
    return "\n".join(parts)


_NOTIFICATIONS = """
return [...document.querySelectorAll('.notification, .alert, [role=alert]')]
    .filter(e => e.offsetParent !== null && e.innerText.trim())
    .map(e => e.innerText.trim().slice(0, 300));
"""

#: Requests the page has completed; one still in flight is not listed.
_REQUESTS = """
return performance.getEntriesByType('resource')
    .filter(e => ['fetch', 'xmlhttprequest'].includes(e.initiatorType))
    .map(e => `${e.name} ${e.responseStatus || ''} ${Math.round(e.duration)} ms`);
"""


def _database_sessions() -> list[dict[str, Any]]:
    """Sessions of the hub's database that are busy, waiting on a lock, or holding a transaction."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from metaseed_hub.config import get_settings

    async def _read() -> list[dict[str, Any]]:
        engine = create_async_engine(get_settings().database_url)
        try:
            async with engine.connect() as connection:
                rows = await connection.execute(text(_SESSIONS))
                return [dict(row._mapping) for row in rows]
        finally:
            await engine.dispose()

    return asyncio.run(_read())
